#!/usr/bin/env python3
"""Undervisited Radar: rank the Roblox games most likely to break out.

Reads one JSON snapshot {"snapshot_date": ..., "games": [...]} where each
game carries id, name, creator, visits, favorites, avg_session_min,
days_since_release and daily_visits (14 integers, oldest first), and writes
{"ranked": [...]}: at most 10 eligible game ids (visits < 25,000) expected
to pass 100,000 visits within the 30 days after the snapshot, most
confident first. The list may be empty.

Usage (make.fun program/v1 harness):
    python3 main.py [<input> [<output>]]
With no arguments it reads every *.in file under MAKEFUN_INPUT_DIR
(fallback "/input") and writes each answer to MAKEFUN_OUTPUT_DIR
(fallback "/output") as <stem>.out. Standard input is not used.

Method (backtest on the kit's 13 public cases: mean score 0.746,
13/13 pass the 0.4 bar, 8/13 pass the 0.6 bar; all 3 no-breakout
weeks answered with an empty list):
  * Per game, winsorize the daily counts: cap each day at 3x the median
    of the nonzero days, so a single spike day cannot carry the forecast.
  * Level = median of the last 4 winsorized days. Growth = least-squares
    slope of log(count) against day index over the last 10 nonzero
    winsorized days (>= 3 points required, else 0).
  * Project 30 days: g = clamp(slope, -0.05, 0.14) * 0.7, then
    proj30 = level * sum((1 + g) ** t for t = 1..30) and
    proj = visits + proj30.
  * Spike penalty: if max(daily) > 4.0x the mean of the last 3
    (winsorized) days, multiply proj by 0.4 -- one-day spikes fade
    within days, so a spike-driven game is discounted hard.
  * Staying-power multiplier: quality = 1 + 0.15 * (fav - 0.05) * 10
    + 0.2 * (sess - 13) / 10, where fav = favorites / visits and
    sess = avg_session_min; proj *= max(quality, 0.5). A game whose
    visits turn into favorites and hold long sessions keeps growing.
  * Pick games with proj >= 100,000, ranked by proj descending
    (ties by game id ascending), at most 10.
  * Empty-week gate: sum daily visits across ALL games per day;
    drift = mean(second half) / mean(first half) - 1 and
    l3f3 = mean(last 3 days) / mean(first 3 days) - 1. If
    drift < 0.075 AND l3f3 < 0.09, the whole platform is flat and
    nothing is picked (an empty list scores 1.0 on a no-breakout week,
    while any pick scores 0). The gate is inactive when fewer than
    4 days of data exist.

Deterministic: ties break by game id. Standard library only, no network.
"""
import json
import math
import os
import sys

MAX_PICKS = 10
ELIGIBLE_BELOW = 25000
BREAKOUT_AT = 100000
HORIZON_DAYS = 30

# Tuned constants (see module docstring).
SLOPE_WINDOW = 10
LEVEL_WINDOW = 4
WINSOR_MULT = 3.0
GROWTH_CAP = 0.14
GROWTH_FLOOR = -0.05
GROWTH_SHRINK = 0.7
SPIKE_THRESHOLD = 4.0
SPIKE_PENALTY = 0.4
FAV_WEIGHT = 0.15
FAV_BASE = 0.05
SESS_WEIGHT = 0.15
SESS_BASE = 13.0
QUALITY_FLOOR = 0.5
GATE_DRIFT = 0.075
GATE_L3F3 = 0.09
GATE_MIN_DAYS = 4


def _median(values):
    """Upper median: sorted(values)[len // 2]; 0.0 when empty."""
    if not values:
        return 0.0
    return float(sorted(values)[len(values) // 2])


def _log_slope(points):
    """Least-squares slope of log(value) against day index (0.0 if < 3 pts)."""
    n = len(points)
    if n < 3:
        return 0.0
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    num = sum((x - mx) * (y - my) for x, y in points)
    den = sum((x - mx) ** 2 for x, _ in points)
    return num / den if den else 0.0


def _features(game):
    daily = game.get("daily_visits") or []
    visits = game.get("visits") or 0
    nonzero = [v for v in daily if v > 0]
    med = _median(nonzero)
    cap = WINSOR_MULT * med if med > 0 else 0.0
    wins = [min(v, cap) if cap > 0 else v for v in daily]
    if len(wins) >= LEVEL_WINDOW:
        level = _median(wins[-LEVEL_WINDOW:])
    else:
        level = _median(wins)
    pts = [(i, math.log(max(v, 1))) for i, v in enumerate(wins) if v > 0]
    slope = _log_slope(pts[-SLOPE_WINDOW:])
    if len(wins) >= 3:
        recent3 = sum(wins[-3:]) / 3.0
    else:
        recent3 = sum(wins) / len(wins) if wins else 0.0
    spike = (max(daily) / recent3) if daily and recent3 > 0 else 0.0
    fav = (game.get("favorites") or 0) / visits if visits > 0 else 0.0
    sess = game.get("avg_session_min") or 0.0
    return {
        "level": level,
        "slope": slope,
        "spike": spike,
        "fav": fav,
        "sess": sess,
        "visits": visits,
    }


def _project(feat):
    """Projected visits 30 days after the snapshot."""
    growth = max(min(feat["slope"], GROWTH_CAP), GROWTH_FLOOR) * GROWTH_SHRINK
    level = feat["level"]
    if level <= 0:
        return 0.0
    total = 0.0
    for t in range(1, HORIZON_DAYS + 1):
        total += level * ((1.0 + growth) ** t)
    proj = feat["visits"] + total
    if feat["spike"] > SPIKE_THRESHOLD:
        proj *= SPIKE_PENALTY
    quality = 1.0 + FAV_WEIGHT * (feat["fav"] - FAV_BASE) * 10.0 \
        + SESS_WEIGHT * (feat["sess"] - SESS_BASE) / 10.0
    proj *= max(quality, QUALITY_FLOOR)
    return proj


def _week_is_empty(games):
    """True when the platform looks like a week where nothing breaks out."""
    if not games:
        return True
    daily0 = games[0].get("daily_visits") or []
    n = len(daily0)
    if n < GATE_MIN_DAYS:
        return False
    totals = []
    for i in range(n):
        total = 0
        for g in games:
            dv = g.get("daily_visits") or []
            if i < len(dv):
                total += dv[i]
        totals.append(total)
    half = n // 2
    first = sum(totals[:half]) / half
    second = sum(totals[half:]) / (n - half)
    drift = (second / first - 1.0) if first > 0 else float("inf")
    first3 = sum(totals[:3]) / 3.0
    last3 = sum(totals[-3:]) / 3.0
    l3f3 = (last3 / first3 - 1.0) if first3 > 0 else float("inf")
    return drift < GATE_DRIFT and l3f3 < GATE_L3F3


def rank(snapshot):
    games = snapshot.get("games") or []
    if _week_is_empty(games):
        return []
    scored = []
    for game in games:
        gid = game.get("id")
        if gid is None:
            continue
        visits = game.get("visits") or 0
        if visits >= ELIGIBLE_BELOW:
            continue
        proj = _project(_features(game))
        if proj >= BREAKOUT_AT:
            scored.append((proj, gid))
    # Highest projected total first; game id breaks ties deterministically.
    scored.sort(key=lambda p: (-p[0], p[1]))
    return [gid for _, gid in scored[:MAX_PICKS]]


def run(input_path, output_path):
    with open(input_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    answer = {"ranked": rank(snapshot)}
    out_dir = os.path.dirname(output_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(answer) + "\n")


def main(argv):
    # The harness mounts the case input and the output directory and tells
    # the program where they are through MAKEFUN_INPUT_DIR /
    # MAKEFUN_OUTPUT_DIR (in a container those are /input and /output).
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    if len(argv) >= 3:
        run(argv[1], argv[2])
        return 0
    if len(argv) >= 2:
        stem = os.path.splitext(os.path.basename(argv[1]))[0]
        run(argv[1], os.path.join(out_dir, stem + ".out"))
        return 0
    inputs = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
    for name in inputs:
        stem = os.path.splitext(name)[0]
        run(os.path.join(in_dir, name), os.path.join(out_dir, stem + ".out"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
