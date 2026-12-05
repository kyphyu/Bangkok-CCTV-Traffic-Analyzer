"""Bangkok traffic guide (Streamlit): a typical week of traffic read from CCTV pictures.

Run from the repository root:   streamlit run app/streamlit_app.py
Data (made by the notebooks): data/master_camera_hour.csv, data/master_camera.csv
Optional (notebook 09):        data/hypothesis_verdicts.csv, data/accuracy_by_condition.csv
Optional example pictures:     app/assets/examples/<camera_id>_busy.jpg and _calm.jpg
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import cctv_analysis as ca  # noqa: E402
import cctv_charts as cc  # noqa: E402
import cctv_names as cn  # noqa: E402
import importlib  # noqa: E402

for _m in (cc, cn):          # Streamlit Cloud can keep an old copy of an imported file in memory after a push; reload it
    importlib.reload(_m)


if not hasattr(cc, "add_hr"):
    st.error("src/cctv_charts.py on GitHub is an older version than app/streamlit_app.py (it has no add_hr). "
             "Replace src/cctv_charts.py with the latest file, push, then reboot the app.")
    st.stop()

DATA = Path(os.environ.get("CCTV_DATA", ROOT / "data"))
EXAMPLES = ROOT / "app" / "assets" / "examples"
st.set_page_config(page_title="Bangkok traffic guide", layout="wide")

PERIOD = "one week, 25-31 Aug 2026"
BUSY_HELP = "1.0 means a normal hour for that road. 2.0 means twice as many vehicles as usual."


# ----------------------------------------------------------------------------- data
@st.cache_data(show_spinner="Loading data...")
def load():
    ch, cam = ca.load_master(DATA)
    cam = cn.apply(cam)                      # fixes junk / wrong English camera names
    cam = ca.assign_areas(cam)
    cam["full_name"] = ca.full_name(cam)
    cam["label"] = ca.camera_label(cam)
    ch_rel = ca.add_reliability(ch)
    summ = ca.road_personality(ca.camera_summary(ch, cam))
    return ch, cam, ch_rel, summ


@st.cache_data(show_spinner="Comparing rainy and dry hours...")
def rain_effect(outcome):
    ch, *_ = load()
    return ca.weather_effect(ch, n_boot=300, outcome=outcome)["any_rain"]["rainy"]


@st.cache_data
def optional_csv(name):
    p = DATA / name
    return pd.read_csv(p, encoding="utf-8-sig") if p.exists() else None


def hhmm(h):
    return f"{int(h):02d}:00"


def day_name(d):
    return pd.Timestamp(d).strftime("%a %d %b")


if not (DATA / "master_camera_hour.csv").exists():
    st.error(f"No data found in {DATA}. Copy master_camera_hour.csv and master_camera.csv into the data/ folder.")
    st.stop()

ch, cam, ch_rel, summ = load()
ok = ca.ok_rows(ch)
dates = sorted(ok["date"].dt.date.unique())

st.markdown("<style>div[data-baseweb='select'] div {white-space: normal !important;} ul[role='listbox'] li {white-space: normal !important; height: auto !important;}</style>",
            unsafe_allow_html=True)       # long camera names wrap instead of being cut off
def guide():
    """Plain-words legend for the traffic words and the road labels (shown on the district and camera pages)."""
    with st.expander("What do the traffic words and road labels mean?"):
        st.markdown("**Traffic words** compare an hour with that road's own average hour:\n"
                    "- **Quiet**: under 0.7x (clearly fewer vehicles than usual)\n"
                    "- **Normal**: 0.7x to 1.2x\n"
                    "- **Busy**: 1.2x to 1.6x\n"
                    "- **Very busy**: above 1.6x (more than one and a half times usual)\n\n"
                    "**Rush pattern**: *Steady all day* = the busiest hour is under 1.35x normal. *Morning rush* / *Evening rush* = the peak leans clearly to one side of the day. "
                    "*Both rushes* = busy in the morning and the evening.\n\n"
                    "**Weekend habit**: *Quiet on weekends* = under 70% of weekday traffic; *Somewhat quieter* = 70-90%; *Busy all week* = 90% or more.")


PAGES = ["Overview", "Traffic Map", "Districts", "Camera Explorer", "Can You Trust This?"]
page = st.sidebar.radio("Go to", PAGES)
st.sidebar.caption(f"Based on {PERIOD}, 100 cameras, 06:00-20:59. It rained a little on every day (heaviest Fri-Sat), so this is one week's pattern, not live traffic.")


# ----------------------------------------------------------------------------- pages
if page == "Overview":
    st.title("Bangkok traffic, read from 61,000 camera pictures")
    st.write(f"We turned pictures from 100 city traffic cameras ({PERIOD}) into counts of cars, motorcycles and heavy vehicles, "
             "then asked: when is each road busy, how do weekends differ, and does rain change anything?")
    pics = int(ok["n_frames_valid"].sum())
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Cameras", ok["camera_id"].nunique())
    c2.metric("Pictures analysed", f"{pics:,}")
    c3.metric("Rush hour vs a normal hour", f"{summ['peak_ratio'].median():.1f}x", help="Median over cameras: the busiest weekday hour compared with that road's average hour.")
    c4.metric("Weekend traffic vs weekday", f"{summ['weekend_ratio'].median():.0%}", help="Median over cameras. Weekend = Sat 29 and Sun 30 Aug.")

    st.subheader("The week at a glance")
    idx = ca.citywide_index(ch)
    st.vega_lite_chart(cc.wide_to_long(idx, "load"), cc.heat_week([d.strftime("%a %d %b") for d in idx.index]), width="stretch")
    st.caption("Each square is the typical camera in that hour. Darker means busier than that road's normal.")

    st.subheader("What we found")
    rush = ca.motorcycle_rush_effect(ch)
    eff = rain_effect("n_vehicles")
    quiet = summ.sort_values("weekend_ratio").iloc[0]
    steady = summ.sort_values("weekend_ratio", ascending=False).iloc[0]
    rain_txt = ("We could not tell. Rainy and dry hours looked alike (change between {lo:+.0f}% and {hi:+.0f}%)."
                if eff["ci_low"] < 0 < eff["ci_high"] else "Rainy hours had {m:+.0f}% vehicles than dry ones.").format(lo=eff["ci_low"], hi=eff["ci_high"], m=eff["effect_pct"])
    cards = [
        ("Rush hours are sharp", f"On the typical road the busiest weekday hour has about {summ['peak_ratio'].median():.1f}x the vehicles of a normal hour; the sharpest roads reach {summ['peak_ratio'].max():.1f}x.", "Solid"),
        ("Weekends are lighter, but not everywhere", f"Overall weekend traffic is {summ['weekend_ratio'].median():.0%} of weekday traffic. It drops most on road {int(quiet.camera_id)} ({quiet.weekend_ratio:.0%}) and hardly at all on road {int(steady.camera_id)} ({steady.weekend_ratio:.0%}). Saturday was also one of the wettest days, so weekend and weather are mixed.", "Solid, with a caveat"),
        ("Rain and traffic", rain_txt + " Only about 1 hour in 5 had real rain (1 mm or more), mostly around midday, and it fell on just a few days (Friday and Saturday most), so rain and day of the week are mixed together. One week is too short for a firmer answer.", "Unclear"),
        ("Motorcycles at rush hour", f"Motorcycles are {rush['median_diff_points']:+.1f} points of the vehicles at rush hours compared with midday (higher in {rush['share_of_cameras_higher_at_rush']:.0%} of cameras). The detector misses some motorcycles, so read it as 'at least'.", "Fairly solid"),
    ]
    cols = st.columns(2)
    for i, (title, body, sure) in enumerate(cards):
        with cols[i % 2]:
            st.markdown(f"**{title}**  \n{body}  \n*How sure: {sure}*")
    with st.expander("How was this made?"):
        st.markdown("1. **Collect:** about 61,000 pictures from 100 city cameras, one every ~10 minutes.\n"
                    "2. **Clean:** remove blank or frozen pictures and camera dropouts.\n"
                    "3. **Count:** a vehicle detector (YOLO), trained further on 300 pictures we labelled by hand, counts cars, motorcycles and heavy vehicles.\n"
                    "4. **Add context:** road type and stations from OpenStreetMap, hourly weather from Open-Meteo.\n"
                    "5. **Compare:** each camera is compared with *itself* (the same road at the same hour), because cameras look at very different views.")

elif page == "Traffic Map":
    st.title("Traffic Map")
    st.write("Pick a time. Each dot is a camera. The colour shows how busy it is compared with **that road's own normal**, "
             "and the ring shows how much to trust the reading. Hover a dot for details.")
    c1, c2, c3 = st.columns([2, 2, 3])
    with c1:
        mode = st.radio("Which day?", ["Typical weekday", "Typical weekend", "A specific day"],
                        help="Typical weekday = the average of Tue 25, Wed 26, Thu 27, Fri 28 and Mon 31 Aug at the chosen hour. "
                             "Typical weekend = the average of Sat 29 and Sun 30 Aug.")
    with c2:
        day = st.selectbox("Day", dates, format_func=day_name) if mode == "A specific day" else None
    with c3:
        hour = st.select_slider("Time of day", options=ca.HOURS, value=8, format_func=hhmm)
    with st.expander("How is 'typical' worked out?"):
        st.markdown("For each camera we take the vehicles seen per picture in the chosen hour, average them over the weekdays (or the two weekend days), "
                    "and divide by that camera's average over the whole week. So 1.0x = a normal hour for that road, 2.0x = twice as busy as usual.\n\n"
                    "Quiet is below 0.7x, Normal 0.7-1.2x, Busy 1.2-1.6x, Very busy above 1.6x. Hours with fewer than 4 usable pictures, and camera dropouts, are left out.")
    f1, f2 = st.columns([3, 2])
    districts = sorted(cam["area"].unique())
    with f1:
        if hasattr(st, "pills"):
            picked = st.pills("Districts (choose none to show all)", districts, selection_mode="multi") or []
        else:
            picked = st.multiselect("Districts (choose none to show all)", districts, default=[])
        if picked:
            st.caption(f"Showing {len(picked)} district{'s' if len(picked) != 1 else ''}: " + ", ".join(picked))
    with f2:
        only_high = st.checkbox("Reliable readings only", value=False, help="Only show cameras whose reading has High data trust at this time.")
        hide_empty = st.checkbox("Hide cameras with no data", value=True)

    key = {"Typical weekday": "weekday", "Typical weekend": "weekend", "A specific day": "day"}[mode]
    snap0 = ca.map_snapshot(ch_rel, cam, key, day, hour)
    snap = snap0
    if picked:
        snap = snap[snap["area"].isin(picked)]
    if only_high:
        snap = snap[snap["reliability"] == "High"]
    if hide_empty:
        snap = snap[snap["band"] != "No data"]
    if snap.empty:
        if (snap0["band"] != "No data").sum() == 0:
            thu = (key == "day" and pd.Timestamp(day).dayofweek == 3 and hour <= 8)
            st.warning("There are no pictures for this day and time." + (" Thursday 27 Aug 06:00-08:50 is mostly missing from the source data." if thu else ""))
        elif only_high:
            st.warning("No camera has a reliable (High) reading with these choices. Untick 'Reliable readings only' or choose another time.")
        else:
            st.warning("No cameras match the districts you chose at this time.")
    else:
        import pydeck as pdk

        def rgb(h):
            h = h.lstrip("#")
            return [int(h[i:i + 2], 16) for i in (0, 2, 4)]

        radius = {"Quiet": 180, "Normal": 240, "Busy": 320, "Very busy": 420, "No data": 150}
        m = snap.copy()
        m["fill"] = m["band"].map(lambda b: rgb(ca.band_color(b)) + [215])
        m["ring"] = m["reliability"].map(lambda r: rgb(ca.RELIABILITY_COLORS.get(r, "#9c9c9c")) + [255])
        m["radius"] = m["band"].map(radius)
        m["busy_text"] = [f"{b}" + ("" if l != l else f" ({l:.1f}x its normal)") for b, l in zip(m["band"], m["load"])]
        m["weather_text"] = [ca.weather_text(r, key) for _, r in m.iterrows()]
        m["trust_text"] = [f"{r}: {w}" for r, w in zip(m["reliability"], m["reliability_reason"].fillna(""))]
        m["name"] = m["full_name"]
        data = m[["name", "area", "lat", "lon", "fill", "ring", "radius", "busy_text", "weather_text", "trust_text"]]
        layer = pdk.Layer("ScatterplotLayer", data=data, get_position="[lon, lat]", get_fill_color="fill", get_line_color="ring",
                          get_radius="radius", pickable=True, stroked=True, line_width_min_pixels=3, radius_min_pixels=5)
        tip = {"html": "<b>{name}</b><br/>District: {area}<br/>Traffic: {busy_text}<br/>Weather: {weather_text}<br/>Data trust: {trust_text}",
               "style": {"backgroundColor": "white", "color": "#191919", "fontSize": "12px", "maxWidth": "320px", "whiteSpace": "normal"}}
        deck = pdk.Deck(layers=[layer], initial_view_state=pdk.ViewState(latitude=13.76, longitude=100.54, zoom=10.2),
                        tooltip=tip, map_provider="carto", map_style="light")
        st.pydeck_chart(deck)
        sw = " ".join(f"<span style='display:inline-block;width:12px;height:12px;border-radius:6px;background:{c};border:1px solid #888'></span> {n} ({('under ' + format(hi, 'g') + 'x') if lo == 0 else ('above ' + format(lo, 'g') + 'x') if hi > 100 else (format(lo, 'g') + '-' + format(hi, 'g') + 'x')})&nbsp;&nbsp;" for n, lo, hi, c in ca.BANDS)
        ring = " ".join(f"<span style='display:inline-block;width:12px;height:12px;border-radius:6px;border:3px solid {c}'></span> {n}&nbsp;&nbsp;" for n, c in ca.RELIABILITY_COLORS.items() if n != "No data")
        st.markdown(f"**Fill = how busy:** {sw}<br/>**Ring = how much to trust it:** {ring}", unsafe_allow_html=True)
        st.caption(BUSY_HELP + " A dot's colour says how busy a road is for itself, so a quiet side street can be 'Very busy' for that street. Cameras look at very different views, so we do not compare raw counts between cameras.")
        top = snap.dropna(subset=["load"]).sort_values("load", ascending=False).head(5)
        st.markdown("**Busiest at this time (compared with their own normal):**")
        for r in top.itertuples():
            st.markdown(f"- {r.full_name} - {r.load:.1f}x")

elif page == "Districts":
    st.title("Districts")
    st.write("Bangkok is divided into 50 districts (khet). Pick one to see its typical day.")
    area = st.selectbox("District", sorted(cam["area"].unique()))
    n_cam = int((cam["area"] == area).sum())
    st.caption(("Based on 1 camera, so this is that one road, not a district average." if n_cam == 1 else f"Based on {n_cam} cameras.")
               + (" Few cameras, so treat this as a rough picture." if 1 < n_cam < 4 else ""))
    wk, we = ca.area_profile(ch, cam, area, False), ca.area_profile(ch, cam, area, True)
    calm, busy = ca.calm_hour(wk)
    mix = summ[summ["area"] == area]
    a_, b_, c_ = st.columns(3)
    a_.metric("Busiest weekday hour", hhmm(busy) if busy is not None else "n/a", help="The weekday hour (06:00-20:59) with the most traffic compared with normal.")
    b_.metric("Calmest weekday hour (09:00-16:00)", hhmm(calm) if calm is not None else "n/a",
              help="Looks at weekdays only, between 09:00 and 16:00, so dawn and night do not count. Good for choosing when to travel.")
    c_.metric("Weekend traffic vs weekdays", f"{mix['weekend_ratio'].median():.0%}",
              help="For every 100 vehicles on a typical weekday, about this many on a weekend (same hours, median over this district's cameras).")
    long = pd.concat([wk.assign(series="weekday"), we.assign(series="weekend")]).reset_index().rename(columns={"index": "hour"}).dropna(subset=["load"])
    st.markdown("**A typical day**")
    ymax = float(max(2.0, np.ceil(long["load"].max() * 2) / 2)) if len(long) else 2.0
    st.vega_lite_chart(long[["hour", "series", "load"]], cc.district_profile(ymax), width="stretch")
    st.caption(BUSY_HELP + " The shaded bands are the traffic words (Quiet, Normal, Busy, Very busy). Hover a point for details.")
    guide()
    l, r = st.columns(2)
    with l:
        st.markdown("**What is on the road** (share of detected vehicles)")
        sh = np.array([mix["car_share"].median(), mix["motorcycle_share"].median(), mix["heavy_share"].median()], dtype=float)
        pie, labels = cc.mix_df(*sh)
        st.vega_lite_chart(pie, cc.mix_pie(labels), width="stretch")
        st.caption("The detector misses some motorcycles (about 1 in 9), so the motorcycle share is slightly low.")
    with r:
        st.markdown("**Cameras here**")
        tab = mix[["full_name", "rush_pattern", "weekend_habit"]].rename(columns={"full_name": "Camera", "rush_pattern": "Rush hour", "weekend_habit": "Weekends"})
        st.table(tab.set_index("Camera"))

elif page == "Camera Explorer":
    st.title("Camera Explorer")
    st.write("Look at one camera: what its day looks like, how it compares with a typical day, and how far to trust each hour.")
    d1, d2 = st.columns([1, 2])
    with d1:
        dist = st.selectbox("District", sorted(cam["area"].unique()))
    sub = cam[cam["area"] == dist].sort_values("full_name")
    with d2:
        pick = st.selectbox("Camera", sub["label"].tolist())
    cid = int(sub.loc[sub["label"] == pick, "camera_id"].iloc[0])
    row = summ[summ["camera_id"] == cid].iloc[0]
    st.subheader(row.full_name)
    st.caption(f"Camera #{cid}, {row.area}")
    day = st.selectbox("Day to show", dates, format_func=day_name)
    st.write(f"**{row.rush_pattern}**, **{row.weekend_habit.lower()}**.")
    guide()
    with st.expander("Why this label?"):
        st.markdown(f"- Its busiest typical weekday hour is **{hhmm(row.peak_hour)}**, with **{row.peak_ratio:.1f}x** the vehicles of its average hour. "
                    "Below 1.35x we call a road 'steady all day'.\n"
                    f"- Weekends have **{row.weekend_ratio:.0%}** of the weekday traffic. Below 70% = 'quiet on weekends', 90% or more = 'busy all week'.\n"
                    "- The label uses the *average* weekday. A single day can look spikier than the average, because each hour is only about 6 pictures.")
    dc = ca.daily_curve(ch, cid, day)
    lab = day_name(day)
    long = dc[["typical weekday", "typical weekend", "chosen day"]].rename(columns={"chosen day": lab}).stack().rename("vehicles").reset_index()
    long.columns = ["hour", "series", "vehicles"]
    st.markdown("**Vehicles seen per picture, by hour of day**")
    st.vega_lite_chart(cc.add_hr(long), cc.camera_curve(lab), width="stretch")
    st.caption("Thick blue line = the day you chose. Grey dashed = a typical weekday, grey dotted = a typical weekend.")
    st.markdown("**Rain in each hour of the chosen day (mm)**")
    rain = dc[["rain_mm"]].fillna(0).copy()
    rain.index.name = "hour"
    rain = rain.reset_index()
    st.vega_lite_chart(cc.add_hr(rain), cc.rain_bars(rain["rain_mm"].max()), width="stretch")
    if rain["rain_mm"].max() <= 0:
        st.caption("No rain recorded this day.")
    st.markdown("**How much to trust each hour**")
    strip = ca.reliability_strip(ch_rel, cid, day).rename(columns={"reliability_reason": "reason"})
    import html as _html
    css = ("<style>.ts{display:flex;margin:0 5px 0 45px}.tb{position:relative;flex:1;text-align:center;font-size:11px;color:#666}"
           ".tb .bar{height:30px;margin:0 1px;border-radius:4px}.tb .tip{display:none;position:absolute;bottom:42px;left:50%;transform:translateX(-50%);"
           "background:#fff;color:#191919;border:1px solid #bbb;border-radius:6px;padding:6px 8px;font-size:12px;width:210px;text-align:left;"
           "box-shadow:0 2px 8px rgba(0,0,0,.18);z-index:99}.tb:hover .tip,.tb:focus .tip{display:block}.tb{cursor:pointer;outline:none}.tb:hover .bar,.tb:focus .bar{outline:2px solid #191919}</style>")
    blocks = "".join(
        f"<div class='tb' tabindex='0' title=\"{hhmm(h)} - {_html.escape(str(r.reliability))}: {_html.escape(str(r.reason))}\">"
        f"<div class='tip'><b>{hhmm(h)} - {_html.escape(str(r.reliability))}</b><br>{_html.escape(str(r.reason))}</div>"
        f"<div class='bar' style='background:{ca.RELIABILITY_COLORS.get(r.reliability, '#9c9c9c')}'></div>{h:02d}</div>"
        for h, r in strip.iterrows())
    strip_html = f"{css}<div class='ts'>{blocks}</div><div style='height:34px'></div>"
    (st.html if hasattr(st, "html") else (lambda x: st.markdown(x, unsafe_allow_html=True)))(strip_html)
    leg = " ".join(f"<span style='display:inline-block;width:12px;height:12px;border-radius:3px;background:{c}'></span> {n}&nbsp;&nbsp;" for n, c in ca.RELIABILITY_COLORS.items())
    st.markdown(f"<span style='font-size:13px'>{leg}</span>", unsafe_allow_html=True)
    st.caption("Hover over (or tap) a block to see why. Night and low-light pictures, rain glare and missing pictures lower the trust.")
    c1, c2 = st.columns(2)
    with c1:
        st.metric("Rush-hour strength", f"{row.peak_ratio:.1f}x at {hhmm(row.peak_hour)}",
                  help="The busiest weekday hour compared with this camera's average hour. 2.0x means twice as many vehicles at the peak as in an average hour.")
        st.metric("Weekend traffic vs weekdays", f"{row.weekend_ratio:.0%}",
                  help="For every 100 vehicles on a typical weekday, about this many on a weekend (same hours).")
    with c2:
        sh = np.array([row.car_share, row.motorcycle_share, row.heavy_share], dtype=float)
        pie, labels = cc.mix_df(*sh)
        st.vega_lite_chart(pie, cc.mix_pie(labels), width="stretch")
    ex = {k: EXAMPLES / f"{cid}_{k}.jpg" for k in ("busy", "calm")}
    if any(p.exists() for p in ex.values()):
        st.markdown("**What the camera sees** (boxes = what the detector found: blue cars, orange motorcycles, green buses and trucks)")
        pc = st.columns(2)
        for col, (k, cap) in zip(pc, (("busy", "A busy hour on a typical weekday"), ("calm", "A calm hour on a typical weekday"))):
            if ex[k].exists():
                col.image(str(ex[k]), caption=cap, width="stretch")

else:
    st.title("Can You Trust This?")
    st.write("Short answer: good enough to see patterns, not exact counts. Here is what we measured.")
    acc = optional_csv("accuracy_by_condition.csv")
    c1, c2, c3 = st.columns(3)
    c1.metric("Real vehicles the detector finds", "≈ 78%")
    c2.metric("Detections that are correct", "≈ 85%")
    c3.metric("Net count compared with reality", "≈ 9% low")
    st.caption("Measured on 100 pictures from 20 cameras that were never used for training. The count is low because missed vehicles outnumber false alarms.")
    if acc is not None:
        t = acc.assign(recall=(acc["recall"] * 100).round(0), precision=(acc["precision"] * 100).round(0), count_bias_pct=acc["count_bias_pct"].round(1))
        st.markdown("**By lighting and weather** (small groups, so only a rough guide)")
        st.dataframe(t[["by", "group", "images", "recall", "precision", "count_bias_pct"]].rename(columns={
            "by": "Condition", "group": "Group", "images": "Pictures", "recall": "Found (%)", "precision": "Correct (%)", "count_bias_pct": "Count error (%)"}), hide_index=True)
    st.subheader("What we tested")
    v = optional_csv("hypothesis_verdicts.csv")
    plain = {"H1": "Do roads fall into a few clear types of daily pattern?", "H2": "Does rain make roads more crowded?",
             "H3": "Does rain change the share of motorcycles?", "H4a": "Does the detector miss more vehicles at night?",
             "H4b": "Does the detector miss more vehicles in rain?", "H4c": "Do blurrier cameras count less accurately?"}
    if v is not None:
        for _, r in v.iterrows():
            code = r["hypothesis"].split(" ")[0]
            word = "Yes" if r["verdict"] == "supported" else ("No" if r["verdict"].startswith("not supported") else "Can't tell")
            st.markdown(f"**{plain.get(code, r['hypothesis'])}** {word}.  \n<span style='color:#666'>{r['evidence']}</span>", unsafe_allow_html=True)
    else:
        st.info("Add data/hypothesis_verdicts.csv (from notebook 09) to show the results of the tests here.")
    st.subheader("Gaps and fixes in the data")
    cov = ca.coverage_matrix(ch)
    st.vega_lite_chart(cc.wide_to_long(cov, "frames"), cc.heat_coverage([d.strftime("%a %d %b") for d in cov.index]), width="stretch")
    st.caption("Each square is one day and hour. Darker = more usable pictures; white = none. Hover for the number.")
    rep = ca.dropout_report(ch)
    st.markdown("- Thursday 27 Aug 06:00-08:50 is mostly missing from the source.\n- Hour 21 is almost empty, so we use 06:00-20:59.\n"
                f"- Blank pictures are removed, and {int(ch['dropout'].sum())} camera-hours ({len(rep)} camera-days) that looked like a stuck or empty feed were removed.\n"
                "- Camera locations were cross-checked with the city's own map layer: 83 of 100 cameras matched, 78 within 50 m.")
