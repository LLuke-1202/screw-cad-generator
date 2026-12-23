"""ScrewGen — offline screw CAD generator (STEP).

  ScrewGen                 normal window (pywebview)
  ScrewGen --selftest      no window: builds sample screws, exports + checks STEP, writes selftest.log
           [--out DIR]
  (developers: python tools/dev_server.py  ->  browser test mode, not part of the package)
Log: Windows -> next to the exe ; macOS -> ~/Library/Logs/ScrewGen/
"""
import json
import logging
import os
import platform
import sys
import threading
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # portable runtime: find screwgen/

APP_VERSION = "1.0.5"


def base_dir():
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def log_dir():
    if sys.platform == "darwin":
        d = os.path.expanduser("~/Library/Logs/ScrewGen")
    elif getattr(sys, "frozen", False):
        d = os.path.dirname(sys.executable)
    else:
        d = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(d, exist_ok=True)
    return d


LOG_PATH = os.path.join(log_dir(), "screwgen.log")
logging.basicConfig(filename=LOG_PATH, filemode="w", level=logging.INFO, encoding="utf-8",
                    format="%(asctime)s [%(threadName)s] %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("screwgen")


class LoggedAPI:
    """Wraps ScrewAPI so every call is logged; only public methods are exposed to JavaScript."""

    def __init__(self, api):
        self._api = api

    def _run(self, name, *a):
        t = time.time()
        try:
            r = getattr(self._api, name)(*a)
            if name not in ("build", "export", "kernel_status", "evaluate", "defaults", "catalog"):
                log.info("%s %.2fs", name, time.time() - t)   # build / export / kernel log their own details
            return r
        except Exception:
            log.error("%s FAILED\n%s", name, traceback.format_exc())
            raise

    def catalog(self): return self._run("catalog")
    def defaults(self, sel): return self._run("defaults", sel)
    def evaluate(self, p): return self._run("evaluate", p)
    def kernel_status(self): return self._run("kernel_status")
    def build(self, p): return self._run("build", p)
    def export(self, p): return self._run("export", p)
    def version(self): return APP_VERSION


# ---------------------------------------------------------------------------- selftest
def selftest(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    lines = [f"ScrewGen {APP_VERSION} selftest  os={platform.platform()} python={platform.python_version()}"]
    ok = True
    try:
        t = time.time()
        from screwgen.api import ScrewAPI
        api = ScrewAPI()
        k = api.kernel_status()
        lines.append(f"kernel ok={k['ok']} {time.time() - t:.2f}s")
        cases = [dict(size="M3"), dict(ttype="pt", size="K30", drive="torx"),
                 dict(system="inch", size="#6", head="flat"), dict(size="M6", head="hex", threading="partial", left=True)]
        for sel in cases:
            info = api.defaults(sel)
            t = time.time()
            r = api.export(info["params"], os.path.join(out_dir, info["name"] + ".step"))
            rep = r.get("report", {})
            lines.append(f"{info['name']}: ok={r['ok']} gap={max(rep.get('gap_edge', 9), rep.get('gap_vertex', 9)):.1e} "
                         f"solids={rep.get('solids')} {time.time() - t:.2f}s")
            ok = ok and r["ok"]
        info = api.defaults(dict(size="M4", drive="torx"))
        t = time.time(); api.build(info["params"]); t1 = time.time() - t
        info2 = api.defaults(dict(size="M4", drive="phillips"))
        t = time.time(); r2 = api.build(info2["params"]); t2 = time.time() - t
        lines.append(f"drive change re-uses thread: full {t1:.2f}s -> drive only {t2:.2f}s ok={r2['ok']}")
        ok = ok and r2["ok"]
    except Exception:
        lines.append(traceback.format_exc())
        ok = False
    lines.append("SELFTEST PASS" if ok else "SELFTEST FAIL")
    with open(os.path.join(out_dir, "selftest.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


# ---------------------------------------------------------------------------- window
def icon_path(ext="ico"):
    p = os.path.join(base_dir(), "assets", "ScrewGen." + ext)
    return p if os.path.isfile(p) else None


def win_taskbar_identity():
    """Give the process its own taskbar identity, so Windows groups and shows ScrewGen's icon instead of
    python's (portable package runs on pythonw.exe). Must be called before any window exists."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("WNC.ScrewGen")
    except Exception:
        log.exception("AppUserModelID not set")


def window_icon():
    """Icon file for the window. Windows (pywebview 6 WinForms) needs an .ico and loads it as a .NET Icon; an
    unusable file there crashes the window thread before it opens (v1.0.3 bug), so it is test-loaded here first,
    where an error can be caught. Mac / Linux use the PNG."""
    if sys.platform != "win32":
        return icon_path("png")
    path = icon_path("ico")
    if not path:
        return None
    try:
        import clr  # pythonnet, the same runtime pywebview uses
        clr.AddReference("System.Drawing")
        from System.Drawing import Icon
        Icon(path).Dispose()
        return path
    except Exception:
        log.exception("window icon unusable, default icon used: %s", path)
        return None


def log_uncaught():
    """Send any uncaught Python error (main or other threads) to screwgen.log - the program has no console."""
    sys.excepthook = lambda t, v, tb: log.error("UNCAUGHT", exc_info=(t, v, tb))
    threading.excepthook = lambda a: log.error("UNCAUGHT in thread %s", a.thread and a.thread.name,
                                               exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


def main():
    if "--selftest" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else log_dir()
        sys.exit(selftest(out))
    log.info("start %s os=%s python=%s frozen=%s", APP_VERSION, platform.platform(), platform.python_version(),
             getattr(sys, "frozen", False))
    log_uncaught()
    win_taskbar_identity()
    import webview
    from screwgen.api import ScrewAPI
    holder = {}

    def save_dialog(fname):
        dlg = getattr(webview, "FileDialog", None)
        res = holder["win"].create_file_dialog(dlg.SAVE if dlg else webview.SAVE_DIALOG, save_filename=fname,
                                               file_types=("STEP (*.step;*.stp)",))
        if not res:
            return None
        return res if isinstance(res, str) else res[0]

    core = ScrewAPI(save_dialog=save_dialog)
    holder["win"] = webview.create_window("ScrewGen — Screw CAD Generator", os.path.join(base_dir(), "web", "index.html"),
                                          js_api=LoggedAPI(core), width=1480, height=940, min_size=(1100, 700))
    # the page loads the CAD kernel itself (kernel_status) right after showing the bundled default model
    icon = window_icon()
    log.info("window icon: %s", icon)
    webview.start(http_server=True, icon=icon)
    log.info("window closed")


if __name__ == "__main__":
    main()
