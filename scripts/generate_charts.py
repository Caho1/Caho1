#!/usr/bin/env python3
"""Generate self-hosted contribution SVGs from a GitHub contribution calendar JSON."""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

# Claude-like warm terracotta
LEVEL_FILL = {
    "NONE": "#F0E8E0",
    "FIRST_QUARTILE": "#E8C4B0",
    "SECOND_QUARTILE": "#D4896A",
    "THIRD_QUARTILE": "#C2663A",
    "FOURTH_QUARTILE": "#8F3D1F",
}
LEVEL_IDX = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}
BG = "#FFFBF7"
BORDER = "#E8DFD6"
TEXT = "#3F3A36"
MUTED = "#8A827A"
ACCENT = "#C2663A"


def load_days(path: Path) -> list[dict]:
    raw = json.loads(path.read_text())
    cal = raw["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = []
    for week_i, week in enumerate(cal["weeks"]):
        for day in week["contributionDays"]:
            days.append({**day, "week": week_i})
    return days, cal["totalContributions"]


def darken(hex_color: str, factor: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    r, g, b = [max(0, min(255, int(c * factor))) for c in (r, g, b)]
    return f"#{r:02x}{g:02x}{b:02x}"


def iso_calendar(days: list[dict], total: int, out: Path) -> None:
    # Isometric tiles. Weeks are rotated to run nearly horizontally.
    tw, th = 16.0, 9.0
    extrude = [1.2, 3.5, 6.5, 10.0, 15.0]
    # Rotate the iso axes so the year runs left-to-right.
    ang = -math.atan2(th, tw)  # flatten the week axis
    cos_a, sin_a = math.cos(ang), math.sin(ang)

    def base_xy(week: int, weekday: int) -> tuple[float, float]:
        x = week * (tw * 0.52) - weekday * (tw * 0.52)
        y = week * (th * 0.52) + weekday * (th * 0.52)
        return x * cos_a - y * sin_a, x * sin_a + y * cos_a

    xs, ys = [], []
    for d in days:
        x, y = base_xy(d["week"], d["weekday"])
        xs.append(x)
        ys.append(y)
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    pad_l, pad_t, pad_r, pad_b = 40, 64, 32, 72
    width = int((max_x - min_x) + tw + pad_l + pad_r)
    height = int((max_y - min_y) + th + max(extrude) + pad_t + pad_b)

    def tx(week, weekday, ez=0.0):
        x, y = base_xy(week, weekday)
        return pad_l + (x - min_x) + tw * 0.5, pad_t + (y - min_y) + ez

    parts: list[str] = []
    # Draw back-to-front: week ascending, weekday descending so nearer tiles overlap correctly
    ordered = sorted(days, key=lambda d: (d["week"] + d["weekday"], d["week"]))
    for i, d in enumerate(ordered):
        lvl = LEVEL_IDX.get(d["contributionLevel"], 0)
        top = LEVEL_FILL.get(d["contributionLevel"], LEVEL_FILL["NONE"])
        left = darken(top, 0.78)
        right = darken(top, 0.62)
        h = extrude[lvl]
        cx, cy = tx(d["week"], d["weekday"], 0)
        # top face sits on top of the extruded prism
        y0 = cy - h
        hw, hh = tw / 2, th / 2
        top_pts = f"{cx:.1f},{y0:.1f} {cx+hw:.1f},{y0+hh:.1f} {cx:.1f},{y0+2*hh:.1f} {cx-hw:.1f},{y0+hh:.1f}"
        left_pts = (
            f"{cx-hw:.1f},{y0+hh:.1f} {cx:.1f},{y0+2*hh:.1f} "
            f"{cx:.1f},{y0+2*hh+h:.1f} {cx-hw:.1f},{y0+hh+h:.1f}"
        )
        right_pts = (
            f"{cx+hw:.1f},{y0+hh:.1f} {cx:.1f},{y0+2*hh:.1f} "
            f"{cx:.1f},{y0+2*hh+h:.1f} {cx+hw:.1f},{y0+hh+h:.1f}"
        )
        delay = 0.012 * (d["week"] + d["weekday"])
        parts.append(
            f'<g class="cell" style="animation-delay:{delay:.2f}s">'
            f'<polygon points="{left_pts}" fill="{left}"/>'
            f'<polygon points="{right_pts}" fill="{right}"/>'
            f'<polygon points="{top_pts}" fill="{top}"/>'
            f"</g>"
        )

    # Month labels, skipped when they would collide.
    seen_months: set[str] = set()
    last_label_x = -999
    for d in days:
        month = d["date"][:7]
        if month in seen_months:
            continue
        if d["date"].endswith("-01") or d["date"] == days[0]["date"]:
            cx, cy = tx(d["week"], 0, 0)
            if cx - last_label_x < 32:
                continue
            seen_months.add(month)
            last_label_x = cx
            label = datetime.strptime(month, "%Y-%m").strftime("%b")
            parts.append(
                f'<text x="{cx:.1f}" y="{cy - 16:.1f}" class="month" text-anchor="middle">{label}</text>'
            )

    # Footer typography
    footer_y = height - 42
    parts.append(
        f'<text x="{pad_l}" y="{footer_y}" class="stat">'
        f'<tspan class="num">{total:,}</tspan> contributions in the last year'
        f'<tspan class="sep">   ·   </tspan>'
        f'<tspan class="num">8</tspan> day longest streak'
        f'<tspan class="sep">   ·   </tspan>'
        f'<tspan class="num">1</tspan> day current streak (through 27 Nov)'
        f"</text>"
    )

    svg = f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{total} contributions in the last year">
  <title>Caho1 — {total} contributions (23 Nov 2025 – 28 Nov 2026)</title>
  <style>
    .cell {{ opacity: 0; animation: rise .6s ease forwards; }}
    @keyframes rise {{ to {{ opacity: 1; }} }}
    .month {{ font: 500 11px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: {MUTED}; }}
    .stat {{ font: 13px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: {TEXT}; }}
    .stat .num {{ font-weight: 600; fill: {ACCENT}; }}
    .stat .sep {{ fill: {MUTED}; }}
  </style>
  <rect width="100%" height="100%" rx="10" fill="{BG}" stroke="{BORDER}"/>
  {"".join(parts)}
</svg>
'''
    out.write_text(svg, encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes, {width}x{height})")


def activity_graph(days: list[dict], total: int, out: Path) -> None:
    weeks: dict[str, int] = {}
    order: list[str] = []
    for d in days:
        # week starts: use the week's first date already on the day
        # group by week index
        key = f"{d['week']:03d}"
        if key not in weeks:
            weeks[key] = 0
            order.append((key, d["date"]))
        weeks[key] += d["contributionCount"]
    series = [(start, weeks[key]) for key, start in order]
    n = len(series)
    w, h = 820, 280
    pl, pr, pt, pb = 36, 24, 52, 48
    iw, ih = w - pl - pr, h - pt - pb
    ymax = max(s for _, s in series) or 1
    # nice y max
    for nice in (20, 25, 40, 50, 60, 80, 100, 120, 150):
        if nice >= ymax:
            ymax = nice
            break

    def xy(i: int, val: int) -> tuple[float, float]:
        x = pl + (i / max(n - 1, 1)) * iw
        y = pt + ih - (val / ymax) * ih
        return x, y

    pts = [xy(i, v) for i, (_, v) in enumerate(series)]

    def smooth_path(points: list[tuple[float, float]]) -> str:
        if not points:
            return ""
        d = [f"M {points[0][0]:.1f},{points[0][1]:.1f}"]
        for i in range(1, len(points)):
            x0, y0 = points[i - 1]
            x1, y1 = points[i]
            mid = (x0 + x1) / 2
            d.append(f"C {mid:.1f},{y0:.1f} {mid:.1f},{y1:.1f} {x1:.1f},{y1:.1f}")
        return " ".join(d)

    line = smooth_path(pts)
    area = line + f" L {pts[-1][0]:.1f},{pt+ih:.1f} L {pts[0][0]:.1f},{pt+ih:.1f} Z"
    path_len = 1800  # generous dash length for draw animation

    # y grid
    grid = []
    for frac, label in ((0, str(ymax)), (0.5, str(ymax // 2)), (1, "0")):
        y = pt + ih * frac
        grid.append(f'<line x1="{pl}" x2="{pl+iw}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>')
        grid.append(f'<text x="{pl-8}" y="{y+4:.1f}" class="tick" text-anchor="end">{label}</text>')

    # month labels on first week of each month
    month_labels = []
    seen = set()
    for i, (start, _) in enumerate(series):
        m = start[:7]
        if m in seen:
            continue
        # label if this week starts a new month or is the first week
        day = int(start[8:10])
        if i == 0 or day <= 7:
            seen.add(m)
            x, _ = xy(i, 0)
            month_labels.append(
                f'<text x="{x:.1f}" y="{h-18}" class="month">{datetime.strptime(m, "%Y-%m").strftime("%b")}</text>'
            )

    # peak marker
    peak_i, (peak_start, peak_val) = max(enumerate(series), key=lambda iv: iv[1][1])
    px, py = xy(peak_i, peak_val)
    peak_label = datetime.strptime(peak_start, "%Y-%m-%d").strftime("%-d %b")

    svg = f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Weekly contributions, {total} in the last year">
  <title>Caho1 — weekly contributions ({total} in the last year)</title>
  <style>
    .grid {{ stroke: {BORDER}; stroke-width: 1; }}
    .tick, .month, .caption, .peak {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .tick {{ font-size: 10px; fill: {MUTED}; }}
    .month {{ font-size: 11px; fill: {MUTED}; font-weight: 500; }}
    .caption {{ font-size: 13px; fill: {TEXT}; }}
    .caption .num {{ font-weight: 600; fill: {ACCENT}; }}
    .line {{ fill: none; stroke: {ACCENT}; stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round;
      stroke-dasharray: {path_len}; stroke-dashoffset: {path_len}; animation: draw 1.6s ease forwards; }}
    .area {{ fill: {ACCENT}; fill-opacity: 0.14; opacity: 0; animation: fade .8s ease 1.1s forwards; }}
    .dot {{ fill: {ACCENT}; opacity: 0; animation: fade .4s ease 1.5s forwards; }}
    .peak {{ font-size: 11px; fill: {ACCENT}; font-weight: 600; opacity: 0; animation: fade .4s ease 1.6s forwards; }}
    @keyframes draw {{ to {{ stroke-dashoffset: 0; }} }}
    @keyframes fade {{ to {{ opacity: 1; }} }}
  </style>
  <rect width="100%" height="100%" rx="10" fill="{BG}" stroke="{BORDER}"/>
  <text x="{pl}" y="28" class="caption"><tspan class="num">{total:,}</tspan> contributions in the last year, by week</text>
  {''.join(grid)}
  <path class="area" d="{area}"/>
  <path class="line" d="{line}"/>
  <circle class="dot" cx="{px:.1f}" cy="{py:.1f}" r="3.5"/>
  <text class="peak" x="{px+8:.1f}" y="{py-8:.1f}">{peak_val} in the week of {peak_label}</text>
  {''.join(month_labels)}
</svg>
'''
    out.write_text(svg, encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes, {w}x{h})")


def main() -> int:
    data = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "contributions.json")
    dest = Path(sys.argv[2] if len(sys.argv) > 2 else Path(__file__).parent)
    days, total = load_days(data)
    kind = sys.argv[3] if len(sys.argv) > 3 else "all"
    if kind in ("all", "isocalendar"):
        iso_calendar(days, total, dest / "isocalendar.svg")
    if kind in ("all", "activity"):
        activity_graph(days, total, dest / "activity-graph.svg")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
