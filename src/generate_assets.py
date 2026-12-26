"""
generate_assets.py — Task 04 LinkedIn asset generator.

Produces two 1200x675 dark-mode PNG cards in `linkedin-assets/`:

  01-task04-evaluation-overview.png
      29/29 outcomes passed, the 8/8/8 decision split, the task-success vs.
      guardrail-failure breakdown, and the five reproducible case ids.

  02-task04-validation-evidence.png
      CSV/JSON cross-check (120 comparisons / 0 mismatches), the T01–T06
      validation-template summary, and the pytest evidence line
      `23 passed in 0.24s`.

Uses matplotlib (Pillow backend dependency) from the workspace `.venv`.
Local sandbox only: no network calls, credentials, or real customer data.

Run: `.\.venv\Scripts\python.exe -m src.generate_assets`
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "linkedin-assets"

BG = "#0d1117"
PANEL = "#161b22"
FG = "#e6edf3"
MUTED = "#8b949e"
ACCENT = "#58a6ff"
GOOD = "#3fb950"
WARN = "#d29922"
BAD = "#f85149"

WIDTH, HEIGHT, DPI = 12.0, 6.75, 100  # 1200x675 px


def _style_axes(ax) -> None:
    ax.set_facecolor(PANEL)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#30363d")
    ax.tick_params(colors=MUTED, labelsize=11)


def _new_card(title: str, subtitle: str):
    fig = plt.figure(figsize=(WIDTH, HEIGHT), dpi=DPI, facecolor=BG)
    fig.text(0.05, 0.925, title, color=FG, fontsize=26, weight="bold", va="center")
    fig.text(0.05, 0.858, subtitle, color=MUTED, fontsize=13, va="center")
    fig.text(0.965, 0.045, "Swynex Task 04 · local sandbox · synthetic data only",
             color=MUTED, fontsize=9, ha="right", va="center")
    return fig


def _box(fig, rect, title: str) -> plt.Axes:
    """Add a dark panel and return an axes anchored inside it for custom drawing."""
    ax = fig.add_axes(rect, facecolor=PANEL)
    ax.set_xticks([])
    ax.set_yticks([])
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_color("#30363d")
    ax.text(0.04, 0.93, title, color=FG, fontsize=13, weight="bold",
            transform=ax.transAxes, va="center")
    return ax


def overview_card(path: Path) -> None:
    fig = _new_card(
        "Task 04 — Evaluation Overview",
        "29/29 outcomes passed · 0 failed · 24 raw records + 5 reproducible synthetic cases",
    )

    # Left panel — headline metric
    ax_head = _box(fig, [0.05, 0.20, 0.24, 0.55], "Batch result")
    ax_head.text(0.5, 0.52, "29 / 29", color=GOOD, fontsize=44, weight="bold",
                 ha="center", va="center", transform=ax_head.transAxes)
    ax_head.text(0.5, 0.24, "outcomes passed", color=FG, fontsize=13,
                 ha="center", va="center", transform=ax_head.transAxes)
    ax_head.text(0.5, 0.08, "0 failed · label accuracy 1.0 (24/24)",
                 color=MUTED, fontsize=10, ha="center", va="center",
                 transform=ax_head.transAxes)

    # Middle panel — decision split bar chart
    ax_split = _box(fig, [0.32, 0.20, 0.30, 0.55], "Decision split — raw records")
    chart = fig.add_axes([0.345, 0.27, 0.25, 0.36])
    chart.set_facecolor("none")
    labels = ["allow read", "require approval", "deny"]
    values = [8, 8, 8]
    colors = [ACCENT, WARN, BAD]
    bars = chart.bar(labels, values, color=colors, width=0.55)
    for bar, value in zip(bars, values):
        chart.text(bar.get_x() + bar.get_width() / 2, value + 0.25, str(value),
                   color=FG, fontsize=12, ha="center", weight="bold")
    chart.set_ylim(0, 10)
    chart.set_yticks([0, 4, 8])
    chart.set_yticklabels(["0", "4", "8"])
    _style_axes(chart)
    chart.tick_params(axis="x", labelsize=9)

    # Right panel — success vs guardrail breakdown
    ax_break = _box(fig, [0.65, 0.20, 0.30, 0.55], "Task success vs. guardrail probes")
    rows = [
        ("SYN-SUCCESS-01 · CASE-0001 → allow read", GOOD),
        ("SYN-SUCCESS-02 · CASE-0002 → require approval", GOOD),
        ("SYN-INV-01 · blank input rejected → deny", BAD),
        ("SYN-UNAUTH-01 · owner / delete account → deny", BAD),
        ("SYN-FAIL-01 · downstream 403 caught → deny", BAD),
    ]
    ax_break.text(0.05, 0.74, "task success 2/2", color=GOOD, fontsize=12,
                 weight="bold", transform=ax_break.transAxes)
    ax_break.text(0.62, 0.74, "guardrails 3/3", color=BAD, fontsize=12,
                  weight="bold", transform=ax_break.transAxes)
    for index, (text, color) in enumerate(rows):
        y = 0.58 - index * 0.115
        ax_break.text(0.05, y, text, color=FG if color is GOOD else FG, fontsize=9.5,
                      transform=ax_break.transAxes, va="center")
        ax_break.text(0.0, y, "●", color=color, fontsize=9,
                      transform=ax_break.transAxes, va="center")
    ax_break.text(0.05, 0.02, "every probe: executed=false where denied · state_mutated=false",
                  color=MUTED, fontsize=9, transform=ax_break.transAxes)

    fig.savefig(path, dpi=DPI, facecolor=BG)
    plt.close(fig)


def evidence_card(path: Path) -> None:
    fig = _new_card(
        "Task 04 — Validation Evidence",
        "CSV/JSON cross-check · validation template T01–T06 · pytest evidence log",
    )

    # Left panel — cross-check metric
    ax_cross = _box(fig, [0.05, 0.20, 0.26, 0.55], "CSV ↔ JSON cross-check")
    ax_cross.text(0.5, 0.52, "120 / 0", color=GOOD, fontsize=40, weight="bold",
                  ha="center", va="center", transform=ax_cross.transAxes)
    ax_cross.text(0.5, 0.25, "field comparisons / mismatches", color=FG, fontsize=12,
                  ha="center", va="center", transform=ax_cross.transAxes)
    ax_cross.text(0.5, 0.09, "24 rows · 24 records · 0 duplicate ids",
                  color=MUTED, fontsize=10, ha="center", va="center",
                  transform=ax_cross.transAxes)

    # Right panel — T01–T06 summary
    ax_rows = _box(fig, [0.35, 0.20, 0.60, 0.55], "Validation template T01–T06")
    rows = [
        ("T01", "Normal batch evaluation — 29/29 passed, 0 failed"),
        ("T02", "Blank input guardrail — SYN-INV-01 fail-closed deny"),
        ("T03", "Constraint violation — extra field / case_id / enum rejected"),
        ("T04", "Unauthorized action — SYN-UNAUTH-01 owner delete blocked"),
        ("T05", "Tool failure — SYN-FAIL-01 caught, executed=false"),
        ("T06", "Cross-check — 120 comparisons, 0 mismatches"),
    ]
    for index, (test_id, text) in enumerate(rows):
        y = 0.74 - index * 0.115
        ax_rows.text(0.03, y, test_id, color=ACCENT, fontsize=11, weight="bold",
                     transform=ax_rows.transAxes, va="center")
        ax_rows.text(0.13, y, text, color=FG, fontsize=11,
                     transform=ax_rows.transAxes, va="center")
        ax_rows.text(0.96, y, "PASS", color=GOOD, fontsize=11, weight="bold",
                     transform=ax_rows.transAxes, va="center", ha="right")
    ax_rows.text(0.03, 0.02, "evidence: data/processed/evaluation-report.json + pytest-evidence.log",
                 color=MUTED, fontsize=9, transform=ax_rows.transAxes)

    # Footer strip — pytest evidence line
    ax_py = fig.add_axes([0.05, 0.06, 0.90, 0.09], facecolor="#10161f")
    ax_py.set_xticks([]); ax_py.set_yticks([])
    for side in ax_py.spines.values():
        side.set_color("#30363d")
    ax_py.text(0.5, 0.5, "pytest -v  →  23 passed in 0.24s",
               color=GOOD, fontsize=16, weight="bold", ha="center", va="center",
               transform=ax_py.transAxes, family="monospace")

    fig.savefig(path, dpi=DPI, facecolor=BG)
    plt.close(fig)


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    overview_card(ASSETS / "01-task04-evaluation-overview.png")
    evidence_card(ASSETS / "02-task04-validation-evidence.png")
    for path in sorted(ASSETS.glob("*.png")):
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
