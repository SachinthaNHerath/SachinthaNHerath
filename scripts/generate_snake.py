"""Generate a dynamic multi-portal, multi-orb Contribution Snake Arcade SVG for GitHub profiles."""

import datetime
import json
import os
import random
import subprocess
import urllib.request
import xml.etree.ElementTree as ET

COLS = 53
ROWS = 7
CELL = 15
GAP = 5
PITCH = CELL + GAP
GRID_X0 = 72
GRID_Y0 = 56
WIDTH = 1200
HEIGHT = 236
NUM_SEGMENTS = 9
DURATION_MS = 22000


def fetch_contributions(username: str) -> list[list[int]]:
    """Fetch 53x7 contribution intensity levels (0-4) via GitHub GraphQL API."""
    query = (
        "query($login: String!) { user(login: $login) { contributionsCollection { "
        "contributionCalendar { weeks { contributionDays { contributionCount contributionLevel } } } } } }"
    )
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    data = None

    if token:
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "contribution-snake-arcade",
            },
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    else:
        gh_cmd = os.environ.get(
            "GH_CMD",
            r"C:\Users\fileb\.gemini\config\plugins\github\skills\github\scripts\gh.cmd",
        )
        if os.path.exists(gh_cmd):
            try:
                proc = subprocess.run(
                    [gh_cmd, "api", "graphql", "-f", f"query={query}", "-f", f"login={username}"],
                    capture_output=True,
                    check=True,
                )
                data = json.loads(proc.stdout.decode("utf-8"))
            except Exception:
                data = None

    grid = [[0 for _ in range(ROWS)] for _ in range(COLS)]
    if not data:
        grid[COLS - 1][3] = 4
        return grid

    level_map = {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }
    weeks = (
        data.get("data", {})
        .get("user", {})
        .get("contributionsCollection", {})
        .get("contributionCalendar", {})
        .get("weeks", [])
    )
    weeks = weeks[-COLS:]
    offset = COLS - len(weeks)
    for w_idx, week in enumerate(weeks):
        col = offset + w_idx
        for row, day in enumerate(week.get("contributionDays", [])[:ROWS]):
            grid[col][row] = level_map.get(day.get("contributionLevel", "NONE"), 0)
    return grid


def cell_xy(col: int, row: int) -> tuple[int, int]:
    """Convert grid (col, row) to SVG pixel top-left coordinates."""
    return GRID_X0 + col * PITCH, GRID_Y0 + row * PITCH


def manhattan_walk(
    start: tuple[int, int], end: tuple[int, int], rng: random.Random
) -> list[tuple[int, int]]:
    """Build an axis-aligned path from start to end with randomized L/Z bends."""
    c, r = start
    tc, tr = end
    path = [(c, r)]

    # Decide whether to insert a mid-waypoint bend for visual variety
    dc = tc - c
    dr = tr - r
    if abs(dc) >= 6 and rng.random() < 0.65:
        mid_c = c + (dc // 2) + rng.randint(-1, 1)
        mid_c = max(0, min(COLS - 1, mid_c))
        waypoints = [(mid_c, r), (mid_c, tr), (tc, tr)]
    elif rng.random() < 0.5:
        waypoints = [(tc, r), (tc, tr)]
    else:
        waypoints = [(c, tr), (tc, tr)]

    for wc, wr in waypoints:
        while c != wc:
            c += 1 if wc > c else -1
            path.append((c, r))
        while r != wr:
            r += 1 if wr > r else -1
            path.append((c, r))
    return path


def build_episodes(
    contrib_grid: list[list[int]], rng: random.Random
) -> list[dict]:
    """Create 4 varied portal-to-portal hunting episodes across different grid regions."""
    active_cells = [
        (c, r) for c in range(COLS) for r in range(ROWS) if contrib_grid[c][r] > 0
    ]

    # Define 4 distinct spatial quadrants so both portals & orbs spawn in varied spots
    quadrants = [
        # (entry_col_range, entry_row_choices, orb_col_ranges, exit_col_range)
        ((1, 5), [0, 1, 2], [(8, 14), (16, 22), (23, 28)], (27, 31)),
        ((47, 51), [4, 5, 6], [(40, 45), (32, 38), (24, 29)], (20, 24)),
        ((20, 26), [0, 1], [(13, 18), (6, 11), (1, 5)], (2, 6)),
        ((4, 9), [5, 6], [(15, 22), (30, 38), (46, 52)], (49, 52)),
    ]
    rng.shuffle(quadrants)

    orb_colors = ["#48f5dd", "#ff7699", "#ffd480", "#bd98ff", "#77caff"]
    episodes = []

    for ep_idx, (ec_rng, er_choices, orb_cols, xc_rng) in enumerate(quadrants):
        entry = (rng.randint(*ec_rng), rng.choice(er_choices))
        orbs = []
        used = {entry}
        for o_idx, (c_lo, c_hi) in enumerate(orb_cols):
            # Include a real active contribution cell if it sits inside this band
            local_real = [
                cell for cell in active_cells if c_lo <= cell[0] <= c_hi and cell not in used
            ]
            if local_real and (o_idx == 2 or rng.random() < 0.7):
                pos = rng.choice(local_real)
            else:
                while True:
                    pos = (rng.randint(c_lo, c_hi), rng.randint(0, ROWS - 1))
                    if pos not in used:
                        break
            used.add(pos)
            orbs.append(
                {
                    "pos": pos,
                    "color": orb_colors[(ep_idx * 3 + o_idx) % len(orb_colors)],
                }
            )

        exit_pt = (rng.randint(*xc_rng), rng.randint(0, ROWS - 1))
        while exit_pt in used:
            exit_pt = (rng.randint(*xc_rng), rng.randint(0, ROWS - 1))

        # Assemble contiguous grid cell path for this episode
        points = [entry] + [o["pos"] for o in orbs] + [exit_pt]
        full_path: list[tuple[int, int]] = [points[0]]
        for idx in range(len(points) - 1):
            seg = manhattan_walk(points[idx], points[idx + 1], rng)
            full_path.extend(seg[1:])
            if idx < len(orbs):
                orbs[idx]["eat_step"] = len(full_path) - 1

        episodes.append(
            {
                "entry": entry,
                "exit": exit_pt,
                "orbs": orbs,
                "path": full_path,
            }
        )
    return episodes


def pct(tick: float, total: int) -> str:
    """Format keyframe percentage cleanly."""
    return f"{(tick / total) * 100:.2f}%"


def generate_svg(contrib_grid: list[list[int]], episodes: list[dict], dark: bool) -> str:
    """Render complete animated SVG string for dark or light mode."""
    if dark:
        bg_stops = ("#080e23", "#12183a", "#25144a")
        border_col = "#2b3d70"
        title_col = "#7ff7e4"
        sub_col = "#b5c4dd"
        cell_colors = ["#141c36", "#0e4429", "#006d32", "#26a641", "#39d353"]
        cell_stroke = "#1d294d"
        portal_in_col = "#48f5dd"
        portal_out_col = "#bd98ff"
        legend_col = "#9fb4db"
    else:
        bg_stops = ("#f8fafc", "#f1f5f9", "#e2e8f0")
        border_col = "#cbd5e1"
        title_col = "#0f172a"
        sub_col = "#475569"
        cell_colors = ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"]
        cell_stroke = "#e2e8f0"
        portal_in_col = "#0284c7"
        portal_out_col = "#7c3aed"
        legend_col = "#475569"

    # Compute global tick schedule across all 4 episodes (clean start offset + warp pauses)
    gap_ticks = 6
    total_ticks = 2
    for ep in episodes:
        ep["start_tick"] = total_ticks
        ep_len = len(ep["path"]) + NUM_SEGMENTS
        ep["end_tick"] = total_ticks + ep_len
        total_ticks = ep["end_tick"] + gap_ticks

    # Build CSS keyframes for each snake segment (0 = head, 1..N-1 = tail)
    seg_styles = []
    seg_palette = [
        "#48f5dd",
        "#5ae6e8",
        "#6ad6f4",
        "#77caff",
        "#8ab9ff",
        "#9da8ff",
        "#b09cff",
        "#c58ff2",
        "#df80cb",
    ]
    if not dark:
        seg_palette = [
            "#0284c7",
            "#0ea5e9",
            "#2563eb",
            "#4f46e5",
            "#6d28d9",
            "#7c3aed",
            "#9333ea",
            "#a855f7",
            "#c026d3",
        ]

    for s_idx in range(NUM_SEGMENTS):
        frames: list[str] = []
        for ep in episodes:
            t0 = ep["start_tick"]
            path = ep["path"]
            plen = len(path)

            # Segment appears at t = t0 + s_idx and finishes at t = t0 + plen - 1 + s_idx
            appear_t = t0 + s_idx
            vanish_t = t0 + plen - 1 + s_idx

            ex, ey = cell_xy(*ep["entry"])
            xx, xy = cell_xy(*ep["exit"])

            # Snap invisibly to entry portal just before appearing
            if appear_t > 0:
                frames.append(
                    f"{pct(appear_t - 0.15, total_ticks)} {{ transform: translate({ex}px,{ey}px); opacity: 0; }}"
                )
            frames.append(
                f"{pct(appear_t, total_ticks)} {{ transform: translate({ex}px,{ey}px); opacity: 1; }}"
            )

            # Emit keyframe at every direction change (corner) so linear glide follows grid exactly
            for step_i in range(1, plen - 1):
                c_prev, r_prev = path[step_i - 1]
                c_cur, r_cur = path[step_i]
                c_next, r_next = path[step_i + 1]
                if (c_cur - c_prev, r_cur - r_prev) != (c_next - c_cur, r_next - r_cur):
                    kx, ky = cell_xy(c_cur, r_cur)
                    frames.append(
                        f"{pct(t0 + s_idx + step_i, total_ticks)} {{ transform: translate({kx}px,{ky}px); opacity: 1; }}"
                    )

            frames.append(
                f"{pct(vanish_t, total_ticks)} {{ transform: translate({xx}px,{xy}px); opacity: 1; }}"
            )
            frames.append(
                f"{pct(vanish_t + 0.15, total_ticks)} {{ transform: translate({xx}px,{xy}px); opacity: 0; }}"
            )

        seg_styles.append(
            f"@keyframes seg{s_idx} {{\n  0%,100% {{ opacity: 0; }}\n  "
            + "\n  ".join(frames)
            + f"\n}}\n#seg{s_idx} {{ animation: seg{s_idx} {DURATION_MS}ms linear infinite; }}"
        )

    # Build CSS keyframes for orbs (spawn before eat, glow, pop when head reaches orb) & portals
    orb_styles = []
    orb_elements = []
    portal_styles = []
    portal_elements = []

    orb_counter = 0
    for ep_idx, ep in enumerate(episodes):
        t0 = ep["start_tick"]
        t_end = ep["end_tick"]

        # Entry & Exit Portals for this episode
        in_x, in_y = cell_xy(*ep["entry"])
        out_x, out_y = cell_xy(*ep["exit"])

        p_in_on = max(0.0, t0 - 3.5)
        p_in_off = min(total_ticks - 0.5, t0 + NUM_SEGMENTS + 3.5)
        p_out_on = max(0.0, t0 + len(ep["path"]) - 8.0)
        p_out_off = min(total_ticks - 0.5, t_end + 2.5)

        portal_styles.append(
            f"@keyframes pin{ep_idx} {{ 0%,{pct(p_in_on, total_ticks)},{pct(p_in_off, total_ticks)},100% {{ opacity: 0; transform: scale(0.3); }} "
            f"{pct(t0, total_ticks)},{pct(t0 + NUM_SEGMENTS, total_ticks)} {{ opacity: 1; transform: scale(1.15); }} }}\n"
            f"#pin{ep_idx} {{ transform-origin: {in_x + CELL / 2}px {in_y + CELL / 2}px; animation: pin{ep_idx} {DURATION_MS}ms ease-in-out infinite; }}"
        )
        portal_styles.append(
            f"@keyframes pout{ep_idx} {{ 0%,{pct(p_out_on, total_ticks)},{pct(p_out_off, total_ticks)},100% {{ opacity: 0; transform: scale(0.3); }} "
            f"{pct(t0 + len(ep['path']) - 1, total_ticks)},{pct(t_end, total_ticks)} {{ opacity: 1; transform: scale(1.15); }} }}\n"
            f"#pout{ep_idx} {{ transform-origin: {out_x + CELL / 2}px {out_y + CELL / 2}px; animation: pout{ep_idx} {DURATION_MS}ms ease-in-out infinite; }}"
        )
        portal_elements.append(
            f'<g id="pin{ep_idx}"><circle cx="{in_x + CELL / 2}" cy="{in_y + CELL / 2}" r="12" fill="none" stroke="{portal_in_col}" stroke-width="2.4" stroke-dasharray="4 3"/>'
            f'<circle cx="{in_x + CELL / 2}" cy="{in_y + CELL / 2}" r="6" fill="{portal_in_col}" opacity="0.45"/></g>'
        )
        portal_elements.append(
            f'<g id="pout{ep_idx}"><circle cx="{out_x + CELL / 2}" cy="{out_y + CELL / 2}" r="12" fill="none" stroke="{portal_out_col}" stroke-width="2.4" stroke-dasharray="4 3"/>'
            f'<circle cx="{out_x + CELL / 2}" cy="{out_y + CELL / 2}" r="6" fill="{portal_out_col}" opacity="0.45"/></g>'
        )

        # Orbs: first 2 spawn at episode start, 3rd spawns when 1st is eaten
        for o_idx, orb in enumerate(ep["orbs"]):
            ox, oy = cell_xy(*orb["pos"])
            cx = ox + CELL / 2
            cy = oy + CELL / 2
            eat_t = t0 + orb["eat_step"]
            if o_idx < 2:
                spawn_t = max(0.5, t0 - 1.5 + o_idx * 1.2)
            else:
                spawn_t = max(0.8, t0 + ep["orbs"][0]["eat_step"] - 1.0)
            appear_done = min(eat_t - 0.5, spawn_t + 1.5)
            pop_end = min(total_ticks - 0.4, eat_t + 3.0)
            col = orb["color"]

            orb_styles.append(
                f"@keyframes orb{orb_counter} {{\n"
                f"  0%,{pct(spawn_t, total_ticks)} {{ opacity: 0; transform: scale(0.2); }}\n"
                f"  {pct(appear_done, total_ticks)},{pct(eat_t - 0.2, total_ticks)} {{ opacity: 1; transform: scale(1.08); }}\n"
                f"  {pct(eat_t + 0.15, total_ticks)},100% {{ opacity: 0; transform: scale(0.2); }}\n"
                f"}}\n"
                f"@keyframes pop{orb_counter} {{\n"
                f"  0%,{pct(eat_t - 0.2, total_ticks)} {{ opacity: 0; transform: scale(0.4); }}\n"
                f"  {pct(eat_t + 0.35, total_ticks)} {{ opacity: 0.95; transform: scale(1.35); }}\n"
                f"  {pct(pop_end, total_ticks)},100% {{ opacity: 0; transform: scale(2.2); }}\n"
                f"}}\n"
                f"#orb{orb_counter} {{ transform-origin: {cx}px {cy}px; animation: orb{orb_counter} {DURATION_MS}ms ease-out infinite; }}\n"
                f"#pop{orb_counter} {{ transform-origin: {cx}px {cy}px; animation: pop{orb_counter} {DURATION_MS}ms ease-out infinite; }}"
            )
            orb_elements.append(
                f'<g id="orb{orb_counter}">'
                f'<circle cx="{cx}" cy="{cy}" r="9.5" fill="{col}" opacity="0.24"/>'
                f'<circle cx="{cx}" cy="{cy}" r="5.8" fill="{col}"/>'
                f'<circle cx="{cx - 1.5}" cy="{cy - 1.5}" r="1.8" fill="#ffffff" opacity="0.85"/>'
                f'</g>'
                f'<g id="pop{orb_counter}">'
                f'<circle cx="{cx}" cy="{cy}" r="10" fill="none" stroke="{col}" stroke-width="2.2"/>'
                f'</g>'
            )
            orb_counter += 1

    # Static Grid Cells (real GitHub contribution colors!)
    grid_rects = []
    for c in range(COLS):
        for r in range(ROWS):
            gx, gy = cell_xy(c, r)
            lvl = contrib_grid[c][r]
            fill = cell_colors[lvl]
            stroke = f' stroke="{cell_stroke}" stroke-width="0.8"' if lvl == 0 else ' stroke="#ffffff" stroke-opacity="0.25" stroke-width="1"'
            grid_rects.append(
                f'<rect x="{gx}" y="{gy}" width="{CELL}" height="{CELL}" rx="3.5" fill="{fill}"{stroke}/>'
            )

    # Snake Body + Head
    snake_elements = []
    for s_idx in range(NUM_SEGMENTS - 1, -1, -1):
        col = seg_palette[s_idx]
        pad = 0 if s_idx == 0 else min(3, s_idx // 3 + 1)
        size = CELL - pad * 2
        rx = 5 if s_idx == 0 else 4
        if s_idx == 0:
            # Snake head with eyes
            inner = (
                f'<rect x="0" y="0" width="{CELL}" height="{CELL}" rx="5" fill="{col}"/>'
                f'<circle cx="4.5" cy="5" r="2" fill="#080e23"/>'
                f'<circle cx="10.5" cy="5" r="2" fill="#080e23"/>'
                f'<circle cx="4.8" cy="4.7" r="0.7" fill="#ffffff"/>'
                f'<circle cx="10.8" cy="4.7" r="0.7" fill="#ffffff"/>'
            )
        else:
            inner = f'<rect x="{pad}" y="{pad}" width="{size}" height="{size}" rx="{rx}" fill="{col}" opacity="{1.0 - s_idx * 0.05:.2f}"/>'
        snake_elements.append(f'<g id="seg{s_idx}">{inner}</g>')

    real_count = sum(1 for c in range(COLS) for r in range(ROWS) if contrib_grid[c][r] > 0)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" font-family="Segoe UI,Arial,sans-serif">
  <defs>
    <linearGradient id="snkBg" x1="0" y1="0" x2="1" y2="0.5">
      <stop offset="0%" stop-color="{bg_stops[0]}"/>
      <stop offset="55%" stop-color="{bg_stops[1]}"/>
      <stop offset="100%" stop-color="{bg_stops[2]}"/>
    </linearGradient>
  </defs>
  <style>
    {''.join(seg_styles)}
    {''.join(orb_styles)}
    {''.join(portal_styles)}
    @media(prefers-reduced-motion:reduce) {{ * {{ animation: none !important; }} }}
  </style>

  <rect width="{WIDTH}" height="{HEIGHT}" rx="18" fill="url(#snkBg)" stroke="{border_col}" stroke-width="1.5"/>

  <circle cx="46" cy="29" r="5" fill="{portal_in_col}"/>
  <text x="60" y="34" font-size="14" font-weight="700" letter-spacing="2.2" fill="{title_col}">CONTRIBUTION ARCADE · PORTAL SNAKE</text>
  <text x="1148" y="34" text-anchor="end" font-size="13.5" font-weight="600" fill="{sub_col}">Multi-Spawn Energy Orbs · Dynamic Portal Warps · Active Days: {real_count}</text>

  <!-- 53x7 Contribution Grid -->
  {''.join(grid_rects)}

  <!-- Portals & Energy Orbs -->
  {''.join(portal_elements)}
  {''.join(orb_elements)}

  <!-- Animated Snake -->
  {''.join(snake_elements)}

  <!-- Legend -->
  <circle cx="78" cy="215" r="5" fill="{portal_in_col}"/>
  <text x="90" y="219" font-size="12" fill="{legend_col}">Entry Portal</text>
  <circle cx="195" cy="215" r="5" fill="{portal_out_col}"/>
  <text x="207" y="219" font-size="12" fill="{legend_col}">Warp Portal</text>
  <circle cx="310" cy="215" r="5" fill="#ff7699"/>
  <text x="322" y="219" font-size="12" fill="{legend_col}">Spawning Energy Orbs</text>

  <text x="1032" y="219" text-anchor="end" font-size="12" fill="{legend_col}">Less</text>
  <rect x="1042" y="208" width="12" height="12" rx="2.5" fill="{cell_colors[0]}" stroke="{cell_stroke}" stroke-width="0.8"/>
  <rect x="1058" y="208" width="12" height="12" rx="2.5" fill="{cell_colors[1]}"/>
  <rect x="1074" y="208" width="12" height="12" rx="2.5" fill="{cell_colors[2]}"/>
  <rect x="1090" y="208" width="12" height="12" rx="2.5" fill="{cell_colors[3]}"/>
  <rect x="1106" y="208" width="12" height="12" rx="2.5" fill="{cell_colors[4]}"/>
  <text x="1126" y="219" font-size="12" fill="{legend_col}">More</text>
</svg>'''


def main() -> None:
    user = os.environ.get("GITHUB_USER", "SachinthaNHerath")
    out_dir = os.environ.get("SNAKE_OUT_DIR", "dist")
    os.makedirs(out_dir, exist_ok=True)

    # New randomized portals & orb spots on every run (seeded cleanly by timestamp)
    rng = random.Random()
    grid = fetch_contributions(user)
    episodes = build_episodes(grid, rng)

    for dark, fname in [
        (True, "github-contribution-grid-snake-dark.svg"),
        (False, "github-contribution-grid-snake.svg"),
    ]:
        svg = generate_svg(grid, episodes, dark=dark)
        ET.fromstring(svg)  # Validate well-formed XML
        out_path = os.path.join(out_dir, fname)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(svg)
        print(f"Generated {out_path} ({len(svg)} bytes)")


if __name__ == "__main__":
    main()
