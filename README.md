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
| App | `app/streamlit_app.py` | interactive dashboard on the master tables |

Data sources: BMA CCTV images (given), BMA ArcGIS camera layer (validation), OpenStreetMap Nominatim and Overpass (district, road, stations), Open-Meteo (hourly weather), our own YOLO feature extraction.

## Run the dashboard
```
pip install -r requirements.txt
# copy master_camera_hour.csv and master_camera.csv (notebook 07) into data/
# optional: hypothesis_verdicts.csv and accuracy_by_condition.csv (notebook 09, in 08_Analysis/) into data/
streamlit run app/streamlit_app.py
```
Optional: put a few example images with detections in `app/assets/examples/` named `<camera_id>_*.jpg`; they appear on the Camera explorer page.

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
