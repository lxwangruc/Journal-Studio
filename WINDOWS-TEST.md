# Windows test for the Journal Studio 0.9 installer

The workflow tests the exact installer in installers/. It runs on changes to the installer, test or workflow when GitHub Actions is enabled. To run it manually, go to Actions → Windows installer and layout test → Run workflow on the default branch. GitHub-hosted Windows runner minutes may count against your account allowance.

The job verifies the installer hash, performs a silent installation, launches the Start menu shortcut, detects the local server, then uses headless Edge to exercise the installed application. It checks whether the printer enumeration command succeeds. Zero printers on a hosted runner is acceptable. It imports a generated landscape A4 PDF, adds an image and text, and saves the export. It checks the print button with a stub and removes the installed app. The workflow does not publish a release or print anything.

Review the Actions log and windows-results artifact, including render.png and layout.png. Check Chinese glyphs visually because fonts depend on the runner. Native interactive prompts, SmartScreen, actual printer drivers and physical print quality still require separate testing. This test is pinned to 0.9. Update the executable path, SHA-256 and workflow trigger when testing a future build.
