"""Shared helpers for kdig command construction, output parsing, and NetEm/qdisc inspection."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

SERVER_IP = "10.10.0.2"
CLIENT_NS = "cn-client"
SERVER_NS = "cn-server"
CLIENT_DEV = "veth-client"
SERVER_DEV = "veth-server"
TLS_HOSTNAME = "resolver.lab.test"
EXPECTED_ANSWER = "10.10.0.2"

PROTOCOL_PORTS = {
    "doudp": 53,
    "dot": 853,
    "doh": 8443,
    "doq": 853,
}

ENCRYPTED_PROTOCOLS = ("dot", "doh", "doq")
ALL_PROTOCOLS = ("doudp", "dot", "doh", "doq")


@dataclass
class ParsedQueryResult:
    query_name: str
    qtype: str
    query_id: Optional[str]
    rcode: Optional[str]
    resolved_address: Optional[str]
    client_reported_latency_ms: Optional[float]
    success: bool
    error_type: str
    notes: str = ""


def build_kdig_cmd(
    protocol: str,
    queries: list[tuple[str, str]],
    ca_cert_path: Path,
    timeout_sec: float = 2.0,
    retry_count: int = 0,
    keepopen: bool = False,
    in_netns: bool = True,
) -> list[str]:
    """Construct the exact kdig command list for a single or batched query run."""
    if protocol not in PROTOCOL_PORTS:
        raise ValueError(f"Unsupported protocol: {protocol}")

    port = PROTOCOL_PORTS[protocol]
    # Format timeout cleanly: use int if whole number (some kdig builds expect integer seconds)
    timeout_arg = (
        f"+timeout={int(timeout_sec)}"
        if float(timeout_sec).is_integer()
        else f"+timeout={timeout_sec}"
    )

    cmd: list[str] = []
    if in_netns:
        cmd.extend(["sudo", "ip", "netns", "exec", CLIENT_NS])

    cmd.extend(["kdig", f"@{SERVER_IP}", "-p", str(port), timeout_arg, f"+retry={retry_count}"])

    if protocol == "dot":
        cmd.extend(["+tls", f"+tls-ca={ca_cert_path}", f"+tls-hostname={TLS_HOSTNAME}"])
    elif protocol == "doh":
        cmd.extend(["+https", f"+tls-ca={ca_cert_path}", f"+tls-hostname={TLS_HOSTNAME}"])
    elif protocol == "doq":
        cmd.extend(["+quic", f"+tls-ca={ca_cert_path}", f"+tls-hostname={TLS_HOSTNAME}"])

    if keepopen and protocol in ENCRYPTED_PROTOCOLS:
        cmd.append("+keepopen")

    for qname, qtype in queries:
        cmd.extend([qname, qtype])

    return cmd


_HEADER_RE = re.compile(
    r"opcode:\s*[A-Z0-9_]+[,;]\s*status:\s*([A-Z0-9_]+)[,;]\s*id:\s*(\d+)"
)
_QUESTION_RE = re.compile(r"^;([^\s;]+?)\.\s+IN\s+([A-Z0-9]+)\s*$", re.MULTILINE)
_ANSWER_A_RE = re.compile(r"^\S+\s+\d+\s+IN\s+A\s+(\d+\.\d+\.\d+\.\d+)\s*$", re.MULTILINE)
_FROM_LATENCY_RE = re.compile(r";;\s*From\s+.*?\s+in\s+([\d.]+)\s*(us|ms|s)\b")


def _to_ms(value: float, unit: str) -> float:
    if unit == "ms":
        return value
    if unit == "us":
        return value / 1000.0
    if unit == "s":
        return value * 1000.0
    return value


def _classify_error(text: str, returncode: int, rcode: Optional[str]) -> str:
    lower = text.lower()
    if "timed out" in lower or "timeout" in lower:
        return "timeout"
    if "connection refused" in lower:
        return "connection_refused"
    if "certificate" in lower or "tls" in lower and ("fail" in lower or "verify" in lower or "error" in lower):
        return "tls_validation_failure"
    if "quic" in lower and ("fail" in lower or "error" in lower or "reset" in lower):
        return "quic_handshake_failure"
    if rcode and rcode != "NOERROR":
        return "unexpected_rcode"
    if returncode != 0:
        return "process_error"
    return "malformed_response"


def parse_kdig_output(
    stdout: str,
    stderr: str,
    returncode: int,
    expected_queries: list[tuple[str, str]],
) -> list[ParsedQueryResult]:
    """
    Parse kdig stdout (single or multi-query +keepopen) into one ParsedQueryResult per expected query.

    Every attempted query produces an output record; missing/timed-out trailing queries in a
    batch are preserved as explicit failures rather than silently dropped.
    """
    combined = f"{stdout}\n{stderr}".strip()
    # Split stdout on each DNS response header block
    chunks = re.split(r"(?=;;\s*->>HEADER<<-)", stdout)
    header_blocks = [c for c in chunks if ";; ->>HEADER<<-" in c]

    # Map parsed blocks by question name when available, falling back to positional order
    parsed_by_qname: dict[str, ParsedQueryResult] = {}
    positional_blocks: list[ParsedQueryResult] = []

    for block in header_blocks:
        hdr_match = _HEADER_RE.search(block)
        rcode = hdr_match.group(1) if hdr_match else None
        qid = hdr_match.group(2) if hdr_match else None

        q_match = _QUESTION_RE.search(block)
        qname = q_match.group(1) if q_match else ""
        qtype = q_match.group(2) if q_match else "A"

        ans_match = _ANSWER_A_RE.search(block)
        resolved = ans_match.group(1) if ans_match else None

        lat_match = _FROM_LATENCY_RE.search(block)
        latency_ms: Optional[float] = (
            round(_to_ms(float(lat_match.group(1)), lat_match.group(2)), 4)
            if lat_match
            else None
        )

        is_ok = (
            rcode == "NOERROR"
            and resolved == EXPECTED_ANSWER
            and latency_ms is not None
        )
        err_type = "" if is_ok else _classify_error(f"{block}\n{stderr}", returncode, rcode)

        res = ParsedQueryResult(
            query_name=qname,
            qtype=qtype,
            query_id=qid,
            rcode=rcode,
            resolved_address=resolved,
            client_reported_latency_ms=latency_ms,
            success=is_ok,
            error_type=err_type,
        )
        positional_blocks.append(res)
        if qname:
            parsed_by_qname[qname.lower()] = res

    results: list[ParsedQueryResult] = []
    default_err = _classify_error(combined, returncode, None)

    for idx, (exp_qname, exp_qtype) in enumerate(expected_queries):
        matched = parsed_by_qname.get(exp_qname.lower())
        if matched is None and idx < len(positional_blocks) and not positional_blocks[idx].query_name:
            matched = positional_blocks[idx]

        if matched is not None:
            matched.query_name = exp_qname
            matched.qtype = exp_qtype
            results.append(matched)
        else:
            results.append(
                ParsedQueryResult(
                    query_name=exp_qname,
                    qtype=exp_qtype,
                    query_id=None,
                    rcode=None,
                    resolved_address=None,
                    client_reported_latency_ms=None,
                    success=False,
                    error_type=default_err if default_err else "timeout",
                    notes="no_response_block_in_kdig_output",
                )
            )

    return results


def get_qdisc_drops(namespace: str, dev: str) -> Optional[int]:
    """Read cumulative dropped packet count from `tc -s qdisc show`."""
    proc = subprocess.run(
        ["sudo", "ip", "netns", "exec", namespace, "tc", "-s", "qdisc", "show", "dev", dev],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    m = re.search(r"dropped\s+(\d+)", proc.stdout)
    return int(m.group(1)) if m else 0


def measure_ping_rtt_ms(count: int = 10) -> Optional[float]:
    """Measure median/avg RTT (ms) from cn-client to 10.10.0.2."""
    proc = subprocess.run(
        ["sudo", "ip", "netns", "exec", CLIENT_NS, "ping", "-c", str(count), "-i", "0.05", SERVER_IP],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    # rtt min/avg/max/mdev = 40.123/40.234/40.456/0.111 ms
    m = re.search(r"=\s*[\d.]+/([\d.]+)/[\d.]+/[\d.]+\s*ms", proc.stdout)
    return round(float(m.group(1)), 3) if m else None


def get_tool_version(cmd: list[str]) -> str:
    """Return first line of a tool's version output."""
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    out = (proc.stdout or proc.stderr).strip().splitlines()
    return out[0] if out else "unknown"
