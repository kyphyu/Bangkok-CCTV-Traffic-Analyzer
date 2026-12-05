# Project criteria checklist

Where to find the evidence for each course component. Hand-in: Streamlit link, GitHub link, YouTube presentation.

| Component | What we did | Evidence (repo) | Where a viewer sees it |
|---|---|---|---|
| **1. Data engineering, cleansing, preparation** | Manifest and sampling of 61,319 pictures; bad-picture flags; detector chosen on a human-checked test set (100 pictures, 20 held-out cameras) and fine-tuned; per-class thresholds; full extraction; weather, OpenStreetMap road features, station distances and location checks joined on integer `camera_id`; blank, frozen and test-card pictures and stuck feeds removed; camera names cleaned | Notebooks 01-07, 12, 13; `src/cctv_analysis.py`, `src/cctv_names.py`; `data/camera_names.csv` | App: "Can You Trust This?" and Overview "gaps and fixes" |
| **2. Data science analysis** | Rush-hour peaks, road personalities, weekend effect, motorcycle share, within-camera rain regression with bootstrap, anomalies, hypothesis verdicts, reliability checks, road-feature drivers with multiple-testing correction | Notebooks 08, 09, 11; `docs/FINDINGS.md`; `data/hypothesis_verdicts.csv`; `tests/` | App: Overview, Camera Explorer |
| **3. Visualization** | Streamlit app: map, hourly curves, heatmaps, traffic bands, reliability strips, camera pictures with detection boxes | `app/streamlit_app.py`, `src/cctv_charts.py`, notebook 10 | The live app |
| **4. Insights** | Findings written with exact numbers and honest limits | `docs/FINDINGS.md`, README "Key findings" | App sidebar and trust page; the video |

## Extra effort and technical quality (the "interesting" criteria)
- Extra data beyond the images: hourly weather, OpenStreetMap roads, BTS/MRT stations, BMA location layer.
- Detector accuracy measured on held-out cameras (recall about 78%, precision about 85%, count bias about -9%), and by day/night and dry/rain.
- Cameras are compared only with themselves (ratios and shares), because raw counts are biased.
- Unit tests for the analysis and a smoke test for the app.
- Honest limits stated: one week, one wet-ish week with little heavy rain, weak road-feature results.

## Headline findings to say in the presentation
1. Rush hours are sharp: the typical camera peaks at 1.43 times its own average hour (36 cameras at 17:00, 31 at 07:00-08:00).
2. Weekends are about 22% quieter (Saturday 82%, Sunday 76% of weekdays), and rain does not explain it.
3. Motorcycles are 28.6% of vehicles at rush hour versus 24.4% at midday.
4. Rain and traffic: no clear effect (-1.5%, interval -8.6% to +3.7%); we say unclear.
5. More lanes goes with a bigger weekend drop (hint only after correcting for 24 tests).

## Before hand-in
- [ ] Repo has all notebooks, `data/` CSVs, `docs/`, `README.md`, `requirements.txt`; no keys, no images, no model weights
- [ ] Notebooks 08-10 re-run and saved with outputs (11, 12 and 13 already saved)
- [ ] Example pictures re-made with notebook 10
- [ ] Streamlit app rebooted and opened on a phone
- [ ] YouTube video public or unlisted, link tested
