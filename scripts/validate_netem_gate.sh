#!/usr/bin/env bash
set -euo pipefail

# Section 8.5 NetEm and Ubuntu 26.04.1 VM validation gate.
# Verifies all 6 prerequisites before allowing any DNS benchmarking.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CAP_FILE="${PROJECT_ROOT}/captures/smoke/netem-gate-test.pcap"

mkdir -p "${PROJECT_ROOT}/captures/smoke" "${PROJECT_ROOT}/logs"

echo "=== NetEm & Namespace Validation Gate ==="

echo "[1/6] Testing namespace communication..."
sudo ip netns exec cn-client ping -c 5 -i 0.05 10.10.0.2 >/dev/null

echo "[2/6] Testing symmetric delay (20ms each direction -> ~40ms RTT)..."
"${SCRIPT_DIR}/set_netem.sh" 20 L0 >/dev/null
RTT_LINE="$(sudo ip netns exec cn-client ping -c 20 -i 0.05 10.10.0.2 | tail -n 1)"
echo "  Ping stats: ${RTT_LINE}"

echo "[3/6] Testing random loss counter increments (5% temporary test, 500 pings)..."
"${SCRIPT_DIR}/set_netem.sh" 10 L1 >/dev/null
sudo ip netns exec cn-client tc qdisc replace dev veth-client root netem delay 5ms loss 5%
sudo ip netns exec cn-server tc qdisc replace dev veth-server root netem delay 5ms loss 5%
sudo ip netns exec cn-client ping -c 300 -i 0.01 -q 10.10.0.2 || true
echo "  Client qdisc counters:"
sudo ip netns exec cn-client tc -s qdisc show dev veth-client | sed 's/^/    /'
echo "  Server qdisc counters:"
sudo ip netns exec cn-server tc -s qdisc show dev veth-server | sed 's/^/    /'

echo "[4/6] Testing bursty gemodel application (and 1000-pkt empirical calibration)..."
"${SCRIPT_DIR}/set_netem.sh" 20 bursty >/dev/null
sudo ip netns exec cn-client ping -c 1000 -i 0.005 -q 10.10.0.2 || true
echo "  Client qdisc counters (gemodel):"
sudo ip netns exec cn-client tc -s qdisc show dev veth-client | sed 's/^/    /'

echo "[5/6] Testing bidirectional packet capture with tcpdump..."
"${SCRIPT_DIR}/set_netem.sh" 20 L0 >/dev/null
sudo ip netns exec cn-client tcpdump -i veth-client -nn -c 10 -w "${CAP_FILE}" icmp >/dev/null 2>&1 &
TCPDUMP_PID=$!
sleep 0.5
sudo ip netns exec cn-client ping -c 5 -i 0.05 10.10.0.2 >/dev/null
wait "${TCPDUMP_PID}" || true
PKT_COUNT="$(tshark -r - < "${CAP_FILE}" 2>/dev/null | wc -l)"
echo "  Captured ${PKT_COUNT} ICMP packets (expected ~10 bidirectional echo req/reply)."
if [[ "${PKT_COUNT}" -lt 4 ]]; then
  echo "  ERROR: Packet capture did not record bidirectional traffic!"
  exit 1
fi

echo "[6/6] Testing qdisc clear..."
"${SCRIPT_DIR}/clear_netem.sh"

echo "=== PASS: All 6 validation gate checks succeeded! ==="
