# Journal Studio

Read HANDOFF.md for the current release, test evidence and known limitations. The owner works in VS Code on Linux Mint. Keep the existing print workflow usable as you make changes.

## Product principles

Design in millimetres. Print at actual size. Keep the workflow approachable for people making journals, scrapbooks, planners and paper crafts, including those using offcuts. Preserve image resolution and proportions by default. Make resizing, cropping and scaling explicit. Distinguish editable guides from hardware limits. Preserve existing artwork dimensions and positions on paper, profile and template changes. Proportional shrinking requires an explicit action.

## Design constraints

- Keep the editor local and offline. Do not add uploads, telemetry or remote fonts to the print workflow. Use synthetic test data in commits and CI.
- Keep English and Simplified Chinese in sync, including warnings, confirmation dialogs, tooltips and accessibility labels. Translate display strings only. Preserve user content, queue names and driver option values.
- Treat millimetres as the layout unit and the lower-left sheet corner as the origin. PDF points are mm × 72 / 25.4. Screen zoom and pan must have no effect on print dimensions.
- Support independent picture sizing and quarter-turn rotations. Preserve proportions in locked modes. Keep the 1 mm automatic spacing, editable guide and optional edge placement unless asked to change them.
- Maintain the distinction between document orientation, feed dimensions and printable area. Keep landscape A4 as A4. Rotate the complete layout for CUPS, including the background and all overlays. Preserve the original orientation on PDF export.
- Preserve the loopback binding, host/origin checks, per-session token and validated print arguments. Use subprocess argument arrays. Keep printer-specific restrictions isolated from generic printer support.

## Development

- studio.py is the editor entry point. printing/ holds CUPS discovery, model policies, capability resolution and job validation. Keep model-specific restrictions there. It includes Python, HTML, CSS and JavaScript. assets/ holds third-party PDF libraries, fonts, maps and licenses. Keep vendored files separate from application edits.
- Use the VS Code tasks or commands in HANDOFF.md. Run the relevant tests after changes. Report exactly what you ran and distinguish simulation from physical or native Windows tests. The Linux smoke test uses mock printer commands.
- Keep existing user profiles and project files readable. Check the outer frame geometry as well as the picture dimensions. Include undo and save/reopen tests for layout changes. Avoid storing test data in real user settings. Do not print physical test pages unless the user asks for them.
- Update both READMEs for user-facing changes. Keep version numbers, package filenames and pinned installer tests consistent for releases. Avoid committing temporary files, local credentials, personal data, browser profiles or generated test output.
