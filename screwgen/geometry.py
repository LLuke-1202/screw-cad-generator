"""Builds the screw solid (bearing face at z = 0, head up, shank down to z = -Ls). mm. Pure OCP (no CadQuery)."""
import math
from . import model as M
from . import occ as O
from . import spec_data as S
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge


# --------------------------------------------------------------------- thread
def body_key(p):
    """Everything the threaded body (thread + shank) depends on. Equal keys -> identical body, so changing only
    the head or the drive can reuse it."""
    Ls, Lt = M.shank_length(p), M.thread_length(p)
    return (round(p["d"], 9), round(p["d3"], 9), round(p["pitch"], 9), round(Ls, 9), round(Lt, 9),
            tuple(round(v, 9) for v in M.tooth(p)), round(p["crest"], 9), bool(p["left"]),
            round(p["tip_d"], 9), round(p["tip_len"], 9), round(p["shank_d"], 9) if Lt < Ls - 1e-9 else None)


def thread_rod(r_core, r_out, P, zl, zu, cl, ch, z0, turns, left):
    """Closed solid of a threaded rod (teeth + core): per turn 4 ruled helical faces; ends closed by a helicoid
    and a planar profile face, so no boolean is needed."""
    # one turn of the rod surface: lower flank, crest, upper flank, root strip
    prof = [(r_core, zl), (r_out, cl), (r_out, ch), (r_core, zu), (r_core, zl + P)]
    hel = [O.helix_edge(P, P, r, dz, left) for r, dz in prof]
    seg = [O.ruled_face(hel[i], hel[i + 1]) for i in range(4)]
    faces = [O.translated(f, z0 + n * P) for n in range(turns) for f in seg]
    # bottom cap: helicoid (axis -> root helix) + planar face in the start half-plane
    axis = BRepBuilderAPI_MakeEdge(O.pnt(0, 0, zl), O.pnt(0, 0, zl + P)).Edge()
    helicoid = O.ruled_face(axis, hel[0])
    s = [O.edge_ends(h)[0] for h in hel]                    # profile points at angle 0
    planar = O.polygon_face([O.pnt(0, 0, zl)] + [O.pnt(p.X(), p.Y(), p.Z()) for p in s] + [O.pnt(0, 0, zl + P)])
    for f in (helicoid, planar):
        faces.append(O.translated(f, z0))
        faces.append(O.translated(f, z0 + turns * P))
    return O.sew_solid(faces)

def threaded_body(p):
    """Threaded rod sewn directly from helical faces (core included, no band + core boolean), then trimmed only
    where needed: below the tip cone and above the thread end. Same geometry as the v1.0 construction
    (band fused with a core cylinder, intersected with an envelope), 3-4x faster on long threads."""
    d, d3, P = p["d"], p["d3"], p["pitch"]
    Ls = M.shank_length(p)
    z_bot, z_top = -Ls, -Ls + M.thread_length(p)
    h, ov, base = M.tooth(p)
    r_out, r_core = d / 2, d3 / 2
    r_in = r_core - ov
    crest = p["crest"]
    lo, hi = base / 2 - crest / 2, base / 2 + crest / 2
    f = ov / (r_out - r_in)                                   # where the flanks cross the root radius
    zl, zu = f * lo, base - f * (base - hi)
    turns = int(math.ceil((z_top - z_bot) / P)) + 3
    rod = thread_rod(r_core, r_out, P, zl, zu, lo, hi, z_bot - 1.5 * P, turns, p["left"])
    # trim only where needed: below the tip cone, and above the thread end
    rt, tl = p["tip_d"] / 2, p["tip_len"]
    slope = tl / (r_out - rt)
    Rb = r_out * 1.3 + 0.05
    zc = z_bot + slope * (Rb - rt)
    zlow = z_bot - 4 * P
    tip_cut = O.revolve_profile(([(0, z_bot)] if rt > 1e-4 else []) + [(rt, z_bot), (Rb, zc), (Rb, zlow), (0, zlow)])
    rod = O.cut(rod, tip_cut)
    top_cut = O.box(4 * Rb, 4 * Rb, z_top, z_top + (turns + 2) * P)
    return O.cut(rod, top_cut)


def body(p):
    """Threaded body plus the unthreaded shank / neck up to the head."""
    b = threaded_body(p)
    z_top = -M.shank_length(p) + M.thread_length(p)
    if z_top < -1e-9:
        b = O.fuse(b, O.cylinder(p["shank_d"] / 2, -z_top, z_top))
    return b


# --------------------------------------------------------------------- heads
def head_solid(p):
    h = p["head"]
    if h in ("rounded", "socket"):
        R, k, r = p["dk"] / 2, p["k"], p["r"]
        seg = [("line", (0, 0)), ("line", (R, 0))]
        if r > 1e-4:
            c = math.cos(math.pi / 4)
            seg += [("line", (R, k - r)), ("arc", (R - r + r * c, k - r + r * c), (R - r, k))]
        else:
            seg += [("line", (R, k))]
        seg += [("line", (0, k))]
        return O.revolve_z(O.xz_face(seg))
    if h == "flat":
        k = M.flat_k(p)
        hc = k - p["e"]
        return O.revolve_profile([(0, 0), (p["d"] / 2, 0), (p["dk"] / 2, hc), (p["dk"] / 2, k), (0, k)])
    if h == "hex":
        s, k = p["s"], p["k"]
        corner = s / math.cos(math.radians(30))
        prism = O.extrude_z(O.polygon_face(O.regular_polygon(6, corner)), k)
        rb, rw = corner / 2 + 0.05, 0.95 * s / 2
        cham = O.revolve_profile([(0, 0), (rb, 0), (rb, k - (rb - rw) * math.tan(math.radians(30))), (rw, k), (0, k)])
        return O.common(prism, cham)
    raise ValueError(h)


# --------------------------------------------------------------------- drives (cutters, top face at z = k)
def _cone_profile(z_apex, half_angle, z_from, z_to):
    ta = math.tan(math.radians(half_angle))
    zf = max(z_from, z_apex)
    pts = [(0, zf)]
    if zf > z_apex + 1e-6:
        pts.append(((zf - z_apex) * ta, zf))
    pts += [((z_to - z_apex) * ta, z_to), (0, z_to)]
    return O.revolve_profile(pts)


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
            if sgn == -1:
                pts += [tp, c1]
            else:
                pts.append(tp)
    h = z1 - z0
    core = O.extrude_z(O.polygon_face([O.pnt(x, y, z0) for x, y in pts]), h)
    for i in range(6):
        a = math.radians(60 * i)
        core = O.fuse(core, O.cylinder(ri, h, z0, dl * math.cos(a), dl * math.sin(a)))
    for i in range(6):
        b = math.radians(60 * i + 30)
        core = O.cut(core, O.cylinder(re, h, z0, d2 * math.cos(b), d2 * math.sin(b)))
    return O.clean(core)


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
        prism = O.extrude_z(O.polygon_face(O.regular_polygon(6, 2 * Rc, zb - hc)), top - zb + hc)
        return O.common(prism, O.revolve_profile([(0, zb - hc), (Rc, zb), (Rc, top), (0, top)]))
    if drv in ("phillips", "jis"):
        m, b, _ = (S.PH if drv == "phillips" else S.JIS)[p["drive_size"]]
        wing_a, ctr_a, ctr_r = (26.5, 46.0, 0.30 * m) if drv == "phillips" else (28.0, 46.0, 0.27 * m)
        apex = k - (m / 2) / math.tan(math.radians(wing_a))
        wings = O.fuse(O.box(m + 4, b, zb, top), O.box(b, m + 4, zb, top))
        wings = O.common(wings, _cone_profile(apex, wing_a, zb, top))
        center = _cone_profile(k - ctr_r / math.tan(math.radians(ctr_a)), ctr_a, zb, top)
        return O.clean(O.fuse(wings, center))
    if drv == "slot":
        return O.box(p["slot_n"], M.head_outer(p) + 4, zb, top)
    if drv in ("torx", "tamper_torx"):
        A, B = S.TORX[p["drive_size"]]
        prism = _torx_prism(A, B, zb, top)
        if drv == "tamper_torx":
            pin_top = k - 0.1 * t
            prism = O.cut(prism, O.cylinder(p["pin_d"] / 2, pin_top - zb + 1, zb - 1))
        return prism
    raise ValueError(drv)


def head(p):
    h = head_solid(p)
    c = drive_cutter(p)
    return h if c is None else O.cut(h, c)


# --------------------------------------------------------------------- assembly
def assemble(body_shape, head_shape):
    shape = O.clean(O.fuse(body_shape, head_shape))
    sol = O.solids(shape)
    return sol[0] if len(sol) == 1 else shape


def build(p):
    return assemble(body(p), head(p))
