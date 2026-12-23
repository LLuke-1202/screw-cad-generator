ScrewGen v1.0.5 - Screw CAD Generator (Windows, portable version)

This version starts with the official, digitally signed Python runtime (runtime\pythonw.exe,
signed by the Python Software Foundation) instead of a self-built exe.

1. Keep the folder structure: ScrewGen.bat, runtime\ and app\ must stay together.
2. Double-click ScrewGen.bat. A black window flashes for a moment and closes - that is normal.
   For a desktop icon: right-click ScrewGen.bat > Send to > Desktop (create shortcut).
   To give that shortcut the ScrewGen icon: right-click the shortcut > Properties >
   Change Icon... > Browse... > choose app\assets\ScrewGen.ico > OK.
3. No installation, no internet needed.
4. Log file: app\screwgen.log

Self-test (no window): type cmd in this folder's address bar, then
    runtime\python.exe app\app.py --selftest --out .
    type selftest.log
