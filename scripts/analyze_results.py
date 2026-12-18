#!/usr/bin/env python3
"""
Statistical Analysis and Figure Generation (Section 15).

Computes:
- Attempted, successful, and success/failure rates (failures never discarded)
- Median, p95, IQR, mean, std (conditional on successful responses)
- 2,000-resample bootstrap 95% CIs for median and p95:
  * Row-level resampling for cold queries
  * Connection-ID cluster resampling for reused queries (reused_first, reused_steady, reused_all)
- Error-type breakdown
- Generates all 6 required figures in results/figures/
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Callable

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "results" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "results" / "processed"
FIGURES_DIR = PROJECT_ROOT / "results" / "figures"

PROTO_ORDER = ["doudp", "dot", "doh", "doq"]
PROTO_LABELS = {"doudp": "DoUDP", "dot": "DoT", "doh": "DoH", "doq": "DoQ"}
PROFILE_ORDER = ["L0", "L1", "L3", "bursty"]


def bootstrap_ci(
    df_sub: pd.DataFrame,
    stat_fn: Callable[[np.ndarray], float],
    clustered: bool,
    n_boot: int = 2000,
    seed: int = 20261205,
) -> tuple[float, float]:
    """Compute 95% percentile bootstrap CI, resampling connections for reused queries."""
    valid = df_sub.dropna(subset=["client_reported_latency_ms"])
    if valid.empty:
        return (np.nan, np.nan)

    rng = np.random.default_rng(seed)
    estimates: list[float] = []

    if clustered:
        groups = [g["client_reported_latency_ms"].to_numpy(dtype=float) for _, g in valid.groupby("connection_id")]
        n_groups = len(groups)
        if n_groups == 0:
            return (np.nan, np.nan)
        for _ in range(n_boot):
            chosen_idx = rng.integers(0, n_groups, size=n_groups)
            sample = np.concatenate([groups[i] for i in chosen_idx])
            estimates.append(stat_fn(sample))
    else:
        vals = valid["client_reported_latency_ms"].to_numpy(dtype=float)
        n_vals = len(vals)
        for _ in range(n_boot):
            sample = vals[rng.integers(0, n_vals, size=n_vals)]
            estimates.append(stat_fn(sample))

    low, high = np.percentile(estimates, [2.5, 97.5])
    return (float(low), float(high))


def summarize_group(df_group: pd.DataFrame, clustered: bool, n_boot: int, seed: int) -> dict[str, object]:
    n_attempted = len(df_group)
    succ_df = df_group[df_group["success"] == True]  # noqa: E712
    n_success = len(succ_df)
    n_conns = df_group["connection_id"].nunique()
    lats = succ_df["client_reported_latency_ms"].dropna().to_numpy(dtype=float)

    if len(lats) > 0:
        med = float(np.median(lats))
        p95 = float(np.percentile(lats, 95))
        q25, q75 = np.percentile(lats, [25, 75])
        iqr = float(q75 - q25)
        mean = float(np.mean(lats))
        std = float(np.std(lats, ddof=1)) if len(lats) > 1 else 0.0
        med_lo, med_hi = bootstrap_ci(succ_df, np.median, clustered=clustered, n_boot=n_boot, seed=seed)
        p95_lo, p95_hi = bootstrap_ci(
            succ_df, lambda x: float(np.percentile(x, 95)), clustered=clustered, n_boot=n_boot, seed=seed + 1
        )
    else:
        med = p95 = iqr = mean = std = med_lo = med_hi = p95_lo = p95_hi = np.nan

    return {
        "n_attempted": n_attempted,
        "n_success": n_success,
        "n_connections": n_conns,
        "success_rate_pct": round(100.0 * n_success / n_attempted, 2) if n_attempted else np.nan,
        "failure_rate_pct": round(100.0 * (n_attempted - n_success) / n_attempted, 2) if n_attempted else np.nan,
        "median_ms": round(med, 3) if not np.isnan(med) else np.nan,
        "median_ci95_low": round(med_lo, 3) if not np.isnan(med_lo) else np.nan,
        "median_ci95_high": round(med_hi, 3) if not np.isnan(med_hi) else np.nan,
        "p95_ms": round(p95, 3) if not np.isnan(p95) else np.nan,
        "p95_ci95_low": round(p95_lo, 3) if not np.isnan(p95_lo) else np.nan,
        "p95_ci95_high": round(p95_hi, 3) if not np.isnan(p95_hi) else np.nan,
        "iqr_ms": round(iqr, 3) if not np.isnan(iqr) else np.nan,
        "mean_ms": round(mean, 3) if not np.isnan(mean) else np.nan,
        "std_ms": round(std, 3) if not np.isnan(std) else np.nan,
        "ci_method": "connection_cluster_bootstrap" if clustered else "row_bootstrap",
    }


def analyze(csv_path: Path, n_boot: int = 2000, seed: int = 20261205) -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(csv_path)
    df["success"] = df["success"].astype(str).str.lower().isin(["true", "1", "yes"])
    df["client_reported_latency_ms"] = pd.to_numeric(df["client_reported_latency_ms"], errors="coerce")

    # Sanity check: DoUDP must never be labeled reused
    bad_doudp = df[(df["protocol"] == "doudp") & (df["connection_state"].str.startswith("reused"))]
    if not bad_doudp.empty:
        raise ValueError("Invalid dataset: DoUDP labeled as reused!")

    summary_rows: list[dict[str, object]] = []

    # 1. Exact state breakdown: cold, reused_first, reused_steady
    for (profile, proto, state), grp in df.groupby(["loss_profile", "protocol", "connection_state"]):
        clustered = state.startswith("reused")
        stats = summarize_group(grp, clustered=clustered, n_boot=n_boot, seed=seed)
        summary_rows.append(
            {
                "loss_profile": profile,
                "protocol": proto,
                "connection_state": state,
                **stats,
            }
        )

    # 2. Combined reused (reused_first + reused_steady) per (profile, proto) for cold-vs-reused plots
    reused_df = df[df["connection_state"].isin(["reused_first", "reused_steady"])]
    for (profile, proto), grp in reused_df.groupby(["loss_profile", "protocol"]):
        stats = summarize_group(grp, clustered=True, n_boot=n_boot, seed=seed)
        summary_rows.append(
            {
                "loss_profile": profile,
                "protocol": proto,
                "connection_state": "reused_all",
                **stats,
            }
        )

    summary_df = pd.DataFrame(summary_rows)
    summary_path = PROCESSED_DIR / "summary_stats.csv"
    summary_df.to_csv(summary_path, index=False)

    # Error breakdown
    err_df = (
        df[~df["success"]]
        .groupby(["loss_profile", "protocol", "connection_state", "error_type"], dropna=False)
        .size()
        .reset_index(name="count")
    )
    err_df.to_csv(PROCESSED_DIR / "error_breakdown.csv", index=False)

    print(f"Saved summary statistics to {summary_path}")
    _plot_all_figures(summary_df)
    print(f"Saved figures to {FIGURES_DIR}")


def _get_row(summary_df: pd.DataFrame, profile: str, proto: str, state: str) -> pd.Series | None:
    sub = summary_df[
        (summary_df["loss_profile"] == profile)
        & (summary_df["protocol"] == proto)
        & (summary_df["connection_state"] == state)
    ]
    return sub.iloc[0] if not sub.empty else None


def _plot_bar_with_ci(
    summary_df: pd.DataFrame,
    profile: str,
    metric: str,
    lo_col: str,
    hi_col: str,
    states: list[tuple[str, str]],
    title: str,
    ylabel: str,
    out_path: Path,
) -> None:
    fig, ax = plt.subplots(figsize=(9, 5))
    x = np.arange(len(PROTO_ORDER))
    width = 0.25 if len(states) > 2 else 0.35

    for idx, (state_key, state_label) in enumerate(states):
        vals, err_lo, err_hi = [], [], []
        for proto in PROTO_ORDER:
            row = _get_row(summary_df, profile, proto, state_key)
            if row is not None and not pd.isna(row[metric]):
                v = float(row[metric])
                vals.append(v)
                err_lo.append(max(0.0, v - float(row[lo_col])))
                err_hi.append(max(0.0, float(row[hi_col]) - v))
            else:
                vals.append(0.0)
                err_lo.append(0.0)
                err_hi.append(0.0)

        offset = (idx - (len(states) - 1) / 2.0) * width
        ax.bar(
            x + offset,
            vals,
            width,
            yerr=[err_lo, err_hi],
            capsize=4,
            label=state_label,
        )

    ax.set_xticks(x)
    ax.set_xticklabels([PROTO_LABELS[p] for p in PROTO_ORDER])
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend()
    # Annotate sample and connection counts (Section 15.5)
    counts_note = []
    for state_key, state_label in states:
        sub = summary_df[(summary_df["loss_profile"] == profile) & (summary_df["connection_state"] == state_key)]
        if not sub.empty:
            counts_note.append(
                f"{state_label}: n={int(sub['n_attempted'].sum())} queries, {int(sub['n_connections'].sum())} conns"
            )
    if counts_note:
        ax.set_xlabel(" | ".join(counts_note), fontsize=8)
    fig.tight_layout()
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def _plot_all_figures(summary_df: pd.DataFrame) -> None:
    # Fig 1: No-loss median latency by protocol and connection state
    _plot_bar_with_ci(
        summary_df,
        profile="L0",
        metric="median_ms",
        lo_col="median_ci95_low",
        hi_col="median_ci95_high",
        states=[("cold", "Cold"), ("reused_steady", "Reused (steady)")],
        title="No-Loss (L0) Median Latency: Cold vs Reused Steady (95% Bootstrap CI)",
        ylabel="Latency (ms)",
        out_path=FIGURES_DIR / "fig1_noloss_median_by_protocol_state.png",
    )

    # Fig 2: No-loss p95 latency by protocol and connection state
    _plot_bar_with_ci(
        summary_df,
        profile="L0",
        metric="p95_ms",
        lo_col="p95_ci95_low",
        hi_col="p95_ci95_high",
        states=[("cold", "Cold"), ("reused_steady", "Reused (steady)")],
        title="No-Loss (L0) p95 Latency: Cold vs Reused Steady (95% Bootstrap CI)",
        ylabel="p95 Latency (ms)",
        out_path=FIGURES_DIR / "fig2_noloss_p95_by_protocol_state.png",
    )

    # Fig 3: Median and p95 latency across random-loss profiles (L0, L1, L3)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=False)
    rand_profiles = [p for p in ["L0", "L1", "L3"] if p in summary_df["loss_profile"].unique()]
    for ax, (metric, label) in zip(axes, [("median_ms", "Median Latency (ms)"), ("p95_ms", "p95 Latency (ms)")]):
        for proto in PROTO_ORDER:
            for state_key, ls in [("cold", "-o"), ("reused_steady", "--s")]:
                if proto == "doudp" and state_key != "cold":
                    continue
                ys = []
                for prof in rand_profiles:
                    row = _get_row(summary_df, prof, proto, state_key)
                    ys.append(float(row[metric]) if row is not None and not pd.isna(row[metric]) else np.nan)
                ax.plot(rand_profiles, ys, ls, label=f"{PROTO_LABELS[proto]} ({'Cold' if state_key == 'cold' else 'Reused'})")
        ax.set_title(f"{label} vs Random Loss")
        ax.set_ylabel(label)
        ax.grid(True, linestyle="--", alpha=0.4)
    axes[1].legend(fontsize=8, loc="upper left")
    fig.suptitle("Latency Across Random Packet-Loss Profiles (L0, L1, L3)")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "fig3_random_loss_latency.png", dpi=200)
    plt.close(fig)

    # Fig 4: Random (L1, L3) vs Bursty loss comparison (p95 cold and reused_steady)
    cmp_profiles = [p for p in ["L1", "bursty", "L3"] if p in summary_df["loss_profile"].unique()]
    if cmp_profiles:
        fig, axes = plt.subplots(1, 2, figsize=(12, 5))
        for ax, state_key, subtitle in [
            (axes[0], "cold", "Cold Connections"),
            (axes[1], "reused_steady", "Reused Connections (Steady)"),
        ]:
            x = np.arange(len(PROTO_ORDER))
            w = 0.25
            for idx, prof in enumerate(cmp_profiles):
                vals = []
                for proto in PROTO_ORDER:
                    row = _get_row(summary_df, prof, proto, state_key)
                    vals.append(float(row["p95_ms"]) if row is not None and not pd.isna(row["p95_ms"]) else 0.0)
                ax.bar(x + (idx - (len(cmp_profiles) - 1) / 2.0) * w, vals, w, label=prof)
            ax.set_xticks(x)
            ax.set_xticklabels([PROTO_LABELS[p] for p in PROTO_ORDER])
            ax.set_title(f"p95 Latency: {subtitle}")
            ax.set_ylabel("p95 Latency (ms)")
            ax.grid(axis="y", linestyle="--", alpha=0.4)
            ax.legend()
        fig.suptitle("Random vs Bursty Packet Loss Comparison")
        fig.tight_layout()
        fig.savefig(FIGURES_DIR / "fig4_random_vs_bursty_loss.png", dpi=200)
        plt.close(fig)

    # Fig 5: Success rate by protocol and loss profile (cold vs reused_all)
    avail_profiles = [p for p in PROFILE_ORDER if p in summary_df["loss_profile"].unique()]
    if avail_profiles:
        fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=True)
        for ax, state_key, subtitle in [
            (axes[0], "cold", "Cold Connections"),
            (axes[1], "reused_all", "Reused Connections (All Queries)"),
        ]:
            x = np.arange(len(avail_profiles))
            w = 0.2
            for idx, proto in enumerate(PROTO_ORDER):
                if proto == "doudp" and state_key != "cold":
                    continue
                vals = []
                for prof in avail_profiles:
                    row = _get_row(summary_df, prof, proto, state_key)
                    vals.append(float(row["success_rate_pct"]) if row is not None else np.nan)
                ax.bar(x + (idx - 1.5) * w, vals, w, label=PROTO_LABELS[proto])
            ax.set_xticks(x)
            ax.set_xticklabels(avail_profiles)
            ax.set_ylim(0, 105)
            ax.set_title(subtitle)
            ax.set_ylabel("Success Rate (%)")
            ax.grid(axis="y", linestyle="--", alpha=0.4)
            ax.legend(loc="lower right")
        fig.suptitle("DNS Transaction Success Rate by Protocol and Loss Profile")
        fig.tight_layout()
        fig.savefig(FIGURES_DIR / "fig5_success_rate.png", dpi=200)
        plt.close(fig)

    # Fig 6: reused_first vs reused_steady latency (L0)
    _plot_bar_with_ci(
        summary_df,
        profile="L0",
        metric="median_ms",
        lo_col="median_ci95_low",
        hi_col="median_ci95_high",
        states=[("reused_first", "Reused (1st query)"), ("reused_steady", "Reused (steady queries)")],
        title="No-Loss (L0) Reused: 1st vs Steady Queries (Median, 95% Bootstrap CI)",
        ylabel="Median Latency (ms)",
        out_path=FIGURES_DIR / "fig6_reused_first_vs_steady.png",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze DNS benchmark raw CSV and plot figures.")
    parser.add_argument(
        "--csv",
        type=Path,
        default=None,
        help="Path to raw CSV file (defaults to newest main_*.csv in results/raw).",
    )
    parser.add_argument("--n-boot", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20261205)
    args = parser.parse_args()

    csv_path = args.csv
    if csv_path is None:
        candidates = sorted(RAW_DIR.glob("main_*.csv"))
        if not candidates:
            candidates = sorted(RAW_DIR.glob("*.csv"))
        if not candidates:
            raise FileNotFoundError(f"No CSV files found in {RAW_DIR}")
        csv_path = candidates[-1]

    print(f"Analyzing {csv_path} ...")
    analyze(csv_path, n_boot=args.n_boot, seed=args.seed)


if __name__ == "__main__":
    main()
