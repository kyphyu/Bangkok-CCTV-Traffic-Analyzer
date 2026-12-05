"""Run the Streamlit script against a stub 'streamlit' module with synthetic data (streamlit is not installed here)."""
import sys, types, os
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tests")); from make_synthetic import make
make("/tmp/synth_app"); os.environ["CCTV_DATA"] = "/tmp/synth_app"

class Ctx:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def __getattr__(self, n): return lambda *a, **k: None if n not in ("columns", "tabs") else None
class St(types.ModuleType):
    def __init__(self, page): super().__init__("streamlit"); self.page = page; self.sidebar = self; self.calls = []
    def cache_data(self, *a, **k):
        if a and callable(a[0]): return a[0]
        return lambda f: f
    def radio(self, label, options, index=0, **k):
        if label in ("Page", "Go to"): return self.page
        return options[0]
    def selectbox(self, label, options, index=0, **k): return list(options)[index]
    def slider(self, label, lo, hi, value=None, step=None, **k): return value if value is not None else lo
    def checkbox(self, label, value=False, **k): return value
    def pills(self, label, options=None, **k): return []
    def vega_lite_chart(self, df, spec=None, **k):
        import json, cctv_charts as cc
        json.dumps(spec); miss = cc.fields_used(spec) - set(df.columns); assert not miss, f"spec fields missing from data: {miss}"; assert len(df) > 0, "empty chart data"; self.calls.append("vega")
    def select_slider(self, label, options=None, value=None, **k): return value
    def multiselect(self, label, options=None, default=None, **k): return default or []
    def columns(self, spec, **k): return [Ctx() for _ in range(spec if isinstance(spec, int) else len(spec))]
    def __getattr__(self, n):
        if n.startswith("__"): raise AttributeError(n)
        def f(*a, **k):
            self.calls.append(n)
            if n in ("expander", "container", "spinner", "form"): return Ctx()
        return f
PAGES = ["Overview", "Traffic Map", "Districts", "Camera Explorer", "Can You Trust This?"]
code = (REPO / "app" / "streamlit_app.py").read_text()
for p in PAGES:
    st = St(p); sys.modules["streamlit"] = st
    pk = types.ModuleType("pydeck")
    for n in ("Layer", "ViewState", "Deck"): setattr(pk, n, type(n, (), {"__init__": lambda self, *a, **k: None}))
    sys.modules["pydeck"] = pk
    g = {"__file__": str(REPO / "app" / "streamlit_app.py"), "__name__": "__main__"}
    exec(compile(code, "streamlit_app.py", "exec"), g)
    print("OK", p, "->", len(st.calls), "ui calls")
print("APP SMOKE TEST PASSED")
