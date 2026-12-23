"""File name / STEP part name:  [P/N_]Screw_<ThreadType>_<Size>_<Head>_<Drive>[_Nylok]  (no spaces).
Partially threaded: "-t" + thread length b after the length, e.g. M3x0.5x10-t6, No6-32x0.5in-t0.375in
(no brackets: Creo does not allow them in model names; lower-case t so it is not read as a Torx size)."""
import re
from . import spec_data as S

_BAD = re.compile(r'[\\/:*?"<>|\s#%&{}$!\'@+`=]+')


def _num(x):
    return f"{x:.3f}".rstrip("0").rstrip(".")


def _inch_size(size):
    if size.startswith("#"):
        return "No" + size[1:]
    if "/" in size:
        a, b = size.split("/")
        return _num(float(a) / float(b))
    return _num(float(size))


def size_token(p):
    L, sz, tt = p["L"], p["size"], p["ttype"]
    inch = p["system"] == "inch"
    Lt = (_num(L / S.INCH) + "in") if inch else _num(L)
    if tt == "machine":
        if inch:
            tok = f"{_inch_size(sz)}-{round(S.INCH / p['pitch'])}x{Lt}"
        else:
            tok = f"{sz}x{_num(p['pitch'])}x{Lt}"
    elif tt == "sheet_metal":
        tok = f"{_inch_size(sz)}-{round(S.INCH / p['pitch'])}x{Lt}" if inch else f"{sz}x{Lt}"
    else:  # pt (K30) / delta_pt (30)
        tok = f"{sz}x{Lt}"
    if p.get("threading") == "partial" and p.get("b"):
        tok += f"-t{_num(p['b'] / S.INCH)}in" if inch else f"-t{_num(p['b'])}"
    return tok + ("-LH" if p["left"] else "")


def head_token(p):
    h = p["head"]
    if h == "flat":
        return f"Flat-{_num(p['angle'])}"
    if h == "rounded":
        return "Rounded-" + p.get("preset", "pan").capitalize()
    return {"socket": "Socket", "hex": "Hex"}[h]


def drive_token(p):
    d, s = p["drive"], p.get("drive_size") or ""
    if d == "none":
        return "NoDrive"
    if d in ("phillips", "jis", "torx"):
        return s
    if d == "tamper_torx":
        return "TR" + s[1:]
    if d == "slot":
        return "Slot"
    if d == "hex":
        return "H" + (_num(S.hex_mm(s) / S.INCH) + "in" if s in S.HEX_INCH else s)
    return d


def clean_pn(pn):
    return _BAD.sub("-", (pn or "").strip()).strip("-")


def base_name(p):
    parts = ([clean_pn(p.get("pn"))] if clean_pn(p.get("pn")) else []) + [
        "Screw", S.TYPE_TOKEN[p["ttype"]], size_token(p), head_token(p), drive_token(p)]
    if p.get("nylok") and p["ttype"] == "machine":
        parts.append("Nylok")  # anti-loosening patch: name only, not modelled
    return "_".join(parts)
