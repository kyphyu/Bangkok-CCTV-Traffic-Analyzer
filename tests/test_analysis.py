import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src")); sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd
from sklearn.metrics import adjusted_rand_score
import cctv_analysis as ca
from make_synthetic import make

truth = make("/tmp/synth")
ch, cam = ca.load_master("/tmp/synth")
rep = ca.dropout_report(ch); print(rep.head())
c0, d0 = truth["outage"]
assert ((rep.camera_id == c0) & (rep.date == d0) & (rep.hours_removed >= 12)).any(), "outage day not flagged"
sc, sd_, sh_ = truth["single_dip"]
assert not ((rep.camera_id == sc) & (rep.date == sd_)).any(), "single-hour dip wrongly flagged"
assert len(rep) == 1, rep
assert ch.analysis_ok.dtype == bool
prof = ca.camera_hour_profile(ch); norm, dropped = ca.normalised_profiles(prof)
print("cameras profiled", len(norm), "dropped", dropped)
res = ca.cluster_profiles(norm)
print("k", res["k"], res["silhouette"], res["names"], "ARI vs hier", round(res["ari_vs_hierarchical"], 3))
ari = adjusted_rand_score(truth["arche"].loc[res["labels"].index], res["labels"]); print("ARI vs truth", round(ari, 3))
assert res["k"] == 3 and ari > 0.9
summ = ca.camera_summary(ch, cam); print(summ[["camera_id", "motorcycle_share", "peak_hour", "peak_ratio", "weekend_ratio"]].head(3))
gc = ca.group_comparison(summ, "road_class"); print(gc["table"], gc["kruskal_p"]); assert gc["kruskal_p"] < 0.001
print("spearman", ca.rank_correlation(summ, "dist_station_m_capped"))
t = time.time(); eff = ca.weather_effect(ch, n_boot=200); print("weather", round(time.time() - t, 1), "s")
print(eff["any_rain"], eff["light_vs_heavy"])
r = eff["any_rain"]["rainy"]; print("true effect %.1f%%" % (np.expm1(truth["rain_effect"]) * 100))
assert abs(r["effect_pct"] - np.expm1(truth["rain_effect"]) * 100) < 2, "rain effect not recovered (log1p shrinks it slightly)"
an = ca.find_anomalies(ch, cam); print(an.head(3)); c, d, h = truth["anomaly"]
assert ((an.camera_id == c) & (an.date == d) & (an.hour == h)).any(), "injected anomaly not found"
cov = ca.coverage_matrix(ch); assert cov.loc[pd.Timestamp("2026-08-27"), [6, 7, 8]].sum() == 0
sd, sh = ca.rain_confounding(ch); print(sd.round(2).to_dict())
print(ca.rain_by_hour_profile(ch).head(3)); print(ca.motorcycle_share_by_hour(ch).head(3))
import matplotlib; matplotlib.use("Agg")
for f in (ca.fig_cluster_profiles(res), ca.fig_cluster_pca(res), ca.fig_groups(gc["table"], "road_class", "Motorcycle share (%)", "t"), ca.fig_weather(eff), ca.fig_coverage(cov)):
    pass
ca.fig_cluster_profiles(res).savefig("/tmp/synth/p1.png", dpi=80); ca.fig_weather(eff).savefig("/tmp/synth/p2.png", dpi=80)
pers = ca.road_personality(summ); print(pers.personality.value_counts())
cw = ca.citywide_index(ch); dev = ca.citywide_deviation(ch); print(cw.shape, dev.abs().max().max().round(1))
mr = ca.motorcycle_rush_effect(ch); print(mr)
e17 = ca.weather_effect(ch, n_boot=100, hours=(17, 18)); print(e17["any_rain"])
import matplotlib.pyplot as plt; ca.fig_citywide(cw).savefig("/tmp/synth/p3.png", dpi=80)
print("ALL TESTS PASSED")

# ---- v3 additions
eo = ca.weather_effect(ch, n_boot=100, outcome="occupancy"); print("occupancy", eo["any_rain"]); assert abs(eo["any_rain"]["rainy"]["effect_pct"] + 9.5) < 2.5
em = ca.weather_effect(ch, n_boot=100, outcome="motorcycle_share"); print("moto share", em["unit"], em["any_rain"]); assert abs(em["any_rain"]["rainy"]["effect_pct"]) < 0.5
rel = ca.add_reliability(ch); print(rel.reliability.value_counts().to_dict()); print(rel.reliability_reason.value_counts().head(4).to_dict())
assert (rel.loc[rel.dropout, "reliability"] == "Low").all()
cam2 = ca.assign_areas(cam); assert cam2.area.nunique() >= 2
s2 = ca.camera_summary(ch, cam2); at = ca.area_table(s2); print(at.head(3)); print(ca.area_profile(ch, cam2, cam2.area.iloc[0]).head(3))

import cctv_accuracy as acc
rng = np.random.default_rng(3); rows_g, rows_d = [], []
ids = [f"i{k}" for k in range(120)]
for k, iid in enumerate(ids):
    night = k % 2 == 0
    for _ in range(20):
        x, y = rng.uniform(.05, .85, 2); w = h = .08
        rows_g.append((iid, 0, x, y, x + w, y + h))
        if rng.random() < (0.55 if night else 0.9):               # recall 0.55 at night, 0.9 by day
            rows_d.append((iid, 0, rng.uniform(.5, 1), x, y, x + w, y + h))
g = pd.DataFrame(rows_g, columns=["image_id", "class_id", "x1n", "y1n", "x2n", "y2n"]); dd = pd.DataFrame(rows_d, columns=["image_id", "class_id", "conf", "x1n", "y1n", "x2n", "y2n"])
dm = acc.match_dets(dd, g); pi = acc.per_image(dm, g, ids, {0: 0.25}); pi["lighting"] = ["night" if k % 2 == 0 else "day" for k in range(120)]
print(acc.group_report(pi, "lighting", n_boot=300).round(2).to_string())
v = acc.contrast(pi, "lighting", worse="night", better="day"); print(v); assert v["verdict"] == "supported"
vv = acc.contrast(pi.assign(flag=np.random.default_rng(9).choice(["a", "b"], 120)), "flag", "a", "b"); print(vv["verdict"]); assert vv["verdict"].startswith("unclear")

snap = ca.map_snapshot(rel, cam2, "weekday", None, 8); print(snap[["camera_id", "load", "band", "reliability", "rainy_days", "n_days"]].head(3)); assert len(snap) == 100 and snap.band.isin(["Quiet", "Normal", "Busy", "Very busy", "No data"]).all()
snap2 = ca.map_snapshot(rel, cam2, "day", "2026-08-27", 7); print("Thursday 7h bands:", snap2.band.value_counts().to_dict()); assert (snap2.band == "No data").all()
snap3 = ca.map_snapshot(rel, cam2, "weekend", None, 18); print(ca.weather_text(snap3.iloc[0], "weekend"), "|", ca.weather_text(ca.map_snapshot(rel, cam2, "day", "2026-08-26", 12).iloc[0], "day"))
dc = ca.daily_curve(ch, int(cam.camera_id.iloc[0]), "2026-08-26"); assert dc.shape == (15, 4)
rs = ca.reliability_strip(rel, int(cam.camera_id.iloc[0]), "2026-08-26"); assert len(rs) == 15
print(ca.calm_hour(ca.area_profile(ch, cam2, cam2.area.iloc[0])))
import cctv_names as cn
assert cn.display_name(1188, "Ratchathewi Intersection").startswith("Phutthamonthon")
assert cn.display_name(999, "connect BMAcctv") == "Camera 999" and cn.display_name(998, float("nan")) == "Camera 998"
assert cn.clean_text("Chan-Sathu Pradit Intersection Intersection") == "Chan-Sathu Pradit Intersection"
assert cn.clean_text("17/5000 Ratchada-Ratchaphruek Intersection") == "Ratchada-Ratchaphruek Intersection"
print("V3 TESTS PASSED")
