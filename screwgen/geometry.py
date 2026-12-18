"""Builds the screw solid (bearing face at z = 0, head up, shank down to z = -Ls). mm."""
import math
import cadquery as cq
from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid
from OCP.TopoDS import TopoDS
from OCP.ShapeFix import ShapeFix_Solid
from . import model as M
from . import spec_data as S

V = cq.Vector


def _revolve(pts):
    """Closed (r, z) polyline revolved about Z."""
    return cq.Workplane("XZ").polyline(pts).close().revolve(360, (0, 0, 0), (0, 1, 0)).val()


# --------------------------------------------------------------------- thread
def thread_band(r_in, r_out, pitch, base, crest, z0, turns, left=False):
    """Closed helical tooth solid, built one turn at a time (robust, fast booleans)."""
    prof = [(r_in, 0.0), (r_in, base), (r_out, base / 2 + crest / 2), (r_out, base / 2 - crest / 2)]
    hel = [cq.Wire.makeHelix(pitch, pitch, r, center=V(0, 0, dz), lefthand=left).Edges()[0] for r, dz in prof]
    seg = [cq.Face.makeRuledSurface(hel[i], hel[(i + 1) % 4]) for i in range(4)]
    faces = [f.translate(V(0, 0, z0 + n * pitch)) for n in range(turns) for f in seg]
    for pts in ([h.startPoint() + V(0, 0, z0) for h in hel],
                [h.endPoint() + V(0, 0, z0 + (turns - 1) * pitch) for h in hel]):
        faces.append(cq.Face.makeFromWires(cq.Wire.makePolygon(pts, close=True)))
    sew = BRepBuilderAPI_Sewing(1e-6)
    for f in faces:
        sew.Add(f.wrapped)
    sew.Perform()
    fix = ShapeFix_Solid(BRepBuilderAPI_MakeSolid(TopoDS.Shell_s(sew.SewedShape())).Solid())
    fix.Perform()
    return cq.Solid(fix.Solid())


def threaded_body(p):
    d, d3, P = p["d"], p["d3"], p["pitch"]
    Ls = M.shank_length(p)
    z_bot, z_top = -Ls, -Ls + M.thread_length(p)
    h, ov, base = M.tooth(p)
    r_out, r_core = d / 2, d3 / 2
    turns = int(math.ceil((z_top - z_bot) / P)) + 3
    band = thread_band(r_core - ov, r_out, P, base, p["crest"], z_bot - 1.5 * P, turns, p["left"])
    core = cq.Solid.makeCylinder(r_core, z_top - z_bot, V(0, 0, z_bot))
    # envelope: tip cone / chamfer + straight part, slightly larger than the crest (no coincident faces)
    R = r_out * 1.02 + 0.01
    rt, tl = p["tip_d"] / 2, p["tip_len"]
    slope = tl / (r_out - rt)
    pts = ([(0, z_bot)] if rt > 1e-4 else []) + [(rt, z_bot), (R, z_bot + slope * (R - rt)), (R, z_top), (0, z_top)]
    if rt <= 1e-4:
        pts[0] = (0, z_bot)
    env = _revolve(pts)
    return band.fuse(core).intersect(env)


# --------------------------------------------------------------------- heads
def head_solid(p):
    h = p["head"]
    if h in ("rounded", "socket"):
        R, k, r = p["dk"] / 2, p["k"], p["r"]
        wp = cq.Workplane("XZ").moveTo(0, 0).lineTo(R, 0)
        if r > 1e-4:
            c = math.cos(math.pi / 4)
            wp = wp.lineTo(R, k - r).threePointArc((R - r + r * c, k - r + r * c), (R - r, k))
        else:
            wp = wp.lineTo(R, k)
        return wp.lineTo(0, k).close().revolve(360, (0, 0, 0), (0, 1, 0)).val()
    if h == "flat":
        k = M.flat_k(p)
        hc = k - p["e"]
        return _revolve([(0, 0), (p["d"] / 2, 0), (p["dk"] / 2, hc), (p["dk"] / 2, k), (0, k)])
    if h == "hex":
        s, k = p["s"], p["k"]
        corner = s / math.cos(math.radians(30))
        prism = cq.Workplane("XY").polygon(6, corner).extrude(k).val()
        rb, rw = corner / 2 + 0.05, 0.95 * s / 2
        cham = _revolve([(0, 0), (rb, 0), (rb, k - (rb - rw) * math.tan(math.radians(30))), (rw, k), (0, k)])
        return prism.intersect(cham)
    raise ValueError(h)


# --------------------------------------------------------------------- drives (cutters, top face at z = k)
def _cone_profile(z_apex, half_angle, z_from, z_to):
    ta = math.tan(math.radians(half_angle))
    zf = max(z_from, z_apex)
    pts = [(0, zf)]
    if zf > z_apex + 1e-6:
        pts.append(((zf - z_apex) * ta, zf))
    pts += [((z_to - z_apex) * ta, z_to), (0, z_to)]
    return _revolve(pts)


def _box(x, y, z0, z1):
    return cq.Solid.makeBox(x, y, z1 - z0, V(-x / 2, -y / 2, z0))


def _torx_prism(A, B, z0, z1):
    ri = 0.1 * A
    dl = A / 2 - ri
    lo, hi = 0.0, A
    for _ in range(60):  # solve valley radius re: |c1 - c2| = ri + re, valley centre at B/2 + re
        re = (lo + hi) / 2
        d2 = B / 2 + re
        dist = math.sqrt(dl ** 2 + d2 ** 2 - 2 * dl * d2 * math.cos(math.radians(30)))
        lo, hi = (re, hi) if dist > ri + re else (lo, re)
    d2 = B / 2 + re
    pts = []
    for i in range(6):
        a = math.radians(60 * i)
        c1 = (dl * math.cos(a), dl * math.sin(a))
        for sgn in (-1, 1):
            b = a + sgn * math.radians(30)
            c2 = (d2 * math.cos(b), d2 * math.sin(b))
            L = math.hypot(c2[0] - c1[0], c2[1] - c1[1])
            tp = (c1[0] + ri * (c2[0] - c1[0]) / L, c1[1] + ri * (c2[1] - c1[1]) / L)
            pts.append(tp) if sgn == -1 else None
            if sgn == -1:
                pts.append(c1)
            else:
                pts.append(tp)
    h = z1 - z0
    core = cq.Workplane("XY").workplane(offset=z0).polyline(pts).close().extrude(h).val()
    for i in range(6):
        a = math.radians(60 * i)
        core = core.fuse(cq.Solid.makeCylinder(ri, h, V(dl * math.cos(a), dl * math.sin(a), z0)))
    for i in range(6):
        b = math.radians(60 * i + 30)
        core = core.cut(cq.Solid.makeCylinder(re, h, V(d2 * math.cos(b), d2 * math.sin(b), z0)))
    return core.clean()


def drive_cutter(p):
    drv = p["drive"]
    if drv == "none":
        return None
    k, t = M.head_height(p), p["t"]
    top = k + 1.0
    zb = k - t
    if drv == "hex":
        s = S.hex_mm(p["drive_size"])
        Rc = s / math.cos(math.radians(30)) / 2
        hc = Rc / math.tan(math.radians(59))
        prism = cq.Workplane("XY").workplane(offset=zb - hc).polygon(6, 2 * Rc).extrude(top - zb + hc).val()
        return prism.intersect(_revolve([(0, zb - hc), (Rc, zb), (Rc, top), (0, top)]))
    if drv in ("phillips", "jis"):
        m, b, _ = (S.PH if drv == "phillips" else S.JIS)[p["drive_size"]]
        wing_a, ctr_a, ctr_r = (26.5, 46.0, 0.30 * m) if drv == "phillips" else (28.0, 46.0, 0.27 * m)
        apex = k - (m / 2) / math.tan(math.radians(wing_a))
        wings = _box(m + 4, b, zb, top).fuse(_box(b, m + 4, zb, top))
        wings = wings.intersect(_cone_profile(apex, wing_a, zb, top))
        center = _cone_profile(k - ctr_r / math.tan(math.radians(ctr_a)), ctr_a, zb, top)
        return wings.fuse(center).clean()
    if drv == "slot":
        return _box(p["slot_n"], M.head_outer(p) + 4, zb, top)
    if drv in ("torx", "tamper_torx"):
        A, B = S.TORX[p["drive_size"]]
        prism = _torx_prism(A, B, zb, top)
        if drv == "tamper_torx":
            pin_top = k - 0.1 * t
            prism = prism.cut(cq.Solid.makeCylinder(p["pin_d"] / 2, pin_top - zb + 1, V(0, 0, zb - 1)))
        return prism
    raise ValueError(drv)


# --------------------------------------------------------------------- assembly
def build(p):
    body = threaded_body(p)
    z_top = -M.shank_length(p) + M.thread_length(p)
    if z_top < -1e-9:  # unthreaded shank / neck up to the head
        body = body.fuse(cq.Solid.makeCylinder(p["shank_d"] / 2, -z_top, V(0, 0, z_top)))
    head = head_solid(p)
    cut = drive_cutter(p)
    if cut is not None:
        head = head.cut(cut)
    shape = body.fuse(head).clean()
    solids = shape.Solids()
    return solids[0] if len(solids) == 1 else shape
