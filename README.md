# Bangkok CCTV traffic: from 61,319 raw images to insights

Course project (Data Science, Chulalongkorn). 100 BMA traffic cameras, 25-31 Aug 2026.

## Pipeline
| Step | Notebook | What it does |
|---|---|---|
| 1 | `01_setup_manifest_sampling` | ASCII image ids, manifest, quality features, locked 300-image labelling sample |
| 2 | `02_prelabel_and_compare` | compare six pretrained YOLO configs, make pre-labels for CVAT |
| 3 | `03_ingest_labels_and_score` | read hand labels, score detectors (P/R/F1, AP50, count error) |
| 4 | `04_full_extraction` | run the detector on all 61,319 images, build the feature table |
| 5 | `05_finetune` | fine-tune YOLO26l on the hand labels (camera-disjoint split) |
| 6 | `06_data_readiness` | integrity and plausibility checks |
| 7 | `07_build_master_tables` | join YOLO + image health + OSM/BMA camera info + Open-Meteo weather |
| 8 | `08_analysis` | week at a glance, road personalities, motorcycles, rain, unusual hours |
| 9 | `09_hypotheses` | tests H1-H4 and writes plain verdicts, accuracy by lighting and rain |
| 10 | `10_example_pictures` | saves a busy and a calm example picture per camera, with detection boxes, for the app |
| 11 | `11_reliability_and_drivers` | checks data integrity, the weekend effect, label repeatability, and which road features explain differences (outputs saved) |
| 12 | `12_data_quality_and_dictionary` | documents every column and every quality check and fix (outputs saved) |
| 13 | `13_stuck_pictures` | finds frozen and colour-bar test-card pictures the health table misses, and removes them from the analysis (outputs saved) |
| App | `app/streamlit_app.py` | interactive dashboard on the master tables |

Data sources: BMA CCTV images (given), BMA ArcGIS camera layer (validation), OpenStreetMap Nominatim and Overpass (district, road, stations), Open-Meteo (hourly weather), our own YOLO feature extraction.

## Run the dashboard
```
pip install -r requirements.txt
# copy master_camera_hour.csv and master_camera.csv (notebook 07) into data/
# optional: hypothesis_verdicts.csv and accuracy_by_condition.csv (notebook 09, in 08_Analysis/) into data/
streamlit run app/streamlit_app.py
```
Optional: put a few example images with detections in `app/assets/examples/` named `<camera_id>_busy.jpg` and `<camera_id>_calm.jpg` (made by notebook 10); they appear on the Camera Explorer page.

## Tests (no real data needed)
```
python tests/test_analysis.py
python tests/test_app_smoke.py   # runs the app against a stub of streamlit with synthetic data
```

## Design choices worth knowing
- Counts are per-frame means; cameras differ in view, so cross-camera comparisons use ratios and shares.
- Only `analysis_ok` camera-hours are used (hours 6-20, at least 4 valid frames); blank/near-uniform frames are dropped.
- Rain effect: same camera, same hour of day, bootstrap over days (weather is shared by all cameras).
- Detector limits: about 9% undercount overall; bus and truck are merged into `n_heavy`.

## Not in this repository
The raw image zip and the model weights (`best.pt`) are too large to host; ask the team for them. API keys, if any, go in Streamlit secrets, never in the repo.


## Key findings (see `docs/FINDINGS.md` for all numbers and limits)
- **Rush hours are sharp:** the typical camera peaks at 1.43x its own average hour; 36 cameras peak at 17:00 and 31 at 07:00-08:00.
- **Weekends are quieter:** about 22% less traffic (Saturday 82%, Sunday 76% of weekdays), while weekdays differ by only a few percent. Sunday was the drier day, so rain is not the cause.
- **Motorcycles take a bigger share at rush hour:** 28.6% vs 24.4% at midday.
- **Rain and traffic:** no clear effect (-1.5%, interval from -8.6% to +3.7%); only one week of data, so we call it unclear.
- **Why roads differ:** more lanes goes with a bigger weekend drop (rho -0.38), but this is exploratory after correcting for 24 tests.
- **Limits:** the detector misses about 1 vehicle in 5 and undercounts by about 9%, so we compare each camera with itself and never compare raw counts across cameras.

See `docs/CRITERIA_CHECKLIST.md` for where each course requirement is covered.
