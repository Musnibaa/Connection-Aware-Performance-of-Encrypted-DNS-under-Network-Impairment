# Report Structure (Section 18 of Revised Plan)

> **Rule:** Do not write the Abstract or Conclusion before real experimental results are collected and validated.

1. **Abstract** — objective, testbed, measured dimensions, actual key results.
2. **Introduction** — DNS privacy/performance motivation and research question.
3. **Background** — DoUDP, DoT, DoH, DoQ, TCP/TLS, QUIC, connection reuse, loss recovery.
4. **Related Work** —
   - Kosek et al., IMC 2022 (`10.1145/3517745.3561445`)
   - Sengupta et al., IEEE TNSM 2024 (`10.1109/TNSM.2024.3383787`)
   - Saif & Matrawy, 2025 preprint (`arXiv:2504.09200`)
   - ODoQ preprint, Dec. 2026 (`arXiv:2612.01665`)
   - Include the comparison table from Section 3.6.
5. **Research Questions and Scope** — RQ1–RQ5; explicitly distinguish course implementation from full reproduction.
6. **Testbed and Implementation** — namespaces, veth, dnsmasq, dnsproxy, certificates, exact versions & configs.
7. **Experimental Methodology** — cold/reused definitions (`cold`, `reused_first`, `reused_steady`), loss models (L0, L1, L3, bursty `gemodel`), delay (~40 ms RTT), timeouts/retries, block randomization, sample sizes (500/cell, 50×10 reused).
8. **Results** — median, p95, IQR, success/failure rate, bootstrap CIs (connection-clustered for reused), timeout sensitivity sweep.
9. **Packet-Level Analysis** — handshake verification, `+keepopen` reuse proof, TCP retransmissions vs QUIC loss recovery, DoH negotiated HTTP version.
10. **Discussion** — separate handshake overhead, steady-state latency, app timeouts, TCP RTO / QUIC PTO, and implementation-specific effects.
11. **Limitations and Threats to Validity** — all 10 items from Section 16.1.
12. **Conclusion and Future Work**.
13. **References and Appendices** — `dnsproxy.yaml`, `dnsmasq.conf`, exact `kdig` commands, environment manifest, CSV data dictionary.
