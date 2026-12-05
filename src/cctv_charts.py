"""Vega-Lite chart specs (interactive, with hover tooltips) for the Streamlit app.

Each function returns a dict to pass to st.vega_lite_chart(df, spec, use_container_width=True).
Data frames must contain the columns named in each docstring.
"""
from __future__ import annotations

HOURS = list(range(6, 21))
PALETTE = {"blue": "#257de0", "orange": "#f47230", "aqua": "#00b894", "grey": "#666666"}
RELIABILITY = {"High": "#0aac23", "Medium": "#f2a600", "Low": "#ec4647", "No data": "#9c9c9c"}


def _hour_x(title="Hour of day"):
    return {"field": "hour", "type": "quantitative", "title": title, "axis": {"values": HOURS, "format": "d", "grid": False}}


BANDS = [("Quiet", 0.0, 0.7, "#cfe2f7"), ("Normal", 0.7, 1.2, "#7fb2e5"), ("Busy", 1.2, 1.6, "#257de0"), ("Very busy", 1.6, 9.0, "#082f6b")]


def _hour_ord(title="Hour of day"):
    """Hours as an ordered category: every bar/block gets a fixed slot, so nothing collapses."""
    return {"field": "hour", "type": "ordinal", "title": title, "sort": "ascending",
            "scale": {"domain": HOURS}, "axis": {"labelAngle": 0, "grid": False}}


def district_profile(ymax=3.0, domain=("weekday", "weekend")):
    """df columns: hour, series ('weekday'/'weekend'), load (1.0 = a normal hour). Shaded bands = the traffic words."""
    band_data = [{"band": f"{n} ({lo:g}-{hi:g}x)" if hi < 9 else f"{n} (above {lo:g}x)", "lo": lo, "hi": min(hi, ymax), "color": c}
                 for n, lo, hi, c in BANDS if lo < ymax]
    return {
        "height": 300,
        "layer": [
            {"data": {"values": band_data},
             "mark": {"type": "rect", "opacity": 0.14},
             "encoding": {"y": {"field": "lo", "type": "quantitative", "scale": {"domain": [0, ymax]}},
                          "y2": {"field": "hi"},
                          "color": {"field": "band", "type": "nominal", "title": "Traffic word",
                                    "scale": {"domain": [b["band"] for b in band_data], "range": [b["color"] for b in band_data]},
                                    "legend": {"orient": "right"}}}},
            {"mark": {"type": "line", "point": {"filled": True, "size": 60}, "strokeWidth": 2.5},
             "encoding": {
                 "x": {"field": "hour", "type": "quantitative", "title": "Hour of day", "scale": {"domain": [6, 20]},
                       "axis": {"values": HOURS, "format": "d", "grid": False}},
                 "y": {"field": "load", "type": "quantitative", "title": "Traffic (1.0 = a normal hour)", "scale": {"domain": [0, ymax]}},
                 "color": {"field": "series", "type": "nominal", "title": "Day type",
                           "scale": {"domain": list(domain), "range": [PALETTE["blue"], PALETTE["orange"]]}, "legend": {"orient": "top"}},
                 "tooltip": [{"field": "series", "title": "Day type"}, {"field": "hour", "title": "Hour"},
                             {"field": "load", "title": "Traffic vs normal", "format": ".2f"}]}},
        ],
        "resolve": {"scale": {"color": "independent"}},
    }


def camera_curve(chosen_label: str, ymax=None):
    """df columns: hour, series, vehicles. series = 'typical weekday' / 'typical weekend' / chosen-day label.
    The chosen day is thick, solid and blue; the two typical lines are thin, grey, dashed / dotted."""
    domain = ["typical weekday", "typical weekend", chosen_label]
    ycfg = {"zero": True}
    if ymax:
        ycfg["domain"] = [0, ymax]
    enc = {
        "x": {"field": "hour", "type": "quantitative", "title": "Hour of day", "scale": {"domain": [6, 20]},
              "axis": {"values": HOURS, "format": "d", "grid": False}},
        "y": {"field": "vehicles", "type": "quantitative", "title": "Vehicles seen per picture", "scale": ycfg},
        "color": {"field": "series", "type": "nominal", "title": None,
                  "scale": {"domain": domain, "range": ["#8a8a8a", "#a9a9a9", PALETTE["blue"]]}, "legend": {"orient": "top"}},
        "strokeDash": {"field": "series", "type": "nominal", "legend": None,
                       "scale": {"domain": domain, "range": [[7, 4], [2, 4], [1, 0]]}},
        "strokeWidth": {"field": "series", "type": "nominal", "legend": None,
                        "scale": {"domain": domain, "range": [1.6, 1.6, 4.5]}},
        "opacity": {"field": "series", "type": "nominal", "legend": None,
                    "scale": {"domain": domain, "range": [0.8, 0.8, 1.0]}},
        "tooltip": [{"field": "series", "title": "Line"}, {"field": "hour", "title": "Hour"},
                    {"field": "vehicles", "title": "Vehicles per picture", "format": ".1f"}],
    }
    return {
        "height": 300,
        "layer": [
            {"mark": {"type": "line"}, "encoding": enc},
            {"transform": [{"filter": {"field": "series", "equal": chosen_label}}],
             "mark": {"type": "point", "filled": True, "size": 80},
             "encoding": {**enc, "strokeDash": {"value": [1, 0]}, "strokeWidth": {"value": 0}}},
        ],
    }


def rain_bars(ymax=None):
    """df columns: hour, rain_mm. ymax keeps the axis open even on dry days."""
    top = max(1.0, float(ymax or 0))
    return {
        "height": 90,
        "mark": {"type": "bar", "color": "#4f9fd6", "cornerRadiusEnd": 2},
        "encoding": {"x": _hour_ord(),
                     "y": {"field": "rain_mm", "type": "quantitative", "title": "Rain (mm in the hour)", "scale": {"domain": [0, top]}},
                     "tooltip": [{"field": "hour", "title": "Hour"}, {"field": "rain_mm", "title": "Rain (mm)", "format": ".1f"}]},
    }


def mix_pie(domain):
    """df columns: kind, share (0-1). `domain` = the kind labels (put the percentages inside the label, e.g. 'Cars 92%')."""
    return {
        "height": 230,
        "view": {"stroke": None},
        "mark": {"type": "arc", "innerRadius": 50, "outerRadius": 100, "stroke": "white", "strokeWidth": 2},
        "encoding": {
            "theta": {"field": "share", "type": "quantitative", "stack": True},
            "color": {"field": "kind", "type": "nominal", "title": None,
                      "scale": {"domain": list(domain), "range": [PALETTE["blue"], PALETTE["orange"], PALETTE["aqua"]]},
                      "legend": {"orient": "right", "labelLimit": 220, "symbolSize": 140}},
            "tooltip": [{"field": "kind", "title": "Type"}, {"field": "share", "title": "Share of vehicles", "format": ".1%"}],
        },
    }


def mix_df(car, moto, heavy):
    """Data frame and domain for mix_pie with the percentage written in each label (nothing sits on the ring, so nothing is clipped)."""
    import pandas as pd
    v = [float(car), float(moto), float(heavy)]
    t = sum(v) or 1.0
    names = ["Cars", "Motorcycles", "Buses and trucks"]
    labels = [f"{n} {x / t:.0%}" if x / t >= 0.005 else f"{n} <1%" for n, x in zip(names, v)]
    return pd.DataFrame({"kind": labels, "share": [x / t for x in v]}), labels


def reliability_strip():
    """df columns: hour, reliability, reason. One row of blocks."""
    return {
        "height": 40,
        "mark": {"type": "rect", "cornerRadius": 3, "stroke": "white", "strokeWidth": 2},
        "encoding": {
            "x": _hour_ord(),
            "y": {"field": "row", "type": "nominal", "title": None, "axis": None},
            "color": {"field": "reliability", "type": "nominal", "title": "Data trust",
                      "scale": {"domain": list(RELIABILITY), "range": list(RELIABILITY.values())}, "legend": {"orient": "right"}},
            "tooltip": [{"field": "hour", "title": "Hour"}, {"field": "reliability", "title": "Trust"}, {"field": "reason", "title": "Why"}],
        },
    }


def heat_week(days, vmax=1.8):
    """df columns: day (text), hour, load. Median camera's load by day and hour (1.0 = normal)."""
    return {
        "height": 260,
        "mark": {"type": "rect", "stroke": "white", "strokeWidth": 1},
        "encoding": {
            "x": _hour_ord(),
            "y": {"field": "day", "type": "ordinal", "title": None, "sort": list(days)},
            "color": {"field": "load", "type": "quantitative", "title": "Traffic (1.0 = normal)",
                      "scale": {"scheme": "blues", "domain": [0.4, vmax], "clamp": True}, "legend": {"orient": "right"}},
            "tooltip": [{"field": "day", "title": "Day"}, {"field": "hour", "title": "Hour"},
                        {"field": "load", "title": "Traffic vs normal", "format": ".2f"}],
        },
    }


def heat_coverage(days):
    """df columns: day (text), hour, frames. Pictures that passed the checks, all cameras together."""
    return {
        "height": 260,
        "mark": {"type": "rect", "stroke": "white", "strokeWidth": 1},
        "encoding": {
            "x": _hour_ord(),
            "y": {"field": "day", "type": "ordinal", "title": None, "sort": list(days)},
            "color": {"field": "frames", "type": "quantitative", "title": "Pictures",
                      "scale": {"scheme": "blues", "domainMin": 0}, "legend": {"orient": "right"}},
            "tooltip": [{"field": "day", "title": "Day"}, {"field": "hour", "title": "Hour"},
                        {"field": "frames", "title": "Usable pictures", "format": ",.0f"}],
        },
    }


def wide_to_long(tbl, value_name):
    """Date x hour table -> long frame with a text day label (Mon 31 Aug) in date order."""
    d = tbl.copy()
    d.index = [x.strftime("%a %d %b") for x in d.index]
    d.index.name = "day"
    out = d.reset_index().melt(id_vars="day", var_name="hour", value_name=value_name)
    return out.dropna(subset=[value_name]) if value_name == "load" else out


def fields_used(spec) -> set:
    """All data field names a spec refers to (used by the tests)."""
    out = set()
    if isinstance(spec, dict):
        if "data" in spec:            # a layer with its own inline data (e.g. shaded bands)
            return out
        if "field" in spec:
            out.add(spec["field"])
        for v in spec.values():
            out |= fields_used(v)
    elif isinstance(spec, list):
        for v in spec:
            out |= fields_used(v)
    return out
