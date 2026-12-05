"""Analysis functions for the Bangkok CCTV project.

Everything here works on the master tables built by notebook 07
(`master_camera_hour` and `master_camera`). The same functions are used by
notebook 08 (analysis) and by the Streamlit app, so numbers always agree.

Conventions
- Counts (n_car, n_motorcycle, n_vehicles, ...) are MEANS PER FRAME inside a camera-hour.
- Only rows with analysis_ok == True are used (hours 6-20, enough valid frames).
- Cameras look at different roads from different angles, so raw counts are NOT
  comparable between cameras. Comparisons across cameras use ratios
  (relative to the camera's own average) or shares (motorcycle share).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

HOURS = list(range(6, 21))
# validated categorical palette (first four slots are safe together, also for colour-blind readers)
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600"]
RAIN_MM = 0.1            # an hour with >= 0.1 mm precipitation counts as rainy
MIN_HOURS_FOR_PROFILE = 12


# ----------------------------------------------------------------------------- loading
def _to_bool(s: pd.Series) -> pd.Series:
    if s.dtype == bool:
        return s
    return s.astype(str).str.strip().str.lower().isin(["true", "1", "yes"])


def flag_dropouts(ch: pd.DataFrame, rel_cut: float = 0.2, min_typical: float = 3.0, min_run: int = 2) -> pd.DataFrame:
    """Mark camera-hours that look like a camera/detector dropout, not real traffic.

    A camera-hour is a dropout when it shows <= 20% of that camera's TYPICAL count for the same hour of day
    (typical = median over all days) AND at least `min_run` consecutive hours of the same camera-day are like that.
    Real traffic does not vanish for two hours at a busy camera; a stuck/blank feed does.
    Adds boolean column `dropout`. Does not change analysis_ok (see load_master)."""
    d = ch.copy()
    ok = d["analysis_ok"]
    typical = d[ok].groupby(["camera_id", "hour"])["n_vehicles"].median().rename("typical")
    d = d.merge(typical, on=["camera_id", "hour"], how="left")
    low = ok & (d["typical"] >= min_typical) & (d["n_vehicles"] <= rel_cut * d["typical"])
    d["_low"] = low
    d = d.sort_values(["camera_id", "date", "hour"])
    grp = (d["_low"] != d["_low"].shift()) | (d["camera_id"] != d["camera_id"].shift()) | (d["date"] != d["date"].shift())
    run_id = grp.cumsum()
    run_len = d.groupby(run_id)["_low"].transform("size")
    d["dropout"] = d["_low"] & (run_len >= min_run)
    return d.drop(columns=["_low", "typical"]).sort_index()


def apply_stuck_frames(ch: pd.DataFrame, path: str | Path, min_valid: int = 4) -> pd.DataFrame:
    """Treat frozen and test-card pictures as bad pictures.

    `stuck_frames.csv` (made by notebook 13 from the picture-health table) lists, per camera-hour, how many pictures were
    a frozen copy of the previous one or a colour-bar test card. They are subtracted from n_frames_valid, and an hour left
    with fewer than `min_valid` pictures (the same rule as `complete`) is removed from analysis_ok.
    Adds `n_stuck` (0 when the file is missing) and `stuck_dropped`."""
    ch = ch.copy(); ch["n_stuck"] = 0; ch["stuck_dropped"] = False
    path = Path(path)
    if not path.exists():
        return ch
    st = pd.read_csv(path)
    st["date"] = pd.to_datetime(st["date"]).dt.normalize()
    ch = ch.drop(columns="n_stuck").merge(st[["camera_id", "date", "hour", "n_stuck"]], on=["camera_id", "date", "hour"], how="left")
    ch["n_stuck"] = ch["n_stuck"].fillna(0).astype(int)
    ch["n_frames_valid"] = (ch["n_frames_valid"] - ch["n_stuck"]).clip(lower=0)
    low = (ch["n_stuck"] > 0) & (ch["n_frames_valid"] < min_valid)
    ch["stuck_dropped"] = low & ch["analysis_ok"]
    ch.loc[low, ["complete", "analysis_ok"]] = False
    return ch


def load_master(folder: str | Path, drop_outages: bool = True):
    """Read master_camera_hour and master_camera (csv). Returns (camera_hour, camera).
    With drop_outages=True, suspected camera dropouts are removed from analysis_ok (column `dropout` marks them)."""
    folder = Path(folder)

    def read(name):
        pq, csv = folder / f"{name}.parquet", folder / f"{name}.csv"
        if csv.exists():                       # csv first: works without pyarrow
            return pd.read_csv(csv, encoding="utf-8-sig", low_memory=False)
        return pd.read_parquet(pq)

    ch, cam = read("master_camera_hour"), read("master_camera")
    ch["date"] = pd.to_datetime(ch["date"]).dt.normalize()
    for c in ("analysis_ok", "in_window", "complete", "is_weekend"):
        if c in ch:
            ch[c] = _to_bool(ch[c])
    for c in ("coord_far", "has_station_600m", "bridge_flag", "oneway_flag"):
        if c in cam:
            cam[c] = _to_bool(cam[c])
    ch = apply_stuck_frames(ch, folder / "stuck_frames.csv")
    if drop_outages:
        ch = flag_dropouts(ch)
        ch["analysis_ok"] = ch["analysis_ok"] & ~ch["dropout"]
    return ch, cam


def ok_rows(ch: pd.DataFrame) -> pd.DataFrame:
    """Rows that are safe to analyse."""
    return ch[ch["analysis_ok"]].copy()


def full_name(cam: pd.DataFrame) -> pd.Series:
    """Complete camera name (never shortened)."""
    name = cam["name_for_display"] if "name_for_display" in cam else cam.get("name_en", pd.Series("", index=cam.index))
    name = name.where(name.notna() & (name.astype(str).str.strip() != ""), "Camera " + cam["camera_id"].astype(str))
    return name.astype(str)


def camera_label(cam: pd.DataFrame) -> pd.Series:
    """Full name plus id, e.g. 'Footbridge in front of Chatuchak Park on Phahon Yothin Road (#176)'."""
    return full_name(cam) + " (#" + cam["camera_id"].astype(str) + ")"


# ----------------------------------------------------------------------------- profiles and clusters
def camera_hour_profile(ch: pd.DataFrame, value: str = "n_vehicles", weekday_only: bool = True) -> pd.DataFrame:
    """Camera x hour table of the mean value (hours 6-20)."""
    d = ok_rows(ch)
    if weekday_only:
        d = d[~d["is_weekend"]]
    p = d.pivot_table(index="camera_id", columns="hour", values=value, aggfunc="mean")
    return p.reindex(columns=HOURS)


def normalised_profiles(profile: pd.DataFrame):
    """Divide each camera's profile by its own mean so shapes can be compared.
    Missing hours are interpolated; cameras with too few hours are dropped (returned separately)."""
    enough = profile.notna().sum(axis=1) >= MIN_HOURS_FOR_PROFILE
    dropped = list(profile.index[~enough])
    p = profile[enough].interpolate(axis=1, limit_direction="both")
    p = p.div(p.mean(axis=1), axis=0)
    return p.dropna(), dropped


def cluster_profiles(norm: pd.DataFrame, k: int | None = None, k_range=(2, 4), seed: int = 0) -> dict:
    """K-means on the normalised daily profile. k is chosen by silhouette unless given.
    k is capped at 4 so every cluster has its own safe colour."""
    from sklearn.cluster import AgglomerativeClustering, KMeans
    from sklearn.decomposition import PCA
    from sklearn.metrics import adjusted_rand_score, silhouette_score

    X = norm.values
    sil = {}
    for kk in range(k_range[0], k_range[1] + 1):
        lab = KMeans(kk, n_init=20, random_state=seed).fit_predict(X)
        sil[kk] = float(silhouette_score(X, lab))
    k = k or max(sil, key=sil.get)
    km = KMeans(k, n_init=20, random_state=seed).fit(X)
    # order clusters by size so numbering is stable
    order = pd.Series(km.labels_).value_counts().index.tolist()
    remap = {old: new for new, old in enumerate(order)}
    labels = pd.Series([remap[l] for l in km.labels_], index=norm.index, name="cluster")
    centers = pd.DataFrame(km.cluster_centers_[order], columns=norm.columns)
    hier = AgglomerativeClustering(k, linkage="ward").fit_predict(X)
    ari = float(adjusted_rand_score(labels, hier))
    pca = PCA(2, random_state=seed).fit(X)
    xy = pd.DataFrame(pca.transform(X), index=norm.index, columns=["pc1", "pc2"])
    names = name_clusters(centers)
    return dict(k=k, silhouette=sil, labels=labels, centers=centers, names=names,
                ari_vs_hierarchical=ari, pca=xy, pca_var=pca.explained_variance_ratio_.tolist())


def name_clusters(centers: pd.DataFrame) -> dict[int, str]:
    """Plain-language name for each cluster from the shape of its centre profile."""
    names, used = {}, {}
    for i, row in centers.iterrows():
        am, pm = row[[7, 8, 9]].mean(), row[[17, 18, 19]].mean()
        mid = row[[11, 12, 13, 14]].mean()
        spread = row.max() - row.min()
        if spread < 0.25:
            n = "Flat all day"
        elif am > pm * 1.1 and am > mid:
            n = "Morning peak"
        elif pm > am * 1.1 and pm > mid:
            n = "Evening peak"
        elif mid >= max(am, pm):
            n = "Midday peak"
        else:
            n = "Double peak (morning + evening)"
        used[n] = used.get(n, 0) + 1
        names[i] = n if used[n] == 1 else f"{n} ({used[n]})"
    return names


# ----------------------------------------------------------------------------- per-camera summary
def camera_summary(ch: pd.DataFrame, cam: pd.DataFrame) -> pd.DataFrame:
    """One row per camera: traffic level, vehicle mix, peaks, weekend ratio, plus camera info."""
    d = ok_rows(ch)
    w = d["n_frames_valid"]
    d = d.assign(_veh=d["n_vehicles"] * w, _mc=d["n_motorcycle"] * w, _car=d["n_car"] * w, _hv=d["n_heavy"] * w)
    g = d.groupby("camera_id")
    s = pd.DataFrame({
        "mean_vehicles": g["n_vehicles"].mean(),
        "mean_occupancy": g["occupancy"].mean(),
        "frames_used": g["n_frames_valid"].sum(),
        "hours_used": g.size(),
    })
    tot = g[["_veh", "_mc", "_car", "_hv"]].sum()
    s["motorcycle_share"] = tot["_mc"] / tot["_veh"].replace(0, np.nan)
    s["car_share"] = tot["_car"] / tot["_veh"].replace(0, np.nan)
    s["heavy_share"] = tot["_hv"] / tot["_veh"].replace(0, np.nan)

    wk = camera_hour_profile(ch, "n_vehicles", True)
    s["peak_hour"] = wk.idxmax(axis=1)
    s["peak_ratio"] = wk.max(axis=1) / wk.mean(axis=1)                 # how much busier the peak is than the camera's average hour
    s["am_ratio"] = wk[[7, 8, 9]].mean(axis=1) / wk.mean(axis=1)
    s["pm_ratio"] = wk[[17, 18, 19]].mean(axis=1) / wk.mean(axis=1)
    we = camera_hour_profile(ch, "n_vehicles", False)
    we_only = ok_rows(ch)[lambda x: x["is_weekend"]].pivot_table(index="camera_id", columns="hour", values="n_vehicles", aggfunc="mean")
    common = [h for h in HOURS if h in we_only.columns]
    s["weekend_ratio"] = (we_only[common].mean(axis=1) / wk[common].mean(axis=1)) if common else np.nan
    s = s.reset_index().merge(cam, on="camera_id", how="left")
    return s


# ----------------------------------------------------------------------------- vehicle mix versus road context
def group_comparison(summary: pd.DataFrame, group: str, value: str = "motorcycle_share", min_n: int = 3) -> dict:
    """Mean/median of `value` per group of cameras plus a Kruskal-Wallis test across groups."""
    from scipy import stats

    d = summary.dropna(subset=[group, value])
    tab = d.groupby(group)[value].agg(n="size", mean="mean", median="median", sd="std").reset_index()
    big = [g[value].values for _, g in d.groupby(group) if len(g) >= min_n]
    p = float(stats.kruskal(*big).pvalue) if len(big) >= 2 else np.nan
    return dict(table=tab[tab.n >= 1], kruskal_p=p, groups_tested=len(big))


def rank_correlation(summary: pd.DataFrame, x: str, y: str = "motorcycle_share") -> dict:
    """Spearman correlation between two camera-level columns."""
    from scipy import stats

    d = summary.dropna(subset=[x, y])
    if len(d) < 8:
        return dict(rho=np.nan, p=np.nan, n=len(d))
    r = stats.spearmanr(d[x], d[y])
    return dict(rho=float(r.statistic), p=float(r.pvalue), n=len(d))


def motorcycle_share_by_hour(ch: pd.DataFrame) -> pd.DataFrame:
    d = ok_rows(ch)
    w = d["n_frames_valid"]
    d = d.assign(_veh=d["n_vehicles"] * w, _mc=d["n_motorcycle"] * w)
    t = d.groupby("hour")[["_veh", "_mc"]].sum()
    return (t["_mc"] / t["_veh"]).rename("motorcycle_share").reset_index()


# ----------------------------------------------------------------------------- weather
def _demean(df: pd.DataFrame, cols: list[str], keys: pd.Series) -> pd.DataFrame:
    return df[cols] - df[cols].groupby(keys.values).transform("mean")


def _fe_fit(d: pd.DataFrame, rain_cols: list[str], extra: list[str]):
    keys = d["camera_id"].astype(str) + "_" + d["hour"].astype(str)        # compare a camera with itself at the same hour of the day
    frame = d[rain_cols + extra].astype(float).assign(_y=d["_y"].values)
    z = _demean(frame, rain_cols + extra + ["_y"], keys)
    X = z[rain_cols + extra].values
    if np.linalg.matrix_rank(X) < X.shape[1]:
        return None
    beta, *_ = np.linalg.lstsq(X, z["_y"].values, rcond=None)
    return dict(zip(rain_cols + extra, beta))


def weather_effect(ch: pd.DataFrame, n_boot: int = 500, seed: int = 0, weekday_only: bool = False, hours: tuple | None = None,
                   outcome: str = "n_vehicles") -> dict:
    """Effect of rain on the number of vehicles seen, comparing each camera with ITSELF at the same hour of day.

    Model: log(1 + vehicles) = camera x hour effect + weekend + rain. The result is a % change.
    Confidence interval: bootstrap over DAYS (weather is shared by all cameras, so days, not camera-hours,
    are the independent units; with 7 days the interval is honestly wide).
    Rain categories: light (0.1-1 mm), heavier (>= 1 mm), each against dry hours.
    outcome: "n_vehicles" (default), "occupancy" or "n_heavy" -> % change; "motorcycle_share" -> change in percentage POINTS.
    """
    d = ok_rows(ch).dropna(subset=["precip_mm", outcome])
    if weekday_only:
        d = d[~d["is_weekend"]]
    if hours is not None:
        d = d[d["hour"].between(*hours)]
    if outcome == "motorcycle_share":
        d = d.assign(_y=d[outcome] * 100)
    elif outcome == "n_vehicles":
        d = d.assign(_y=np.log1p(d[outcome]))
    else:
        eps = max(0.05 * float(d.loc[d[outcome] > 0, outcome].median()), 1e-6)
        d = d.assign(_y=np.log(d[outcome] + eps))
    to_effect = (lambda v: float(v)) if outcome == "motorcycle_share" else (lambda v: float(np.expm1(v) * 100))
    d = d.assign(rain_light=((d.precip_mm >= RAIN_MM) & (d.precip_mm < 1)).astype(int),
                 rain_heavy=(d.precip_mm >= 1).astype(int),
                 rainy=(d.precip_mm >= RAIN_MM).astype(int),
                 weekend=d["is_weekend"].astype(int))
    out = {"n_rows": len(d), "n_days": int(d["date"].nunique()), "rainy_share": float(d["rainy"].mean()),
           "outcome": outcome, "unit": "percentage points" if outcome == "motorcycle_share" else "%"}

    def estimate(df, cols):
        b = _fe_fit(df, cols, ["weekend"] if df["weekend"].nunique() > 1 else [])
        return b

    rng = np.random.default_rng(seed)
    dates = d["date"].drop_duplicates().tolist()
    per_date = {dt: d[d["date"] == dt] for dt in dates}
    for label, cols in {"any_rain": ["rainy"], "light_vs_heavy": ["rain_light", "rain_heavy"]}.items():
        point = estimate(d, cols)
        if point is None:
            out[label] = None
            continue
        boots = {c: [] for c in cols}
        for _ in range(n_boot):
            pick = rng.choice(len(dates), len(dates), replace=True)
            bd = pd.concat([per_date[dates[i]] for i in pick], ignore_index=True)
            b = estimate(bd, cols)
            if b:
                for c in cols:
                    boots[c].append(b[c])
        res = {}
        for c in cols:
            arr = np.array(boots[c])
            pct = to_effect
            res[c] = dict(effect_pct=pct(point[c]),
                          ci_low=pct(np.percentile(arr, 2.5)) if len(arr) > 20 else np.nan,
                          ci_high=pct(np.percentile(arr, 97.5)) if len(arr) > 20 else np.nan,
                          share_boot_negative=float((arr < 0).mean()) if len(arr) else np.nan,
                          n_boot_ok=int(len(arr)))
        out[label] = res
    return out


def rain_confounding(ch: pd.DataFrame):
    """Share of rainy camera-hours by date and by hour: shows how weather is tangled with day and time."""
    d = ok_rows(ch).dropna(subset=["precip_mm"]).assign(rainy=lambda x: x.precip_mm >= RAIN_MM)
    return d.groupby("date")["rainy"].mean(), d.groupby("hour")["rainy"].mean()


def rain_by_hour_profile(ch: pd.DataFrame) -> pd.DataFrame:
    """Relative load (vs the camera's own mean) by hour for dry and rainy hours."""
    d = ok_rows(ch).dropna(subset=["precip_mm"])
    d = d.assign(rel=d["n_vehicles"] / d.groupby("camera_id")["n_vehicles"].transform("mean"),
                 rainy=np.where(d.precip_mm >= RAIN_MM, "rainy", "dry"))
    return d.pivot_table(index="hour", columns="rainy", values="rel", aggfunc="mean").reindex(HOURS)


# ----------------------------------------------------------------------------- unusual hours
def find_anomalies(ch: pd.DataFrame, cam: pd.DataFrame | None = None, z_cut: float = 3.5, top: int = 25) -> pd.DataFrame:
    """Camera-hours far from the usual level of the same camera at the same hour (robust z-score, MAD)."""
    d = ok_rows(ch)
    grp = d.groupby(["camera_id", "hour", "is_weekend"])["n_vehicles"]
    med = grp.transform("median")
    mad = grp.transform(lambda s: np.median(np.abs(s - np.median(s))))
    scale = np.maximum(1.4826 * mad, 0.15 * med + 0.5)               # floor so tiny MADs do not explode
    d = d.assign(expected=med, robust_z=(d["n_vehicles"] - med) / scale)
    d = d[d["robust_z"].abs() >= z_cut].copy()
    d["direction"] = np.where(d.robust_z > 0, "busier than usual", "emptier than usual")
    d = d.reindex(d["robust_z"].abs().sort_values(ascending=False).index).head(top)
    cols = ["camera_id", "date", "hour", "n_vehicles", "expected", "robust_z", "direction", "precip_mm", "n_frames_valid"]
    d = d[[c for c in cols if c in d]]
    if cam is not None and "name_for_display" in cam:
        d = d.merge(cam[["camera_id", "name_for_display"]], on="camera_id", how="left")
    return d.reset_index(drop=True)


# ----------------------------------------------------------------------------- data quality
def coverage_matrix(ch: pd.DataFrame) -> pd.DataFrame:
    """Valid frames per date x hour (all cameras together). Shows the Thursday gap and the empty hour 21."""
    return ch.pivot_table(index="date", columns="hour", values="n_frames_valid", aggfunc="sum").fillna(0)


def bad_frames_by_camera(ch: pd.DataFrame, top: int = 10) -> pd.Series:
    return ch.groupby("camera_id")["n_bad_frames"].sum().sort_values(ascending=False).head(top)



# ----------------------------------------------------------------------------- city-wide view and road "personality"
def relative_load(ch: pd.DataFrame) -> pd.DataFrame:
    """analysis rows with `rel` = vehicles / the camera's own average (1.0 = a normal hour for that camera)."""
    d = ok_rows(ch)
    return d.assign(rel=d["n_vehicles"] / d.groupby("camera_id")["n_vehicles"].transform("mean"))


def citywide_index(ch: pd.DataFrame) -> pd.DataFrame:
    """Date x hour table: the MEDIAN camera's relative load (1.0 = normal). One picture of the whole week."""
    return relative_load(ch).pivot_table(index="date", columns="hour", values="rel", aggfunc="median").reindex(columns=HOURS)


def citywide_deviation(ch: pd.DataFrame) -> pd.DataFrame:
    """Each date-hour compared with the other days of the same kind (weekday / weekend) at that hour, in %.
    Positive = busier than the other days. Needs at least 2 other days of the same kind."""
    idx = citywide_index(ch)
    wk = pd.Series(idx.index.dayofweek >= 5, index=idx.index)
    out = idx.copy() * np.nan
    for kind in (False, True):
        sub = idx[wk == kind]
        for dt in sub.index:
            others = sub.drop(dt)
            if len(others) >= 2:
                out.loc[dt] = (idx.loc[dt] / others.mean() - 1) * 100
    return out


def road_personality(summary: pd.DataFrame, steady_cut: float = 1.35, tilt_cut: float = 0.15,
                     quiet_cut: float = 0.70, busy_cut: float = 0.90) -> pd.DataFrame:
    """Plain-language label for each camera from two easy-to-check numbers (cut-offs are our own, stated in the report):
    rush pattern  : steady all day (peak < 1.35x own average) / morning rush / evening rush / both rushes
    weekend habit : quiet on weekends (< 70% of weekday) / somewhat quieter / busy all week (>= 90%)"""
    s = summary.copy()
    tilt = np.log(s["am_ratio"] / s["pm_ratio"])
    s["rush_pattern"] = np.select([s["peak_ratio"] < steady_cut, tilt > tilt_cut, tilt < -tilt_cut],
                                  ["Steady all day", "Morning rush", "Evening rush"], default="Both rushes")
    s["weekend_habit"] = np.select([s["weekend_ratio"] < quiet_cut, s["weekend_ratio"] >= busy_cut],
                                   ["Quiet on weekends", "Busy all week"], default="Somewhat quieter on weekends")
    s["personality"] = s["rush_pattern"] + " | " + s["weekend_habit"]
    return s


def motorcycle_rush_effect(ch: pd.DataFrame) -> dict:
    """Is the motorcycle share higher in rush hours (7-9, 17-19) than at midday (11-15)? Weekdays, paired by camera."""
    from scipy import stats
    d = ok_rows(ch)
    d = d[~d["is_weekend"]]
    w = d["n_frames_valid"]
    d = d.assign(_veh=d["n_vehicles"] * w, _mc=d["n_motorcycle"] * w)
    d["slot"] = np.select([d.hour.isin([7, 8, 9, 17, 18, 19]), d.hour.isin([11, 12, 13, 14, 15])], ["rush", "midday"], default="other")
    t = d[d.slot != "other"].groupby(["camera_id", "slot"])[["_veh", "_mc"]].sum()
    share = (t["_mc"] / t["_veh"]).unstack().dropna()
    diff = (share["rush"] - share["midday"]) * 100
    p = float(stats.wilcoxon(diff).pvalue) if len(diff) >= 8 else np.nan
    return dict(n_cameras=len(diff), median_diff_points=float(diff.median()), share_of_cameras_higher_at_rush=float((diff > 0).mean()),
                wilcoxon_p=p, rush_share=float(share["rush"].median()), midday_share=float(share["midday"].median()))


def dropout_report(ch: pd.DataFrame) -> pd.DataFrame:
    """Camera-days that lost hours to suspected dropouts (check these images before trusting the rule)."""
    if "dropout" not in ch:
        return pd.DataFrame()
    r = ch[ch["dropout"]].groupby(["camera_id", "date"]).agg(hours_removed=("hour", "size"), first_hour=("hour", "min"), last_hour=("hour", "max")).reset_index()
    return r.sort_values("hours_removed", ascending=False)


# ----------------------------------------------------------------------------- reliability badge and areas
def add_reliability(ch: pd.DataFrame) -> pd.DataFrame:
    """Plain-language DATA RELIABILITY for every camera-hour (High / Medium / Low) with a reason.

    This describes how much to trust the reading from the picture and the data we have; it is NOT a measured accuracy
    for that camera (accuracy was only measured on 100 labelled test images from 20 cameras).
    Low   : suspected dropout, too few valid frames (< 4), or a much blurrier picture than the camera's norm (< 50%)
    Medium: twilight/night picture, some bad frames, somewhat blurry (< 80% of norm), or heavy rain (>= 1 mm)
    High  : otherwise"""
    d = ch.copy()
    norm = d[d["analysis_ok"]].groupby("camera_id")["sharpness"].median().rename("_sharp_norm")
    d = d.merge(norm, on="camera_id", how="left")
    sr = d["sharpness"] / d["_sharp_norm"]
    dropout = d["dropout"] if "dropout" in d else pd.Series(False, index=d.index)
    low_rules = [(dropout, "Camera feed looked stuck or empty"), (d["n_frames_valid"] < 4, "Too few usable pictures this hour"),
                 (sr < 0.5, "Picture much blurrier than usual")]
    med_rules = [(d["period"].isin(["night"]), "Night picture: the detector misses more vehicles"),
                 (d["period"].isin(["twilight"]), "Low light: the detector misses more vehicles"),
                 (d["n_bad_frames"] > 0, "Some pictures were unusable"), (sr < 0.8, "Picture a little blurry"),
                 (d["precip_mm"].fillna(0) >= 1, "Heavy rain: glare and reflections")]
    level = pd.Series("High", index=d.index); reason = pd.Series("Clear picture, enough data", index=d.index)
    for cond, text in reversed(med_rules):
        level = level.mask(cond, "Medium"); reason = reason.mask(cond, text)
    for cond, text in reversed(low_rules):
        level = level.mask(cond, "Low"); reason = reason.mask(cond, text)
    d["reliability"], d["reliability_reason"] = level, reason
    return d.drop(columns="_sharp_norm")


def assign_areas(cam: pd.DataFrame, min_cams: int = 1) -> pd.DataFrame:
    """area = district. Every district stands alone (min_cams=1); a missing district becomes 'Unknown district'.
    With min_cams > 1, smaller districts are merged into 'Other districts'."""
    c = cam.copy()
    n = c["district"].map(c["district"].value_counts())
    c["area"] = np.where(c["district"].isna(), "Unknown district", np.where(n < min_cams, "Other districts", c["district"]))
    return c


def area_profile(ch: pd.DataFrame, cam: pd.DataFrame, area: str, weekend: bool = False) -> pd.DataFrame:
    """Hourly typical load of an area (1.0 = the cameras' own average), plus the number of cameras behind it."""
    ids = cam.loc[cam["area"] == area, "camera_id"]
    d = relative_load(ch)
    d = d[d["camera_id"].isin(ids) & (d["is_weekend"] == weekend)]
    g = d.groupby("hour")
    return pd.DataFrame({"load": g["rel"].mean(), "cameras": g["camera_id"].nunique()}).reindex(HOURS)


def area_table(summary: pd.DataFrame) -> pd.DataFrame:
    """One row per area from the per-camera summary (needs `area` column): size, rush, weekend, motorcycle share."""
    g = summary.groupby("area")
    t = pd.DataFrame({"cameras": g.size(), "peak_ratio": g["peak_ratio"].median(), "weekend_ratio": g["weekend_ratio"].median(),
                      "motorcycle_share": g["motorcycle_share"].median(), "am_ratio": g["am_ratio"].median(), "pm_ratio": g["pm_ratio"].median()})
    t["rush"] = np.where(t["peak_ratio"] < 1.35, "Steady all day", np.where(np.log(t.am_ratio / t.pm_ratio) > 0.15, "Morning rush",
                         np.where(np.log(t.am_ratio / t.pm_ratio) < -0.15, "Evening rush", "Both rushes")))
    return t.reset_index().sort_values("cameras", ascending=False)


# ----------------------------------------------------------------------------- helpers for the app (map, curves, badges)
BANDS = [("Quiet", 0.0, 0.7, "#cfe2f7"), ("Normal", 0.7, 1.2, "#7fb2e5"), ("Busy", 1.2, 1.6, "#257de0"), ("Very busy", 1.6, 1e9, "#082f6b")]
RELIABILITY_COLORS = {"High": "#0aac23", "Medium": "#f2a600", "Low": "#ec4647", "No data": "#9c9c9c"}


def band_of(rel: float) -> str:
    """Plain word for how busy an hour is compared with that camera's own average hour (1.0)."""
    if rel != rel:
        return "No data"
    for name, lo, hi, _ in BANDS:
        if lo <= rel < hi:
            return name
    return "No data"


def band_color(name: str) -> str:
    return {b[0]: b[3] for b in BANDS}.get(name, "#bdbdbd")


def map_snapshot(ch_rel: pd.DataFrame, cam: pd.DataFrame, mode: str = "weekday", day=None, hour: int = 8) -> pd.DataFrame:
    """One row per camera for the map. ch_rel = camera-hour table after add_reliability().
    mode: 'weekday' / 'weekend' (typical, averaged over those days) or 'day' (a specific date)."""
    ok = ch_rel[ch_rel["analysis_ok"]]
    base = ok.groupby("camera_id")["n_vehicles"].mean().rename("base")
    sel = ch_rel[ch_rel["hour"] == hour]
    if mode == "weekday":
        sel = sel[~sel["is_weekend"]]
    elif mode == "weekend":
        sel = sel[sel["is_weekend"]]
    else:
        sel = sel[sel["date"] == pd.Timestamp(day)]
    rows = []
    for cid, g in sel.groupby("camera_id"):
        g_ok = g[g["analysis_ok"]]
        load = g_ok["n_vehicles"].mean() / base.get(cid, np.nan) if len(g_ok) else np.nan
        hi, lo = (g["reliability"] == "High").mean(), (g["reliability"] == "Low").mean()
        level = "High" if hi >= 0.6 else ("Low" if lo >= 0.4 else "Medium")
        notes = g.loc[g["reliability"] != "High", "reliability_reason"]
        reason = notes.mode().iloc[0] if len(notes) and level != "High" else "Clear picture, enough data"
        n_rain = int((g["precip_mm"].fillna(0) >= RAIN_MM).sum())
        rows.append(dict(camera_id=cid, load=load, n_days=len(g), reliability=level, reliability_reason=reason,
                         rain_mm=g["precip_mm"].mean(), rainy_days=n_rain, temp=g["temperature_2m"].mean()))
    cols = ["camera_id", "load", "n_days", "reliability", "reliability_reason", "rain_mm", "rainy_days", "temp"]
    out = cam.merge(pd.DataFrame(rows, columns=cols), on="camera_id", how="left")
    out["band"] = out["load"].map(band_of)
    out["reliability"] = out["reliability"].fillna("No data")
    return out


def weather_text(row, mode: str) -> str:
    if row.get("n_days", 0) != row.get("n_days", 0) or not row.get("n_days"):
        return "No weather data"
    t = "" if row["temp"] != row["temp"] else f", {row['temp']:.0f} C"
    if mode == "day":
        return ("Raining" if row["rainy_days"] else "Dry") + (f" ({row['rain_mm']:.1f} mm in that hour)" if row["rainy_days"] else "") + t
    return f"Rained on {int(row['rainy_days'])} of {int(row['n_days'])} days at this hour{t}"


def daily_curve(ch: pd.DataFrame, camera_id: int, day) -> pd.DataFrame:
    """Hour table for one camera: its typical weekday, typical weekend and one chosen day (vehicles per picture)."""
    d = ok_rows(ch)
    d = d[d["camera_id"] == camera_id]
    out = pd.DataFrame(index=HOURS)
    out["typical weekday"] = d[~d["is_weekend"]].groupby("hour")["n_vehicles"].mean()
    out["typical weekend"] = d[d["is_weekend"]].groupby("hour")["n_vehicles"].mean()
    out["chosen day"] = d[d["date"] == pd.Timestamp(day)].set_index("hour")["n_vehicles"]
    out["rain_mm"] = ch[(ch["camera_id"] == camera_id) & (ch["date"] == pd.Timestamp(day))].set_index("hour")["precip_mm"]
    return out


def reliability_strip(ch_rel: pd.DataFrame, camera_id: int, day) -> pd.DataFrame:
    d = ch_rel[(ch_rel["camera_id"] == camera_id) & (ch_rel["date"] == pd.Timestamp(day))].set_index("hour")
    return d[["reliability", "reliability_reason"]].reindex(HOURS).fillna({"reliability": "No data", "reliability_reason": "No pictures"})


def calm_hour(profile: pd.DataFrame, lo: int = 9, hi: int = 16):
    """Calmest daytime hour (9-16) and busiest hour (6-20) of an area profile (column 'load')."""
    day = profile.loc[lo:hi, "load"].dropna()
    return (int(day.idxmin()) if len(day) else None), (int(profile["load"].idxmax()) if profile["load"].notna().any() else None)

# ----------------------------------------------------------------------------- plots (matplotlib, minimal and colour-safe)
def _style(ax, title=None, xlabel=None, ylabel=None):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors="#666666")
    if title:
        ax.set_title(title, loc="left", fontsize=11, color="#191919")
    if xlabel:
        ax.set_xlabel(xlabel, color="#666666")
    if ylabel:
        ax.set_ylabel(ylabel, color="#666666")
    return ax


def fig_cluster_profiles(res: dict):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7.5, 4))
    counts = res["labels"].value_counts()
    for i, row in res["centers"].iterrows():
        ax.plot(row.index, row.values, color=PALETTE[i], lw=2.2, label=f"{res['names'][i]} ({counts[i]} cameras)")
    ax.axhline(1, color="#9c9c9c", lw=0.8, ls="--")
    ax.set_xticks(HOURS)
    ax.legend(frameon=False, fontsize=9)
    return _style(ax, "Typical weekday rhythm of each camera group", "Hour of day (Bangkok time)", "Traffic relative to the camera's own average").figure


def fig_cluster_pca(res: dict):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5.5, 4))
    for i in sorted(res["centers"].index):
        m = res["labels"] == i
        ax.scatter(res["pca"].loc[m, "pc1"], res["pca"].loc[m, "pc2"], s=36, color=PALETTE[i], edgecolor="white", linewidth=1, label=res["names"][i])
    ax.legend(frameon=False, fontsize=8)
    return _style(ax, "Cameras in profile space (PCA)", f"PC1 ({res['pca_var'][0]:.0%})", f"PC2 ({res['pca_var'][1]:.0%})").figure


def fig_groups(table: pd.DataFrame, group: str, value_label: str, title: str):
    import matplotlib.pyplot as plt
    t = table.sort_values("mean", ascending=False)
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.bar(t[group].astype(str), t["mean"] * 100, color=PALETTE[0], width=0.55)
    for x, (m, n) in enumerate(zip(t["mean"], t["n"])):
        ax.text(x, m * 100 + 0.8, f"{m:.0%}\nn={n}", ha="center", fontsize=8, color="#666666")
    return _style(ax, title, None, value_label).figure


def fig_weather(eff: dict, daily_rain=None):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 3.2))
    res = (eff.get("light_vs_heavy") or {})
    labels, mids, lo, hi = [], [], [], []
    for key, lab in (("rain_light", "Light rain (0.1-1 mm)"), ("rain_heavy", "Heavier rain (>= 1 mm)")):
        if key in res:
            labels.append(lab); mids.append(res[key]["effect_pct"]); lo.append(res[key]["ci_low"]); hi.append(res[key]["ci_high"])
    y = np.arange(len(labels))
    ax.hlines(y, lo, hi, color="#666666", lw=2)
    ax.scatter(mids, y, s=60, color=PALETTE[0], zorder=3, edgecolor="white", linewidth=1.5)
    ax.axvline(0, color="#9c9c9c", lw=1)
    ax.set_yticks(y); ax.set_yticklabels(labels)
    return _style(ax, "Change in vehicles seen vs dry hours (same camera, same hour)", "% change, 95% interval (bootstrap over days)").figure


def fig_coverage(cov: pd.DataFrame):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 3.2))
    im = ax.imshow(cov.values, aspect="auto", cmap="Blues")
    ax.set_xticks(range(len(cov.columns))); ax.set_xticklabels(cov.columns)
    ax.set_yticks(range(len(cov.index))); ax.set_yticklabels([d.strftime("%a %d %b") for d in cov.index])
    fig.colorbar(im, ax=ax, label="valid frames (all cameras)")
    ax.set_title("Data coverage by day and hour", loc="left", fontsize=11)
    ax.set_xlabel("Hour of day")
    return fig


def fig_citywide(idx: pd.DataFrame):
    """Week at a glance: median camera's load by day and hour (1.0 = normal for that camera)."""
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 3.4))
    im = ax.imshow(idx.values, aspect="auto", cmap="Blues", vmin=0.4, vmax=max(1.6, np.nanmax(idx.values)))
    ax.set_xticks(range(len(idx.columns))); ax.set_xticklabels(idx.columns)
    ax.set_yticks(range(len(idx.index))); ax.set_yticklabels([d.strftime("%a %d %b") for d in idx.index])
    fig.colorbar(im, ax=ax, label="1.0 = a normal hour")
    ax.set_title("Bangkok's week at a glance (darker = busier)", loc="left", fontsize=11)
    ax.set_xlabel("Hour of day")
    return fig
