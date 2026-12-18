#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
LOGS_DIR="${PROJECT_ROOT}/logs"

mkdir -p "${LOGS_DIR}"
cd "${PROJECT_ROOT}"

# Stop any previous instances first
"${SCRIPT_DIR}/stop_services.sh" >/dev/null 2>&1 || true

if [[ ! -f "certs/resolver.crt" || ! -f "certs/resolver.key" ]]; then
  echo "ERROR: Missing certificates. Run ./certs/generate_certs.sh first."
  exit 1
fi

echo "Starting dnsmasq in cn-server (10.10.0.2:5353)..."
sudo ip netns exec cn-server bash -c \
  "nohup dnsmasq --no-daemon --conf-file='${PROJECT_ROOT}/configs/dnsmasq.conf' </dev/null > '${LOGS_DIR}/dnsmasq.log' 2>&1 & echo \$! > '${LOGS_DIR}/dnsmasq.pid'"

sleep 0.5
DNSMASQ_PID="$(cat "${LOGS_DIR}/dnsmasq.pid")"
if ! sudo kill -0 "${DNSMASQ_PID}" 2>/dev/null; then
  echo "ERROR: dnsmasq failed to start. See ${LOGS_DIR}/dnsmasq.log"
  cat "${LOGS_DIR}/dnsmasq.log"
  exit 1
fi

echo "Verifying dnsmasq backend directly from cn-client..."
sudo ip netns exec cn-client kdig @10.10.0.2 -p 5353 +time=2 +retry=0 www.lab.test A | tee "${LOGS_DIR}/dnsmasq-direct-check.txt"

echo "Starting dnsproxy in cn-server (DoUDP:53, DoT:853, DoH:8443, DoQ:853)..."
cd "${PROJECT_ROOT}"
sudo ip netns exec cn-server bash -c \
  "nohup dnsproxy --config-path='${PROJECT_ROOT}/configs/dnsproxy.yaml' </dev/null > '${LOGS_DIR}/dnsproxy.log' 2>&1 & echo \$! > '${LOGS_DIR}/dnsproxy.pid'"

sleep 1.0
DNSPROXY_PID="$(cat "${LOGS_DIR}/dnsproxy.pid")"
if ! sudo kill -0 "${DNSPROXY_PID}" 2>/dev/null; then
  echo "ERROR: dnsproxy failed to start. See ${LOGS_DIR}/dnsproxy.log"
  cat "${LOGS_DIR}/dnsproxy.log"
  exit 1
fi

echo "Listening sockets inside cn-server:"
sudo ip netns exec cn-server ss -tulnp | grep -E "5353|8443|853|:53 " || true

echo "Services started (dnsmasq PID=${DNSMASQ_PID}, dnsproxy PID=${DNSPROXY_PID})."
