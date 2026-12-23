ScrewGen v1.0.5 - Screw CAD Generator (macOS, Apple silicon M1/M2/M3/M4)

1. Unzip ScrewGen-mac-arm64.zip to get ScrewGen.app (you can move it to Applications).
2. Before the first launch, in Terminal (adjust the path if needed):
     xattr -cr ~/Downloads/ScrewGen.app
3. Double-click to open. No internet needed.
4. Log file: ~/Library/Logs/ScrewGen/screwgen.log

Self-test (no window), in Terminal:
  ~/Downloads/ScrewGen.app/Contents/MacOS/ScrewGen --selftest --out ~/Desktop/screwgen_test
  cat ~/Desktop/screwgen_test/selftest.log
