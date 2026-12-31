# Journal Studio · Codex handoff

## v0.10 development on main

The source and local package recipes target 0.10-dev. The public downloads and Windows Actions hash remain pinned to 0.9. No release or application license has been selected.

- Run `python3 -m unittest discover -s tests` for fixture tests and `.venv/bin/python tests/linux_smoke.py` for the Chromium integration test. The suite exercises legacy profile loading, Canon media, asymmetric guides, rotation, explicit fitting and mock submissions. The unit tests, Chromium and Firefox checks passed on Linux. Set `STUDIO_TEST_BROWSER=firefox` for the Firefox run after installing it through Playwright.
- `printing/cups.py` reads queue capabilities and optional model metadata. `profiles.py` contains model policies. `capabilities.py` resolves driver choices and `validation.py` checks the print request against the server snapshot. Keep raw CUPS identifiers separate from translated labels.
- Project files retain editable crops. Store top, right, bottom and left trim amounts in original image pixels. Rotate them into the preview orientation and back when applying. Each crop uses the original source. The resulting full-resolution PNG feeds the existing preview and both PDF paths. The Linux smoke test checks free and locked sizes, rotation, reset and mock CUPS output.
- Hardware insets use feed coordinates. The UI transforms these to document coordinates. Saved guides are in document coordinates. Layout or guide conflicts block output until resolved. Hardware conflicts prompt before printing. Fit selected picture respects known hardware limits and active guides.
- Version 2 profiles use named options. Back up v0.9 preferences before testing a downgrade. Use temporary test directories. Model margins come from supplied measurements and are not live IPP queries. Unknown margins remain unknown.
- Both development installers were built locally and extracted to compare the source and assets. The Windows UI smoke scenario passed under Linux Chromium with a mock queue and stubbed print dialog. Native Windows installation remains outstanding.
- Physical test on Linux Mint with the SELPHY CP1300, `Postcard.Borderless` (100 × 148 mm) and `print-scaling=none`. The owner measured the printed photos and confirmed the intended dimensions. No numeric tolerance or edge-cropping measurement was recorded. The original `implicitclass` queue stopped when cups-browsed failed to supply a destination. Direct IPP with a printer-generated Apple Raster driver completed the existing job. This was a local CUPS configuration change. See both READMEs for recovery steps.

## v0.9 baseline

Version 0.9 is the first publication candidate. The initial source and installer snapshot is commit `215a1fa`. The handoff commit adds developer documentation, a portable Linux test and VS Code tasks. The app and installers are unchanged. Earlier prototypes were separate downloads and have no Git commit history here.

The public repository is [lxwangruc/Journal-Studio](https://github.com/lxwangruc/Journal-Studio). The published v0.9 baseline is `26fa98e` on `main`. The [first Windows run](https://github.com/lxwangruc/Journal-Studio/actions/runs/52827419345) was manually dispatched and queued at takeover. Check its result before claiming native validation. The project owner has not selected an application license. The bundled dependencies retain their own licenses.

## Run in VS Code

Open this folder, which contains AGENTS.md, studio.py and assets/. Use **Terminal → Run Task → Journal Studio: Run from source** or run the following command in the integrated terminal.

```sh
python3 studio.py
```

The local server prints its loopback URL and tries to launch a browser. Open that URL manually if needed. Stop with Ctrl+C. Avoid confusing this source instance with a previously installed launcher. The runtime uses Python 3.9+ standard library modules. The PDF libraries are already bundled. Test dependencies below are separate.

## Architecture and layout

| Component | Responsibilities |
|---|---|
| studio.py, Python portion | Browser launch, preferences, OS integration, CUPS, loopback HTTP and asset delivery |
| Embedded HTML and JavaScript | Paper and canvas state, zoom, translation, PNG text overlays, image layout and printing |
| assets/ | PDF.js preview and worker, pdf-lib export, font resources, character maps and license notices |
| package.sh / setup.nsi | Debian package and optional NSIS installer with embedded Windows Python |
| configure.py | Rewrites the GitHub destination for a fork. Check both READMEs and package metadata afterward. |
| installers/ | Pinned 0.9 artifacts. Source edits alone do not rebuild them. |

Read the implementation around draw, render, update, fit, arrange, showPage, composite, pdf, printPDF and refresh. The CSS display scale is separate from document geometry. A 3 mm guide applies by default. The edge override allows zero coordinates but cannot override printer hardware. The preview uses the selected template page. The normal PDF export retains page content, while added text becomes a transparent bitmap. The simpler image-only path uses lossless compressed RGB. Preserve the calibration page with 3 and 8 mm frames and a 50 mm measuring line.

Linux presets live under XDG_CONFIG_HOME or ~/.config in JournalStudio/preferences.json. Windows uses the roaming application-data folder. Presets, language and printer profiles persist. Editable layouts can be saved locally. Imported fonts are session-only. Changing template pages keeps the overlays. The app exports one selected page at a time. The .jstudio format starts with the eight ASCII bytes JSTUDIO1, a four-byte little-endian JSON byte length, a UTF-8 manifest, and embedded binary assets in manifest order. Duplicate sources share one asset. Preserve the original and regenerate cropped PNGs. Text includes its editable fields and rendered PNG. Exclude imported font binaries, history, queue names and printer options.

Undo stores the last 40 layout changes, sharing original image and PDF references. Release object URLs only after all retained states have dropped them. The outer frame box controls bounds, spacing and placement. The photo keeps its dimensions. Preview uses SVG and PDF export uses vector rectangles with the same millimetre insets.

## Linux verification

On Linux Mint, use a dedicated virtual environment for test tools. If needed, install python3-venv through the OS package manager.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install playwright pymupdf pillow
.venv/bin/python -m playwright install chromium
.venv/bin/python tests/linux_smoke.py
```

The test launches the source server using temporary preferences and mock lpstat, lpoptions and lp commands. It creates its own sample files. To use a local Chromium binary instead of downloading a browser, set CHROMIUM_PATH to the executable path. The VS Code Linux test task uses .venv/bin/python.

Tested under Linux with Chromium and simulated CUPS: two 35 mm pictures on 77 × 105 mm, A4 landscape import and export, portrait CUPS job geometry, language switching with an open layout, and preference restoration. Earlier checks covered rotation, fit, font import, calibration and the owner's physical printer workflow. A full physical retest of 0.9 remains outstanding.

## Printer reference

The Epson ET-2850 queue used in development reported a 54–215.9 mm feed width and 86–1200 mm feed length. Its standard A4 and Letter printable regions have approximately 3 mm margins. Custom-size margins are estimates. Other models may differ. A common use case is cutting two 110 × 210 mm A5 Slim inserts from landscape A4, leaving 77 × 210 mm for covers. Half of that strip is 77 × 105 mm. Test this case when changing layout calculations.

## Other platforms and releases

Windows uses the system print dialog. The embedded Windows files were extracted and compared with the build. Simulated interface tests passed. Native Windows installation, printer drivers and physical output are unverified. Review WINDOWS-TEST.md and the Actions run after publishing. The installer workflow checks the pinned binary. The separate source workflow exercises the checkout in Edge with temporary preferences. Both stub the print dialog. Run `.venv/bin/python tests/windows_smoke.py --simulate` for the Linux simulation. macOS browser launch is experimental and untested. Both READMEs include instructions.

Run `sh package.sh` on Linux with dpkg-deb. The script also builds Windows when makensis is available and ../win contains the official Windows x64 Python embeddable distribution. See README.md. Review the package outputs in dist/ before replacing tracked installers. For a new version, update UI version, package metadata, README links, workflow paths and SHA-256 assertion in tests/windows_smoke.py. Keep the workflow read-only unless a release task explicitly requires more.

## Proposed roadmap

The approved v0.10 architecture separates discovered capabilities from saved user choices. The SELPHY CP1300 advertises custom media, but its default choices should be native Postcard, 89x119mm and 54x86mm with their bordered and borderless variants. Physical measurements cover only the borderless Postcard test above. Use synthetic queue names and fixtures for tests. Preserve Epson custom sizes, generic printing and v0.9 profiles.

Duplication, frames, undo and editable projects were brought forward. Other cut-apart layouts, free composition and release preparation are deferred.

## Open decisions

- Review the first native Windows CI run and collect macOS feedback.
- Decide which license to use before advertising reuse rights.
- Consider persistent imported fonts and independent multi-page editing after stabilizing the first release. These are ideas, not committed scope.
