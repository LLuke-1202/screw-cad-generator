# ScrewGen — Screw CAD Generator v1.0.1

Offline tool that builds real-thread screw models and exports STEP (AP214, mm, single solid).
Metric / inch · machine, sheet-metal tapping, PT (EJOT K), Delta PT · Flat / Rounded / Socket / Hex heads ·
Hex, Phillips, JIS, Slotted, Torx, Tamper Torx drives · Flat / Blunt / Pointed tips.

## Build (manual)
GitHub → Actions → **Build ScrewGen (manual)** → **Run workflow** → choose `windows` or `mac`.
Download the result under **Artifacts** at the bottom of the run page.
Windows gives two packages: `ScrewGen-windows-exe` (self-built exe) and `ScrewGen-windows-portable`
(official signed Python runtime + `ScrewGen.bat`, for PCs whose antivirus removes unsigned exe files).

## Repository layout
- `app.py` – entry point (window / `--selftest`)
- `assets/` – icon and Windows version info for the exe
- `tools/` – developer tools, not packaged (`dev_server.py` browser test mode, `stress_test.py`)
- `screwgen/` – engine: spec tables, defaults & validation, geometry, naming, STEP export with checks
- `web/` – user interface (HTML/CSS/JS, bundled three.js and fonts — no internet needed)
- `dist_docs/` – read-me files copied into the packages
- `.github/workflows/build-windows.yml` – packaging for Windows and macOS

Third-party: CadQuery/OCCT (LGPL), pywebview (BSD), three.js (MIT), Barlow / JetBrains Mono fonts (OFL).
