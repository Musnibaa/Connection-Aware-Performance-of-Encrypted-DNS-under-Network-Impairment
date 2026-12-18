# Connection-Aware Performance of Encrypted DNS Under Controlled Delay and Packet Loss

**12-Slide Presentation Deck & Demo Runbook**

---

## Slide 1 — Title & Motivation
- **Title:** Connection-Aware Performance of Encrypted DNS Under Delay and Packet Loss
- **Course:** Computer Networks — End Semester Project (December 2026)
- **Motivation:**
  - Plaintext DNS over UDP (DoUDP) leaks query names to on-path observers.
  - Encrypted DNS (DoT, DoH, DoQ) protects privacy, but benchmarking only one-shot "cold" queries overstates steady-state latency by conflating handshake setup with per-query cost.
  - Under packet loss, TCP-based transports (DoT/DoH) and QUIC-based DoQ recover differently.
- *Speaker Notes:* Introduce why separating cold setup from connection reuse—and random loss from bursty loss—is essential to fairly evaluate encrypted DNS.

---

## Slide 2 — DNS Transport Background
- **DoUDP (port 53):** Connectionless UDP; ~1 RTT query/response; no encryption; no transport retransmission.
- **DoT (TCP/TLS 1.3, port 853):** TCP 3-way handshake + TLS 1.3 + DNS framing (~3 RTT cold, ~1 RTT reused).
- **DoH (TCP/TLS 1.3/HTTP/2, port 8443):** `POST /dns-query` over `h2` (`http3: false`) (~3 RTT cold, ~1 RTT reused).
- **DoQ (QUICv1/UDP, port 853, RFC 9250):** Dedicated bidirectional QUIC stream per query; integrated TLS 1.3 (~2 RTT cold, ~1 RTT reused).
- *Speaker Notes:* Highlight the structural handshake difference (~3 RTT TCP+TLS vs ~2 RTT QUIC vs ~1 RTT DoUDP) and how all three encrypted protocols converge to ~1 RTT once connected.

---

## Slide 3 — Related Work & Honest Positioning
| Work | Main Focus | Relation to This Project |
|---|---|---|
| Kosek et al., IMC 2022 | DoQ performance & web impact | Establishes prior protocol comparison |
| Sengupta et al., IEEE TNSM 2024 | DoQ + HTTP/3 coalescing & 0-RTT | Reference architecture (not reproduced) |
| Saif & Matrawy, 2025 preprint | DoQ stream vs datagram with NetEm loss | Prior NetEm DoQ loss evaluation |
| ODoQ preprint, Dec. 2026 | Large-scale connection-state & loss study | Recent adjacent work; narrows novelty |
| **This course project** | **4-protocol local testbed, cold vs reused, random vs bursty, pcap validation** | **Reproducible scoped comparative study** |
- *Speaker Notes:* Explicitly state that novelty is not claimed; this is an independent, reproducible measurement exercise with strict connection-state controls.

---

## Slide 4 — Research Questions & Scope
- **Main RQ:** How do connection establishment and connection reuse change latency and reliability of DoT, DoH, and DoQ under controlled delay and random vs. bursty loss?
- **RQ1 (Cold):** Baseline comparison when every query opens a new connection.
- **RQ2 (Reuse):** Latency gain from `reused_first` to `reused_steady` (`+keepopen`).
- **RQ3 (Loss):** Impact of random (`1%`, `3%`) vs. bursty (`gemodel`) loss on p95 tail & success rate.
- **RQ4 (Interaction):** Does protocol ranking flip between cold/reused or random/bursty?
- **RQ5 (Packet-level):** Handshake counts, TCP retransmissions, QUIC recovery, timeout sensitivity.
- *Speaker Notes:* Clarify scope limits—synthetic `dnsmasq` backend, no HTTP/3 coalescing, no 0-RTT resumption, no browser page-load sum.

---

## Slide 5 — Testbed Architecture
- **Platform:** VirtualBox Ubuntu 26.04.1 LTS VM (`kernel 7.0.0-44-generic`, 4 vCPUs, 5.3 GiB RAM).
- **Topology:** `cn-client` (`veth-client`, `10.10.0.1/24`) $\leftrightarrow$ `cn-server` (`veth-server`, `10.10.0.2/24`). Unimpaired RTT: `0.059 ms`.
- **Services in `cn-server`:**
  - `dnsproxy v0.87.1` exposing DoUDP (`:53`), DoT (`:853`), DoH (`h2`, `:8443`), DoQ (`:853`), `cache: false`.
  - `dnsmasq 2.92` (`10.10.0.2:5353`, `cache-size=0`, wildcard `*.lab.test -> 10.10.0.2`).
- **Client & PKI:** Patched Knot DNS `kdig 3.5.3` verifying local RSA-3072 CA + `resolver.lab.test` certificate.
- *Speaker Notes:* Briefly mention our real-world Ubuntu 26.04.1 debugging findings: `tshark -r -` AppArmor workaround and fixing `kdig`'s `quic.c` `ctx->stream.id = -1` reuse race.

---

## Slide 6 — Connection-State Experiment (`cold` vs `reused`)
- **`cold` (DoUDP, DoT, DoH, DoQ):** Fresh `kdig` process and handshake per query (`500` queries/cell).
- **`reused_first` & `reused_steady` (DoT, DoH, DoQ):** `10` unique sequential queries over **one** connection (`+keepopen`); `50` independent connections (`50` first + `450` steady = `500`/cell).
- **Mandatory Pcap Gate Passed (`calibration_report.json`):**
  - DoT reused: `tcp_syn_count = 1`, ALPN `dot`.
  - DoH reused: `tcp_syn_count = 1`, ALPN `h2`.
  - DoQ reused: `unique_initial_dcids = 1`, ALPN `doq`.
- *Speaker Notes:* Emphasize that DoUDP is connectionless and never labeled reused, and `+keepopen` was verified via packet capture rather than assumed.

---

## Slide 7 — Network Impairment Design (Symmetric `tc netem`)
- **Fixed Delay:** `20 ms` per egress direction (`~40 ms` RTT; measured block baseline `40.3–45.6 ms`).
- **Loss Profiles (recorded per block via `tc -s qdisc`):**
  - `L0`: `0%` loss (`0` drops across `10` blocks).
  - `L1`: `1%` random/dir (`377` total drops across `10` blocks).
  - `L3`: `3%` random/dir (`1,171` total drops across `10` blocks).
  - `bursty`: `gemodel 0.25% 20% 80% 0%` (~`0.99%` theoretical one-way; `2.0%` avg empirical ICMP round-trip; `311` total drops across `10` blocks).
- *Speaker Notes:* Explain why symmetric delay/loss is required on both `veth-client` and `veth-server`, and why `gemodel` is verified empirically rather than trusted by formula alone.

---

## Slide 8 — Methodology & Statistical Rigor
- **Main Benchmark:** `14,000` queries (`40` randomized blocks, `seed=20261205`, `+timeout=2 +retry=0`).
- **Sensitivity Sweep:** `3,360` queries (`+timeout=1` and `+timeout=4` on `L3` & `bursty`).
- **Statistical Rigor:**
  - All failures preserved in raw 27-column CSV (`0` wall-clock timeouts).
  - Report median, p95, IQR, and success/failure rates.
  - **2,000-resample 95% bootstrap CIs:** row-level for cold; **connection-ID cluster bootstrap** for reused queries.
- *Speaker Notes:* Note why medians/p95 beat means: one isolated `13.6 s` host-scheduling outlier in `b029_L1` (`doudp`) skewed mean/std (`72.2 ms / 610.7 ms`) while median (`43.2 ms`) remained stable.

---

## Slide 9 — Results: Median & p95 Latency
- **Figure References:** `fig1_noloss_median_by_protocol_state.png`, `fig2_noloss_p95_by_protocol_state.png`, `fig6_reused_first_vs_steady.png`
- **No-Loss (`L0`) Medians (95% CI):**
  - Cold: DoUDP **`43.0 ms`** | DoQ **`90.1 ms`** | DoT **`130.0 ms`** | DoH **`131.1 ms`**.
  - Reused steady: DoT **`42.95 ms`** | DoQ **`43.3 ms`** | DoH **`43.7 ms`** (all within `< 1 ms` of DoUDP!).
- **Random Loss (`L3`) p95 Tail (`fig3_random_loss_latency.png`):**
  - Cold `L3` p95: DoUDP `50.86 ms`, DoQ **`227.10 ms`**, DoT **`526.00 ms`**, DoH **`1,126.52 ms`**.
  - Reused steady `L3` p95: DoH `107.00 ms`, DoQ `137.34 ms`, DoT `289.65 ms`.
- *Speaker Notes:* Show how connection reuse erases the handshake penalty at `L0`, while under `3%` loss DoQ keeps cold p95 `< 230 ms` vs `526–1,127 ms` for TCP+TLS.

---

## Slide 10 — Results: Reliability, Bursty Loss & Packet Evidence
- **Figure References:** `fig4_random_vs_bursty_loss.png`, `fig5_success_rate.png`
- **Success Rates (`L3`, `t=2,000 ms`, `retry=0`):**
  - Cold: DoH `99.8%`, DoT `99.4%`, DoQ `94.2%`, DoUDP `93.8%` (matches ~`5.91%` round-trip loss).
  - Reused: DoT `100.0%`, DoH `98.8%`, DoQ `98.8%`.
- **Timeout Sensitivity (`L3` cold, `1s` $\to$ `4s`):** DoT `89.2% -> 100.0%`, DoH `93.3% -> 100.0%` (p95 `765.5 ms`), DoQ `96.7% -> 90.8%`.
- **Bursty vs Random (`L1` vs `bursty`):** Bursty drops cluster onto fewer connections, yielding lower cold p95 for DoT/DoH (`194 / 165 ms` vs `398 / 407 ms`).
- **Pcap Verification (`28` pcaps):** `50` SYNs/`dcid`s cold; `5` SYNs/`dcid`s reused (`L0`); `11` TCP retransmissions observed in `bursty` DoT reused.
- *Speaker Notes:* Connect the packet-level retransmission counts directly to the latency and reliability curves.

---

## Slide 11 — Limitations & Honest Boundaries
- Single-VM local `veth` + `dnsmasq` synthetic testbed (not Internet paths or recursive resolution).
- Implementation-specific effects (`kdig 3.5.3` + `quic.c` patch, `dnsproxy v0.87.1`, `h2` DoH).
- `10`-query back-to-back reuse bursts; no long idle-keepalive or `h3` DoH evaluation.
- **What was NOT reproduced:** No DoQ + HTTP/3 cross-layer connection coalescing (Sengupta et al. 2024), no 0-RTT session resumption, no synthetic DNS + HTTP/3 page-load metric.
- *Speaker Notes:* Acknowledge all key threats to validity transparently.

---

## Slide 12 — Conclusion & Future Work
- **Key Takeaways:**
  1. Handshake cost—not encryption overhead—separates cold DoT/DoH (`~130 ms`), DoQ (`~90 ms`), and DoUDP (`~43 ms`).
  2. Connection reuse collapses steady-state encrypted DNS latency to **`43–44 ms`** (matching DoUDP).
  3. Under `3%` loss, TCP+TLS maximizes cold reliability (`99.4–99.8%` at `2s` timeout) at heavy p95 tail cost (`526–1,127 ms`), while DoQ cuts cold tail latency by `2.3–5.0×` and reused connections stabilize both latency and reliability.
- **Future Work:** TLS 1.3 / QUIC 0-RTT session resumption, HTTP/3 DoH (`h3`), and multi-resolver comparison (`coredns`, `knot-resolver`).

---

## Live Demo Sequence (with Pre-Captured Backups on Windows)
1. **Topology & Smoke Tests:** Show `ip netns list`, `tc -s qdisc`, and run `./scripts/smoke_test.sh` (backups in `captures/smoke/*.pcap`, `logs/smoke-*.txt`).
2. **Cold vs Reused Pcap Proof (Wireshark):** Open `captures/cold/main_*_L0_doq_cold.pcap` (`50` unique DCIDs) alongside `captures/reused/main_*_L0_doq_reused.pcap` (`5` unique DCIDs for `50` queries) and `L0_doh_reused.pcap` (`5` SYNs, ALPN `h2`).
3. **Loss Capture & Figures:** Open `captures/loss/main_*_bursty_dot_reused.pcap` (`tcp.analysis.retransmission` filter) alongside `results/figures/fig3_random_loss_latency.png` and `fig4_random_vs_bursty_loss.png`.
4. **Reproducibility Pipeline:** Show `results/raw/main_20261212T060651Z_t2000ms.csv`, its `*_manifest.json`, and `scripts/analyze_results.py` generating `results/processed/summary_stats.csv`.
