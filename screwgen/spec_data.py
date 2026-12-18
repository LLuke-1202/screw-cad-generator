"""Reference data for ScrewGen (all lengths in mm).

Sources (see 螺絲生成器_參數架構_v3.xlsx):
  machine metric  ISO 261 / ISO 724      machine inch  ASME B1.1 (UNC/UNF/UNEF)
  sheet metal     ISO 1478 / ASME B18.6.4 (AB)
  PT (K series)   EJOT PT compatible catalogue (≈ WN 1452): d1 / d2 / P
  Delta PT        public EJOT Delta PT table: d / P ; d3 estimated 0.62 d (no public data)
  heads           ISO 7045, 7380, 1207, 4762, 7046/10642, 4017
  drives          ISO 4757 (PH), JIS B 1012, ISO 10664 (Torx), ISO 4762 (hex)
"""
INCH = 25.4

THREAD_TYPES = ["machine", "sheet_metal", "pt", "delta_pt"]
TYPE_TOKEN = {"machine": "Machine", "sheet_metal": "SheetMetal", "pt": "PT", "delta_pt": "DeltaPT"}

# ---------------------------------------------------------------- metric machine (ISO 261)
# size: (d, coarse, fine, extra_fine)
METRIC = {
    "M1": (1.0, .25, .2, None), "M1.2": (1.2, .25, .2, None), "M1.4": (1.4, .3, .2, None),
    "M1.6": (1.6, .35, .2, None), "M2": (2.0, .4, .25, None), "M2.5": (2.5, .45, .35, None),
    "M3": (3.0, .5, .35, None), "M3.5": (3.5, .6, .35, None), "M4": (4.0, .7, .5, None),
    "M5": (5.0, .8, .5, None), "M6": (6.0, 1.0, .75, None), "M8": (8.0, 1.25, 1.0, .75),
    "M10": (10.0, 1.5, 1.25, 1.0),
}
# ---------------------------------------------------------------- UN (ASME B1.1): major inch, UNC, UNF, UNEF tpi
UN = {
    "#1": (.073, 64, 72, None), "#2": (.086, 56, 64, None), "#3": (.099, 48, 56, None),
    "#4": (.112, 40, 48, None), "#5": (.125, 40, 44, None), "#6": (.138, 32, 40, None),
    "#8": (.164, 32, 36, None), "#10": (.190, 24, 32, None), "#12": (.216, 24, 28, 32),
    "1/4": (.250, 20, 28, 32), "5/16": (.3125, 18, 24, 32), "3/8": (.375, 16, 24, 32),
    "7/16": (.4375, 14, 20, 28), "1/2": (.500, 13, 20, 28),
}
# ---------------------------------------------------------------- sheet metal tapping
ST = {  # ISO 1478: d, d3, P
    "ST2.2": (2.24, 1.63, .8), "ST2.9": (2.90, 2.18, 1.1), "ST3.5": (3.53, 2.64, 1.3),
    "ST3.9": (3.90, 2.92, 1.3), "ST4.2": (4.22, 3.10, 1.4), "ST4.8": (4.80, 3.58, 1.6),
    "ST5.5": (5.46, 4.17, 1.8), "ST6.3": (6.25, 4.88, 1.8),
}
AB = {  # ASME B18.6.4 type AB: major inch, tpi ; minor approximated (to be checked against table)
    "#2": (.086, 32), "#3": (.099, 28), "#4": (.112, 24), "#5": (.125, 20), "#6": (.138, 20),
    "#7": (.151, 19), "#8": (.164, 18), "#10": (.190, 16), "#12": (.216, 14), "#14": (.250, 14),
}
AB_MINOR_RATIO = 0.70  # ≈ d3/d for AB threads (approximation)
# ---------------------------------------------------------------- plastic
PT = {  # K: d1, d2, P
    "K16": (1.6, .92, .67), "K18": (1.8, 1.04, .80), "K20": (2.0, 1.15, .89), "K22": (2.2, 1.25, .98),
    "K25": (2.5, 1.40, 1.12), "K30": (3.0, 1.66, 1.34), "K35": (3.5, 1.91, 1.57), "K40": (4.0, 2.17, 1.79),
    "K45": (4.5, 2.42, 2.02), "K50": (5.0, 2.68, 2.24), "K60": (6.0, 3.19, 2.69),
}
DELTA_PT = {  # size: d, P
    "20": (2.0, .78), "22": (2.2, .85), "25": (2.5, .95), "30": (3.0, 1.12), "35": (3.5, 1.29),
    "40": (4.0, 1.46), "45": (4.5, 1.63), "50": (5.0, 1.80), "60": (6.0, 2.14), "70": (7.0, 2.48),
    "80": (8.0, 2.82), "100": (10.0, 3.50),
}
DELTA_PT_MINOR_RATIO = 0.62  # estimate (Q6)


def sizes(system, ttype):
    """List of size keys valid for unit system + thread type."""
    if ttype == "machine":
        return list(METRIC) if system == "metric" else list(UN)
    if ttype == "sheet_metal":
        return list(ST) if system == "metric" else list(AB)
    if ttype == "pt":
        return list(PT) if system == "metric" else []
    if ttype == "delta_pt":
        return list(DELTA_PT) if system == "metric" else []
    return []


def pitches(system, ttype, size):
    """{series: pitch_mm or None}; None = not available (shown greyed out)."""
    if ttype == "machine":
        if system == "metric":
            _, c, f, e = METRIC[size]
            return {"coarse": c, "fine": f, "extra_fine": e}
        _, c, f, e = UN[size]
        return {k: (INCH / v if v else None) for k, v in (("coarse", c), ("fine", f), ("extra_fine", e))}
    return {"coarse": thread_basic(system, ttype, size, "coarse")["pitch"], "fine": None, "extra_fine": None}


def thread_basic(system, ttype, size, series="coarse"):
    """Standard d, d3, pitch, flank angle, crest flat for a size."""
    if ttype == "machine":
        if system == "metric":
            d = METRIC[size][0]
        else:
            d = UN[size][0] * INCH
        p = pitches(system, ttype, size)[series]
        if p is None:
            raise ValueError(f"{size} has no {series} pitch")
        return dict(d=d, d3=d - 1.22687 * p, pitch=p, flank=60.0, crest=p / 8)
    if ttype == "sheet_metal":
        if system == "metric":
            d, d3, p = ST[size]
        else:
            d_in, tpi = AB[size]
            d, p = d_in * INCH, INCH / tpi
            d3 = d * AB_MINOR_RATIO
        return dict(d=d, d3=d3, pitch=p, flank=60.0, crest=0.06 * p)
    if ttype == "pt":
        d, d3, p = PT[size]
        return dict(d=d, d3=d3, pitch=p, flank=30.0, crest=0.06 * p)
    if ttype == "delta_pt":
        d, p = DELTA_PT[size]
        return dict(d=d, d3=d * DELTA_PT_MINOR_RATIO, pitch=p, flank=30.0, crest=0.06 * p)
    raise ValueError(ttype)


# ---------------------------------------------------------------- heads (metric tables, interpolated by d)
T_PAN = {1.6: (3.2, 1.3), 2: (4.0, 1.6), 2.5: (5.0, 2.1), 3: (5.6, 2.4), 3.5: (7.0, 2.6), 4: (8.0, 3.1),
         5: (9.5, 3.7), 6: (12, 4.6), 8: (16, 6.0), 10: (20, 7.5)}
T_BUTTON = {3: (5.7, 1.65), 4: (7.6, 2.2), 5: (9.5, 2.75), 6: (10.5, 3.3), 8: (14, 4.4), 10: (17.5, 5.5)}
T_CHEESE = {1.6: (3.0, 1.1), 2: (3.8, 1.4), 2.5: (4.5, 1.8), 3: (5.5, 2.0), 4: (7.0, 2.6), 5: (8.5, 3.3),
            6: (10, 3.9), 8: (13, 5.0), 10: (16, 6.0)}
T_SOCKET = {1.6: (3.0, 1.6), 2: (3.8, 2), 2.5: (4.5, 2.5), 3: (5.5, 3), 4: (7, 4), 5: (8.5, 5), 6: (10, 6),
            8: (13, 8), 10: (16, 10)}
T_FLAT = {1.6: 3.0, 2: 3.8, 2.5: 4.7, 3: 5.5, 3.5: 7.3, 4: 8.4, 5: 9.3, 6: 11.3, 8: 15.8, 10: 18.3}
T_HEX = {1.6: (3.2, 1.1), 2: (4, 1.4), 2.5: (5, 1.7), 3: (5.5, 2), 3.5: (6, 2.4), 4: (7, 2.8), 5: (8, 3.5),
         6: (10, 4), 8: (13, 5.3), 10: (16, 6.4)}
BLEND_RATIO = {"pan": 0.45, "button": 0.9, "cheese": 0.15}  # r = ratio * k
T_SLOT = {1.6: .4, 2: .5, 2.5: .6, 3: .8, 3.5: 1.0, 4: 1.2, 5: 1.2, 6: 1.6, 8: 2.0, 10: 2.5}


def interp(table, d):
    keys = sorted(table)
    val = lambda k: table[k] if isinstance(table[k], tuple) else (table[k],)
    if d <= keys[0]:
        return tuple(v * d / keys[0] for v in val(keys[0]))
    if d >= keys[-1]:
        return tuple(v * d / keys[-1] for v in val(keys[-1]))
    for a, b in zip(keys, keys[1:]):
        if a <= d <= b:
            t = (d - a) / (b - a)
            return tuple(x + (y - x) * t for x, y in zip(val(a), val(b)))


# ---------------------------------------------------------------- drives
PH = {"PH0": (1.9, .61, 1.0), "PH1": (3.0, .97, 1.5), "PH2": (4.4, 1.47, 2.2), "PH3": (6.9, 2.41, 3.4),
      "PH4": (9.0, 3.48, 4.5)}  # m (top dia), b (wing width), t
JIS = {"JIS0": (1.9, .61, .85), "JIS1": (3.0, .97, 1.3), "JIS2": (4.4, 1.47, 1.9), "JIS3": (6.9, 2.41, 2.9)}
TORX = {"T5": (1.42, 1.02), "T6": (1.70, 1.23), "T8": (2.31, 1.65), "T9": (2.50, 1.80), "T10": (2.74, 1.98),
        "T15": (3.27, 2.35), "T20": (3.86, 2.75), "T25": (4.43, 3.18), "T27": (4.99, 3.56), "T30": (5.52, 3.95),
        "T40": (6.65, 4.76), "T45": (7.82, 5.62), "T50": (8.83, 6.30)}
HEX_METRIC = [0.7, 0.9, 1.3, 1.5, 2, 2.5, 3, 4, 5, 6, 8]
HEX_INCH = {"0.050in": .05, "1/16in": 1 / 16, "5/64in": 5 / 64, "3/32in": 3 / 32, "7/64in": 7 / 64,
            "1/8in": .125, "9/64in": 9 / 64, "5/32in": 5 / 32, "3/16in": 3 / 16, "7/32in": 7 / 32,
            "1/4in": .25, "5/16in": 5 / 16}
DRIVES = ["none", "hex", "phillips", "jis", "slot", "torx", "tamper_torx"]


def drive_sizes(drive, system="metric"):
    if drive == "phillips":
        return list(PH)
    if drive == "jis":
        return list(JIS)
    if drive in ("torx", "tamper_torx"):
        return list(TORX)
    if drive == "hex":
        return [f"{v:g}" for v in HEX_METRIC] if system == "metric" else list(HEX_INCH)
    return []


def hex_mm(label):
    return HEX_INCH[label] * INCH if label in HEX_INCH else float(label)


def drive_outer(drive, size, slot_n=None, dk=None):
    """Outer size (mm) used for the 'outer > 0.8 head dia' rule."""
    if drive == "phillips":
        return PH[size][0]
    if drive == "jis":
        return JIS[size][0]
    if drive in ("torx", "tamper_torx"):
        return TORX[size][0]
    if drive == "hex":
        return hex_mm(size) / 0.8660254
    return 0.0


def _pick(d, pairs):
    for lim, v in pairs:
        if d <= lim + 1e-6:
            return v
    return pairs[-1][1]


def default_drive_size(drive, d, head):
    if drive in ("phillips", "jis"):
        s = _pick(d, [(2.0, 0), (3.0, 1), (5.0, 2), (6.5, 3), (99, 4)])
        return ("PH%d" % s) if drive == "phillips" else ("JIS%d" % min(s, 3))
    if drive in ("torx", "tamper_torx"):
        return _pick(d, [(1.6, "T5"), (2, "T6"), (2.5, "T8"), (3, "T10"), (3.5, "T15"), (4, "T20"), (5, "T25"),
                         (6, "T30"), (8, "T40"), (99, "T50")])
    if drive == "hex":
        if head == "socket":
            return _pick(d, [(1.6, "1.5"), (2, "1.5"), (2.5, "2"), (3, "2.5"), (4, "3"), (5, "4"), (6, "5"),
                             (8, "6"), (99, "8")])
        return _pick(d, [(2, "1.3"), (2.5, "1.5"), (3, "2"), (4, "2.5"), (5, "3"), (6, "4"), (8, "5"), (99, "6")])
    return ""
