# Windows verification

## Current source

The **Windows source and layout test** runs against the checkout on a Windows 2022 runner. Changes to the editor, printing package, bundled assets, source tests or source workflow trigger it. It runs the unit tests and `python -u tests/windows_smoke.py --source` with Edge and temporary settings. It checks blank-sheet controls, multiple pictures, profile restoration, bilingual layout, PDF export and a stubbed print dialog. Review the `windows-source-results` artifact. This check skips the installer and Start menu.

On Linux, use `.venv/bin/python tests/windows_smoke.py --simulate` with the Chromium setup in HANDOFF.md to exercise the same UI with a synthetic printer. This simulation cannot verify PowerShell, native Edge or installation.

## Pinned 0.9 installer

The workflow tests the exact installer in installers/. It runs on changes to the installer, test or workflow when GitHub Actions is enabled. To run it manually, go to Actions → Windows installer and layout test → Run workflow on the default branch. GitHub-hosted Windows runner minutes may count against your account allowance.

The job verifies the installer hash, performs a silent installation, launches the Start menu shortcut, detects the local server, then uses headless Edge to exercise the installed application. It checks whether the printer enumeration command succeeds. Zero printers on a hosted runner is acceptable. It imports a generated landscape A4 PDF, adds an image and text, and saves the export. It checks the print button with a stub and removes the installed app. The workflow does not publish a release or print anything.

Review the Actions log and windows-results artifact, including render.png and layout.png. Check Chinese glyphs visually because fonts depend on the runner. Native interactive prompts, SmartScreen, actual printer drivers and physical print quality still require separate testing. This test is pinned to 0.9. Update the executable path, SHA-256 and workflow trigger when testing a future build.
