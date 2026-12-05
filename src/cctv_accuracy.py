"""Detector accuracy by condition (hypothesis H4), from the hand-labelled TEST images only.

Matching logic is the same as notebook 03 (IoU >= 0.5, each labelled box matched once, class-specific thresholds).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

IOU = 0.5


def match_dets(d: pd.DataFrame, g: pd.DataFrame, iou: float = IOU) -> pd.DataFrame:
    """Mark each detection as true positive (tp) or not. Columns needed: image_id, class_id, conf, x1n, y1n, x2n, y2n."""
    d = d.sort_values("conf", ascending=False).reset_index(drop=True)
    groups = {k: v[["x1n", "y1n", "x2n", "y2n"]].to_numpy() for k, v in g.groupby(["image_id", "class_id"])}
    used, tp = {}, np.zeros(len(d), bool)
    keys = list(zip(d.image_id, d.class_id.astype(int)))
    boxes = d[["x1n", "y1n", "x2n", "y2n"]].to_numpy()
    for i, (key, b) in enumerate(zip(keys, boxes)):
        gb = groups.get(key)
        if gb is None:
            continue
        m = used.setdefault(key, np.zeros(len(gb), bool))
        iw = np.clip(np.minimum(b[2], gb[:, 2]) - np.maximum(b[0], gb[:, 0]), 0, None)
        ih = np.clip(np.minimum(b[3], gb[:, 3]) - np.maximum(b[1], gb[:, 1]), 0, None)
        inter = iw * ih
        u = (b[2] - b[0]) * (b[3] - b[1]) + (gb[:, 2] - gb[:, 0]) * (gb[:, 3] - gb[:, 1]) - inter + 1e-12
        o = inter / u
        o[m] = -1
        j = int(o.argmax())
        if o[j] >= iou:
            tp[i] = True
            m[j] = True
    d["tp"] = tp
    return d


def per_image(d: pd.DataFrame, g: pd.DataFrame, ids: list[str], thr: dict[int, float]) -> pd.DataFrame:
    """Per image: labelled vehicles (gt_n), detected vehicles at the tuned thresholds (pred_n), correct detections (tp_n)."""
    d = d[d.image_id.isin(ids)]
    keep = d.conf >= d.class_id.astype(int).map(thr).fillna(0.25)
    d = d[keep]
    out = pd.DataFrame(index=pd.Index(ids, name="image_id"))
    out["gt_n"] = g[g.image_id.isin(ids)].groupby("image_id").size().reindex(ids, fill_value=0)
    out["pred_n"] = d.groupby("image_id").size().reindex(ids, fill_value=0)
    out["tp_n"] = d[d.tp].groupby("image_id").size().reindex(ids, fill_value=0)
    return out


def _stats(x: pd.DataFrame) -> dict:
    gt, pr, tp = x.gt_n.sum(), x.pred_n.sum(), x.tp_n.sum()
    return dict(recall=tp / gt if gt else np.nan, precision=tp / pr if pr else np.nan,
                count_bias_pct=(pr - gt) / gt * 100 if gt else np.nan)


def group_report(df: pd.DataFrame, col: str, n_boot: int = 2000, seed: int = 0) -> pd.DataFrame:
    """Recall, precision and count bias per group with 95% bootstrap intervals (images are resampled)."""
    rng = np.random.default_rng(seed)
    rows = []
    for name, x in df.groupby(col):
        base = _stats(x)
        boots = [_stats(x.iloc[rng.integers(0, len(x), len(x))]) for _ in range(n_boot)]
        row = dict(group=name, images=len(x), labelled_vehicles=int(x.gt_n.sum()), **base)
        for k in ("recall", "count_bias_pct"):
            arr = np.array([b[k] for b in boots], dtype=float)
            row[f"{k}_lo"], row[f"{k}_hi"] = np.nanpercentile(arr, 2.5), np.nanpercentile(arr, 97.5)
        rows.append(row)
    return pd.DataFrame(rows)


def contrast(df: pd.DataFrame, col: str, worse: str, better: str, metric: str = "recall", n_boot: int = 4000, seed: int = 0) -> dict:
    """Difference (better - worse) in `metric` with a bootstrap interval, and a plain verdict for the hypothesis
    'the detector is worse in `worse` than in `better`'."""
    rng = np.random.default_rng(seed)
    a, b = df[df[col] == worse], df[df[col] == better]
    if len(a) < 5 or len(b) < 5:
        return dict(verdict="unclear: too few images", diff=np.nan, lo=np.nan, hi=np.nan, n_worse=len(a), n_better=len(b))
    point = _stats(b)[metric] - _stats(a)[metric]
    boots = np.array([_stats(b.iloc[rng.integers(0, len(b), len(b))])[metric] - _stats(a.iloc[rng.integers(0, len(a), len(a))])[metric]
                      for _ in range(n_boot)], dtype=float)
    lo, hi = np.nanpercentile(boots, 2.5), np.nanpercentile(boots, 97.5)
    verdict = "supported" if lo > 0 else ("not supported (the opposite is more likely)" if hi < 0 else "unclear: the interval includes no difference")
    return dict(verdict=verdict, diff=float(point), lo=float(lo), hi=float(hi), n_worse=len(a), n_better=len(b))
