#!/usr/bin/env python3
"""
Automated DNS Benchmark Runner (Sections 10 & 14).

Implements:
- Cold connections (fresh kdig process + new connection per query)
- Reused connections (kdig +keepopen, 10 queries per independent connection:
  1 reused_first + 9 reused_steady)
- DoUDP baseline (marked connection_state='cold', never labeled reused)
- Randomized block-interleaved trial order across protocols and loss profiles
- Exact 27-column raw CSV schema preserving all failures
- Per-block qdisc drop counters, measured baseline RTT, and reproducibility manifest
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import platform
import random
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

from kdig_common import (
    ALL_PROTOCOLS,
    CLIENT_DEV,
    CLIENT_NS,
    ENCRYPTED_PROTOCOLS,
    SERVER_DEV,
    SERVER_NS,
    build_kdig_cmd,
    get_qdisc_drops,
    get_tool_version,
    measure_ping_rtt_ms,
    parse_kdig_output,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CA_CERT = PROJECT_ROOT / "certs" / "ca.crt"
RAW_DIR = PROJECT_ROOT / "results" / "raw"
CAP_DIR = PROJECT_ROOT / "captures"
CONFIG_DNSPROXY = PROJECT_ROOT / "configs" / "dnsproxy.yaml"
CONFIG_DNSMASQ = PROJECT_ROOT / "configs" / "dnsmasq.conf"

CSV_COLUMNS = [
    "run_id",
    "block_id",
    "timestamp_utc",
    "protocol",
    "connection_state",
    "connection_id",
    "query_id",
    "query_name",
    "qtype",
    "loss_profile",
    "netem_parameters",
    "configured_delay_each_direction_ms",
    "measured_baseline_rtt_ms",
    "client_timeout_ms",
    "client_retry_count",
    "client_reported_latency_ms",
    "pcap_transaction_latency_ms",
    "connection_setup_ms",
    "success",
    "rcode",
    "resolved_address",
    "error_type",
    "qdisc_drops_client",
    "qdisc_drops_server",
    "client_version",
    "proxy_version",
    "notes",
]

PROFILE_NETEM_DESC = {
    "L0": "delay {d}ms",
    "L1": "delay {d}ms loss 1%",
    "L3": "delay {d}ms loss 3%",
    "bursty": "delay {d}ms loss gemodel 0.25% 20% 80% 0%",
}


def sha256_file(path: Path) -> str:
    if not path.exists():
        return "missing"
    return hashlib.sha256(path.read_bytes()).hexdigest()


def start_block_capture(pcap_path: Path) -> subprocess.Popen[bytes]:
    pcap_path.parent.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(
        [
            "sudo",
            "ip",
            "netns",
            "exec",
            CLIENT_NS,
            "tcpdump",
            "-U",
            "--immediate-mode",
            "-i",
            CLIENT_DEV,
            "-nn",
            "-s",
            "0",
            "-w",
            str(pcap_path),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def stop_block_capture(proc: subprocess.Popen[bytes]) -> None:
    time.sleep(0.2)
    subprocess.run(["sudo", "pkill", "-INT", "-P", str(proc.pid)], check=False)
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        subprocess.run(["sudo", "kill", "-INT", str(proc.pid)], check=False)
        proc.wait(timeout=5)


def apply_netem(delay_ms: int, profile: str) -> None:
    subprocess.run(
        [str(PROJECT_ROOT / "scripts" / "set_netem.sh"), str(delay_ms), profile],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def _run_kdig(cmd: list[str], wall_timeout_sec: float) -> tuple[str, str, int]:
    """Execute kdig with a hard wall-clock safeguard to prevent benchmark stalls."""
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, check=False, timeout=wall_timeout_sec
        )
        return proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as exc:
        subprocess.run(["sudo", "pkill", "-9", "-x", "kdig"], check=False)
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return out, f"{err}\nWALL_TIMEOUT_EXPIRED ({wall_timeout_sec}s)".strip(), 124


def run_benchmark(
    mode: str,
    seed: int,
    delay_ms: int,
    timeout_sec: float,
    retry_count: int,
    profiles: list[str],
    blocks_per_profile: int,
    cold_per_block: int,
    reused_conns_per_block: int,
    queries_per_reused_conn: int,
    capture_first_block: bool,
) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)

    utc_now = dt.datetime.now(dt.timezone.utc)
    run_id = f"{mode}_{utc_now.strftime('%Y%m%dT%H%M%SZ')}_t{int(timeout_sec * 1000)}ms"
    csv_path = RAW_DIR / f"{run_id}.csv"
    manifest_path = RAW_DIR / f"{run_id}_manifest.json"

    client_version = get_tool_version(["kdig", "-V"])
    proxy_version = get_tool_version(["dnsproxy", "--version"])
    client_timeout_ms = int(round(timeout_sec * 1000))

    # Build balanced block schedule: each profile appears blocks_per_profile times,
    # interleaved in randomized order across rounds so drift affects all profiles fairly.
    block_schedule: list[tuple[int, str]] = []
    block_idx = 0
    for _round in range(blocks_per_profile):
        round_profiles = list(profiles)
        rng.shuffle(round_profiles)
        for prof in round_profiles:
            block_idx += 1
            block_schedule.append((block_idx, prof))

    manifest: dict[str, Any] = {
        "run_id": run_id,
        "mode": mode,
        "started_at_utc": utc_now.isoformat(),
        "seed": seed,
        "os_release": platform.platform(),
        "kernel": platform.release(),
        "cpu_count": os.cpu_count(),
        "client_version": client_version,
        "proxy_version": proxy_version,
        "dnsproxy_yaml_sha256": sha256_file(CONFIG_DNSPROXY),
        "dnsmasq_conf_sha256": sha256_file(CONFIG_DNSMASQ),
        "ca_cert_sha256": sha256_file(CA_CERT),
        "configured_delay_each_direction_ms": delay_ms,
        "client_timeout_ms": client_timeout_ms,
        "client_retry_count": retry_count,
        "profiles": profiles,
        "blocks_per_profile": blocks_per_profile,
        "cold_per_block": cold_per_block,
        "reused_conns_per_block": reused_conns_per_block,
        "queries_per_reused_conn": queries_per_reused_conn,
        "blocks": [],
        "captures": [],
    }

    query_seq = 0
    conn_seq = 0
    captured_keys: set[tuple[str, str, str]] = set()

    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()

        for b_num, profile in block_schedule:
            block_id = f"b{b_num:03d}_{profile}"
            netem_desc = PROFILE_NETEM_DESC[profile].format(d=delay_ms)
            apply_netem(delay_ms, profile)
            measured_rtt = measure_ping_rtt_ms(count=10)

            drops_client_start = get_qdisc_drops(CLIENT_NS, CLIENT_DEV)
            drops_server_start = get_qdisc_drops(SERVER_NS, SERVER_DEV)

            # Randomize (protocol, state_mode) tasks within the block
            tasks: list[tuple[str, str]] = []
            for p in ALL_PROTOCOLS:
                if cold_per_block > 0:
                    tasks.append((p, "cold"))
                if p in ENCRYPTED_PROTOCOLS and reused_conns_per_block > 0:
                    tasks.append((p, "reused"))
            rng.shuffle(tasks)

            block_log = {
                "block_id": block_id,
                "loss_profile": profile,
                "netem_parameters": netem_desc,
                "measured_baseline_rtt_ms": measured_rtt,
                "task_order": [f"{p}:{s}" for p, s in tasks],
            }

            print(
                f"[{b_num}/{len(block_schedule)}] {block_id} | RTT={measured_rtt} ms | order={block_log['task_order']}"
            )

            for proto, state_mode in tasks:
                cap_proc: Optional[subprocess.Popen[bytes]] = None
                cap_key = (profile, proto, state_mode)
                if capture_first_block and cap_key not in captured_keys:
                    captured_keys.add(cap_key)
                    sub_dir = "loss" if profile != "L0" else state_mode
                    cap_file = CAP_DIR / sub_dir / f"{run_id}_{profile}_{proto}_{state_mode}.pcap"
                    cap_proc = start_block_capture(cap_file)
                    manifest["captures"].append(str(cap_file.relative_to(PROJECT_ROOT)))
                    time.sleep(0.7)

                if state_mode == "cold":
                    for _ in range(cold_per_block):
                        query_seq += 1
                        conn_seq += 1
                        qname = f"q{query_seq:06d}.lab.test"
                        conn_id = f"c{conn_seq:06d}"
                        cmd = build_kdig_cmd(
                            proto,
                            [(qname, "A")],
                            CA_CERT,
                            timeout_sec=timeout_sec,
                            retry_count=retry_count,
                            keepopen=False,
                        )
                        ts = dt.datetime.now(dt.timezone.utc).isoformat()
                        stdout, stderr, rc = _run_kdig(cmd, wall_timeout_sec=max(15.0, timeout_sec + 10.0))
                        parsed = parse_kdig_output(stdout, stderr, rc, [(qname, "A")])[0]
                        writer.writerow(
                            {
                                "run_id": run_id,
                                "block_id": block_id,
                                "timestamp_utc": ts,
                                "protocol": proto,
                                "connection_state": "cold",
                                "connection_id": conn_id,
                                "query_id": parsed.query_id or "",
                                "query_name": qname,
                                "qtype": "A",
                                "loss_profile": profile,
                                "netem_parameters": netem_desc,
                                "configured_delay_each_direction_ms": delay_ms,
                                "measured_baseline_rtt_ms": measured_rtt if measured_rtt is not None else "",
                                "client_timeout_ms": client_timeout_ms,
                                "client_retry_count": retry_count,
                                "client_reported_latency_ms": (
                                    parsed.client_reported_latency_ms
                                    if parsed.client_reported_latency_ms is not None
                                    else ""
                                ),
                                "pcap_transaction_latency_ms": "",
                                "connection_setup_ms": "",
                                "success": parsed.success,
                                "rcode": parsed.rcode or "",
                                "resolved_address": parsed.resolved_address or "",
                                "error_type": parsed.error_type,
                                "qdisc_drops_client": "",
                                "qdisc_drops_server": "",
                                "client_version": client_version,
                                "proxy_version": proxy_version,
                                "notes": parsed.notes,
                            }
                        )
                else:
                    for _ in range(reused_conns_per_block):
                        conn_seq += 1
                        conn_id = f"c{conn_seq:06d}"
                        batch: list[tuple[str, str]] = []
                        for _q in range(queries_per_reused_conn):
                            query_seq += 1
                            batch.append((f"q{query_seq:06d}.lab.test", "A"))

                        cmd = build_kdig_cmd(
                            proto,
                            batch,
                            CA_CERT,
                            timeout_sec=timeout_sec,
                            retry_count=retry_count,
                            keepopen=True,
                        )
                        ts = dt.datetime.now(dt.timezone.utc).isoformat()
                        wall_t = max(25.0, len(batch) * (timeout_sec + 2.0))
                        stdout, stderr, rc = _run_kdig(cmd, wall_timeout_sec=wall_t)
                        parsed_list = parse_kdig_output(stdout, stderr, rc, batch)
                        for idx, parsed in enumerate(parsed_list):
                            c_state = "reused_first" if idx == 0 else "reused_steady"
                            writer.writerow(
                                {
                                    "run_id": run_id,
                                    "block_id": block_id,
                                    "timestamp_utc": ts,
                                    "protocol": proto,
                                    "connection_state": c_state,
                                    "connection_id": conn_id,
                                    "query_id": parsed.query_id or "",
                                    "query_name": parsed.query_name,
                                    "qtype": parsed.qtype,
                                    "loss_profile": profile,
                                    "netem_parameters": netem_desc,
                                    "configured_delay_each_direction_ms": delay_ms,
                                    "measured_baseline_rtt_ms": measured_rtt if measured_rtt is not None else "",
                                    "client_timeout_ms": client_timeout_ms,
                                    "client_retry_count": retry_count,
                                    "client_reported_latency_ms": (
                                        parsed.client_reported_latency_ms
                                        if parsed.client_reported_latency_ms is not None
                                        else ""
                                    ),
                                    "pcap_transaction_latency_ms": "",
                                    "connection_setup_ms": "",
                                    "success": parsed.success,
                                    "rcode": parsed.rcode or "",
                                    "resolved_address": parsed.resolved_address or "",
                                    "error_type": parsed.error_type,
                                    "qdisc_drops_client": "",
                                    "qdisc_drops_server": "",
                                    "client_version": client_version,
                                    "proxy_version": proxy_version,
                                    "notes": parsed.notes,
                                }
                            )

                fh.flush()
                if cap_proc is not None:
                    stop_block_capture(cap_proc)

            drops_client_end = get_qdisc_drops(CLIENT_NS, CLIENT_DEV)
            drops_server_end = get_qdisc_drops(SERVER_NS, SERVER_DEV)
            dc_delta = (
                drops_client_end - drops_client_start
                if (drops_client_end is not None and drops_client_start is not None)
                else None
            )
            ds_delta = (
                drops_server_end - drops_server_start
                if (drops_server_end is not None and drops_server_start is not None)
                else None
            )
            block_log["qdisc_drops_client_delta"] = dc_delta
            block_log["qdisc_drops_server_delta"] = ds_delta
            manifest["blocks"].append(block_log)

    # Backfill block-level qdisc drop deltas onto CSV rows for easy pandas aggregation
    _backfill_block_qdisc_drops(csv_path, manifest["blocks"])

    manifest["finished_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    manifest["total_queries_attempted"] = query_seq
    manifest["total_connections"] = conn_seq
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Clear netem after run so link returns to clean state
    subprocess.run([str(PROJECT_ROOT / "scripts" / "clear_netem.sh")], check=False)
    print(f"\nCompleted {run_id}: {query_seq} queries written to {csv_path}")
    print(f"Manifest saved to {manifest_path}")
    return csv_path


def _backfill_block_qdisc_drops(csv_path: Path, blocks: list[dict[str, Any]]) -> None:
    drop_map = {
        b["block_id"]: (
            "" if b["qdisc_drops_client_delta"] is None else str(b["qdisc_drops_client_delta"]),
            "" if b["qdisc_drops_server_delta"] is None else str(b["qdisc_drops_server_delta"]),
        )
        for b in blocks
    }
    rows = list(csv.DictReader(csv_path.open("r", newline="", encoding="utf-8")))
    for row in rows:
        dc, ds = drop_map.get(row["block_id"], ("", ""))
        row["qdisc_drops_client"] = dc
        row["qdisc_drops_server"] = ds
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run controlled encrypted DNS benchmark.")
    parser.add_argument(
        "--mode",
        choices=["dry-run", "main", "sensitivity"],
        default="main",
        help="dry-run (quick check), main (14,000 queries), or sensitivity (subset across timeouts).",
    )
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--delay-ms", type=int, default=20, help="One-way delay per direction (ms).")
    parser.add_argument("--timeout-sec", type=float, default=2.0, help="kdig +timeout value (seconds).")
    parser.add_argument("--retry-count", type=int, default=0, help="kdig +retry value.")
    parser.add_argument("--no-capture", action="store_true", help="Disable representative per-cell pcap capture.")
    args = parser.parse_args()

    if args.mode == "dry-run":
        run_benchmark(
            mode="dry-run",
            seed=args.seed,
            delay_ms=args.delay_ms,
            timeout_sec=args.timeout_sec,
            retry_count=args.retry_count,
            profiles=["L0", "L1"],
            blocks_per_profile=1,
            cold_per_block=5,
            reused_conns_per_block=1,
            queries_per_reused_conn=5,
            capture_first_block=not args.no_capture,
        )
    elif args.mode == "main":
        # 10 blocks x 50 cold = 500 cold/cell; 10 blocks x 5 conns x 10 queries = 500 reused/cell
        run_benchmark(
            mode="main",
            seed=args.seed,
            delay_ms=args.delay_ms,
            timeout_sec=args.timeout_sec,
            retry_count=args.retry_count,
            profiles=["L0", "L1", "L3", "bursty"],
            blocks_per_profile=10,
            cold_per_block=50,
            reused_conns_per_block=5,
            queries_per_reused_conn=10,
            capture_first_block=not args.no_capture,
        )
    elif args.mode == "sensitivity":
        # Section 15.4: Timeout sensitivity sweep on L3 and bursty across two timeout values
        for t_sec in (1.0, 4.0):
            run_benchmark(
                mode="sensitivity",
                seed=args.seed,
                delay_ms=args.delay_ms,
                timeout_sec=t_sec,
                retry_count=args.retry_count,
                profiles=["L3", "bursty"],
                blocks_per_profile=3,
                cold_per_block=40,
                reused_conns_per_block=4,
                queries_per_reused_conn=10,
                capture_first_block=False,
            )


if __name__ == "__main__":
    main()
