#!/usr/bin/env python3
"""
Generate ann-benchmarks style Pareto-frontier plots from benchmark results.

Usage:
    python3 plot_results.py results/benchmark_results.json
    python3 plot_results.py results/benchmark_results.json --output-dir plots/
"""

import argparse
import json
import os
import sys

import numpy as np

try:
    import matplotlib
    matplotlib.use("Agg")           # headless – no display needed
    import matplotlib.pyplot as plt
    from matplotlib.ticker import ScalarFormatter
except ImportError:
    print("ERROR: matplotlib not installed.  pip install matplotlib")
    sys.exit(1)

# ─── Style ────────────────────────────────────────────────────────────────────

ALGO_STYLE = {
    "hnsw_m32":           {"color": "#1f77b4", "marker": "o", "label": "HNSW (m=32, ef_c=256)"},
    "diskann_r32":        {"color": "#d62728", "marker": "s", "label": "DiskANN (R=32, L_ib=200)"},
    "diskann_r64":        {"color": "#2ca02c", "marker": "^", "label": "DiskANN (R=64, L_ib=200)"},
    "diskann_r32_pq":     {"color": "#ff7f0e", "marker": "D", "label": "DiskANN (R=32, PQ96, rerank)"},
    "diskann_r64_pq":     {"color": "#9467bd", "marker": "v", "label": "DiskANN (R=64, PQ96, rerank)"},
    "diskann_r32_pq_ib400": {"color": "#e377c2", "marker": "P", "label": "DiskANN (R=32, L_ib=400, PQ96)"},
    "diskann_r32_ib400":  {"color": "#8c564b", "marker": "X", "label": "DiskANN (R=32, L_ib=400)"},
    "diskann_r64_ib400":  {"color": "#17becf", "marker": "P", "label": "DiskANN (R=64, L_ib=400)"},
}

def style_for(name: str) -> dict:
    return ALGO_STYLE.get(name, {
        "color": "#7f7f7f", "marker": "D",
        "label": name,
    })

def _param_label(name: str, val) -> str:
    """Return annotated label like 'ef=100' or 'L=150' based on index type."""
    if "hnsw" in name:
        return f"ef={val}"
    elif "diskann" in name:
        return f"L={val}"
    return str(val)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def pareto_frontier(xs, ys, maximise_y=True):
    """Return indices forming the Pareto frontier (higher x is better recall,
    higher/lower y depends on the metric)."""
    idx = np.argsort(xs)
    xs, ys = np.array(xs)[idx], np.array(ys)[idx]
    pareto = [0]
    best_y = ys[0]
    for i in range(1, len(xs)):
        if (maximise_y and ys[i] > best_y) or (not maximise_y and ys[i] < best_y):
            best_y = ys[i]
            pareto.append(i)
    return idx[pareto]


def extract_medians(idx_data: dict):
    """Extract parallel arrays of median metrics from search_results."""
    recalls, qps_vals = [], []
    p50, p95, p99, p999 = [], [], [], []
    search_params = []

    for sr in idx_data["search_results"]:
        m = sr["median"]
        recalls.append(m["recall"])
        qps_vals.append(m["qps"])
        p50.append(m["p50_ms"])
        p95.append(m["p95_ms"])
        p99.append(m["p99_ms"])
        p999.append(m["p999_ms"])
        search_params.append(sr["search_param_value"])

    return {
        "recall": np.array(recalls),
        "qps":    np.array(qps_vals),
        "p50":    np.array(p50),
        "p95":    np.array(p95),
        "p99":    np.array(p99),
        "p999":   np.array(p999),
        "param":  np.array(search_params),
    }


# ─── Plot Creators ────────────────────────────────────────────────────────────

def _base_figure() -> tuple:
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.grid(True, alpha=0.3, linestyle="--")
    ax.set_xlim(0.85, 1.005)
    return fig, ax


def plot_config_summary(data: dict, outdir: str):
    """Plot 0 — Configuration & parameters summary page."""
    cfg = data.get("config", {})
    indexes = data.get("indexes", {})
    pg = cfg.get("pg_tune", {})

    fig, ax = plt.subplots(figsize=(11, 14))
    ax.axis("off")

    lines = []
    lines.append("BENCHMARK CONFIGURATION & RESULTS SUMMARY")
    lines.append("" + "═" * 60)

    # Dataset
    lines.append("")
    lines.append("Dataset")
    lines.append(f"  Name             : {cfg.get('dataset', 'N/A')}")
    lines.append(f"  Vectors          : {cfg.get('num_vectors', 0):,}")
    lines.append(f"  Dimensions       : {cfg.get('dim', 'N/A')}")
    lines.append(f"  Distance Metric  : {cfg.get('distance_metric', 'N/A')}")
    lines.append(f"  Query Vectors    : {cfg.get('num_queries', 0):,}")
    lines.append(f"  Top-K            : {cfg.get('k', 'N/A')}")

    # Benchmark params
    lines.append("")
    lines.append("Benchmark Parameters")
    lines.append(f"  Runs per Point   : {cfg.get('num_runs', 'N/A')}  (median taken)")
    lines.append(f"  Warmup Queries   : {cfg.get('warmup_queries', 0):,}")

    # PG Tuning
    lines.append("")
    lines.append("PostgreSQL Tuning (ALTER SYSTEM)")
    for k, v in pg.items():
        lines.append(f"  {k:40s} = {v}")

    # Index configurations
    lines.append("")
    lines.append("Index Configurations")
    for name, idx_data in indexes.items():
        s = style_for(name)
        bp = idx_data.get("build_params", {})
        bp_str = ", ".join(f"{k}={v}" for k, v in bp.items())
        sr = idx_data.get("search_results", [])
        sweep_vals = [str(r["search_param_value"]) for r in sr]
        lines.append(f"")
        lines.append(f"  ┌─ {s['label']}")
        lines.append(f"  │  Build params   : {bp_str}")
        lines.append(f"  │  Search GUC     : {idx_data.get('search_param_name', 'N/A')}")
        lines.append(f"  │  Sweep values   : [{', '.join(sweep_vals)}]")
        lines.append(f"  │  Build time     : {idx_data.get('build_time_s', 0):.1f}s")
        size_mb = idx_data.get('index_size_mb', 0)
        if size_mb >= 1024:
            lines.append(f"  │  Index size     : {size_mb / 1024:.1f} GB  ({size_mb:.0f} MB)")
        else:
            lines.append(f"  │  Index size     : {size_mb:.0f} MB")
        lines.append(f"  └─")

    # Results summary table
    lines.append("")
    lines.append("Results Summary (Median of 5 Runs)")
    lines.append("" + "─" * 60)
    hdr = f"{'Algorithm':<25s} {'Param':>6} {'QPS':>7} {'Recall':>8} {'P50':>7} {'P99':>7}"
    lines.append(hdr)
    lines.append("─" * 60)
    for name, idx_data in indexes.items():
        s = style_for(name)
        for sr in idx_data.get("search_results", []):
            m = sr["median"]
            lines.append(
                f"{s['label']:<25s} {sr['search_param_value']:>6} "
                f"{m['qps']:>7.0f} {m['recall']:>8.4f} "
                f"{m['p50_ms']:>7.2f} {m['p99_ms']:>7.2f}"
            )
    lines.append("─" * 60)

    text = "\n".join(lines)
    ax.text(0.02, 0.98, text, transform=ax.transAxes,
            fontsize=8.5, fontfamily="monospace",
            verticalalignment="top", horizontalalignment="left",
            bbox=dict(boxstyle="round,pad=0.8", facecolor="#f8f8f8",
                      edgecolor="#cccccc", linewidth=1.5))

    fig.tight_layout()
    path = os.path.join(outdir, "00_config_summary.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  → {path}")


def plot_recall_vs_qps(data: dict, outdir: str):
    """Plot 1 — Recall@K vs Queries/sec (log scale)."""
    fig, ax = _base_figure()
    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("Queries / second  (single-thread)", fontsize=12)
    ax.set_yscale("log")
    ax.set_title("Recall vs QPS", fontsize=14, fontweight="bold")

    for name, idx_data in data["indexes"].items():
        s = style_for(name)
        m = extract_medians(idx_data)
        ax.plot(m["recall"], m["qps"],
                color=s["color"], marker=s["marker"], markersize=7,
                linewidth=1.5, label=s["label"], zorder=3)
        # Annotate every point with its search parameter value
        for i in range(len(m["param"])):
            ax.annotate(_param_label(name, m["param"][i]),
                        (m["recall"][i], m["qps"][i]),
                        fontsize=6, alpha=0.75, textcoords="offset points",
                        xytext=(5, 5), color=s["color"])

    ax.legend(loc="lower right", fontsize=10)
    ax.yaxis.set_major_formatter(ScalarFormatter())
    ax.ticklabel_format(axis='y', style='plain')
    fig.tight_layout()
    path = os.path.join(outdir, "01_recall_vs_qps.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"  → {path}")


def plot_recall_vs_build(data: dict, outdir: str):
    """Plot 2 — Build time & index size comparison (bar chart)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    names, build_times, sizes_mb = [], [], []
    for name, idx_data in data["indexes"].items():
        s = style_for(name)
        names.append(s["label"])
        build_times.append(idx_data["build_time_s"])
        sizes_mb.append(idx_data["index_size_mb"])

    colors = [style_for(n)["color"] for n in data["indexes"]]
    x = np.arange(len(names))
    w = 0.5

    # Build time
    ax1.bar(x, build_times, w, color=colors, edgecolor="black", linewidth=0.5)
    ax1.set_ylabel("Build Time (seconds)", fontsize=11)
    ax1.set_title("Index Build Time", fontsize=13, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(names, fontsize=9, rotation=15, ha="right")
    for i, v in enumerate(build_times):
        ax1.text(i, v + max(build_times) * 0.02, f"{v:.0f}s",
                 ha="center", fontsize=10, fontweight="bold")
    ax1.grid(axis="y", alpha=0.3, linestyle="--")

    # Index size
    ax2.bar(x, sizes_mb, w, color=colors, edgecolor="black", linewidth=0.5)
    ax2.set_ylabel("Index Size (MB)", fontsize=11)
    ax2.set_title("Index Size on Disk", fontsize=13, fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels(names, fontsize=9, rotation=15, ha="right")
    for i, v in enumerate(sizes_mb):
        ax2.text(i, v + max(sizes_mb) * 0.02, f"{v:.0f} MB",
                 ha="center", fontsize=10, fontweight="bold")
    ax2.grid(axis="y", alpha=0.3, linestyle="--")

    fig.suptitle("Build Cost Comparison", fontsize=14, fontweight="bold", y=1.02)
    fig.tight_layout()
    path = os.path.join(outdir, "02_build_time_and_size.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  → {path}")


def plot_recall_vs_index_size_qps(data: dict, outdir: str):
    """Plot 3 — Bubble chart: Recall (x) vs QPS (y), bubble size = index size."""
    fig, ax = _base_figure()
    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("Queries / second", fontsize=12)
    ax.set_yscale("log")
    ax.set_title("Recall vs QPS  (bubble = index size)", fontsize=14, fontweight="bold")

    max_size = max(d["index_size_mb"] for d in data["indexes"].values())

    for name, idx_data in data["indexes"].items():
        s = style_for(name)
        m = extract_medians(idx_data)
        # Bubble size proportional to index size
        bsize = idx_data["index_size_mb"] / max_size * 200 + 30
        ax.scatter(m["recall"], m["qps"],
                   s=bsize, c=s["color"], marker=s["marker"],
                   alpha=0.7, edgecolors="black", linewidths=0.5,
                   label=f'{s["label"]}  ({idx_data["index_size_mb"]:.0f} MB)',
                   zorder=3)

    ax.legend(loc="lower right", fontsize=9)
    ax.yaxis.set_major_formatter(ScalarFormatter())
    ax.ticklabel_format(axis='y', style='plain')
    fig.tight_layout()
    path = os.path.join(outdir, "03_recall_qps_bubble.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"  → {path}")


def _plot_recall_vs_latency(data: dict, outdir: str,
                            metric_key: str, metric_label: str,
                            filename: str, title: str):
    """Generic Recall vs latency-percentile plot."""
    fig, ax = _base_figure()
    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel(f"{metric_label}  (ms)", fontsize=12)
    ax.set_title(title, fontsize=14, fontweight="bold")

    for name, idx_data in data["indexes"].items():
        s = style_for(name)
        m = extract_medians(idx_data)
        ax.plot(m["recall"], m[metric_key],
                color=s["color"], marker=s["marker"], markersize=7,
                linewidth=1.5, label=s["label"], zorder=3)
        for i in (0, -1):
            ax.annotate(_param_label(name, m["param"][i]),
                        (m["recall"][i], m[metric_key][i]),
                        fontsize=7, alpha=0.7, textcoords="offset points",
                        xytext=(5, 5))

    ax.legend(loc="upper left", fontsize=10)
    fig.tight_layout()
    path = os.path.join(outdir, filename)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"  → {path}")


def plot_recall_vs_p50(data, outdir):
    _plot_recall_vs_latency(data, outdir, "p50", "P50 latency",
                            "04_recall_vs_p50.png", "Recall vs P50 Latency")

def plot_recall_vs_p95(data, outdir):
    _plot_recall_vs_latency(data, outdir, "p95", "P95 latency",
                            "05_recall_vs_p95.png", "Recall vs P95 Latency")

def plot_recall_vs_p99(data, outdir):
    _plot_recall_vs_latency(data, outdir, "p99", "P99 latency",
                            "06_recall_vs_p99.png", "Recall vs P99 Latency")

def plot_recall_vs_p999(data, outdir):
    _plot_recall_vs_latency(data, outdir, "p999", "P99.9 latency",
                            "07_recall_vs_p999.png", "Recall vs P99.9 Latency")


def plot_combined_latency(data: dict, outdir: str):
    """Plot 8 — Combined latency percentiles on one chart per algorithm."""
    n_idx = len(data["indexes"])
    fig, axes = plt.subplots(1, n_idx, figsize=(6 * n_idx, 5), squeeze=False)

    for col, (name, idx_data) in enumerate(data["indexes"].items()):
        ax = axes[0, col]
        s = style_for(name)
        m = extract_medians(idx_data)
        for pkey, plabel, ls in [
            ("p50",  "P50",   "-"),
            ("p95",  "P95",   "--"),
            ("p99",  "P99",   "-."),
            ("p999", "P99.9", ":"),
        ]:
            ax.plot(m["recall"], m[pkey], linestyle=ls, marker=".",
                    label=plabel, linewidth=1.5)
        ax.set_xlabel("Recall@10", fontsize=11)
        ax.set_ylabel("Latency (ms)", fontsize=11)
        ax.set_title(s["label"], fontsize=12, fontweight="bold")
        ax.legend(fontsize=9)
        ax.grid(True, alpha=0.3, linestyle="--")
        ax.set_xlim(0.6, 1.005)

    fig.suptitle("Latency Percentiles vs Recall", fontsize=14,
                 fontweight="bold", y=1.02)
    fig.tight_layout()
    path = os.path.join(outdir, "08_combined_latency.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  → {path}")


def plot_concurrent_qps(data: dict, outdir: str):
    """Plot 9 — Concurrent QPS bar chart: grouped by concurrency level.

    For each search param value tested concurrently, plots QPS at each
    concurrency level grouped by algorithm.
    """
    # Check if any index has concurrent_results
    has_conc = any("concurrent_results" in d for d in data["indexes"].values())
    if not has_conc:
        return

    # Gather all concurrency levels tested
    all_c_levels = set()
    for idx_data in data["indexes"].values():
        for cr in idx_data.get("concurrent_results", []):
            all_c_levels.update(int(c) for c in cr.get("concurrency", {}).keys())
    c_levels = sorted(all_c_levels)
    if not c_levels:
        return

    n_panels = len(c_levels)
    fig, axes = plt.subplots(1, n_panels, figsize=(6 * n_panels, 6),
                             squeeze=False)

    for ci, c_level in enumerate(c_levels):
        ax = axes[0, ci]
        ax.set_title(f"Concurrency = {c_level}", fontsize=13, fontweight="bold")
        ax.set_xlabel("Recall@10", fontsize=11)
        ax.set_ylabel("Queries / second", fontsize=11)
        ax.grid(True, alpha=0.3, linestyle="--")

        for name, idx_data in data["indexes"].items():
            s = style_for(name)
            recalls, qps_vals = [], []
            for cr in idx_data.get("concurrent_results", []):
                c_data = cr.get("concurrency", {}).get(str(c_level))
                if c_data:
                    recalls.append(c_data["recall"])
                    qps_vals.append(c_data["qps"])
            if recalls:
                ax.plot(recalls, qps_vals,
                        color=s["color"], marker=s["marker"], markersize=7,
                        linewidth=1.5, label=s["label"], zorder=3)

        ax.legend(loc="lower right" if ci == 0 else "best", fontsize=9)
        ax.set_yscale("log")
        ax.yaxis.set_major_formatter(ScalarFormatter())
        ax.ticklabel_format(axis='y', style='plain')

    fig.suptitle("Concurrent QPS vs Recall", fontsize=14,
                 fontweight="bold", y=1.02)
    fig.tight_layout()
    path = os.path.join(outdir, "09_concurrent_qps.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  → {path}")


def plot_concurrent_scaling(data: dict, outdir: str):
    """Plot 10 — Concurrency scaling: QPS vs concurrency level per algorithm.

    Picks 3 representative search param values per index (low/mid/high recall)
    and shows how QPS scales with concurrency.
    """
    has_conc = any("concurrent_results" in d for d in data["indexes"].values())
    if not has_conc:
        return

    n_idx = len(data["indexes"])
    fig, axes = plt.subplots(1, n_idx, figsize=(6 * n_idx, 5), squeeze=False)

    for col, (name, idx_data) in enumerate(data["indexes"].items()):
        ax = axes[0, col]
        s = style_for(name)
        ax.set_title(s["label"], fontsize=12, fontweight="bold")
        ax.set_xlabel("Concurrency Level", fontsize=11)
        ax.set_ylabel("Queries / second", fontsize=11)
        ax.grid(True, alpha=0.3, linestyle="--")

        conc_results = idx_data.get("concurrent_results", [])
        if not conc_results:
            continue

        # Pick 3 representative points: first, middle, last
        n_params = len(conc_results)
        pick_indices = [0, n_params // 2, n_params - 1]
        pick_indices = sorted(set(pick_indices))

        linestyles = ["-", "--", "-."]
        markers = ["o", "s", "^"]

        for pi, idx in enumerate(pick_indices):
            cr = conc_results[idx]
            sv = cr["search_param_value"]
            c_levels = []
            qps_vals = []
            for c_str, m in sorted(cr["concurrency"].items(),
                                   key=lambda x: int(x[0])):
                c_levels.append(int(c_str))
                qps_vals.append(m["qps"])
            recall = cr["concurrency"].get(
                str(c_levels[0]), {}).get("recall", 0)
            ax.plot(c_levels, qps_vals,
                    linestyle=linestyles[pi % 3],
                    marker=markers[pi % 3], markersize=7,
                    linewidth=1.5,
                    label=f"param={sv} (R={recall:.3f})",
                    zorder=3)

        ax.legend(fontsize=9)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.yaxis.set_major_formatter(ScalarFormatter())
        ax.xaxis.set_major_formatter(ScalarFormatter())
        ax.ticklabel_format(axis='both', style='plain')

    fig.suptitle("Concurrency Scaling", fontsize=14,
                 fontweight="bold", y=1.02)
    fig.tight_layout()
    path = os.path.join(outdir, "10_concurrent_scaling.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  → {path}")


def plot_serial_vs_concurrent_recall_qps(data: dict, outdir: str):
    """Plot 11 — Serial vs Concurrent Recall-QPS Pareto overlay.

    For each algorithm, plots the serial Recall-QPS curve alongside the
    concurrent curve at the highest concurrency level tested.  This directly
    answers: "does concurrency change the algorithm ranking?"
    """
    has_conc = any(
        idx_data.get("concurrent_results")
        for idx_data in data["indexes"].values()
    )
    if not has_conc:
        return

    # Find highest concurrency level
    max_c = 0
    for idx_data in data["indexes"].values():
        for cr in idx_data.get("concurrent_results", []):
            for c_str in cr.get("concurrency", {}):
                max_c = max(max_c, int(c_str))
    if max_c == 0:
        return

    fig, ax = plt.subplots(figsize=(10, 7))
    ax.set_xlabel("Recall@K", fontsize=12)
    ax.set_ylabel("Queries / second", fontsize=12)
    ax.set_title(f"Serial vs Concurrent (C={max_c}) — Recall vs QPS",
                 fontsize=14, fontweight="bold")
    ax.grid(True, alpha=0.3, linestyle="--")

    for name, idx_data in data["indexes"].items():
        s = style_for(name)

        # Serial curve
        sr_recalls = [sr["median"]["recall"]
                      for sr in idx_data.get("search_results", [])]
        sr_qps = [sr["median"]["qps"]
                  for sr in idx_data.get("search_results", [])]
        if sr_recalls:
            ax.plot(sr_recalls, sr_qps,
                    color=s["color"], marker=s["marker"], markersize=6,
                    linewidth=2, label=f"{s['label']} serial", zorder=4)

        # Concurrent curve at max_c
        cr_recalls, cr_qps = [], []
        for cr in idx_data.get("concurrent_results", []):
            c_data = cr.get("concurrency", {}).get(str(max_c))
            if c_data:
                cr_recalls.append(c_data["recall"])
                cr_qps.append(c_data["qps"])
        if cr_recalls:
            ax.plot(cr_recalls, cr_qps,
                    color=s["color"], marker=s["marker"], markersize=6,
                    linewidth=2, linestyle="--", alpha=0.8,
                    label=f"{s['label']} C={max_c}", zorder=3)

    ax.legend(fontsize=9, loc="lower right")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(ScalarFormatter())
    ax.ticklabel_format(axis='y', style='plain')

    fig.tight_layout()
    path = os.path.join(outdir, "11_serial_vs_concurrent.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  → {path}")


def plot_concurrent_latency(data: dict, outdir: str):
    """Plot 12 — Concurrent P50 and P99 latency vs Recall at highest concurrency.

    Two subplots: P50 and P99, showing how latency compares across algorithms
    under concurrent load.
    """
    has_conc = any(
        idx_data.get("concurrent_results")
        for idx_data in data["indexes"].values()
    )
    if not has_conc:
        return

    max_c = 0
    for idx_data in data["indexes"].values():
        for cr in idx_data.get("concurrent_results", []):
            for c_str in cr.get("concurrency", {}):
                max_c = max(max_c, int(c_str))
    if max_c == 0:
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))

    for ax, pkey, plabel in [(ax1, "p50_ms", "P50"),
                              (ax2, "p99_ms", "P99")]:
        ax.set_xlabel("Recall@K", fontsize=11)
        ax.set_ylabel(f"{plabel} Latency (ms)", fontsize=11)
        ax.set_title(f"{plabel} Latency vs Recall (C={max_c})",
                     fontsize=12, fontweight="bold")
        ax.grid(True, alpha=0.3, linestyle="--")

        for name, idx_data in data["indexes"].items():
            s = style_for(name)
            recalls, lats = [], []
            for cr in idx_data.get("concurrent_results", []):
                c_data = cr.get("concurrency", {}).get(str(max_c))
                if c_data:
                    recalls.append(c_data["recall"])
                    lats.append(c_data[pkey])
            if recalls:
                ax.plot(recalls, lats,
                        color=s["color"], marker=s["marker"], markersize=6,
                        linewidth=1.5, label=s["label"], zorder=3)

        ax.legend(fontsize=9)
        ax.set_yscale("log")
        ax.yaxis.set_major_formatter(ScalarFormatter())
        ax.ticklabel_format(axis='y', style='plain')

    fig.suptitle(f"Concurrent Latency (C={max_c})", fontsize=14,
                 fontweight="bold", y=1.02)
    fig.tight_layout()
    path = os.path.join(outdir, "12_concurrent_latency.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  → {path}")


def plot_concurrency_hnsw_vs_diskann(data: dict, outdir: str):
    """Plot 13 — DiskANN advantage ratio vs concurrency level.

    For each concurrency level, computes DiskANN QPS / HNSW QPS at the
    closest recall-matched points, showing how the ranking changes with
    concurrency.
    """
    has_conc = any(
        idx_data.get("concurrent_results")
        for idx_data in data["indexes"].values()
    )
    if not has_conc:
        return

    # Find HNSW index and DiskANN indexes
    hnsw_name = None
    da_names = []
    for name in data["indexes"]:
        if "hnsw" in name.lower():
            hnsw_name = name
        elif "diskann" in name.lower():
            da_names.append(name)
    if not hnsw_name or not da_names:
        return

    # Get all concurrency levels
    all_c = set()
    for idx_data in data["indexes"].values():
        for cr in idx_data.get("concurrent_results", []):
            all_c.update(int(c) for c in cr.get("concurrency", {}))
    c_levels = sorted(all_c)
    if not c_levels:
        return

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.set_xlabel("Concurrency Level", fontsize=12)
    ax.set_ylabel("DiskANN QPS / HNSW QPS", fontsize=12)
    ax.set_title("DiskANN Advantage Ratio vs Concurrency",
                 fontsize=14, fontweight="bold")
    ax.grid(True, alpha=0.3, linestyle="--")
    ax.axhline(y=1.0, color="gray", linestyle="-", linewidth=1.5,
               alpha=0.5, label="Parity (ratio = 1.0)")

    # For each recall band, compute ratio at each concurrency
    # Use mid-recall search param (median index in concurrent_results)
    for da_name in da_names:
        s = style_for(da_name)
        hnsw_data = data["indexes"][hnsw_name]
        da_data = data["indexes"][da_name]

        hnsw_conc = hnsw_data.get("concurrent_results", [])
        da_conc = da_data.get("concurrent_results", [])
        if not hnsw_conc or not da_conc:
            continue

        # Pick mid search param for each
        hnsw_mid = hnsw_conc[len(hnsw_conc) // 2]
        da_mid = da_conc[len(da_conc) // 2]

        ratios = []
        cls = []
        for c in c_levels:
            hc = hnsw_mid.get("concurrency", {}).get(str(c))
            dc = da_mid.get("concurrency", {}).get(str(c))
            if hc and dc and hc["qps"] > 0:
                ratios.append(dc["qps"] / hc["qps"])
                cls.append(c)

        if cls:
            hnsw_r = hnsw_mid.get("concurrency", {}).get(
                str(cls[0]), {}).get("recall", 0)
            da_r = da_mid.get("concurrency", {}).get(
                str(cls[0]), {}).get("recall", 0)
            ax.plot(cls, ratios,
                    color=s["color"], marker=s["marker"], markersize=8,
                    linewidth=2,
                    label=f"{s['label']} / HNSW (R≈{da_r:.3f} vs {hnsw_r:.3f})",
                    zorder=3)

    ax.legend(fontsize=9)
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(ScalarFormatter())
    ax.ticklabel_format(axis='x', style='plain')

    fig.tight_layout()
    path = os.path.join(outdir, "13_da_advantage_vs_concurrency.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  → {path}")


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description="Plot benchmark results")
    ap.add_argument("results_json", help="Path to benchmark_results.json")
    ap.add_argument("--output-dir", default="plots",
                    help="Directory for PNG outputs")
    args = ap.parse_args()

    with open(args.results_json) as f:
        data = json.load(f)

    os.makedirs(args.output_dir, exist_ok=True)

    cfg = data.get("config", {})
    n_idx = len(data.get("indexes", {}))
    print(f"Loaded results: {n_idx} index configs, "
          f"k={cfg.get('k')}, {cfg.get('num_vectors',0):,} vectors")
    print(f"Generating plots → {args.output_dir}/\n")

    plot_config_summary(data, args.output_dir)
    plot_recall_vs_qps(data, args.output_dir)
    plot_recall_vs_build(data, args.output_dir)
    plot_recall_vs_index_size_qps(data, args.output_dir)
    plot_recall_vs_p50(data, args.output_dir)
    plot_recall_vs_p95(data, args.output_dir)
    plot_recall_vs_p99(data, args.output_dir)
    plot_recall_vs_p999(data, args.output_dir)
    plot_combined_latency(data, args.output_dir)
    plot_concurrent_qps(data, args.output_dir)
    plot_concurrent_scaling(data, args.output_dir)
    plot_serial_vs_concurrent_recall_qps(data, args.output_dir)
    plot_concurrent_latency(data, args.output_dir)
    plot_concurrency_hnsw_vs_diskann(data, args.output_dir)

    n_plots = 9
    has_conc = any("concurrent_results" in d for d in data.get("indexes", {}).values())
    if has_conc:
        n_plots = 14
    print(f"\nAll {n_plots} plots saved to {args.output_dir}/")


if __name__ == "__main__":
    main()
