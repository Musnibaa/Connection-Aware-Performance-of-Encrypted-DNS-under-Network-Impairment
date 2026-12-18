# NetEm Impairment Profiles

All impairments are applied symmetrically on egress of both `veth-client` (in `cn-client`) and `veth-server` (in `cn-server`) via `scripts/set_netem.sh`.

## Delay Condition
- **Primary fixed delay:** `20 ms` one-way per direction (`~40 ms` added RTT).
- Measured baseline RTT without NetEm is recorded separately by `scripts/baseline_check.sh`.

## Loss Profiles

| Profile | NetEm Command (per egress direction) | Notes |
|---|---|---|
| `L0` | `delay 20ms` | No packet loss baseline |
| `L1` | `delay 20ms loss 1%` | Independent random loss (1% per direction) |
| `L3` | `delay 20ms loss 3%` | Independent random loss (3% per direction) |
| `bursty` | `delay 20ms loss gemodel 0.25% 20% 80% 0%` | Gilbert-Elliott 2-state Markov bursty loss |

## Gilbert-Elliott (`gemodel`) Calibration Notes
Linux `tc netem loss gemodel p r 1-h 1-k`:
- `p = 0.25%`: transition probability from Good to Bad state.
- `r = 20%`: transition probability from Bad to Good state (mean burst state length $1/r = 5$ packets).
- `1-h = 80%`: packet drop probability while in Bad state.
- `1-k = 0%`: packet drop probability while in Good state.

Theoretical steady-state probability of Bad state:
$$\pi_B = \frac{p}{p + r} = \frac{0.0025}{0.0025 + 0.20} \approx 0.01235$$
Theoretical average per-direction loss rate:
$$E[\text{loss}] = \pi_B \cdot (1-h) + (1 - \pi_B) \cdot (1-k) \approx 0.01235 \times 0.80 \approx 0.99\%$$

> **Mandatory methodological rule (Plan Section 8.3):** Do not claim the bursty profile equals 1% random loss based solely on this formula. Always record actual `tc -s qdisc` sent/dropped counters per block and report observed loss alongside configured parameters.
