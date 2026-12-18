#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
LOGS_DIR="${PROJECT_ROOT}/logs"

for svc in dnsproxy dnsmasq; do
  PID_FILE="${LOGS_DIR}/${svc}.pid"
  if [[ -f "${PID_FILE}" ]]; then
    PID="$(cat "${PID_FILE}")"
    if [[ -n "${PID}" ]] && sudo kill -0 "${PID}" 2>/dev/null; then
      echo "Stopping ${svc} (PID ${PID})..."
      sudo kill "${PID}" 2>/dev/null || true
      sleep 0.3
      sudo kill -9 "${PID}" 2>/dev/null || true
    fi
    rm -f "${PID_FILE}"
  fi
  sudo ip netns exec cn-server pkill -x "${svc}" 2>/dev/null || true
done

echo "Services stopped."
