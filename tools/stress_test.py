"""Stress-test pack: worst cases for CAD import."""
import json, os, sys, time
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__))))
from screwgen import model as M, geometry as G, naming as N, export as X
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
INCH = 25.4
CASES = [
 ("01 long full thread, socket hex", dict(size="M10", head="socket", drive="hex", L=60)),
 ("02 flat head, deep Phillips", dict(size="M3", head="flat", drive="phillips", L=12)),
 ("03 sheet-metal tapping, pointed", dict(ttype="sheet_metal", size="ST3.5", head="rounded", drive="phillips", tip="pointed", L=13)),
 ("04 PT K30, blunt, Torx", dict(ttype="pt", size="K30", head="rounded", drive="torx", tip="blunt", L=10)),
 ("05 Delta PT 40, tamper Torx", dict(ttype="delta_pt", size="40", head="rounded", drive="tamper_torx", tip="blunt", L=12)),
 ("06 hex head, partial thread, left hand", dict(size="M6", head="hex", drive="none", L=30, left=True, partial=18)),
 ("07 inch #6-32, button, JIS", dict(system="inch", size="#6", head="rounded", preset="button", drive="jis", L=0.5 * INCH)),
 ("08 tiny M1.6, cheese, slot", dict(size="M1.6", head="rounded", preset="cheese", drive="slot", L=4)),
 ("09 flat M4, Torx, fine pitch", dict(size="M4", series="fine", head="flat", drive="torx", L=16)),
 ("10 M2 x 25 slender, socket, P/N", dict(size="M2", head="socket", drive="hex", L=25, pn="ABC 123/4")),
]
rows = []
for title, kw in CASES:
    partial = kw.pop("partial", None)
    p = M.defaults(**kw)
    if partial:
        p["threading"], p["b"] = "partial", float(partial)
    errs = M.validate(p)
    if errs:
        rows.append(dict(case=title, error=errs)); print(title, errs); continue
    t = time.time()
    s = G.build(p)
    tb = time.time() - t
    name = N.base_name(p)
    rep = X.check_and_export(s, os.path.join(OUT, name + ".step"), name)
    rep.update(case=title, build_s=round(tb, 2), threads=round(M.thread_engagement(p), 1),
               size_kb=os.path.getsize(rep["path"]) // 1024 if rep["ok"] else None)
    rows.append(rep)
    print(f"{title:42s} ok={rep['ok']} gap e/v={rep['gap_edge']:.1e}/{rep['gap_vertex']:.1e} "
          f"free={rep['free_edges']} dV={rep.get('volume_diff_pct', -1):.4f}% {tb:.1f}s  {name}")
json.dump(rows, open(os.path.join(OUT, "_report.json"), "w"), indent=1, default=str)
