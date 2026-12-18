#!/usr/bin/env bash
set -euo pipefail

# Section 9.4 Protocol Smoke Tests
# Verifies DoUDP, DoT, DoH, DoQ resolve www.lab.test -> 10.10.0.2 with cert verification
# and captures one pcap per protocol in captures/smoke/.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CAP_DIR="${PROJECT_ROOT}/captures/smoke"
LOGS_DIR="${PROJECT_ROOT}/logs"
CA_CERT="${PROJECT_ROOT}/certs/ca.crt"

mkdir -p "${CAP_DIR}" "${LOGS_DIR}"
cd "${PROJECT_ROOT}"

run_smoke() {
  local proto="$1"
  local pcap="${CAP_DIR}/${proto}-smoke.pcap"
  local out="${LOGS_DIR}/smoke-${proto}.txt"
  shift

  echo "=== Smoke test: ${proto} ==="
  sudo ip netns exec cn-client tcpdump -U --immediate-mode -i veth-client -nn -s 0 -w "${pcap}" >/dev/null 2>&1 &
  local td_pid=$!
  sleep 0.9

  set +e
  sudo ip netns exec cn-client "$@" > "${out}" 2>&1
  local rc=$?
  set -e

  sleep 0.5
  sudo pkill -INT -P "${td_pid}" 2>/dev/null || sudo kill -INT "${td_pid}" 2>/dev/null || true
  wait "${td_pid}" 2>/dev/null || true

  cat "${out}"
  if [[ ${rc} -ne 0 ]]; then
    echo "FAIL: ${proto} command exited with code ${rc}"
    return 1
  fi
  if ! grep -q "10\.10\.0\.2" "${out}" || ! grep -q "NOERROR" "${out}"; then
    echo "FAIL: ${proto} did not return expected NOERROR + 10.10.0.2 answer"
    return 1
  fi

  local pkts
  pkts="$(tshark -r - < "${pcap}" 2>/dev/null | wc -l)"
  if [[ "${pkts}" -lt 2 ]]; then
    echo "FAIL: ${proto} captured only ${pkts} packets in ${pcap}"
    return 1
  fi
  echo "PASS: ${proto} (${pkts} packets captured in ${pcap})"
}

run_smoke "doudp" kdig @10.10.0.2 -p 53 +timeout=2 +retry=0 www.lab.test A
run_smoke "dot"   kdig @10.10.0.2 -p 853 +tls +tls-ca="${CA_CERT}" +tls-hostname=resolver.lab.test +timeout=2 +retry=0 www.lab.test A
run_smoke "doh"   kdig @10.10.0.2 -p 8443 +https +tls-ca="${CA_CERT}" +tls-hostname=resolver.lab.test +timeout=2 +retry=0 www.lab.test A
run_smoke "doq"   kdig @10.10.0.2 -p 853 +quic +tls-ca="${CA_CERT}" +tls-hostname=resolver.lab.test +timeout=2 +retry=0 www.lab.test A

echo "=== All 4 protocol smoke tests PASSED ==="
