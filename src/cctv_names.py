"""Camera display names: fix junk, wrong and missing English names in the source (cctv_info.csv).

Problems found by reading all 100 rows against the Thai names and coordinates:
  - placeholder text ("connect BMAcctv"), empty names, and "0" as detail;
  - English names that do not match the Thai name (e.g. camera 1188);
  - two cameras with the same English name but different Thai names (432 / 619);
  - small typos ("Juncion", "Intersection Intersection", stray "17/5000 ").
`display_name(camera_id, current_name)` returns the cleaned name; `build_table(info)` writes the audit table.
"""
from __future__ import annotations

import re

import pandas as pd

# Hand-checked from the Thai name (and detail), coordinates, and the neighbouring cameras.
OVERRIDES = {
    915: "Wongwian Yai (roundabout)",
    939: "Mahatthai Intersection",
    913: "S.A.B. Intersection",
    938: "Ramkhamhaeng - Rama 9",
    1188: "Phutthamonthon Sai 2 Road (crossing)",
    529: "Phutthamonthon Sai 2 Road (inbound)",
    432: "Samyan Intersection",
    619: "Henri Dunant Intersection",
    1589: "Maen Si Intersection",
    1368: "Panichayakan Intersection (Rama 6 Road side)",
    546: "Panichayakan Intersection (Phitsanulok Road side)",
    572: "Borommaratchachonnani elevated parallel road (towards Taling Chan)",
    1362: "Samsen Intersection",
    500: "Mit Samphan Intersection",
    542: "Lang Suan Intersection",
    277: "Victory Monument (Phayathai Road side)",
}

JUNK = ("connect bmacctv", "nan", "0", "")


def clean_text(s) -> str:
    s = "" if s is None or (isinstance(s, float) and s != s) else str(s)
    s = re.sub(r"^\s*\d+/\d+\s+", "", s)                     # stray "17/5000 "
    s = re.sub(r"\bIntersection\s+Intersection\b", "Intersection", s)
    s = s.replace("Juncion", "Junction").replace("Junction", "Intersection")
    return re.sub(r"\s+", " ", s).strip()


def display_name(camera_id: int, current) -> str:
    if int(camera_id) in OVERRIDES:
        return OVERRIDES[int(camera_id)]
    c = clean_text(current)
    return c if c.lower() not in JUNK else f"Camera {int(camera_id)}"


def apply(cam: pd.DataFrame) -> pd.DataFrame:
    """Replace name_for_display in a camera table (needs camera_id; uses name_for_display or name_en as the starting point)."""
    cam = cam.copy()
    base = cam["name_for_display"] if "name_for_display" in cam else cam.get("name_en", pd.Series(index=cam.index, dtype=object))
    cam["name_for_display"] = [display_name(i, n) for i, n in zip(cam["camera_id"], base)]
    return cam


def build_table(info: pd.DataFrame) -> pd.DataFrame:
    """Audit table: one row per camera with the original name, the cleaned name and why it changed."""
    rows = []
    for r in info.itertuples():
        orig = "" if pd.isna(r.location_en) else str(r.location_en)
        new = display_name(r.camera_id, orig)
        if r.camera_id in OVERRIDES:
            src = "hand-checked from the Thai name" if (orig.lower() in JUNK or True) else ""
        elif new != orig.strip():
            src = "cleaned (typo or placeholder)"
        else:
            src = "original"
        rows.append({"camera_id": r.camera_id, "name_th": r.location, "name_en_original": orig, "name_for_display": new,
                     "name_source": src, "latitude": r.latitude, "longitude": r.longitude})
    return pd.DataFrame(rows)
