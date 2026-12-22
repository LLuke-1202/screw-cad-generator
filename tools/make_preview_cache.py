"""Builds screwgen/preview_cache.json: meshes of the model(s) shown when the program starts, so the preview appears
before the CAD kernel has loaded. Run after any change to the geometry (the build workflow runs it every time)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from screwgen.api import ScrewAPI, PREVIEW_CACHE, _key  # noqa: E402

STARTUP = [dict(system="metric", ttype="machine", size="M3", series="coarse", head="rounded", preset="pan",
                drive="phillips", left=False, threading="full", nylok=False)]

api = ScrewAPI()
out = {}
for sel in STARTUP:
    p = api.defaults(sel)["params"]
    res, timing = api.mesh(p)
    out[_key(p)] = res
    print(sel["size"], res["ntri"], "triangles", {k: round(v, 2) for k, v in timing.items()})
with open(PREVIEW_CACHE, "w", encoding="utf-8") as f:
    json.dump(out, f, separators=(",", ":"))
print("wrote", PREVIEW_CACHE, os.path.getsize(PREVIEW_CACHE) // 1024, "KB")
