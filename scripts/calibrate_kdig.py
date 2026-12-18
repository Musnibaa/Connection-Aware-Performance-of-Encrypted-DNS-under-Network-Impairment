#!/usr/bin/env python3
"""
Section 11.2 & 12 Calibration Experiment.

Validates:
1. Cold query timing and connection setup (20 cold queries per protocol).
2. Reused connection behavior with `kdig +keepopen` (10 queries in one invocation
   for DoT, DoH, DoQ).
3. Packet capture verification via tshark:
   - Counts TCP SYNs / QUIC Initials to prove 1 connection per reused batch vs N for cold.
   - Compares client-reported latency against pcap packet timestamps.
   - Records negotiated DoH HTTP version / ALPN if visible.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

from kdig_common import (
    ALL_PROTOCOLS,
    CLIENT_DEV,
    CLIENT_NS,
    ENCRYPTED_PROTOCOLS,
    PROTOCOL_PORTS,
    build_kdig_cmd,
    parse_kdig_output,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CA_CERT = PROJECT_ROOT / "certs" / "ca.crt"
CAP_DIR = PROJECT_ROOT / "captures" / "calibration"
OUT_DIR = PROJECT_ROOT / "results" / "processed"
LOGS_DIR = PROJECT_ROOT / "logs"


def start_tcpdump(pcap_path: Path) -> subprocess.Popen[bytes]:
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


def stop_tcpdump(proc: subprocess.Popen[bytes]) -> None:
    time.sleep(0.3)
    subprocess.run(["sudo", "pkill", "-INT", "-P", str(proc.pid)], check=False)
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        subprocess.run(["sudo", "kill", "-INT", str(proc.pid)], check=False)
        proc.wait(timeout=5)


def inspect_pcap_connections(pcap_path: Path, protocol: str) -> dict[str, object]:
    """Use tshark to count handshakes/connections and total frames in pcap."""
    port = PROTOCOL_PORTS[protocol]
    if protocol == "doudp":
        total = _tshark_count(pcap_path, f"udp.port == {port}")
        return {"total_proto_packets": total, "handshakes_observed": "not_applicable"}
    if protocol in ("dot", "doh"):
        total = _tshark_count(pcap_path, f"tcp.port == {port}")
        syns = _tshark_count(
            pcap_path, f"tcp.port == {port} && tcp.flags.syn == 1 && tcp.flags.ack == 0"
        )
        # Check ALPN / TLS ClientHello / ServerHello extensions if visible
        alpn = _tshark_fields(
            pcap_path, f"tcp.port == {port} && tls.handshake.extensions_alpn_str", "tls.handshake.extensions_alpn_str"
        )
        syn_times = _tshark_fields(
            pcap_path, f"tcp.port == {port} && tcp.flags.syn == 1 && tcp.flags.ack == 0", "frame.time_relative"
        )
        app_times = _tshark_fields(
            pcap_path, f"tcp.port == {port} && tls.record.content_type == 23", "frame.time_relative"
        )
        first_setup_ms = (
            round((float(app_times[0]) - float(syn_times[0])) * 1000.0, 3)
            if syn_times and app_times
            else None
        )
        return {
            "total_proto_packets": total,
            "tcp_syn_count": syns,
            "tls_alpn_observed": sorted(set(alpn)),
            "first_syn_to_first_appdata_ms": first_setup_ms,
        }
    if protocol == "doq":
        total = _tshark_count(pcap_path, f"udp.port == {port}")
        # Count client QUIC Initial packets carrying TLS ClientHello (excludes coalesced Initial ACK+Finished).
        ch_filter = f"udp.port == {port} && ip.src == 10.10.0.1 && quic.long.packet_type == 0 && tls.handshake.type == 1"
        initials = _tshark_count(pcap_path, ch_filter)
        dcids = _tshark_fields(pcap_path, ch_filter, "quic.dcid")
        return {
            "total_proto_packets": total,
            "client_quic_initial_count": initials,
            "unique_initial_dcids": len(set(dcids)),
        }
    return {}


def _tshark_count(pcap_path: Path, display_filter: str) -> int:
    # Read via stdin (`-r -`) to avoid Ubuntu 26.04 AppArmor `tshark` profile denials on user paths.
    proc = subprocess.run(
        ["tshark", "-r", "-", "-Y", display_filter],
        input=pcap_path.read_bytes(),
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        return -1
    stdout = proc.stdout.decode("utf-8", errors="replace")
    return sum(1 for line in stdout.splitlines() if line.strip())


def _tshark_fields(pcap_path: Path, display_filter: str, field: str) -> list[str]:
    # Read via stdin (`-r -`) to avoid Ubuntu 26.04 AppArmor `tshark` profile denials on user paths.
    proc = subprocess.run(
        ["tshark", "-r", "-", "-Y", display_filter, "-T", "fields", "-e", field],
        input=pcap_path.read_bytes(),
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    stdout = proc.stdout.decode("utf-8", errors="replace")
    return [line.strip() for line in stdout.splitlines() if line.strip()]


def run_calibration(cold_n: int = 20, reused_n: int = 10, delay_ms: int = 20) -> None:
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Applying calibration netem: {delay_ms} ms each direction (L0)...")
    subprocess.run(
        [str(PROJECT_ROOT / "scripts" / "set_netem.sh"), str(delay_ms), "L0"],
        check=True,
    )

    report: dict[str, object] = {
        "delay_each_dir_ms": delay_ms,
        "cold_n": cold_n,
        "reused_n": reused_n,
        "protocols": {},
    }

    q_counter = 1

    for proto in ALL_PROTOCOLS:
        print(f"\n=== Calibrating {proto.upper()} (cold={cold_n}) ===")
        cold_pcap = CAP_DIR / f"{proto}-cold.pcap"
        td = start_tcpdump(cold_pcap)
        time.sleep(0.8)

        cold_latencies: list[float] = []
        cold_success = 0
        sample_stdout = ""
        for i in range(cold_n):
            qname = f"cal{q_counter:05d}.lab.test"
            q_counter += 1
            cmd = build_kdig_cmd(proto, [(qname, "A")], CA_CERT, timeout_sec=2, retry_count=0)
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if i == 0:
                sample_stdout = proc.stdout
            parsed = parse_kdig_output(proc.stdout, proc.stderr, proc.returncode, [(qname, "A")])[0]
            if parsed.success and parsed.client_reported_latency_ms is not None:
                cold_success += 1
                cold_latencies.append(parsed.client_reported_latency_ms)

        stop_tcpdump(td)
        cold_pcap_info = inspect_pcap_connections(cold_pcap, proto)
        (LOGS_DIR / f"calibration-{proto}-cold-sample.txt").write_text(sample_stdout, encoding="utf-8")

        proto_entry: dict[str, object] = {
            "cold": {
                "attempted": cold_n,
                "successful": cold_success,
                "latencies_ms": cold_latencies,
                "pcap_verification": cold_pcap_info,
            }
        }

        if proto in ENCRYPTED_PROTOCOLS:
            print(f"=== Calibrating {proto.upper()} (reused +keepopen, n={reused_n}) ===")
            reused_pcap = CAP_DIR / f"{proto}-reused.pcap"
            td_r = start_tcpdump(reused_pcap)
            time.sleep(0.8)

            batch_queries = []
            for _ in range(reused_n):
                batch_queries.append((f"cal{q_counter:05d}.lab.test", "A"))
                q_counter += 1

            cmd_r = build_kdig_cmd(
                proto, batch_queries, CA_CERT, timeout_sec=2, retry_count=0, keepopen=True
            )
            t0 = time.perf_counter()
            proc_r = subprocess.run(cmd_r, capture_output=True, text=True, check=False)
            whole_proc_ms = round((time.perf_counter() - t0) * 1000.0, 3)

            stop_tcpdump(td_r)
            (LOGS_DIR / f"calibration-{proto}-reused-sample.txt").write_text(
                proc_r.stdout + "\n--- STDERR ---\n" + proc_r.stderr, encoding="utf-8"
            )

            parsed_batch = parse_kdig_output(
                proc_r.stdout, proc_r.stderr, proc_r.returncode, batch_queries
            )
            reused_lats = [p.client_reported_latency_ms for p in parsed_batch]
            reused_pcap_info = inspect_pcap_connections(reused_pcap, proto)

            proto_entry["reused"] = {
                "attempted": reused_n,
                "successful": sum(1 for p in parsed_batch if p.success),
                "whole_process_diagnostic_ms": whole_proc_ms,
                "first_query_ms": reused_lats[0] if reused_lats else None,
                "steady_queries_ms": reused_lats[1:],
                "pcap_verification": reused_pcap_info,
            }

            print(
                f"  Cold pcap info:   {cold_pcap_info}\n"
                f"  Reused pcap info: {reused_pcap_info}\n"
                f"  Reused latencies: first={reused_lats[0]} ms, steady={reused_lats[1:]}"
            )

        report["protocols"][proto] = proto_entry

    json_path = OUT_DIR / "calibration_report.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved calibration report to {json_path}")
    print("IMPORTANT: Verify tcp_syn_count == 1 (DoT/DoH) and unique_initial_dcids == 1 (DoQ) for reused runs before running full benchmark!")


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibrate kdig timing and verify +keepopen via pcap.")
    parser.add_argument("--cold-n", type=int, default=20)
    parser.add_argument("--reused-n", type=int, default=10)
    parser.add_argument("--delay-ms", type=int, default=20)
    args = parser.parse_args()
    run_calibration(cold_n=args.cold_n, reused_n=args.reused_n, delay_ms=args.delay_ms)


if __name__ == "__main__":
    main()
