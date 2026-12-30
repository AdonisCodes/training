# Simon Ferns — Training

**Live site: https://adoniscodes.github.io/training/**

A static site for Simon Ferns's training plan on the road to **IRONMAN 70.3 Durban (Sun 6 Jun 2027)** and a **first marathon (Wed 22 Dec 2027)**. The plan runs from 5 Oct 2026 to 26 Dec 2027; all dates use Africa/Johannesburg time.

## What's on the site

- **Overview** — current phase, current week, today's and next sessions, and a weekly-hours chart across the whole plan.
- **Plan** — every planned session, browsable by week or by month (sport, duration, distance, interval structure).
- **Phases** — the eight training phases with date ranges and notes.
- **Races & tests** — goal races, training races and solo tests (A-races: Durban 70.3 and the December 2027 marathon).
- **Predictions** ([#predictions](https://adoniscodes.github.io/training/#predictions)) — the 60 kg weight plan, projected June race splits, including an honest look at the cutoffs, and an estimated daily calorie-burn chart through 1 Jan 2028. **Updated about once a week** by refreshing `data/predictions.json`. Recompute the calorie chart with `python3 scripts/calorie_projection.py`.

## How it works

Plain HTML/CSS/JS (no build step). Chart.js is loaded from a CDN. All content is read at page load from the files in [`data/`](data/):

| File | Drives |
| --- | --- |
| `data/sessions.csv` | the full session plan (weeks, months, hours charts) |
| `data/phases.json` | the phase breakdown |
| `data/races.json` | races and tests |
| `data/predictions.json` | race-day predictions on the Predictions tab (weekly refresh = replace this file) |
| `data/calorie_projection.json` | estimated daily calorie-burn chart on the Predictions tab |
| `data/site.json` | title, plan dates, goal races |
| `scripts/calorie_projection.py` | rebuilds `data/calorie_projection.json` from `data/sessions.csv` |

To update the site, edit the data files and push to `main` — no HTML changes needed for weekly prediction refreshes.

## Local preview

```bash
python3 -m http.server 8000
# then open http://localhost:8000/
```

(Serving over HTTP is needed because the page fetches the `data/` files.)

## Deployment

GitHub Pages is published by [`.github/workflows/pages.yml`](.github/workflows/pages.yml) on every push to `main` (and via **Actions → Deploy GitHub Pages → Run workflow**).

The site content lives at the repo root (with `.nojekyll` so Jekyll is skipped). Pages source must stay set to **GitHub Actions**.
