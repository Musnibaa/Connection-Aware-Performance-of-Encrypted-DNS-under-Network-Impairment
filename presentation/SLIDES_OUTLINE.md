# Presentation Plan (10–12 Slides, Section 19 of Revised Plan)

1. Title and motivation.
2. DNS transport background (DoUDP, DoT, DoH, DoQ).
3. Related work and what is already known (honest positioning table).
4. Research question (RQ1–RQ5) and project scope.
5. Testbed architecture (`cn-client` <-> `veth` <-> `cn-server`, `dnsproxy` -> `dnsmasq`).
6. Connection-state experiment: `cold` vs `reused_first` vs `reused_steady`.
7. Network impairment design: symmetric delay, random loss (`L0`/`L1`/`L3`), bursty loss (`gemodel`).
8. Methodology: sample size (14,000 queries), timeouts/retries, randomization, pcap timing validation.
9. Results: median and p95 latency (with bootstrap CIs).
10. Results: reliability (success/failure rates) and packet-level evidence.
11. Limitations and what was not reproduced (no coalescing, no synthetic DNS+H3 sum).
12. Conclusion and future work.

## Live Demo Sequence (keep backup pcaps, screenshots, and screen recording)
1. Show local topology (`ip netns`, `tc -s qdisc`) and working 4-protocol smoke tests.
2. Show one cold DoQ/DoT/DoH pcap with connection setup.
3. Show a reused-connection pcap (`+keepopen`) with multiple DNS transactions over one connection.
4. Show a loss-profile capture and the corresponding analysis figure.
5. Show the raw CSV and `analyze_results.py` that produced the figure.
