"""Synthetic master tables with the same columns as notebook 07 output, with KNOWN structure for testing."""
import numpy as np, pandas as pd
from pathlib import Path

def make(folder, seed=1, rain_effect=-0.10):
    rng = np.random.default_rng(seed)
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    hours = np.arange(6, 22)
    dates = pd.date_range("2026-08-25", "2026-08-31")
    shapes = {
        0: np.exp(-0.5 * ((hours - 8) / 1.5) ** 2) + 0.35,            # morning peak
        1: np.exp(-0.5 * ((hours - 18) / 1.5) ** 2) + 0.35,           # evening peak
        2: np.ones(len(hours)) * 0.9 + 0.05 * np.sin(hours),          # flat
    }
    cam_ids = np.array(sorted(rng.choice(np.arange(10, 1900), 100, replace=False)))
    arche = np.arange(100) % 3
    road = rng.choice(["major", "secondary", "local_or_other"], 100, p=[.5, .35, .15])
    mc_base = {"major": .40, "secondary": .55, "local_or_other": .70}
    cam = pd.DataFrame({"camera_id": cam_ids, "lat": 13.7 + rng.random(100) * .12, "lon": 100.45 + rng.random(100) * .15,
                        "name_for_display": [f"Camera {c}" for c in cam_ids], "district": rng.choice(["A", "B", "C", "D"], 100),
                        "road_class": road, "lanes": rng.integers(2, 5, 100).astype(float), "dist_station_m_capped": rng.uniform(100, 600, 100),
                        "has_station_600m": rng.random(100) < .6, "coord_far": False, "verdict": "verified"})
    rain_p = {d: p for d, p in zip(dates, [.2, .3, .6, .7, .97, .5, .7])}
    rows = []
    anomaly = (cam_ids[5], pd.Timestamp("2026-08-26"), 17)
    outage = (cam_ids[7], pd.Timestamp("2026-08-28"))
    single_dip = (cam_ids[9], pd.Timestamp("2026-08-26"), 12)
    for ci, c in enumerate(cam_ids):
        scale = rng.uniform(5, 30)
        for d in dates:
            wk = d.dayofweek >= 5
            for hi, h in enumerate(hours):
                if d == pd.Timestamp("2026-08-27") and h in (6, 7, 8):
                    continue
                rainy = rng.random() < rain_p[d] * (0.6 if h < 9 else 1.0)
                lam = scale * shapes[arche[ci]][hi] * (0.8 if wk else 1.0) * (np.exp(rain_effect) if rainy else 1.0)
                nv = rng.gamma(40, lam / 40)
                if (c, d, h) == anomaly: nv *= 4
                if (c, d) == outage: nv *= 0.05
                if (c, d, h) == single_dip: nv *= 0.05
                mcs = np.clip(rng.normal(mc_base[road[ci]], .03), .05, .95)
                nf = 6 if rng.random() > .05 else 3
                rows.append(dict(camera_id=c, date=d.date(), hour=h, hour_start=d + pd.Timedelta(hours=int(h)), n_frames_total=nf, n_bad_frames=0,
                                 n_frames_valid=nf, n_car=nv * (1 - mcs) * .9, n_motorcycle=nv * mcs, n_bus=nv * .02, n_truck=nv * .03,
                                 n_heavy=nv * .05, n_vehicles=nv, occupancy=nv * .01, brightness=120.0, sharpness=3000.0, zero_share=0.0,
                                 motorcycle_share=mcs, weekday=d.day_name(), is_weekend=wk,
                                 period="day", in_window=6 <= h <= 20, complete=nf >= 4,
                                 analysis_ok=(6 <= h <= 20) and nf >= 4, temperature_2m=30.0, precip_mm=(rng.uniform(.1, 3) if rainy else 0.0)))
    ch = pd.DataFrame(rows)
    ch.to_csv(folder / "master_camera_hour.csv", index=False)
    cam.to_csv(folder / "master_camera.csv", index=False)
    return dict(arche=pd.Series(arche, index=cam_ids), road=pd.Series(road, index=cam_ids), anomaly=anomaly, outage=outage, single_dip=single_dip, rain_effect=rain_effect)
