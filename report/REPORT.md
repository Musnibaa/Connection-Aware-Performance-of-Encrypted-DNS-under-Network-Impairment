# Connection-Aware Performance of Encrypted DNS Under Controlled Delay and Packet Loss

**Course:** Computer Networks — End Semester Project  
**Date:** December 12, 2026  
**Testbed Platform:** Windows 11 Host + VirtualBox Ubuntu 26.04.1 LTS (`resolute`) VM (`kernel 7.0.0-44-generic`, 4 vCPUs, 5.3 GiB RAM)

---

## 1. Abstract

Encrypted DNS transports—DNS over TLS (DoT), DNS over HTTPS (DoH), and DNS over QUIC (DoQ)—protect query confidentiality but introduce connection-establishment and loss-recovery overheads that depend strongly on connection state and packet loss patterns. Evaluating encrypted DNS solely with one-shot cold queries conflates handshake cost with steady-state resolution latency.

We implemented a reproducible local Linux network-namespace testbed (`cn-client` `10.10.0.1/24` $\leftrightarrow$ `cn-server` `10.10.0.2/24` via `veth`) with AdGuard `dnsproxy` (`v0.87.1`) fronting a non-caching `dnsmasq` (`2.92`) backend, using a patched Knot DNS `kdig` (`3.5.3`, fixing an upstream QUIC stream-cleanup race in `+keepopen`) under symmetric `tc netem` impairments (`20 ms` per direction, ~`40 ms` RTT) across four loss profiles (`L0`: `0%`, `L1`: `1%` random, `L3`: `3%` random, and `bursty`: `gemodel 0.25% 20% 80% 0%`). Across **14,000** main benchmark queries (`500` cold and `50 × 10` reused queries per cell across `40` randomized blocks, `2,000 ms` timeout, `0` retries) and **3,360** timeout-sensitivity queries (`1,000 ms` and `4,000 ms`), we find:
1. **Cold connections (`L0`):** DoUDP achieves a `43.0 ms` median (`52.11 ms` p95), DoQ achieves `90.1 ms` (`106.31 ms` p95, ~`2.1×` DoUDP), and TCP+TLS transports require an extra RTT—DoT `130.0 ms` (`149.11 ms` p95) and DoH over HTTP/2 `131.1 ms` (`148.11 ms` p95).
2. **Connection reuse (`L0`):** After the first query (`reused_first`: DoT `129.85 ms`, DoH `131.0 ms`, DoQ `90.3 ms`), steady-state `reused_steady` medians converge to **42.95 ms** (DoT), **43.3 ms** (DoQ), and **43.7 ms** (DoH)—within `< 1 ms` of DoUDP (`43.0 ms`).
3. **Packet loss and tail latency (`L3` 3% symmetric loss):** Cold DoUDP reliability drops to `93.8%` (`6.2%` failure, matching `1 - 0.97² = 5.91%` expected round-trip loss) and cold DoQ to `94.2%` (p95 `227.1 ms`), while TCP-backed cold DoT (`99.4%`) and DoH (`99.8%`) recover via retransmissions at the cost of severe p95 tail inflation (**`526.0 ms`** for DoT, **`1,126.52 ms`** for DoH). Over reused connections at `L3`, DoQ (`137.34 ms` p95) and DoH (`107.0 ms` p95) cut steady-state p95 tail latency by more than half relative to DoT (`289.65 ms` p95).

---

## 2. Introduction

Conventional DNS over UDP (DoUDP, port 53) sends queries and responses in plaintext, exposing visited domains to on-path observers and permitting trivial injection or modification. Three standardized encrypted DNS protocols address this privacy gap: **DNS over TLS (DoT, RFC 7858)** on TCP port 853, **DNS over HTTPS (DoH, RFC 8484)** over HTTP/2 (or HTTP/3) on TCP/UDP port 443 (or 8443 locally), and **DNS over QUIC (DoQ, RFC 9250)** over UDP port 853.

A recurring pitfall in empirical DNS evaluations is benchmarking each query in a fresh client process ("cold" execution) and treating that latency as representative of production stub-to-recursive or browser-to-resolver traffic. In practice, resolvers and clients amortize handshake costs across multiple queries via persistent connections. Conversely, under packet loss, TCP-based DoT and DoH rely on TCP loss recovery (with head-of-line blocking across multiplexed streams and exponential RTO backoffs), whereas QUIC-based DoQ handles encryption and loss recovery inside user-space UDP streams and DoUDP relies solely on application-level retries.

This project implements a controlled, local four-protocol testbed to isolate the effects of **connection state** (`cold`, `reused_first`, `reused_steady`), **packet loss** (`L0`, `L1`, `L3`, and Gilbert-Elliott `bursty`), and **application timeout configuration** (`1,000 ms`, `2,000 ms`, `4,000 ms`) using packet-capture verification.

---

## 3. Background

- **DoUDP (RFC 1035):** Connectionless single-datagram request/response (`~1 RTT` total latency). Offers zero encryption and no transport-layer retransmission; lost packets either trigger an application timeout or rely on application retries.
- **DoT (RFC 7858):** DNS framing (2-byte length prefix) directly over TLS 1.3 atop TCP. Requires a TCP 3-way handshake (`1 RTT`) followed by a TLS 1.3 handshake (`1 RTT`) before sending the DNS query (`+1 RTT`), yielding ~`3 RTT` cold setup latency in our configuration (`130.0 ms` at `40 ms` RTT), and ~`1 RTT` on persistent connections.
- **DoH (RFC 8484):** DNS wire messages carried in HTTP/2 (`h2` ALPN in our setup, `http3: false`) `POST` requests over TLS 1.3/TCP. Shares the `~3 RTT` cold setup cost of DoT plus minimal HTTP/2 framing (`SETTINGS`/`HEADERS`/`DATA`) and achieves `~1 RTT` on persistent connections (`43.7 ms` steady median).
- **DoQ (RFC 9250):** DNS messages sent over dedicated QUIC v1 bidirectional streams (one stream per DNS transaction, 2-byte length prefix). QUIC integrates the cryptographic TLS 1.3 handshake with transport setup, reducing cold transaction setup to ~`2 RTT` (`90.1 ms` median at `40 ms` RTT) while eliminating inter-stream head-of-line blocking and supporting `~1 RTT` steady-state queries on reused connections.
- **Random vs. Bursty Loss:** Independent Bernoulli loss drops packets independently with probability $p$, whereas real wireless and congested paths exhibit temporal correlation—modeled via Linux `tc netem loss gemodel` (2-state Gilbert-Elliott Markov chain).

---

## 4. Related Work

Several prior studies and recent preprints examine encrypted DNS performance, connection reuse, and packet loss. Our literature review confirms that **novelty is not claimed**; rather, this work serves as an independent, reproducible course-level measurement exercise with strict connection-state separation and packet-capture validation.

1. **Kosek et al., IMC 2022** (*DOI: 10.1145/3517745.3561445*): Evaluated DoQ alongside DoUDP, DoT, and DoH in web performance contexts, highlighting connection reuse and implementation effects across resolvers and clients.
2. **Sengupta et al., IEEE TNSM 2024** (*DOI: 10.1109/TNSM.2024.3383787*): Evaluated cross-layer coalescing of DoQ with HTTP/3 content delivery and HTTP/3 0-RTT. That cross-layer coalescing mechanism is **not reproduced** in this project.
3. **Saif & Matrawy, 2025 preprint** (*arXiv:2504.09200*): Applied Linux NetEm delay and random packet loss to compare stream-based and datagram-based DoQ modes over 100-query experiments.
4. **ODoQ Evaluation preprint, Dec. 2026** (*arXiv:2612.01665*): Reported a large-scale controlled evaluation of privacy-preserving DNS (including ODoQ) examining cold connections, reused connections, 0-RTT resumption, and emulated delay/loss.

| Work | Main focus | Relation to this project |
|---|---|---|
| Kosek et al., IMC 2022 | DoQ performance and web impact | Establishes that protocol comparison and web-performance implications are already studied |
| Sengupta et al., IEEE TNSM 2024 | DoQ + HTTP/3 cross-layer connection coalescing and 0-RTT | Main reference architecture; not fully reproduced here |
| Saif & Matrawy, 2025 preprint | DoQ stream/datagram modes, NetEm delay and loss | Shows that NetEm loss experiments on DoQ already exist |
| ODoQ preprint, Dec. 2026 | Large-scale controlled measurements with connection states and loss | Very recent adjacent work; narrows novelty claims further |
| This course project | Local four-protocol testbed, cold vs reused connections, random vs bursty loss, packet-level validation | Reproducible implementation and scoped comparative exercise |

---

## 5. Research Questions and Scope

**Primary Research Question:** *How do connection establishment and connection reuse change the latency and reliability of DoT, DoH and DoQ under controlled network delay and random versus bursty packet loss?*

- **RQ1 — Cold connections:** How do DoUDP, DoT, DoH, and DoQ compare when each query establishes a fresh transport/TLS/QUIC connection?
- **RQ2 — Connection reuse:** How much does persistent-connection reuse (`+keepopen`) reduce latency after the first query (`reused_first` vs. `reused_steady`)?
- **RQ3 — Network impairment:** How do random (`L1`, `L3`) and bursty (`gemodel`) packet loss affect median/p95 latency and transaction success rates?
- **RQ4 — Interaction:** Does protocol ranking change between cold and reused connections, or between random and bursty loss?
- **RQ5 — Packet-level explanation:** Which observed delays correspond to handshake RTTs, TCP retransmissions, QUIC recovery, and client timeout thresholds?

**Scope Distinction:** This is a single-host virtualized course measurement study (`1` backend, `1` proxy, `1` client tool, synthetic `*.lab.test` A records). It does not evaluate public resolvers, cross-layer DoQ+HTTP/3 coalescing, 0-RTT session resumption, or end-to-end browser page loads.

---

## 6. Testbed and Implementation

### 6.1 Network Topology and Services

Two isolated Linux network namespaces are bridged by a virtual Ethernet pair:
- **Client namespace (`cn-client`):** `veth-client` assigned `10.10.0.1/24`.
- **Server namespace (`cn-server`):** `veth-server` assigned `10.10.0.2/24`.
- **Unimpaired baseline RTT** (`logs/baseline_rtt.txt`, 20 ICMP pings each way): `0.059 ms` avg (`cn-client` $\to$ `cn-server`) and `0.066 ms` avg (`cn-server` $\to$ `cn-client`).
- **DNS Backend (`dnsmasq 2.92`):** Bound to `10.10.0.2:5353` with `cache-size=0`, `no-resolv`, `no-hosts`, and wildcard `address=/lab.test/10.10.0.2` so every unique query (`q000001.lab.test`, ...) resolves deterministically without upstream recursion or caching.
- **Encrypted DNS Front-End (`dnsproxy v0.87.1`):** Listening on `10.10.0.2` across DoUDP (`udp/tcp:53`), DoT (`tls:853`), DoH (`https:8443`, `http3: false` forcing HTTP/2 over TCP), and DoQ (`quic:853`), forwarding to `10.10.0.2:5353` with `cache: false`.
- **TLS PKI (`certs/generate_certs.sh`):** Local RSA-3072 CA (`ca_cert_sha256=68:6F:8D:6A:FA:87:C2:7F:5B:69:60:5A:B5:7A:75:75:0D:D2:A0:F9:90:37:C1:82:CF:5B:F2:FF:59:B3:65:6B`) installed into `/usr/local/share/ca-certificates/`, signing a 2048-bit RSA server certificate (`resolver_cert_sha256=08:E4:FC:1B:12:68:F8:A5:8D:72:A0:5A:02:7F:B9:97:7F:2B:6F:13:D1:41:66:F3:C5:B0:B2:D9:8F:D9:0C:11`) with SANs `DNS:resolver.lab.test`, `DNS:www.lab.test`, and `IP:10.10.0.2`. All encrypted `kdig` queries enforce certificate and hostname verification (`+tls-ca=certs/ca.crt +tls-hostname=resolver.lab.test`).

### 6.2 Ubuntu 26.04.1 Engineering Fixes & Software Versions

During pre-benchmark validation on Ubuntu 26.04.1 (`resolute`), we resolved four environment-specific issues without altering testbed fairness:
1. **AppArmor `tshark` confinement:** Ubuntu 26.04's `/etc/apparmor.d/tshark` blocks direct reads of `.pcap` files under user home directories. Scripts pipe captures over stdin (`tshark -r -`), and `tcpdump` runs with `-U --immediate-mode` so all packets flush immediately.
2. **DoQ `+keepopen` upstream bug in Knot DNS `kdig`:** Both `apt` `kdig 3.5.3` and unmodified `3.6.3` exhibited ~`20%` intermittent failures on 10-query `+quic +keepopen` batches. Root-cause inspection of `src/utils/common/quic.c` revealed that `quic_recv_dns_response()` returned the parsed DNS answer upon `quic_respcpy()` without resetting `ctx->stream.id = -1` (before `stream_close_cb` ran on trailing server `FIN`), causing subsequent queries in `+keepopen` to hit `assert(ctx->stream.id < 0)` (`SIGABRT`) or reuse an already-FIN'd stream (`PROTOCOL_VIOLATION`). Furthermore, `kdig 3.6.3` introduced an ~`80 ms` DoH/DoT latency regression (`126 ms` vs `44 ms` DoH steady). We therefore compiled **Knot DNS `3.5.3`** at `/usr/local/bin/kdig` with the minimal 2-part `quic.c` fix (reset `ctx->stream.id = -1` on `ret > 0` and ignore empty trailing `FIN` on completed prior streams), achieving **30/30** (`300/300` queries) at `L0` and **15/15** (`148/150` queries, zero crashes) under `L3`.
3. **Integer-only `kdig +timeout`:** Verified `kdig` rejects fractional `+timeout=0.5`; sensitivity sweeps use integer seconds (`1.0`, `4.0`).
4. **Wall-clock safeguard:** `run_dns_bench.py` wraps each `kdig` invocation in `_run_kdig` (`15 s` cold / `40 s` reused wall-clock guard); **0** `WALL_TIMEOUT` events occurred across all `17,360` benchmark queries.

*(Full version manifest in `environment/versions.txt`.)*

---

## 7. Experimental Methodology

1. **Connection-State Separation:**
   - **`cold`:** One fresh `kdig` process and transport handshake per query (`doudp`, `dot`, `doh`, `doq`). DoUDP is connectionless and never labeled `reused`.
   - **`reused_first` & `reused_steady`:** One `kdig +keepopen` process issuing `10` sequential unique queries (`qXXXXXX.lab.test A`) over a single connection (`dot`, `doh`, `doq`). Query `1` is `reused_first`; queries `2–10` are `reused_steady` (analyzed both separately and combined as `reused_all` with **connection-ID cluster bootstrapping** across `50` independent connections/cell).
2. **NetEm Delay & Loss Profiles (`scripts/set_netem.sh`):**
   - Symmetric `20 ms` egress delay on both `veth-client` and `veth-server` (~`40 ms` RTT; measured per-block ICMP RTT median ~`40.7–45.6 ms` across 40 main blocks).
   - `L0`: `delay 20ms` (`0` qdisc drops observed across 10 blocks).
   - `L1`: `delay 20ms loss 1%` (`214` client + `163` server = `377` qdisc drops across 10 blocks).
   - `L3`: `delay 20ms loss 3%` (`660` client + `511` server = `1,171` qdisc drops across 10 blocks).
   - `bursty`: `delay 20ms loss gemodel 0.25% 20% 80% 0%` (theoretical one-way loss `0.99%`; validation gate empirical 1,000-ping round-trip loss `2.7%` and `1.3%`, avg `2.0%`; main benchmark `207` client + `104` server = `311` qdisc drops across 10 blocks).
3. **Timeouts, Retries, Randomization & Sample Size:**
   - Primary timeout: `2,000 ms` (`+timeout=2 +retry=0`). Sensitivity sweep: `1,000 ms` and `4,000 ms` on `L3` and `bursty` (`3` blocks/profile = `3,360` queries).
   - Main benchmark: `40` blocks (`10` per profile), randomized task order within each block (`seed=20261205`), `50` cold + `5 × 10` reused queries per cell = **14,000** queries total (`500` per primary `(profile, protocol, state)` cell).
   - All failures are preserved in raw CSVs; latency statistics are conditional on `success == True` and paired with 2,000-resample 95% bootstrap CIs (row-level for cold, connection-clustered for reused).

---

## 8. Results

### 8.1 Calibration Gate Verification

Pre-benchmark calibration (`results/processed/calibration_report.json`, `20` cold + `10` reused per protocol at `20 ms L0`) verified `100%` parse accuracy and confirmed connection reuse in packet captures:
- **DoT:** Cold `tcp_syn_count = 20` (`380` pkts, ALPN `dot`); Reused `tcp_syn_count = 1` (`55` pkts, `first = 131.1 ms`, `steady = 42.1–60.6 ms`).
- **DoH:** Cold `tcp_syn_count = 20` (`494` pkts, ALPN `h2`); Reused `tcp_syn_count = 1` (`82` pkts, `first = 143.2 ms`, `steady = 44.9–58.0 ms`).
- **DoQ:** Cold `unique_initial_dcids = 20` (`204` pkts); Reused `unique_initial_dcids = 1` (`47` pkts, `first = 106.6 ms`, `steady = 43.6–87.8 ms`).

### 8.2 Main Benchmark: Latency & Reliability Summary (`t = 2,000 ms`, `N = 14,000`)

#### No-Loss Baseline (`L0`, `n = 500` per cell)

| Protocol | State | `n_succ / n_att` | Success (%) | Median (ms) [95% CI] | p95 (ms) [95% CI] | IQR (ms) |
|---|---|---:|---:|---:|---:|---:|
| DoUDP | `cold` | 500 / 500 | 100.0 | **43.0** [42.80, 43.15] | 52.11 [50.70, 53.90] | 1.93 |
| DoQ | `cold` | 500 / 500 | 100.0 | **90.1** [89.60, 90.40] | 106.31 [102.21, 109.40] | 6.23 |
| DoT | `cold` | 500 / 500 | 100.0 | **130.0** [129.50, 130.40] | 149.11 [146.00, 154.33] | 6.33 |
| DoH | `cold` | 499 / 500 | 99.8 | **131.1** [130.60, 131.60] | 148.11 [145.82, 150.50] | 7.35 |
| DoT | `reused_first` | 50 / 50 | 100.0 | **129.85** [128.90, 132.00] | 174.15 [140.26, 206.25] | 6.03 |
| DoH | `reused_first` | 50 / 50 | 100.0 | **131.0** [129.90, 131.95] | 151.54 [136.49, 172.38] | 5.13 |
| DoQ | `reused_first` | 50 / 50 | 100.0 | **90.3** [89.30, 92.10] | 103.12 [96.60, 109.24] | 6.80 |
| DoT | `reused_steady` | 450 / 450 | 100.0 | **42.95** [42.60, 43.30] | 52.01 [48.41, 54.61] | 2.30 |
| DoQ | `reused_steady` | 450 / 450 | 100.0 | **43.3** [42.90, 43.85] | 51.76 [48.86, 54.50] | 3.10 |
| DoH | `reused_steady` | 450 / 450 | 100.0 | **43.7** [43.40, 44.10] | 53.12 [50.90, 59.53] | 2.70 |

![No-Loss Median Latency](../results/figures/fig1_noloss_median_by_protocol_state.png)
![No-Loss p95 Latency](../results/figures/fig2_noloss_p95_by_protocol_state.png)
![Reused First vs Steady](../results/figures/fig6_reused_first_vs_steady.png)

#### Packet-Loss Comparison (`L1`, `L3`, `bursty`, `n = 500` cold and `n = 450` steady per cell)

| Profile | Protocol | State | Success (%) | Median (ms) [95% CI] | p95 (ms) [95% CI] | IQR (ms) |
|---|---|---|---:|---:|---:|---:|
| `L1` | DoUDP | `cold` | 98.4 | 43.2 [43.10, 43.40] | 52.90 [51.15, 54.58] | 3.13 |
| `L1` | DoQ | `cold` | 97.8 | 90.7 [90.40, 91.00] | 109.26 [103.70, 121.82] | 6.50 |
| `L1` | DoT | `cold` | 100.0 | 131.2 [130.70, 132.00] | 398.25 [183.04, 465.20] | 10.40 |
| `L1` | DoH | `cold` | 99.8 | 132.4 [131.80, 133.30] | 407.08 [194.32, 424.03] | 13.90 |
| `L1` | DoT | `reused_steady` | 100.0 | 43.1 [42.70, 43.40] | 54.91 [51.26, 98.10] | 2.58 |
| `L1` | DoQ | `reused_steady` | 98.0 | 44.1 [43.80, 44.60] | 73.50 [55.70, 85.00] | 3.80 |
| `L1` | DoH | `reused_steady` | 100.0 | 44.0 [43.50, 44.55] | 66.99 [55.85, 98.50] | 3.40 |
| `L3` | DoUDP | `cold` | 93.8 | 43.0 [42.80, 43.20] | 50.86 [49.84, 53.70] | 2.60 |
| `L3` | DoQ | `cold` | 94.2 | 91.2 [90.60, 91.70] | 227.10 [196.80, 297.40] | 8.80 |
| `L3` | DoT | `cold` | 99.4 | 131.4 [130.80, 132.10] | 526.00 [478.44, 1179.00] | 17.20 |
| `L3` | DoH | `cold` | 99.8 | 134.0 [133.10, 135.70] | **1126.52** [466.14, 1176.00] | 51.55 |
| `L3` | DoT | `reused_steady` | 100.0 | 43.5 [42.95, 44.15] | 289.65 [114.52, 371.31] | 6.30 |
| `L3` | DoQ | `reused_steady` | 98.67 | 43.9 [43.50, 44.10] | 137.34 [81.90, 156.62] | 3.70 |
| `L3` | DoH | `reused_steady` | 98.67 | 44.1 [43.80, 44.70] | 107.00 [96.85, 308.11] | 3.73 |
| `bursty` | DoUDP | `cold` | 99.0 | 43.3 [43.10, 43.40] | 54.73 [52.80, 57.66] | 2.60 |
| `bursty` | DoQ | `cold` | 98.0 | 90.4 [89.80, 90.95] | 108.56 [103.80, 112.11] | 6.10 |
| `bursty` | DoT | `cold` | 99.4 | 130.2 [129.80, 130.70] | 194.40 [162.06, 313.69] | 6.80 |
| `bursty` | DoH | `cold` | 98.2 | 130.3 [130.00, 130.80] | 164.65 [150.00, 207.75] | 6.40 |
| `bursty` | DoT | `reused_steady` | 99.56 | 42.9 [42.50, 43.40] | 53.53 [49.80, 61.90] | 2.60 |
| `bursty` | DoQ | `reused_steady` | 99.11 | 43.7 [43.40, 44.20] | 54.55 [50.16, 59.99] | 3.10 |
| `bursty` | DoH | `reused_steady` | 99.56 | 43.8 [43.50, 44.10] | 55.17 [51.04, 58.98] | 2.90 |

![Random Loss Latency](../results/figures/fig3_random_loss_latency.png)
![Random vs Bursty Loss](../results/figures/fig4_random_vs_bursty_loss.png)
![Success Rate](../results/figures/fig5_success_rate.png)

### 8.3 Timeout Sensitivity Sweep (`1,000 ms` vs. `4,000 ms`, `N = 3,360`)

From `results/processed/sensitivity_summary.csv` (`n = 120` per `(timeout, profile, protocol, state)`):
- **`L3` Cold (`1,000 ms` $\to$ `4,000 ms`):**
  - DoT cold success rises from **`89.17%`** (p95 `431.57 ms`) at `1,000 ms` to **`100.00%`** (p95 `487.49 ms`) at `4,000 ms`.
  - DoH cold success rises from **`93.33%`** (p95 `484.24 ms`) at `1,000 ms` to **`100.00%`** (p95 `765.48 ms`) at `4,000 ms`.
  - DoQ cold success is `96.67%` (p95 `217.18 ms`) at `1,000 ms` vs. `90.83%` (p95 `311.66 ms`) at `4,000 ms`, reflecting `kdig` failing fast on unrecovered QUIC Initial/handshake loss (`+retry=0`) rather than waiting out long TCP SYN/TLS RTOs.
- **`bursty` Cold (`1,000 ms` $\to$ `4,000 ms`):** DoT improves from `90.00%` to `99.17%` (p95 `141.15 ms` $\to$ `682.17 ms`), DoH from `95.00%` to `99.17%` (`143.68 ms` $\to$ `171.82 ms`), and DoQ stays `95.00%` $\to$ `95.83%` (`102.95 ms` $\to$ `101.18 ms`).
- **Reused (`reused_all`) under `bursty`:** All three encrypted protocols achieve `100.00%` at `1,000 ms` and `99.17%–100.00%` at `4,000 ms`, with steady medians unchanged at `42.85–44.05 ms`.

---

## 9. Packet-Level Analysis

Packet-capture analysis (`results/processed/pcap_summary.csv`, 28 representative `main_*.pcap` captures inspected via `tshark`) confirms all transport mechanisms:
1. **Connection Setup & Reuse Proof (`L0`):**
   - Cold blocks (`50` queries): DoH had exactly `50` TCP `SYN` packets (ALPN `h2`), DoT had `50` `SYN` packets (ALPN `dot`), DoQ had `50` QUIC ClientHello Initials across `50` unique `quic.dcid` values (ALPN `doq`), and DoUDP had `100` UDP packets (`50` queries + `50` responses).
   - Reused blocks (`5` connections $\times$ `10` queries): DoH had `5` `SYN`s (`408` pkts), DoT had `5` `SYN`s (`277` pkts), and DoQ had `5` QUIC Initials across `5` unique `dcid`s (`227` pkts)—confirming strict 1-connection-per-batch reuse.
2. **Retransmissions vs. QUIC Recovery (`L3` & `bursty`):**
   - Under `L3` cold (`50` connections), DoT exhibited `5` TCP retransmissions (`51` SYNs) and DoH `3` TCP retransmissions (`51` SYNs). Under `bursty` reused (`5` connections), DoT experienced `11` TCP retransmissions (`7` SYNs), explaining why TCP-backed transports maintain ~`99.4–100%` success under `2s–4s` timeouts at the expense of multi-hundred-millisecond RTO tail spikes (`526–1,126 ms` p95).
   - Under `L3` cold DoQ (`488` pkts, `49` ClientHello Initials), lost Initial/Handshake packets or `kdig` fast-fail aborts produced `29` `process_error` failures (`5.8%` failure rate), whereas surviving connections had a tightly bounded `227.10 ms` p95.
3. **Diagnostic & Anomaly Notes:**
   - **VirtualBox clock stall (`06:18 UTC`, `b009`–`b010`):** A `218 s` VirtualBox clocksource readout jump tripped `systemd`'s 3-minute watchdog (`logind`/`resolved`/`journald`/`oomd` restarted), with zero latency outliers in `b009`–`b010`. One isolated `13,591.2 ms` host-scheduling outlier occurred in `b029_L1` (`doudp cold`), inflating `L1 doudp` mean (`72.24 ms`) and std (`610.74 ms`) while leaving median (`43.2 ms`) and p95 (`52.9 ms`) unaffected.
   - **Error classification (`_classify_error`):** Loss-induced TLS handshake failures in `L1`/`L3`/`bursty` matched `"tls"`+`"fail"` in `kdig_common.py` (`tls_validation_failure`), whereas `L0` recorded `0` TLS errors across all `2,000` `L0` queries, confirming certificate trust remained valid throughout.

---

## 10. Discussion

1. **Separating Handshake Cost from Steady-State Latency (RQ1 & RQ2):** Comparing cold vs. reused medians at `L0` cleanly explains the `~3.0×` (`DoT`/`DoH`) and `~2.1×` (`DoQ`) overhead of cold queries: TCP+TLS1.3 adds ~`87–88 ms` (~`2.2` RTTs) over DoUDP, and QUICv1 adds ~`47 ms` (~`1.2` RTTs). Once connected (`reused_steady`), DoT (`42.95 ms`), DoQ (`43.3 ms`), and DoH (`43.7 ms`) are practically indistinguishable from DoUDP (`43.0 ms`).
2. **Tail Latency vs. Reliability Trade-Off Under Loss (RQ3 & RQ4):** Protocol ranking shifts dramatically between cold and reused states and across metrics:
   - On **cold `L3`**, DoT/DoH trade extreme p95 tail latency (`526 ms` / `1,127 ms`) for high reliability (`99.4%` / `99.8%`), whereas DoQ has a `2.3×–5.0×` lower p95 (`227.1 ms`) but higher cold failure (`5.8%`) with `kdig +retry=0`.
   - On **reused `L3`**, amortizing the handshake eliminates SYN/TLS handshake loss exposure: DoQ (`43.9 ms` median, `137.3 ms` p95) and DoH (`44.1 ms` median, `107.0 ms` p95) both outperform DoT (`289.7 ms` p95) in tail latency.
   - **Bursty vs. Random (`L1` vs. `bursty`):** Despite similar ~`1%` average per-direction loss (`377` vs. `311` total qdisc drops), `bursty` (`gemodel`) produced *lower* cold p95 latency on DoT/DoH (`194.4 ms` / `164.7 ms` vs. `398.3 ms` / `407.1 ms` in `L1`) because burst drops are clustered into fewer distinct connections/transactions rather than hitting ~1% of transactions uniformly—though affected bursts still suffer multi-packet drops when hit.
3. **Implementation Effects (RQ5):** Client stack behavior materially affects results: `kdig 3.6.3` showed an `80 ms` DoH/DoT Nagle/delayed-ACK interaction, while `kdig 3.5.3` required patching `quic.c` to support multi-query DoQ reuse reliably.

---

## 11. Limitations and Threats to Validity

1. **Single local testbed:** Results do not generalize automatically to public resolvers or real Internet paths.
2. **Implementation confounding:** Client (`kdig 3.5.3` + `quic.c` fix), proxy (`dnsproxy v0.87.1`), TLS (`GnuTLS`), and QUIC (`libngtcp2` / `quic-go`) stacks strongly influence handshake/recovery behavior.
3. **Synthetic DNS backend:** Local `dnsmasq` answers (`0.5–2 ms`) do not reproduce recursive resolution across the Internet.
4. **NetEm model:** Symmetric `veth` delay and `gemodel` simplify real wireless/mobile congestion and correlated cross-traffic.
5. **Client timing:** `kdig`-reported transaction time includes local client processing after handshake/setup; validated against pcap counts.
6. **DoH version:** DoH was pinned to HTTP/2 (`http3: false`); HTTP/3 DoH would exhibit QUIC transport dynamics rather than TCP/TLS.
7. **Connection reuse:** Reused trials sent 10 back-to-back queries per connection; longer idle gaps or different query counts would change keepalive/timeout dynamics.
8. **No browser integration:** No end-to-end webpage-load claim is made.
9. **No full connection coalescing:** Does not reproduce Sengupta et al.'s shared DoQ + HTTP/3 mechanism.
10. **Resumption support:** Session resumption and 0-RTT were not evaluated here and no 0-RTT claim is made.

---

## 12. Conclusion and Future Work

Under controlled `40 ms` RTT emulation, connection establishment—not cryptographic framing—dominates encrypted DNS overhead: DoQ saves `~40 ms` (`~1 RTT`) over DoT and HTTP/2 DoH on cold connections (`90.1 ms` vs. `130.0–131.1 ms`), while connection reuse collapses steady-state medians across all three encrypted protocols to `42.95–43.7 ms`, matching unencrypted DoUDP (`43.0 ms`). Under `3%` random loss, persistent connections and QUIC transport cut tail latency sharply compared to cold TCP+TLS (`137.3 ms` vs. `526–1,127 ms` p95), while application timeout thresholds (`1s` vs. `4s`) directly govern TCP retry completion versus fast failure. Future work should evaluate TLS 1.3/QUIC 0-RTT session resumption, HTTP/3 DoH (`h3`), and multiple client/resolver implementations (e.g., `knot-resolver`, `coredns`, `aioquic`).

---

## 13. References and Appendices

### References
1. Kosek, M., Schumann, L., Marx, R., Doan, T. V., & Bajpai, V. (2022). *DNS Privacy with Speed?: Evaluating DNS over QUIC and Its Impact on Web Performance.* ACM IMC '22, pp. 44–50. DOI: `10.1145/3517745.3561445`.
2. Sengupta, J., Kosek, M., Fries, J., Ferlin-Reiter, S., & Bajpai, V. (2024). *On Cross-Layer Interactions of QUIC, Encrypted DNS and HTTP/3: Design, Evaluation, and Dataset.* IEEE TNSM, 21(3), 2992–3007. DOI: `10.1109/TNSM.2024.3383787`.
3. Huitema, C., Dickinson, S., & Mankin, A. (2022). *RFC 9250: DNS over Dedicated QUIC Connections.* IETF.
4. Saif, D., & Matrawy, A. (2025). *A Datagram Extension to DNS over QUIC: Proven Resource Conservation in the Internet of Things.* arXiv:2504.09200.
5. *Revisiting the Performance of Privacy-Preserving DNS Resolution: An Evaluation of ODoQ.* (2026). arXiv:2612.01665.

### Appendix A — Key Configuration Files
- `configs/dnsmasq.conf`: `port=5353`, `listen-address=10.10.0.2`, `bind-interfaces`, `no-resolv`, `no-hosts`, `cache-size=0`, `address=/lab.test/10.10.0.2`.
- `configs/dnsproxy.yaml`: `listen-addrs: ["10.10.0.2"]`, `listen-ports: [53]`, `tls-port: [853]`, `https-port: [8443]`, `quic-port: [853]`, `http3: false`, `cache: false`, `upstream: ["10.10.0.2:5353"]`.

### Appendix B — Exact `kdig` Command Shapes
- **DoUDP:** `sudo ip netns exec cn-client kdig @10.10.0.2 -p 53 +timeout=2 +retry=0 qXXXXXX.lab.test A`
- **DoT (cold/reused):** `sudo ip netns exec cn-client kdig @10.10.0.2 -p 853 +timeout=2 +retry=0 +tls +tls-ca=certs/ca.crt +tls-hostname=resolver.lab.test [+keepopen] qXXXXXX.lab.test A ...`
- **DoH (cold/reused):** `sudo ip netns exec cn-client kdig @10.10.0.2 -p 8443 +timeout=2 +retry=0 +https +tls-ca=certs/ca.crt +tls-hostname=resolver.lab.test [+keepopen] qXXXXXX.lab.test A ...`
- **DoQ (cold/reused):** `sudo ip netns exec cn-client kdig @10.10.0.2 -p 853 +timeout=2 +retry=0 +quic +tls-ca=certs/ca.crt +tls-hostname=resolver.lab.test [+keepopen] qXXXXXX.lab.test A ...`

### Appendix C — 27-Column Raw CSV Schema (`results/raw/main_20261212T060651Z_t2000ms.csv`)
`run_id`, `block_id`, `timestamp_utc`, `protocol`, `connection_state`, `connection_id`, `query_id`, `query_name`, `qtype`, `loss_profile`, `netem_parameters`, `configured_delay_each_direction_ms`, `measured_baseline_rtt_ms`, `client_timeout_ms`, `client_retry_count`, `client_reported_latency_ms`, `pcap_transaction_latency_ms`, `connection_setup_ms`, `success`, `rcode`, `resolved_address`, `error_type`, `qdisc_drops_client`, `qdisc_drops_server`, `client_version`, `proxy_version`, `notes`.
