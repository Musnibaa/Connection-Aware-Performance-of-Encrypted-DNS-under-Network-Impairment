#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
OUT_FILE="${PROJECT_ROOT}/logs/baseline_rtt.txt"

mkdir -p "${PROJECT_ROOT}/logs"

{
  echo "=== Baseline RTT check ($(date -u +"%Y-%m-%dT%H:%M:%SZ")) ==="
  echo "--- Clear any existing netem ---"
  "${SCRIPT_DIR}/clear_netem.sh"
  echo "--- cn-client -> cn-server (20 pings) ---"
  sudo ip netns exec cn-client ping -c 20 -i 0.05 10.10.0.2
  echo "--- cn-server -> cn-client (20 pings) ---"
  sudo ip netns exec cn-server ping -c 20 -i 0.05 10.10.0.1
} | tee "${OUT_FILE}"

echo "Saved baseline RTT to ${OUT_FILE}"
