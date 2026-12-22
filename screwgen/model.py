"""Screw parameters: standard defaults and out-of-spec validation. All lengths mm."""
import math
from . import spec_data as S

STD_LENGTHS = [2, 2.5, 3, 4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 25, 30, 35, 40, 45, 50, 55, 60, 70, 80, 90, 100]
ALLOWED_TIPS = {"machine": ["flat"], "sheet_metal": ["pointed", "blunt"], "pt": ["blunt", "pointed"],
                "delta_pt": ["blunt", "pointed"]}
MIN_FLAT = 0.02  # mm, minimum crest flat (no knife edges)


def default_length(d, system="metric"):
    if system == "inch":
        step = S.INCH / 8
        return math.ceil(3 * d / step - 1e-9) * step
    return float(next((L for L in STD_LENGTHS if L >= 3 * d), round(4 * d)))


def head_defaults(head, d, preset="pan", angle=None, system="metric"):
    if head == "rounded":
        tab = {"pan": S.T_PAN, "button": S.T_BUTTON, "cheese": S.T_CHEESE}[preset]
        dk, k = S.interp(tab, d)
        return dict(dk=dk, k=k, r=S.BLEND_RATIO[preset] * k)
    if head == "socket":
        dk, k = S.interp(S.T_SOCKET, d)
        return dict(dk=dk, k=k, r=0.08 * d)
    if head == "flat":
        dk = S.interp(S.T_FLAT, d)[0]
        a = angle or (90.0 if system == "metric" else 82.0)
        return dict(dk=dk, angle=a, e=max(0.1, 0.05 * d))
    if head == "hex":
        s, k = S.interp(S.T_HEX, d)
        return dict(s=s, k=k)
    raise ValueError(head)


def flat_k(p):
    return (p["dk"] - p["d"]) / 2 / math.tan(math.radians(p["angle"] / 2)) + p["e"]


def head_height(p):
    return flat_k(p) if p["head"] == "flat" else p["k"]


def head_outer(p):
    return p["s"] if p["head"] == "hex" else p["dk"]


def drive_defaults(p):
    drv, k, d = p["drive"], head_height(p), p["d"]
    out = {}
    if drv == "none":
        return dict(drive_size="", t=0.0)
    size = p.get("drive_size") or S.default_drive_size(drv, d, p["head"])
    if size not in S.drive_sizes(drv, p["system"]) and drv != "slot":
        size = S.default_drive_size(drv, d, p["head"])
    out["drive_size"] = size if drv != "slot" else ""
    flat = p["head"] == "flat"
    if drv in ("phillips", "jis"):
        tab = S.PH if drv == "phillips" else S.JIS
        t = tab[size][2] * (1.05 if flat else 1.0)
        out["t"] = min(t, 0.75 * k)
    elif drv == "slot":
        out["slot_n"] = S.interp(S.T_SLOT, d)[0]
        out["t"] = (0.5 if flat else 0.55) * k
    elif drv == "hex":
        out["t"] = (0.5 if p["head"] == "socket" else 0.6) * k
    elif drv in ("torx", "tamper_torx"):
        out["t"] = (0.5 if p["head"] == "socket" else 0.6) * k
        if drv == "tamper_torx":
            out["pin_d"] = 0.3 * S.TORX[size][0]
    return out


def tip_defaults(p):
    d, d3, P, tip = p["d"], p["d3"], p["pitch"], p["tip"]
    if tip == "flat":
        return dict(tip_len=(d - d3) / 2 + 0.1 * P, tip_d=0.9 * d3)
    if tip == "blunt":
        return dict(tip_len=1.0 * P, tip_d=0.7 * d3)
    return dict(tip_len=2.2 * P, tip_d=0.25 * d3)


def defaults(system="metric", ttype="machine", size=None, series="coarse", head="rounded", preset="pan",
             drive="phillips", drive_size=None, tip=None, L=None, left=False, pn="", custom_pitch=None,
             threading="full", angle=None, nylok=False):
    if size not in S.sizes(system, ttype):
        size = S.sizes(system, ttype)[0]
    if ttype != "machine":
        series = "coarse"
    elif series != "custom" and S.pitches(system, ttype, size).get(series) is None:
        series = "coarse"
    tb = S.thread_basic(system, ttype, size, "coarse" if series == "custom" else series)
    if series == "custom":
        cp = float(custom_pitch) if custom_pitch else tb["pitch"]
        tb.update(pitch=cp, d3=tb["d"] - 1.22687 * cp, crest=cp / 8)
    p = dict(system=system, ttype=ttype, size=size, series=series if ttype == "machine" else "coarse",
             d=tb["d"], d3=tb["d3"], pitch=tb["pitch"], flank=tb["flank"], crest=max(tb["crest"], MIN_FLAT),
             left=left, head=head, preset=preset, drive=drive, drive_size=drive_size, pn=pn,
             nylok=bool(nylok) and ttype == "machine")
    p["L"] = float(L) if L else default_length(p["d"], system)
    p["threading"], p["b"] = threading, None
    p["shank_d"] = round(pitch_dia(p), 4)
    p.update(head_defaults(head, p["d"], preset, angle, system))
    p.update(drive_defaults(p))
    p["tip"] = tip if tip in ALLOWED_TIPS[ttype] else ALLOWED_TIPS[ttype][0]
    p.update(tip_defaults(p))
    if threading == "partial":
        p["b"] = default_b(p)
    return p


def default_b(p):
    """ISO 888-style b = 2d + 6, kept inside the valid window."""
    Ls, lo = shank_length(p), p["tip_len"] + 2 * p["pitch"]
    hi = Ls - max(p["pitch"], 0.15 * Ls)
    return round(min(max(2 * p["d"] + 6, lo), max(hi, lo)), 2)


def shank_length(p):
    return p["L"] - (flat_k(p) if p["head"] == "flat" else 0.0)


def neck_length(p):
    """Unthreaded neck under a countersunk head (avoids crest / cone-edge coincidence)."""
    return p["pitch"] if (p["head"] == "flat" and p["threading"] == "full") else 0.0


def pitch_dia(p):
    return p["d"] - 0.6495 * p["pitch"] if p["flank"] == 60 else (p["d"] + p["d3"]) / 2


def thread_length(p):
    return shank_length(p) - neck_length(p) if p["threading"] == "full" else p["b"]


def thread_engagement(p):
    """Number of full-profile threads (thread length minus tip zone) / P."""
    return max(0.0, thread_length(p) - p["tip_len"]) / p["pitch"]


def tooth(p):
    """Thread tooth geometry: depth h, base width at root, overlap into core."""
    h = (p["d"] - p["d3"]) / 2
    ov = 0.05 * p["pitch"]
    base = p["crest"] + 2 * (h + ov) * math.tan(math.radians(p["flank"] / 2))
    return h, ov, base


def validate(p):
    """List of (field, message). Empty list = can be modelled."""
    E = []
    add = lambda f, m: E.append((f, m))
    d, d3, P = p["d"], p["d3"], p["pitch"]
    pos = ["d", "d3", "pitch", "L", "tip_len"] + (["dk"] if p["head"] != "hex" else ["s"])
    for f in pos:
        if not (p.get(f) or 0) > 0:
            add(f, f"{f} must be > 0")
    if E:
        return E
    # --- thread
    if p["series"] == "custom" and not (0.1 <= P <= 0.33 * d):
        add("pitch", f"Custom pitch must be 0.1–{0.33 * d:.3f} mm (minor dia. ≥ 0.6 d)")
    if not (0.5 * d - 1e-9 <= d3 < d):
        add("d3", f"Minor dia. must be ≥ 0.5 d ({0.5 * d:.3f}) and < d")
    if not (20 <= p["flank"] <= 90):
        add("flank", "Flank angle must be 20–90°")
    if p["crest"] < MIN_FLAT:
        add("crest", f"Crest flat must be ≥ {MIN_FLAT} mm")
    _, _, base = tooth(p)
    if base >= 0.95 * P:
        add("crest", "Thread profile wider than the pitch: reduce crest flat / flank angle or increase pitch")
    if p["L"] / P > 300:
        add("L", "More than 300 thread turns: length too long for this pitch")
    # --- length
    Ls = shank_length(p)
    if Ls < p["tip_len"] + 2 * P:
        add("L", f"Length too short: needs ≥ tip + 2 threads ({p['tip_len'] + 2 * P + (p['L'] - Ls):.2f} mm)")
    if p["threading"] == "partial":
        b = p.get("b") or 0
        if not (p["tip_len"] + 2 * P <= b < Ls):
            add("b", f"Thread length must be {p['tip_len'] + 2 * P:.2f} – <{Ls:.2f} mm")
        if not (d3 <= p["shank_d"] <= d - 0.02):
            add("shank_d", f"Shank dia. must be {d3:.3f} – {d - 0.02:.3f} mm (≥ 0.01 mm below the crest)")
    # --- tip
    if p["tip"] not in ALLOWED_TIPS[p["ttype"]]:
        add("tip", f"Tip '{p['tip']}' not available for this thread type")
    if not (0 <= p["tip_d"] < d3):
        add("tip_d", "Tip dia. must be < minor dia.")
    # --- head
    if p["head"] in ("rounded", "socket"):
        if p["dk"] < 1.3 * d:
            add("dk", f"Head dia. must be ≥ 1.3 d ({1.3 * d:.2f})")
        if p["k"] < 0.2 * d:
            add("k", "Head height must be ≥ 0.2 d")
        if not (0 <= p["r"] < p["k"]):
            add("r", "Top blend must be < head height")
    elif p["head"] == "flat":
        if p["dk"] <= d * 1.05:
            add("dk", "Head dia. must be > d")
        if p["angle"] not in (60.0, 82.0, 90.0, 100.0):
            add("angle", "Countersink angle must be 60 / 82 / 90 / 100°")
        if not (0 <= p["e"] < 0.5 * flat_k(p)):
            add("e", "Top edge must be < 50 % of head height")
    elif p["head"] == "hex":
        if p["s"] < 1.3 * d:
            add("s", f"Across flats must be ≥ 1.3 d ({1.3 * d:.2f})")
        if p["k"] < 0.2 * d:
            add("k", "Head height must be ≥ 0.2 d")
    # --- drive
    if p["drive"] != "none":
        k, outer = head_height(p), S.drive_outer(p["drive"], p.get("drive_size"))
        if p["drive"] == "slot":
            n = p.get("slot_n") or 0
            if not (0 < n < 0.4 * head_outer(p)):
                add("slot_n", "Slot width must be < 0.4 × head dia.")
        elif outer > 0.8 * head_outer(p):
            add("drive_size", "Drive too large for the head (outer > 0.8 × head dia.)")
        t = p.get("t") or 0
        if not (0 < t < k):
            add("t", f"Recess depth must be > 0 and < head height ({k:.2f})")
        if p["head"] in ("rounded", "socket") and p["drive"] != "slot" and p.get("r", 0) > 0:
            top_flat = p["dk"] / 2 - p["r"]
            if outer / 2 > top_flat + 1e-9 and p["head"] == "socket":
                add("r", "Top blend runs into the drive recess")
        if p["head"] == "flat" and p["drive"] != "slot":
            # wall between recess side and cone at recess bottom
            z = k - t
            cone_r = p["d"] / 2 + max(0.0, z) * math.tan(math.radians(p["angle"] / 2))
            rr = {"phillips": outer / 2 - 0.5 * t, "jis": outer / 2 - 0.45 * t}.get(p["drive"], outer / 2)
            if cone_r - rr < 0.2:
                add("t", "Recess too deep for the countersink (wall < 0.2 mm)")
        if p["drive"] == "tamper_torx":
            B = S.TORX[p["drive_size"]][1]
            if not (0 < p.get("pin_d", 0) < B - 0.2):
                add("pin_d", "Pin dia. must be < inner dia. B − 0.2 mm")
    return E
