"""Presentation: render the GEX profile as a dashboard image
that visually matches the target SpotGamma-style layout.

Layout:
    +------------------------------------------------------+
    |  Spot | Net GEX | Call GEX | Put GEX                 |
    |  Total GEX | Call Wall | Put Wall | Zero Gamma       |
    +------------------------------------------------------+
    |  Strike Profile                                       |
    |  [green/red bars]                                     |
    |  [dashed spot line]                                   |
    |  [highlighted walls]                                  |
    +------------------------------------------------------+
"""
from __future__ import annotations

import logging
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle

from ..compute.gex_engine import GexProfile

logger = logging.getLogger(__name__)

# --- Color palette (matching target dashboard) ---
BG_COLOR = "#0a0a0a"
PANEL_COLOR = "#141414"
TEXT_PRIMARY = "#ffffff"
TEXT_SECONDARY = "#888888"
GREEN = "#22c55e"          # call gamma
RED = "#ef4444"            # put gamma
BLUE = "#3b82f6"           # spot line
WALL_HIGHLIGHT = "#ffffff" # outline of wall bars
GRID_COLOR = "#1f1f1f"


def render_dashboard(
    profile: GexProfile,
    output_path: Path | str,
    zoom: str = "near",  # "all" or "near"
    near_window_pct: float = 0.05,
) -> Path:
    """Render the GEX dashboard to a PNG file.

    Args:
        profile: the computed GEX profile
        output_path: where to save the PNG
        zoom: "all" shows all available strikes, "near" zooms to +/- near_window_pct of spot
        near_window_pct: strike window for "near" mode (e.g. 0.05 = +/-5%)

    Returns:
        Path to the saved file.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fig = plt.figure(figsize=(14, 10), facecolor=BG_COLOR)

    # Layout: KPI panel on top (height 1), chart below (height 4)
    gs = fig.add_gridspec(
        nrows=2,
        ncols=1,
        height_ratios=[1, 4],
        hspace=0.15,
        left=0.06, right=0.97,
        top=0.96, bottom=0.06,
    )

    ax_kpi = fig.add_subplot(gs[0])
    ax_chart = fig.add_subplot(gs[1])

    _render_kpi_panel(ax_kpi, profile)
    _render_strike_profile(ax_chart, profile, zoom, near_window_pct)

    fig.savefig(output_path, dpi=120, facecolor=BG_COLOR, bbox_inches="tight")
    plt.close(fig)

    logger.info("Saved dashboard to %s", output_path)
    return output_path


def _render_kpi_panel(ax, profile: GexProfile) -> None:
    """Render the top-of-dashboard KPI tiles."""
    ax.set_facecolor(BG_COLOR)
    ax.set_xlim(0, 8)
    ax.set_ylim(0, 2)
    ax.axis("off")

    spot = profile.spot_price

    # Row 1
    _tile(ax, 0, 1, "Spot Price", f"${spot:,.2f}", profile.ticker, TEXT_PRIMARY)
    _tile(
        ax, 2, 1, "Net GEX",
        _format_dollars(profile.net_gex),
        f"Ratio: {profile.call_put_ratio:.2f}" if profile.call_put_ratio else "Ratio: n/a",
        RED if profile.net_gex < 0 else GREEN,
    )
    _tile(
        ax, 4, 1, "Call GEX",
        _format_dollars(profile.call_gex),
        f"{profile.call_oi:,} OI",
        GREEN,
    )
    _tile(
        ax, 6, 1, "Put GEX",
        _format_dollars(profile.put_gex),
        f"{profile.put_oi:,} OI",
        RED,
    )

    # Row 2
    _tile(
        ax, 0, 0, "Total GEX",
        _format_dollars(profile.total_gex_abs),
        f"{profile.total_oi:,} OI",
        BLUE,
    )
    if profile.call_wall is not None:
        diff_pct = (profile.call_wall - spot) / spot * 100
        _tile(
            ax, 2, 0, "Call Wall",
            f"${profile.call_wall:,.0f}",
            f"{diff_pct:+.2f}%",
            GREEN,
        )
    else:
        _tile(ax, 2, 0, "Call Wall", "N/A", "", TEXT_SECONDARY)

    if profile.put_wall is not None:
        diff_pct = (profile.put_wall - spot) / spot * 100
        _tile(
            ax, 4, 0, "Put Wall",
            f"${profile.put_wall:,.0f}",
            f"{diff_pct:+.2f}%",
            RED,
        )
    else:
        _tile(ax, 4, 0, "Put Wall", "N/A", "", TEXT_SECONDARY)

    if profile.zero_gamma is not None:
        diff_pct = (profile.zero_gamma - spot) / spot * 100
        _tile(
            ax, 6, 0, "Zero Gamma",
            f"${profile.zero_gamma:,.0f}",
            f"{diff_pct:+.2f}%",
            TEXT_PRIMARY,
        )
    else:
        _tile(ax, 6, 0, "Zero Gamma", "N/A", "", TEXT_SECONDARY)


def _tile(ax, x, y, label, value, subvalue, value_color):
    """Render a single KPI tile."""
    ax.text(
        x + 1, y + 0.75, label,
        ha="center", va="center",
        color=TEXT_SECONDARY, fontsize=9, fontweight="normal",
    )
    ax.text(
        x + 1, y + 0.45, value,
        ha="center", va="center",
        color=value_color, fontsize=18, fontweight="bold",
    )
    ax.text(
        x + 1, y + 0.15, subvalue,
        ha="center", va="center",
        color=TEXT_SECONDARY, fontsize=8,
    )


def _render_strike_profile(ax, profile: GexProfile, zoom: str, near_window_pct: float) -> None:
    """Render the per-strike bar chart."""
    ax.set_facecolor(BG_COLOR)
    spot = profile.spot_price
    df = profile.strike_profile

    if df.empty:
        ax.text(
            0.5, 0.5, "No data",
            ha="center", va="center",
            transform=ax.transAxes,
            color=TEXT_SECONDARY, fontsize=14,
        )
        return

    # Zoom window
    if zoom == "near":
        lo = spot * (1.0 - near_window_pct)
        hi = spot * (1.0 + near_window_pct)
        df = df[df["strike"].between(lo, hi)]

    if df.empty:
        ax.text(
            0.5, 0.5, "No strikes in window",
            ha="center", va="center",
            transform=ax.transAxes,
            color=TEXT_SECONDARY, fontsize=14,
        )
        return

    strikes = df["strike"].values

    # Bar width: median gap between strikes, scaled down a touch
    if len(strikes) > 1:
        bar_width = float(np.median(np.diff(np.sort(strikes)))) * 0.8
    else:
        bar_width = 1.0

    # Plot call gamma (green, positive)
    ax.bar(
        strikes,
        df["call_gex"].values / 1e6,  # convert to millions
        width=bar_width,
        color=GREEN,
        alpha=0.85,
        edgecolor="none",
    )

    # Plot put gamma (red, negative — they're already negative-signed)
    ax.bar(
        strikes,
        df["put_gex"].values / 1e6,
        width=bar_width,
        color=RED,
        alpha=0.85,
        edgecolor="none",
    )

    # Highlight Call Wall and Put Wall bars
    if profile.call_wall is not None:
        cw_row = df[df["strike"] == profile.call_wall]
        if not cw_row.empty:
            ax.bar(
                [profile.call_wall],
                [cw_row["call_gex"].iloc[0] / 1e6],
                width=bar_width,
                color=GREEN,
                edgecolor=WALL_HIGHLIGHT,
                linewidth=1.5,
            )

    if profile.put_wall is not None:
        pw_row = df[df["strike"] == profile.put_wall]
        if not pw_row.empty:
            ax.bar(
                [profile.put_wall],
                [pw_row["put_gex"].iloc[0] / 1e6],
                width=bar_width,
                color=RED,
                edgecolor=WALL_HIGHLIGHT,
                linewidth=1.5,
            )

    # Spot price line
    ax.axvline(
        x=spot,
        color=BLUE,
        linestyle="--",
        linewidth=1.2,
        alpha=0.8,
        zorder=5,
    )
    # Spot label at top
    ymax = ax.get_ylim()[1]
    ax.text(
        spot, ymax * 0.95, "Spot",
        ha="center", va="top",
        color=BLUE, fontsize=10, fontweight="bold",
    )

    # Zero-gamma line
    if profile.zero_gamma is not None:
        ax.axvline(
            x=profile.zero_gamma,
            color=TEXT_SECONDARY,
            linestyle=":",
            linewidth=1.0,
            alpha=0.6,
        )

    # Zero baseline
    ax.axhline(y=0, color=TEXT_SECONDARY, linewidth=0.5, alpha=0.5)

    # Styling
    ax.set_xlabel("Strike", color=TEXT_PRIMARY, fontsize=11)
    ax.set_ylabel("Gamma Exposure ($M, per 1% move)", color=TEXT_PRIMARY, fontsize=11)
    ax.set_title(
        f"Strike Profile — {profile.ticker}",
        color=TEXT_PRIMARY, fontsize=14, fontweight="bold",
        loc="left", pad=12,
    )
    ax.tick_params(colors=TEXT_PRIMARY, labelsize=9)
    ax.grid(True, color=GRID_COLOR, linewidth=0.5, alpha=0.5)
    for spine in ax.spines.values():
        spine.set_color(GRID_COLOR)

    # Legend
    from matplotlib.patches import Patch
    legend_elements = [
        Patch(facecolor=GREEN, label="Call Gamma"),
        Patch(facecolor=RED, label="Put Gamma"),
    ]
    leg = ax.legend(
        handles=legend_elements,
        loc="lower center",
        ncol=2,
        frameon=False,
        labelcolor=TEXT_PRIMARY,
        fontsize=10,
        bbox_to_anchor=(0.5, -0.12),
    )


def _format_dollars(value: float) -> str:
    """Format a dollar value compactly: $14.7B, $-2.3M, etc."""
    abs_val = abs(value)
    sign = "-" if value < 0 else ""
    if abs_val >= 1e9:
        return f"{sign}${abs_val / 1e9:.1f}B"
    if abs_val >= 1e6:
        return f"{sign}${abs_val / 1e6:.1f}M"
    if abs_val >= 1e3:
        return f"{sign}${abs_val / 1e3:.1f}K"
    return f"{sign}${abs_val:.0f}"
