# Connection-Aware Performance of Encrypted DNS Under Delay and Packet Loss

Controlled local testbed comparing **DoUDP**, **DoT**, **DoH**, and **DoQ** across **cold** vs **reused** connections under controlled **delay**, **random packet loss**, and **bursty packet loss** using Linux network namespaces, `tc netem`, `dnsmasq`, AdGuard `dnsproxy`, and Knot `kdig`.

> See [CN_Encrypted_DNS_Project_Plan_REVISED.md](CN_Encrypted_DNS_Project_Plan_REVISED.md) for the full methodology and design rationale, and [PROGRESS.md](PROGRESS.md) for current implementation status and handoff instructions.

## Directory Layout

- `configs/` — `dnsmasq.conf`, `dnsproxy.yaml`, `netem-profiles.md`
- `certs/` — Local CA (`ca.crt`) and resolver cert (`resolver.crt`) generation script (`generate_certs.sh`)
- `scripts/` — Topology, NetEm, service management, smoke tests, calibration, benchmark runner, and analysis scripts
- `environment/` — Setup notes, package lists, Python freeze, and version manifest
- `captures/` — Packet captures (`smoke/`, `calibration/`, `cold/`, `reused/`, `loss/`)
- `results/` — Raw CSVs (`raw/`), summary tables (`processed/`), and plots (`figures/`)
- `logs/` — Daemon and run logs
- `report/` — Report structure and draft notes
- `presentation/` — Slide outline and demo sequence

## Quick Start (inside Ubuntu 26.04.1 VirtualBox VM)

1. Install prerequisites & Python venv:
   ```bash
   chmod +x scripts/*.sh certs/*.sh environment/*.sh
   ./environment/install_linux_prereqs.sh
   ```
2. Create network namespaces (`cn-client` 10.10.0.1/24 <-> `cn-server` 10.10.0.2/24) and validate NetEm:
   ```bash
   ./scripts/create_topology.sh
   ./scripts/baseline_check.sh
   ./scripts/validate_netem_gate.sh
   ```
3. Generate local CA & resolver certificate (and trust CA):
   ```bash
   ./certs/generate_certs.sh
   ```
4. Start backend (`dnsmasq`) & proxy (`dnsproxy`), then run smoke tests:
   ```bash
   ./scripts/start_services.sh
   ./scripts/smoke_test.sh
   ```
5. Run calibration (20 cold + 10 reused queries per protocol with pcap verification):
   ```bash
   source .venv/bin/activate
   python3 scripts/calibrate_kdig.py
   ```
6. Run the full 14,000-query benchmark:
   ```bash
   python3 scripts/run_dns_bench.py --mode main
   ```
7. Analyze results and generate figures:
   ```bash
   python3 scripts/analyze_results.py
   ```
