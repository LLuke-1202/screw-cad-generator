"""Application API: the window's JavaScript calls these (pywebview js_api, or the dev HTTP server)."""
import array
import base64
import json
import logging
import os
import sys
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
            "pn", "custom_pitch", "threading", "angle", "nylok")


log = logging.getLogger("screwgen")
PREVIEW_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview_cache.json")


def _b64(typecode, values):
    a = array.array(typecode, values)
    if sys.byteorder != "little":
        a.byteswap()
    return base64.b64encode(a.tobytes()).decode()


def _desc(p):
    """Short description of a model for the log."""
    return (f"{p.get('ttype')} {p.get('size')} P{p.get('pitch', 0):g} L{p.get('L', 0):g} {p.get('threading')} "
            f"{p.get('head')} {p.get('drive')} {p.get('drive_size')} {p.get('tip')}")


def _key(p):
    # numbers normalised to float: JavaScript sends 3 where Python had 3.0
    return json.dumps({k: (round(float(v), 6) if isinstance(v, (int, float)) and not isinstance(v, bool) else v)
                       for k, v in sorted(p.items()) if k not in ("pn", "nylok")})


class ScrewAPI:
    """Every public method is callable from JavaScript. Private state is prefixed with _ (pywebview rule)."""

    def __init__(self, save_dialog=None):
        self._lock = threading.Lock()
        self._cache = {}          # params key -> shape
        self._bodies = {}         # body key -> threaded body (reused when only the head / drive changes)
        self._preview = None      # bundled meshes of the default models: shown before the CAD kernel is loaded
        self._previewed = None    # params last served from the preview cache (solid built in the background later)
        self._meshes = {}         # params key -> packed mesh, so showing a model again needs no re-meshing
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
        for b in ("left", "nylok"):
            if b in sel:
                kw[b] = bool(sel[b])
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
        with self._lock:
            if self._kernel_ok is None:
                t = time.time()
                try:
                    from . import geometry  # noqa: F401  (loads OCP / OpenCASCADE)
                    self._kernel_ok = dict(ok=True, seconds=time.time() - t)
                except Exception:
                    self._kernel_ok = dict(ok=False, error=traceback.format_exc())
                log.info("kernel load %.2fs ok=%s", time.time() - t, self._kernel_ok["ok"])
                if self._kernel_ok["ok"] and self._previewed is not None:
                    threading.Thread(target=self._prebuild, args=(self._previewed,), name="prebuild", daemon=True).start()
            return self._kernel_ok

    def _prebuild(self, p):
        """Builds the solid behind the preview shown at start-up, so the first change (e.g. the drive) is fast."""
        try:
            timing = {}
            t = time.time()
            self._shape(p, timing)
            log.info("prebuild %.2fs %s", time.time() - t, _desc(p))
        except Exception:
            log.error("prebuild FAILED\n%s", traceback.format_exc())

    def _shape(self, p, timing=None):
        from . import geometry as G
        timing = {} if timing is None else timing
        k = _key(p)
        with self._lock:
            if k in self._cache:
                timing["cached"] = 1
                return self._cache[k]
            bk = G.body_key(p)
            t = time.time()
            body = self._bodies.get(bk)
            if body is None:
                body = G.body(p)
                if len(self._bodies) > 6:
                    self._bodies.pop(next(iter(self._bodies)))
                self._bodies[bk] = body
                timing["thread"] = time.time() - t
            else:
                timing["thread_reused"] = 1
            t = time.time()
            head = G.head(p)
            timing["head"] = time.time() - t
            t = time.time()
            shape = G.assemble(body, head)
            timing["join"] = time.time() - t
            if len(self._cache) > 8:
                self._cache.pop(next(iter(self._cache)))
            self._cache[k] = shape
            return shape

    def _preview_hit(self, p):
        if self._preview is None:
            try:
                with open(PREVIEW_CACHE, encoding="utf-8") as f:
                    self._preview = json.load(f)
            except Exception:
                self._preview = {}
        return self._preview.get(_key(p))

    def mesh(self, p):
        """Mesh + edges of a valid parameter set (used by build and by tools/make_preview_cache.py)."""
        from . import occ as O
        timing = {}
        k = _key(p)
        if k in self._meshes:
            timing["mesh_cached"] = 1
            return self._meshes[k], timing
        shape = self._shape(p, timing)
        t = time.time()
        verts, tris, segs = O.tessellate(shape, max(0.002, p["d"] / 400), 0.2)
        timing["mesh"] = time.time() - t
        t = time.time()
        res = dict(verts=_b64("f", verts), tris=_b64("I", tris), edges=_b64("f", segs), ntri=len(tris) // 3)
        timing["pack"] = time.time() - t
        if len(self._meshes) > 12:
            self._meshes.pop(next(iter(self._meshes)))
        self._meshes[k] = res
        return res, timing

    def build(self, p):
        info = self.evaluate(p)
        if info["errors"]:
            return dict(ok=False, **info)
        t0 = time.time()
        try:
            hit = self._preview_hit(info["params"])
            if hit is not None and _key(info["params"]) not in self._cache:   # bundled default: no kernel needed
                log.info("build preview-cache %s", _desc(info["params"]))
                self._previewed = info["params"]
                return dict(ok=True, preview=True, **hit, **info)
            res, timing = self.mesh(info["params"])
            parts = " ".join(f"{k} {v:.2f}s" if isinstance(v, float) else k for k, v in timing.items())
            log.info("build %.2fs [%s] %s", time.time() - t0, parts, _desc(info["params"]))
            return dict(ok=True, build_s=time.time() - t0, **res, **info)
        except Exception:
            log.error("build FAILED %s\n%s", _desc(info["params"]), traceback.format_exc())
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
            t = time.time()
            shape = self._shape(info["params"])
            rep = X.check_and_export(shape, path, info["name"])
            log.info("export %.2fs ok=%s gap=%.1e %s", time.time() - t, rep["ok"],
                     max(rep.get("gap_edge", 9), rep.get("gap_vertex", 9)), info["name"])
        except Exception:
            return dict(ok=False, message="Export failed:\n" + traceback.format_exc())
        if not rep["ok"]:
            return dict(ok=False, message="Model failed the pre-export check — file not written.", report=_clean(rep))
        return dict(ok=True, path=path, message="Saved " + os.path.basename(path), report=_clean(rep))


def _clean(rep):
    return {k: (float(v) if isinstance(v, float) else v) for k, v in rep.items()}
