"""Application API: the window's JavaScript calls these (pywebview js_api, or the dev HTTP server)."""
import base64
import json
import os
import threading
import time
import traceback

from . import spec_data as S
from . import model as M
from . import naming as N

LABELS = {
    "ttype": {"machine": "Machine", "sheet_metal": "Sheet metal tapping", "pt": "PT (EJOT K)", "delta_pt": "Delta PT"},
    "head": {"flat": "Flat", "rounded": "Rounded", "socket": "Socket", "hex": "Hex"},
    "preset": {"pan": "Pan · ISO 7045", "button": "Button · ISO 7380", "cheese": "Cheese · ISO 1207"},
    "drive": {"none": "None", "hex": "Hex", "phillips": "Phillips", "jis": "JIS cross", "slot": "Slotted",
              "torx": "Torx", "tamper_torx": "Tamper Torx"},
    "tip": {"flat": "Flat", "blunt": "Blunt", "pointed": "Pointed"},
    "series": {"coarse": "Coarse", "fine": "Fine", "extra_fine": "Extra fine", "custom": "Custom"},
}
SEL_KEYS = ("system", "ttype", "size", "series", "head", "preset", "drive", "drive_size", "tip", "L", "left",
            "pn", "custom_pitch", "threading", "angle")


def _key(p):
    return json.dumps({k: (round(v, 6) if isinstance(v, float) else v) for k, v in sorted(p.items()) if k != "pn"})


class ScrewAPI:
    """Every public method is callable from JavaScript. Private state is prefixed with _ (pywebview rule)."""

    def __init__(self, save_dialog=None):
        self._lock = threading.Lock()
        self._cache = {}          # params key -> shape
        self._save_dialog = save_dialog
        self._kernel_ok = None

    # ---------------------------------------------------------------- static data
    def catalog(self):
        sizes, pitch = {}, {}
        for sysm in ("metric", "inch"):
            for tt in S.THREAD_TYPES:
                ks = S.sizes(sysm, tt)
                sizes[f"{sysm}|{tt}"] = ks
                for k in ks:
                    pitch[f"{sysm}|{tt}|{k}"] = S.pitches(sysm, tt, k)
        dsz = {}
        for sysm in ("metric", "inch"):
            for dr in S.DRIVES:
                dsz[f"{sysm}|{dr}"] = [[s, S.drive_outer(dr, s)] for s in S.drive_sizes(dr, sysm)]
        return dict(labels=LABELS, sizes=sizes, pitches=pitch, drive_sizes=dsz, allowed_tips=M.ALLOWED_TIPS,
                    angles=[60, 82, 90, 100], inch=S.INCH)

    # ---------------------------------------------------------------- parameters
    def defaults(self, sel):
        kw = {k: sel[k] for k in SEL_KEYS if k in sel and sel[k] not in (None, "")}
        if kw.get("head") == "hex" and "drive" not in kw:
            kw["drive"] = "none"
        if "left" in sel:
            kw["left"] = bool(sel["left"])
        p = M.defaults(**kw)
        return self.evaluate(p)

    def evaluate(self, p):
        p = dict(p)
        if p.get("threading") == "partial" and not p.get("b"):
            p["b"] = M.default_b(p)
        try:
            errs = M.validate(p)
        except Exception as e:  # malformed input from the UI
            errs = [("_", f"Invalid input: {e}")]
        info = dict(params=p, errors=errs)
        try:
            info.update(name=N.base_name(p), head_k=M.head_height(p), shank_len=M.shank_length(p),
                        thread_len=M.thread_length(p), threads=M.thread_engagement(p))
        except Exception:
            info.update(name="", head_k=0, shank_len=0, thread_len=0, threads=0)
        return info

    # ---------------------------------------------------------------- modelling
    def kernel_status(self):
        if self._kernel_ok is None:
            t = time.time()
            try:
                from . import geometry  # noqa: F401  (imports CadQuery / OCCT)
                self._kernel_ok = dict(ok=True, seconds=time.time() - t)
            except Exception:
                self._kernel_ok = dict(ok=False, error=traceback.format_exc())
        return self._kernel_ok

    def _shape(self, p):
        from . import geometry as G
        k = _key(p)
        with self._lock:
            if k not in self._cache:
                if len(self._cache) > 8:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[k] = G.build(p)
            return self._cache[k]

    def build(self, p):
        info = self.evaluate(p)
        if info["errors"]:
            return dict(ok=False, **info)
        try:
            import numpy as np
            t = time.time()
            shape = self._shape(info["params"])
            tb = time.time() - t
            verts, tris = shape.tessellate(max(0.002, info["params"]["d"] / 400), 0.2)
            v = np.array([(q.x, q.y, q.z) for q in verts], dtype="<f4").ravel()
            f = np.array(tris, dtype="<u4").ravel()
            return dict(ok=True, verts=base64.b64encode(v.tobytes()).decode(), tris=base64.b64encode(f.tobytes()).decode(),
                        ntri=len(f) // 3, build_s=tb, **info)
        except Exception:
            return dict(ok=False, build_error=traceback.format_exc(), **info)

    def export(self, p, path=None):
        info = self.evaluate(p)
        if info["errors"]:
            return dict(ok=False, message="Out of spec: " + "; ".join(m for _, m in info["errors"]))
        fname = info["name"] + ".step"
        if path is None:
            path = self._save_dialog(fname) if self._save_dialog else None
            if not path:
                return dict(ok=False, cancelled=True, message="Cancelled")
        from . import export as X
        try:
            shape = self._shape(info["params"])
            rep = X.check_and_export(shape, path, info["name"])
        except Exception:
            return dict(ok=False, message="Export failed:\n" + traceback.format_exc())
        if not rep["ok"]:
            return dict(ok=False, message="Model failed the pre-export check — file not written.", report=_clean(rep))
        return dict(ok=True, path=path, message="Saved " + os.path.basename(path), report=_clean(rep))


def _clean(rep):
    return {k: (float(v) if isinstance(v, float) else v) for k, v in rep.items()}
