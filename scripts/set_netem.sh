#!/usr/bin/env bash
set -euo pipefail

# Apply symmetric tc netem delay and loss on both veth-client and veth-server.
# Usage:
#   ./scripts/set_netem.sh <delay_each_dir_ms> <profile>
# Profiles:
#   L0     - 0% loss
#   L1     - 1% random independent loss per direction
#   L3     - 3% random independent loss per direction
#   bursty - Gilbert-Elliott bursty loss (gemodel 0.25% 20% 80% 0%)
#            Theoretical steady-state loss ~ (0.0025 / 0.2025) * 0.80 = 0.99%
#            MUST be calibrated empirically with tc -s qdisc before main benchmark!

if [[ $# -lt 2 ]]; then
  echo "Usage: $0 <delay_each_dir_ms> <L0|L1|L3|bursty>"
  exit 1
fi

DELAY_MS="$1"
PROFILE="$2"

case "${PROFILE}" in
  L0)
    NETEM_ARGS="delay ${DELAY_MS}ms"
    ;;
  L1)
    NETEM_ARGS="delay ${DELAY_MS}ms loss 1%"
    ;;
  L3)
    NETEM_ARGS="delay ${DELAY_MS}ms loss 3%"
    ;;
  bursty)
    # gemodel p r [1-h [1-k]]
    # p=0.25% (good->bad), r=20% (bad->good, mean bad duration 5 pkts),
    # 1-h=80% (drop in bad state), 1-k=0% (drop in good state)
    GEMODEL_PARAMS="${BURSTY_GEMODEL:-0.25% 20% 80% 0%}"
    NETEM_ARGS="delay ${DELAY_MS}ms loss gemodel ${GEMODEL_PARAMS}"
    ;;
  *)
    echo "Unknown profile: ${PROFILE}. Expected L0, L1, L3, or bursty."
    exit 1
    ;;
esac

# shellcheck disable=SC2086
sudo ip netns exec cn-client tc qdisc replace dev veth-client root netem ${NETEM_ARGS}
# shellcheck disable=SC2086
sudo ip netns exec cn-server tc qdisc replace dev veth-server root netem ${NETEM_ARGS}

echo "Applied netem on both directions: ${NETEM_ARGS}"
sudo ip netns exec cn-client tc -s qdisc show dev veth-client
sudo ip netns exec cn-server tc -s qdisc show dev veth-server
