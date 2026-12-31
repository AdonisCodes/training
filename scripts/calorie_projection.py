#!/usr/bin/env python3
"""Project weekly-average daily calorie burn from 30 Dec 2026 to 1 Jan 2028.

Reads planned session minutes from data/sessions.csv and writes
data/calorie_projection.json for the Predictions page.

Re-run from the repo root:
    python3 scripts/calorie_projection.py
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SESSIONS_CSV = ROOT / "data" / "sessions.csv"
OUT_JSON = ROOT / "data" / "calorie_projection.json"

# --- calendar ---
TODAY = date(2026, 12, 30)
CHART_END = date(2028, 1, 1)
DURBAN = date(2027, 6, 6)
PLAN_END = date(2027, 12, 26)
ANCHOR_WEEK_START = date(2026, 12, 28)  # Mon 28 Dec 2026 – Sun 3 Jan 2027
ANCHOR_KCAL = 3000  # MacroFactor current average daily intake/expenditure

# --- body mass path ---
# Linear by week from MASS_START_KG on MASS_START_WEEK to MASS_END_KG on
# MASS_END_WEEK, then held at MASS_END_KG through the chart end.
# Run kcal/h and the non-training baseline scale with that week's mass.
# Bike, swim and gym rates do not.
MASS_START_KG = 76.0
MASS_END_KG = 60.0
MASS_START_WEEK = date(2026, 12, 28)  # week of 28 Dec 2026
MASS_END_WEEK = date(2027, 12, 27)  # week of 27 Dec 2027

SPORTS = ("Swim", "Bike", "Run", "Gym")

# Energy cost at the same heart-rate zones, rising only as fitness improves.
# Run: ~1 kcal per kg per km. Easy/Z2 pace 8:00/km today.
RUN_PACE_TODAY_S = 8 * 60
RUN_PACE_DURBAN_S = 6 * 60 + 45
RUN_PACE_END_S = 6 * 60 + 15
RUN_KCAL_PER_KG_PER_KM = 1.0

# Bike: kcal/h ≈ average watts × 3.6. Z2 ~110 W today.
BIKE_WATTS_TODAY = 110.0
BIKE_WATTS_DURBAN = 110.0 * 1.15  # +15% by Durban
BIKE_WATTS_END = 110.0 * 1.25  # +25% by end 2027

# Swim: ~450 kcal/h now, +10% by end 2027.
SWIM_KCAL_H_TODAY = 450.0
SWIM_KCAL_H_END = 450.0 * 1.10

# Gym stays flat.
GYM_KCAL_H = 250.0

# Conservative band: slower vs slightly faster fitness gains than the central path.
# Volume is the same in every band.
GAIN_LOW = 0.50
GAIN_CENTRAL = 1.00
GAIN_HIGH = 1.30


def parse_iso(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def iso(d: date) -> str:
    return d.isoformat()


def monday_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def lerp(d: date, d0: date, d1: date, v0: float, v1: float) -> float:
    if d <= d0:
        return v0
    if d >= d1:
        return v1
    t = (d - d0).days / (d1 - d0).days
    return v0 + t * (v1 - v0)


def with_gain(today_v: float, target_v: float, gain: float) -> float:
    return today_v + (target_v - today_v) * gain


def mass_kg(week_start: date) -> float:
    """Planned body mass for a Monday-start week, linear by week then held."""
    if week_start <= MASS_START_WEEK:
        return MASS_START_KG
    if week_start >= MASS_END_WEEK:
        return MASS_END_KG
    n_weeks = (MASS_END_WEEK - MASS_START_WEEK).days / 7.0
    i = (week_start - MASS_START_WEEK).days / 7.0
    return MASS_START_KG + (MASS_END_KG - MASS_START_KG) * (i / n_weeks)


def fitness(d: date, gain: float, mass: float) -> dict:
    """Sport energy rates on date d for a fitness-gain multiplier and body mass."""
    d = min(max(d, TODAY), CHART_END)

    pace_durban = with_gain(RUN_PACE_TODAY_S, RUN_PACE_DURBAN_S, gain)
    pace_end = with_gain(RUN_PACE_TODAY_S, RUN_PACE_END_S, gain)
    if d <= DURBAN:
        pace_s = lerp(d, TODAY, DURBAN, RUN_PACE_TODAY_S, pace_durban)
    else:
        pace_s = lerp(d, DURBAN, date(2027, 12, 31), pace_durban, pace_end)

    watts_durban = with_gain(BIKE_WATTS_TODAY, BIKE_WATTS_DURBAN, gain)
    watts_end = with_gain(BIKE_WATTS_TODAY, BIKE_WATTS_END, gain)
    if d <= DURBAN:
        watts = lerp(d, TODAY, DURBAN, BIKE_WATTS_TODAY, watts_durban)
    else:
        watts = lerp(d, DURBAN, date(2027, 12, 31), watts_durban, watts_end)

    swim_end = with_gain(SWIM_KCAL_H_TODAY, SWIM_KCAL_H_END, gain)
    swim = lerp(d, TODAY, date(2027, 12, 31), SWIM_KCAL_H_TODAY, swim_end)

    kmh = 3600.0 / pace_s
    run_kcal_h = mass * RUN_KCAL_PER_KG_PER_KM * kmh
    bike_kcal_h = watts * 3.6
    return {
        "run_pace_s": pace_s,
        "run_kmh": kmh,
        "run_kcal_h": run_kcal_h,
        "bike_watts": watts,
        "bike_kcal_h": bike_kcal_h,
        "swim_kcal_h": swim,
        "gym_kcal_h": GYM_KCAL_H,
    }


def load_weekly_minutes() -> dict[date, dict[str, float]]:
    weekly: dict[date, dict[str, float]] = defaultdict(lambda: {s: 0.0 for s in SPORTS})
    with SESSIONS_CSV.open(newline="") as f:
        for row in csv.DictReader(f):
            sport = row["sport"]
            if sport not in SPORTS:
                continue
            weekly[monday_of(parse_iso(row["date"]))][sport] += float(row["duration_min"] or 0)
    return weekly


def training_kcal_per_day(minutes: dict[str, float], rates: dict) -> float:
    hours = {s: minutes.get(s, 0.0) / 60.0 for s in SPORTS}
    week = (
        hours["Run"] * rates["run_kcal_h"]
        + hours["Bike"] * rates["bike_kcal_h"]
        + hours["Swim"] * rates["swim_kcal_h"]
        + hours["Gym"] * rates["gym_kcal_h"]
    )
    return week / 7.0


def week_eval_date(week_start: date) -> date:
    """Wednesday of the week, clamped to the chart window."""
    mid = week_start + timedelta(days=2)
    return min(max(mid, TODAY), CHART_END)


def round_kcal(x: float) -> int:
    return int(round(x))


def main() -> None:
    weekly = load_weekly_minutes()
    last_planned_week = monday_of(PLAN_END)
    stub_week = last_planned_week + timedelta(days=7)  # 27 Dec 2027

    # After the written plan ends on 26 Dec 2027, hold a light recovery week
    # using the same minutes as the last planned week (already a post-marathon
    # lighter week). The CSV does include sessions after Durban through 26 Dec.
    volume_by_week: dict[date, dict[str, float]] = {}
    w = ANCHOR_WEEK_START
    last_chart_week = monday_of(CHART_END)
    while w <= last_chart_week:
        if w <= last_planned_week:
            volume_by_week[w] = dict(weekly.get(w, {s: 0.0 for s in SPORTS}))
        else:
            volume_by_week[w] = dict(weekly.get(last_planned_week, {s: 0.0 for s in SPORTS}))
        w += timedelta(days=7)

    # Calibrate non-training baseline so the current week totals ~3,000 kcal/day
    # at central fitness and the starting body mass. Later weeks scale that
    # baseline in proportion to the week's planned mass.
    anchor_mass = mass_kg(ANCHOR_WEEK_START)
    anchor_rates = fitness(TODAY, GAIN_CENTRAL, anchor_mass)
    anchor_train = training_kcal_per_day(volume_by_week[ANCHOR_WEEK_START], anchor_rates)
    baseline_anchor = ANCHOR_KCAL - anchor_train

    weeks_out = []
    w = ANCHOR_WEEK_START
    while w <= last_chart_week:
        eval_d = week_eval_date(w)
        minutes = volume_by_week[w]
        mass = mass_kg(w)
        baseline = baseline_anchor * (mass / anchor_mass)
        row = {
            "week_start": iso(w),
            "eval_date": iso(eval_d),
            "minutes": {s: round(minutes[s], 1) for s in SPORTS},
            "hours_total": round(sum(minutes.values()) / 60.0, 2),
        }
        for key, gain in (("low", GAIN_LOW), ("central", GAIN_CENTRAL), ("high", GAIN_HIGH)):
            rates = fitness(eval_d, gain, mass)
            total = baseline + training_kcal_per_day(minutes, rates)
            row[key] = round_kcal(total)
        # Keep the published anchor week on the 3,000 kcal central line.
        if w == ANCHOR_WEEK_START:
            row["central"] = ANCHOR_KCAL
            row["low"] = ANCHOR_KCAL
            row["high"] = ANCHOR_KCAL
        weeks_out.append(row)
        w += timedelta(days=7)

    def checkpoint(week_start: date) -> dict:
        row = next(r for r in weeks_out if r["week_start"] == iso(week_start))
        return {
            "week_start": row["week_start"],
            "low": row["low"],
            "central": row["central"],
            "high": row["high"],
            "hours_total": row["hours_total"],
        }

    durban_week = monday_of(DURBAN)
    end_week = monday_of(date(2027, 12, 31))

    payload = {
        "updated": "2026-12-31",
        "timezone": "Africa/Johannesburg",
        "unit": "kcal/day",
        "averaging": "weekly",
        "chart_start": iso(TODAY),
        "chart_end": iso(CHART_END),
        "anchor": {
            "week_start": iso(ANCHOR_WEEK_START),
            "week_end": iso(ANCHOR_WEEK_START + timedelta(days=6)),
            "kcal_per_day": ANCHOR_KCAL,
            "source": "MacroFactor current average daily intake/expenditure, treated as current average total daily burn",
        },
        "baseline_kcal_per_day": round_kcal(baseline_anchor),
        "markers": [
            {"id": "today", "date": iso(TODAY), "week_start": iso(ANCHOR_WEEK_START), "label": "Today"},
            {"id": "durban", "date": iso(DURBAN), "week_start": iso(durban_week), "label": "Durban 70.3"},
        ],
        "checkpoints": {
            "today": checkpoint(ANCHOR_WEEK_START),
            "durban_week": checkpoint(durban_week),
            "end_2027": checkpoint(end_week),
        },
        "weeks": weeks_out,
        "assumptions": [
            "Total daily burn = a non-training baseline plus calories from planned Swim, Bike, Run and Gym sessions.",
            "The baseline is set so the week of 28 Dec 2026 – 3 Jan 2027 averages about 3,000 kcal/day, matching Simon's current MacroFactor average.",
            "Body mass follows a planned gradual decrease through 2027. Run calories and the non-training baseline scale with that week's mass; bike, swim and gym rates do not.",
            "Training calories use planned minutes from data/sessions.csv through the written plan end on 26 Dec 2027.",
            "The CSV includes post-Durban recovery and the marathon build, so those planned minutes are used. After 26 Dec 2027 the last planned week's minutes are held through 1 Jan 2028.",
            "Fitness gains are conservative and assume the same heart-rate zones: run easy pace 8:00/km now, 6:45/km by 6 Jun 2027 and 6:15/km by end 2027; bike Z2 110 W now, +15% by Durban and +25% by end 2027; swim 450 kcal/h now, +10% by end 2027; gym 250 kcal/h throughout.",
            "Run cost is about 1 kcal per kg per km. Bike cost is average watts × 3.6 kcal/h.",
            "The band uses the same weekly volume with slower (half) or slightly faster (1.3×) fitness gains than the central path.",
            "Figures are weekly averages, so a single long day does not spike the line. This is a planning estimate, not a lab measurement.",
        ],
        "chart_note": (
            "Weekly-average total daily burn from 30 Dec 2026 to 1 Jan 2028. "
            "The line starts at about 3,000 kcal/day and then follows planned training hours plus conservative fitness gains at the same heart-rate zones. "
            "Body mass follows a planned gradual decrease. The shaded band is slower versus slightly faster fitness gains. "
            "Durban week is a taper week, so burn dips even though fitness is higher. "
            "On these conservative assumptions the weekly average stays well short of about 4,000 kcal/day."
        ),
    }

    OUT_JSON.write_text(json.dumps(payload, indent=2) + "\n")
    c = payload["checkpoints"]
    print(f"Wrote {OUT_JSON.relative_to(ROOT)}")
    print(f"Baseline {payload['baseline_kcal_per_day']} kcal/day at start mass")
    peak = max(weeks_out, key=lambda r: r["central"])
    print(
        "Today {central} ({low}–{high})  Durban week {d[central]} ({d[low]}–{d[high]})  "
        "End 2027 {e[central]} ({e[low]}–{e[high]})".format(
            **c["today"], d=c["durban_week"], e=c["end_2027"]
        )
    )
    print(
        f"Peak build week {peak['week_start']} {peak['central']} ({peak['low']}–{peak['high']})"
    )


if __name__ == "__main__":
    main()
