# Project Implementation Progress & Agent Handoff

**Last Updated:** 2026-12-12T12:50:00+05:00  
**Plan Reference:** [CN_Encrypted_DNS_Project_Plan_REVISED.md](CN_Encrypted_DNS_Project_Plan_REVISED.md)  
**Workspace Path (Windows):** `c:\Users\ACER\MyProjects\CN-End Semester Project`  
**Target VM Workspace (Ubuntu 26.04.1):** `~/cn-encrypted-dns` (synced via `scp -P 2222`)  
**Current Phase:** **ALL STEPS (0 through F) COMPLETED — Main 14,000-query benchmark, 3,360-query timeout sensitivity sweep, packet-capture verification, 6 figures, report, and 12-slide presentation completed and synced to Windows**

---

## 1. Current Status Summary

All local scaffolding, configuration files, topology/NetEm bash scripts, certificate generator, smoke-test runner, calibration script, full 14,000-query benchmark runner, and statistical analysis/plotting pipeline are written and normalized to Unix `LF` line endings.

The plan and docs have been updated from WSL2/Ubuntu 24.04 to **Windows 11 + VirtualBox Ubuntu 26.04.1 VM**.

### Host & VM Status Observed (2026-12-12)
- `C:\Program Files\Wireshark\Wireshark.exe` -> Installed (`True`).
- `C:\WINDOWS\System32\OpenSSH\ssh.exe` & `scp.exe` -> Installed.
- `C:\Program Files\Oracle\VirtualBox\VBoxManage.exe` -> `7.2.22r175245`.
- **Ubuntu 26.04.1 VM configured & verified:** Ubuntu 26.04.1 LTS (`resolute`), kernel `7.0.0-44-generic`, 4 vCPUs (`Intel(R) Core(TM) Ultra 5 125H`), 5.3 GiB RAM, 50 GB SATA VDI, Adapter 1 NAT with port forwarding `127.0.0.1:2222 -> guest:22`, passwordless `sudo`, and SSH key authentication (`ssh -p 2222 ubuntu@127.0.0.1`).

### Completed Steps & Findings (Steps 0–C + DoQ Investigation)
1. **Step 0 (Sync):** Project synced to `~/cn-encrypted-dns` on VM; subdirectories set to `0755` and scripts normalized to Unix LF.
2. **Step A (Prerequisites & Tooling):**
   - Installed Ubuntu packages (`iproute2 6.19.0`, `tcpdump 4.99.6`, `tshark 4.6.4`, `dnsmasq-base 2.92`, `knot-dnsutils`, `strace 6.19`, Python `3.14.4` `.venv` with `pandas`, `numpy`, `matplotlib`, `scipy`).
   - Verified `sch_netem` kernel module loaded (`lsmod`).
   - Verified `kdig` supports `+tls`, `+https`, `+quic`, `+keepopen`, `+timeout`, `+retry` (note: `+timeout=N` requires integer seconds; fractional `+timeout=0.5` is rejected by `kdig`).
   - Verified `configs/dnsproxy.yaml` against `dnsproxy` (`cache: false`, `http3: false`, `listen-addrs`, `listen-ports`, `tls-port`, `https-port`, `quic-port`).
   - Upgraded `dnsproxy` from `v0.73.2` to `v0.87.1` during DoQ diagnostics (both versions compatible with `configs/dnsproxy.yaml`; `versions.txt` on VM will be updated to `v0.87.1`).
3. **Step B (Topology & NetEm Validation Gate):**
   - Created `cn-client` (`10.10.0.1/24`) <-> `cn-server` (`10.10.0.2/24`) veth pair; baseline RTT `0.059 ms` (`cn-client -> cn-server`) and `0.066 ms` (`cn-server -> cn-client`).
   - All 6 checks in `scripts/validate_netem_gate.sh` passed after fixing Ubuntu 26.04 AppArmor `tshark` restriction (`tshark -r - < pcap` via stdin) and clearing `gemodel` loss prior to step `[5/6]`.
   - Empirical `gemodel 0.25% 20% 80% 0%` check (`1000` ICMP pings at `20 ms` delay) observed `2.7%` and `1.3%` round-trip loss across two runs (average `2.0%` round-trip, ~`1.0%` one-way, matching theoretical `0.99%` per direction).
4. **Step C (Certs, Services, & 4-Protocol Smoke Tests):**
   - Generated local CA + `resolver.lab.test` cert (`ca_cert_sha256=68:6F:8D:6A:FA:87:C2:7F:5B:69:60:5A:B5:7A:75:75:0D:D2:A0:F9:90:37:C1:82:CF:5B:F2:FF:59:B3:65:6B`, `resolver_cert_sha256=08:E4:FC:1B:12:68:F8:A5:8D:72:A0:5A:02:7F:B9:97:7F:2B:6F:13:D1:41:66:F3:C5:B0:B2:D9:8F:D9:0C:11`) and installed CA in `/usr/local/share/ca-certificates/`.
   - Fixed `scripts/start_services.sh` (`sudo kill -0` for root-owned `dnsmasq`/`dnsproxy` PIDs; `nohup ... </dev/null` so SSH returns cleanly) and `scripts/stop_services.sh` (`pkill -x` fallback).
   - Fixed `tcpdump` capture completeness (`-U --immediate-mode`, child `pkill -INT -P`, and `0.7s–0.9s` startup delay) in `smoke_test.sh`, `calibrate_kdig.py`, and `run_dns_bench.py`.
   - Smoke tests passed for all 4 protocols (`doudp`: 2 pkts, `dot`: 17 pkts, `doh` HTTP/2: 26 pkts, `doq` QUICv1: 9 pkts).
5. **Step D Pre-Gate Fix (DoQ `+keepopen` Upstream Bug Fixed in `kdig 3.6.3`):**
   - Initial `calibrate_kdig.py` run showed `tcp_syn_count == 1` for DoT (`['dot']`) and DoH (`['h2']`) reused runs, and confirmed DoQ `+keepopen` used 1 connection (Packet 1 ClientHello Initial + Packet 4 coalesced Initial ACK+Finished), prompting refinement of `calibrate_kdig.py` DoQ filter to `quic.long.packet_type == 0 && tls.handshake.type == 1`.
   - Subsequent stress tests uncovered an intermittent upstream Knot DNS `kdig` bug (`~20%` failure on 10-query `+quic +keepopen` batches) in both `apt` `kdig 3.5.3` (`WARNING: QUIC, failed to send` / `PROTOCOL_VIOLATION`) and upstream `kdig 3.6.3` (`Assertion 'ctx->stream.id < 0' failed`, `SIGABRT` exit `134`, creating `/var/crash/` Apport popups, which were cleared).
   - **Root cause in `src/utils/common/quic.c`:** `quic_recv_dns_response()` returned the parsed DNS answer as soon as `quic_respcpy()` succeeded without resetting `ctx->stream.id = -1` (before `stream_close_cb` fired on trailing server `FIN`).
   - **Note on `3.6.3` vs `3.5.3`:** Testing `kdig 3.6.3` revealed an `~80 ms` DoH/DoT regression (`126 ms` vs `44 ms` DoH steady due to extra TLS/HTTP2 round-trips), so we rebuilt **Knot DNS `3.5.3`** (matching Ubuntu 26.04.1's packaged version) at `/usr/local/bin/kdig` with the minimal `quic.c` fix (`ctx->stream.id = -1` on `ret > 0` in `quic_recv_dns_response()`, and ignoring empty trailing `FIN` on already-completed streams in `recv_stream_data_cb()`). Verified **30/30** (`300/300` queries, `rc=0`) at `20 ms L0` and **15/15** (`148/150` queries, zero crashes/hangs) under `20 ms L3` (`3%` loss).

6. **Step D & Dry Run Verified (2026-12-12):**
   - `calibrate_kdig.py` passed with `20/20` cold and `10/10` reused queries per protocol at `20 ms` (`L0`):
     - DoUDP cold: `45.2–76.7 ms`, `40` packets (`20` req + `20` resp).
     - DoT: cold `tcp_syn_count == 20` (`134.9–168.1 ms`, ALPN `['dot']`); reused `tcp_syn_count == 1`, `first = 131.1 ms`, steady `42.1–60.6 ms`.
     - DoH: cold `tcp_syn_count == 20` (`131.3–155.5 ms`, ALPN `['h2']`); reused `tcp_syn_count == 1`, `first = 143.2 ms`, steady `44.9–58.0 ms`.
     - DoQ: cold `unique_initial_dcids == 20` (`90.0–162.2 ms`); reused `unique_initial_dcids == 1`, `first = 106.6 ms`, steady `43.6–87.8 ms`.
   - Added hard wall-clock safeguards (`_run_kdig`) to `scripts/run_dns_bench.py`.
   - `run_dns_bench.py --mode dry-run` (`70` queries across `L0` and `L1`, `46` connections) + `analyze_results.py` completed cleanly, generating `summary_stats.csv`, `error_breakdown.csv`, and all 6 figures (`fig1`–`fig6`).
7. **Main 14,000-Query Benchmark Completed (2026-12-12):**
   - `main_20261212T060651Z_t2000ms.csv`: `14,000` queries across `40` randomized blocks (`L0`, `L1`, `L3`, `bursty`), `0` `WALL_TIMEOUT` events.
   - During `b009`–`b010` (~`06:18 UTC`), VirtualBox experienced a `218 s` clocksource readout jump (`dmesg`) that tripped systemd's 3-min watchdog (`logind`/`resolved`/`journald`/`oomd` restarted; `/var/crash/*.crash` cleared), while SSH and the benchmark remained intact with zero outliers in `b009`–`b010`. One isolated `13,591.2 ms` host-scheduling outlier occurred later in `b029_L1` (`doudp cold`), illustrating why median/p95/IQR are used instead of mean/std.
   - **Key `L0` medians:** DoUDP `43.0 ms` (p95 `52.1 ms`), DoQ cold `90.1 ms` (p95 `106.3 ms`), DoT cold `130.0 ms` (p95 `149.1 ms`), DoH cold `131.1 ms` (p95 `148.1 ms`); reused steady medians: DoT `42.95 ms`, DoQ `43.3 ms`, DoH `43.7 ms`.
   - **Key `L3` (3% symmetric loss) medians / p95 / success:** DoUDP `43.0 ms` / `50.9 ms` / `93.8%`; DoQ cold `91.2 ms` / `227.1 ms` / `94.2%`; DoT cold `131.4 ms` / `526.0 ms` / `99.4%`; DoH cold `134.0 ms` / `1,126.5 ms` / `99.8%`; reused steady: DoT `43.5 ms` / `289.7 ms` / `100.0%`, DoQ `43.9 ms` / `137.3 ms` / `98.67%`, DoH `44.1 ms` / `107.0 ms` / `98.67%`.
   - Note on `_classify_error`: in `kdig_common.py`, loss-induced TLS handshake failures during `L1`/`L3`/`bursty` matched `"tls"` + `"fail"` (`tls_validation_failure`), whereas `L0` had `0` TLS errors across all `2,000` `L0` queries.
8. **Timeout Sensitivity Sweep & Packet-Level Analysis Completed (2026-12-12):**
   - `sensitivity_20261212T071110Z_t1000ms.csv` (`1,680` queries) and `sensitivity_20261212T072332Z_t4000ms.csv` (`1,680` queries) completed with `0` `WALL_TIMEOUT` events; summarized in `results/processed/sensitivity_summary.csv`.
   - `L3` cold success across timeouts (`1,000 ms` $\to$ `4,000 ms`): DoT `89.17% -> 100.0%` (p95 `431.6 -> 487.5 ms`), DoH `93.33% -> 100.0%` (p95 `484.2 -> 765.5 ms`), DoQ `96.67% -> 90.83%` (p95 `217.2 -> 311.7 ms`).
   - Verified `main_*_manifest.json` qdisc drops across `40` blocks (`L0`: `0`, `L1`: `377`, `L3`: `1,171`, `bursty`: `311`) and analyzed all `28` representative `main_*.pcap` captures (`results/processed/pcap_summary.csv`).
9. **Step F — Final Sync, Report & Presentation Completed (2026-12-12):**
   - Fixed minor layout clipping in `fig5` and `fig6` (`scripts/analyze_results.py`), regenerated all 6 figures from `main_20261212T060651Z_t2000ms.csv`, and synced `environment/`, `logs/`, `captures/`, `results/`, and `certs/fingerprints.txt` to Windows.
   - Completed [report/REPORT.md](report/REPORT.md) (all 13 sections + Section 3.6 table + all 10 Section 16.1 limitations + Appendices) and [presentation/SLIDES.md](presentation/SLIDES.md) (12 slides + speaker notes + live demo runbook).

---

## 2. SSH & Environment Access (Already Configured by User)

1. VirtualBox NAT Port Forwarding (`127.0.0.1:2222 -> guest:22`), OpenSSH server, SSH key auth (`ubuntu@127.0.0.1`), and passwordless `sudo` are all active.
2. **Note on Ubuntu 26.04.1 tools:**
   - `tshark` AppArmor profile blocks reading `.pcap` paths directly; all scripts use `tshark -r - < file.pcap` (or `input=pcap_path.read_bytes()` in Python).
   - Ubuntu 26.04 uses Rust `uutils-coreutils` (`timeout`) and `sudo-rs`; avoid piping `sudo timeout` into `head`/`grep` that closes stdout early (can leave `.crash` files in `/var/crash/`). Python `subprocess.run(..., capture_output=True)` avoids this cleanly.

---

## 3. Complete File Inventory (Local Windows Workspace)

| File | Purpose | Status |
|---|---|---|
| `.gitignore`, `.gitattributes` | Excludes `.venv`, keys, raw pcaps/CSVs; enforces LF line endings | Created |
| `README.md` | Quick-start guide and directory layout | Created (updated for 26.04.1) |
| `PROGRESS.md` | This progress & handoff tracker | Created (updated for 26.04.1) |
| `environment/setup-notes.md` | Host/VM specs & SSH over NAT instructions | Created (updated for 26.04.1) |
| `environment/versions.txt` | Populated on VM and synced to Windows (`kdig 3.5.3` patched, `dnsproxy v0.87.1`, SHA-256 cert fingerprints) | **Populated & synced** |
| `environment/install_linux_prereqs.sh` | Installs apt pkgs, `sch_netem` check, `dnsproxy`, `.venv` (`pandas`, `numpy`, `matplotlib`, `scipy`), checks `kdig -h`, populates `versions.txt` | Executed on VM |
| `configs/dnsmasq.conf` | Backend on `10.10.0.2:5353`, `cache-size=0`, `address=/lab.test/10.10.0.2` | Verified on VM |
| `configs/dnsproxy.yaml` | Front-end proxy (`DoUDP:53`, `DoT:853`, `DoH:8443`, `DoQ:853`, `http3: false`, `cache: false`) | Verified on VM (`v0.73.2` & `v0.87.1`) |
| `configs/netem-profiles.md` | Documents `L0`, `L1`, `L3`, and `bursty` (`gemodel 0.25% 20% 80% 0%`) | Verified on VM |
| `certs/generate_certs.sh` | Generates local CA (`ca.crt`) + resolver cert (`resolver.crt` SANs) and trusts CA | Executed & verified on VM |
| `scripts/create_topology.sh` | Creates `cn-client` (`10.10.0.1/24`) <-> `cn-server` (`10.10.0.2/24`) veth pair | Executed & verified on VM |
| `scripts/destroy_topology.sh` | Deletes `cn-client` / `cn-server` namespaces and veth links | Ready |
| `scripts/baseline_check.sh` | Clears netem and records 20-ping RTT both ways to `logs/baseline_rtt.txt` | Executed & verified on VM |
| `scripts/set_netem.sh` | Applies symmetric delay + loss profile (`L0`, `L1`, `L3`, `bursty`) | Executed & verified on VM |
| `scripts/clear_netem.sh` | Removes root netem qdiscs on both veth devices | Executed & verified on VM |
| `scripts/validate_netem_gate.sh` | Section 8.5 6-point NetEm/VM validation gate (`tshark -r -` + `L0` before `[5/6]`) | **Passed on VM (all 6 checks)** |
| `scripts/start_services.sh` | Starts `dnsmasq` + `dnsproxy` in `cn-server` (`sudo kill -0` + `nohup ... </dev/null`) | **Verified on VM** |
| `scripts/stop_services.sh` | Stops `dnsmasq` + `dnsproxy` via PID files + `pkill -x` fallback | **Verified on VM** |
| `scripts/smoke_test.sh` | Runs all 4 protocol smoke tests (`tcpdump -U --immediate-mode`, `tshark -r -`, `pkts >= 2` check) | **Passed on VM (all 4 protocols)** |
| `scripts/kdig_common.py` | `kdig` command builder, multi-query output parser, `tc -s qdisc` & `ping` helpers | Verified in smoke/calibration/bench |
| `scripts/calibrate_kdig.py` | Section 11.2 calibration: 20 cold + 10 reused (`+keepopen`) + `tshark -r -` (`tls.handshake.type == 1` for DoQ) | **Passed on VM** |
| `scripts/run_dns_bench.py` | Section 10 & 14 benchmark (`--mode dry-run|main|sensitivity`, `-U --immediate-mode`, `_run_kdig` wall timeout), 27-col CSV + manifest | **Dry-run, main (14,000), & sensitivity (3,360) completed** |
| `scripts/analyze_results.py` | Section 15 stats, 2,000-resample (cluster) bootstrap CIs, 6 figures in `results/figures/` | **Completed & synced** |
| `report/REPORT_OUTLINE.md`, `report/REPORT.md` | Section 18 report outline & full final report with observed tables/figures/limitations | **Completed** |
| `presentation/SLIDES_OUTLINE.md`, `presentation/SLIDES.md` | Section 19 slide outline & 12-slide presentation + live demo runbook | **Completed** |

---

## 4. Exact Next Steps (For This or Any Resuming Agent)

> **Context-saving instruction for any resuming agent:** Use `ssh -p 2222 -o BatchMode=yes <user>@127.0.0.1` and `scp -P 2222` (outside sandbox if `127.0.0.1:2222` / `~/.ssh` requires `BypassSandbox: true`). Do **NOT** re-read `CN_Encrypted_DNS_Project_Plan_REVISED.md` in full unless verifying a specific methodological rule.

### Step 0 — Sync Project Into Ubuntu 26.04.1 VM
1. Copy workspace files (excluding `.venv` / empty large folders) to `~/cn-encrypted-dns` in the VM via `scp -P 2222 -r` (or `tar` over `ssh`).

### Step A — Install Packages & Verify `kdig` / `dnsproxy`
1. Inside VM at `~/cn-encrypted-dns`:
   ```bash
   ./environment/install_linux_prereqs.sh
   ```
2. **CRITICAL CHECK 1 (`kdig` features):** Inspect `logs/kdig-help.txt`.
   - Confirm `+tls`, `+https`, `+quic`, `+keepopen`, `+timeout`, `+retry` are supported by Ubuntu 26.04.1's `knot-dnsutils` package.
   - If `+quic` or `+keepopen` is missing, install a Knot DNS build with QUIC enabled or adjust accordingly.
3. **CRITICAL CHECK 2 (`dnsproxy` YAML syntax):** Inspect `logs/dnsproxy-help.txt`.
   - Confirm `configs/dnsproxy.yaml` keys match the installed `dnsproxy` release.

### Step B — Topology & NetEm Validation Gate (Section 8.5)
1. Run:
   ```bash
   ./scripts/create_topology.sh
   ./scripts/baseline_check.sh
   ./scripts/validate_netem_gate.sh
   ```
2. Verify all 6 checks pass and inspect the empirical `gemodel` drop percentage from step `[4/6]`; adjust `BURSTY_GEMODEL` if observed loss is far from ~1%.

### Step C — Certificates, Services, & 4-Protocol Smoke Tests (Section 9)
1. Run:
   ```bash
   ./certs/generate_certs.sh
   ./scripts/start_services.sh
   ./scripts/smoke_test.sh
   ```
2. Verify `logs/dnsproxy.log`, `logs/dnsmasq.log`, and `captures/smoke/*.pcap`, and append `certs/fingerprints.txt` to `environment/versions.txt`.

### Step D — Calibration & Parser Verification (Sections 2.4, 11.2, 12)
1. Run:
   ```bash
   source .venv/bin/activate
   python3 scripts/calibrate_kdig.py
   ```
2. Inspect `results/processed/calibration_report.json` and `logs/calibration-*-sample.txt`:
   - Confirm `kdig_common.py` parsed all 20 cold and 10 reused queries accurately.
   - **MANDATORY REUSE GATE:** Confirm `tcp_syn_count == 1` (DoT & DoH), `unique_initial_dcids == 1` (DoQ), and `first_query_ms > steady_queries_ms` for reused runs.
   - Record negotiated DoH HTTP version (`tls_alpn_observed`).

### Step E — Dry Run, Main Benchmark (14,000 Queries), & Timeout Sensitivity
1. Dry run: `python3 scripts/run_dns_bench.py --mode dry-run` & test `analyze_results.py`.
2. Main benchmark: `python3 scripts/run_dns_bench.py --mode main` (14,000 queries).
3. Timeout sensitivity sweep: `python3 scripts/run_dns_bench.py --mode sensitivity`.

### Step F — Final Analysis, Sync Back to Windows, Report & Presentation
1. Run `python3 scripts/analyze_results.py`.
2. Sync `environment/`, `logs/`, `captures/`, `results/` back to `c:\Users\ACER\MyProjects\CN-End Semester Project\` via `scp -P 2222 -r` so Windows Wireshark and the user have everything locally.
3. Complete `report/` and `presentation/` using only observed results and exact configs.

---

## 5. Progress Checklist (Plan Section 20)

- [x] Directory structure and scripts created
- [x] Plan and docs updated for Ubuntu 26.04.1 VirtualBox VM
- [x] VirtualBox NAT port forwarding + SSH + passwordless sudo configured (verified by user)
- [x] Project synced to VM (`~/cn-encrypted-dns`) & Linux prerequisites installed (`versions.txt` populated)
- [x] `kdig` flags (`+quic`, `+keepopen`, `+timeout`, `+retry`) & `dnsproxy.yaml` verified
- [x] Namespaces, veth, and NetEm validation gate passed
- [x] Local CA & resolver certs generated and trusted
- [x] 4-protocol smoke tests passed with pcaps
- [x] Calibration (`calibrate_kdig.py`) passed & `+keepopen` verified by pcap
- [x] Dry-run benchmark + analysis verified
- [x] Main 14,000-query benchmark completed
- [x] Timeout sensitivity sweep completed
- [x] Statistical analysis + 6 figures generated & synced to Windows
- [x] Report and presentation completed
