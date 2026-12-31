# Journal Studio

[简体中文](README.zh-CN.md) · [Try it on macOS](#macos) · [Report a problem](https://github.com/lxwangruc/Journal-Studio/issues)

**Design in millimetres. Print at actual size.**

Journal Studio is a free, local-first layout and printing app for journal keepers, scrapbookers, planner enthusiasts and paper crafters. Use the paper you have, down to a leftover strip. For example, two 35 mm wide pictures fit side by side on a 77 mm wide offcut with a 1 mm gap and 3 mm on each side.

Choose **English** or **简体中文** in the top bar. The app remembers your language, paper presets and printer profiles on this computer. Images and PDFs stay local. No account is required.

## Try v0.10 from source

The downloads below contain v0.9. To try the development version, keep `studio.py`, `printing/` and `assets/` together and run `python3 studio.py`. Back up your preferences before switching between versions. The development version reads v0.9 profiles and saves driver settings by name. v0.9 expects them in a different format.

On a blank sheet, add a picture or PDF to enable printing. For calibration, select **Test sheet only** under **Paper** and use **Save test PDF** or **Print test via CUPS**. The system print dialog stays disabled in this mode.

1. On Linux, choose a CUPS queue under **Manage printers & defaults**. The SELPHY CP1300 offers Postcard (100 × 148 mm), L (89 × 119 mm) and Card (54 × 86 mm) when listed by the driver. Select **Borderless** for the corresponding native media. The Epson ET-2850 still supports custom offcuts. Select **PDF / system dialog** to design freely without the printer’s paper restrictions.
2. Check **Printable area** for known printer limits. The solid outline shows the hardware boundary. The dashed layout guide starts at 3 mm and can be adjusted separately on each side. Guides rotate with the sheet. Placement at 0 mm can still be clipped by the printer.
3. Switching paper, printer or template page keeps picture dimensions and positions. If a picture falls outside the sheet or guide, move it or use **Fit selected picture** to move it inside the available area and shrink it proportionally if necessary. **Fit** above the page changes only the zoom.
4. Save the setup as a default profile to restore the media, guides and available driver settings. CUPS jobs request actual size. Measure a calibration print when changing printers or paper. Borderless printing can enlarge or crop artwork.

### Save and reopen an editable project

Choose **Save project** to download a local `.jstudio` file. **Open project** reloads the sheet, guides, placement, pictures, crops, frames, editable text and selected PDF page. Save again after editing. The browser downloads a new copy. Printer settings stay with your computer.

**Keep project files private.** They contain the original pictures, including cropped-out areas and embedded metadata, and every page of the background PDF. Open only trusted projects. Imported font files are excluded. Existing text keeps its rendered appearance. To edit text made with an imported font, import it again or choose another font.

### Duplicate, frame and undo

- **Duplicate** (Ctrl+D) makes an independent copy with the same size, crop, rotation and frame. It looks for free space with a 1 mm gap. If there is no room, the sheet stays unchanged.
- **Picture frame** adds a border outside the photo. Thin black adds 0.5 mm per side, white adds 3 mm and double line adds 1.6 mm. Instant photo adds 3 mm on three sides and 10 mm at the bottom before rotation. A 35 × 35 mm photo with the instant frame measures 41 × 48 mm overall. The placement coordinates refer to the outside of the frame. Check **Including frame** before printing.
- **Undo** (Ctrl+Z) and **Redo** (Ctrl+Shift+Z or Ctrl+Y) cover up to 40 layout edits. A batch of pictures or one drag counts as one edit. Use ⌘ in place of Ctrl on Mac. Opening a project starts a new history. Printer settings and zoom are separate.

### Crop a picture in v0.10

Select a picture and choose **Crop picture**. Drag the handles to trim it and drag inside the frame to reposition the selection. Expand **Trim from each edge** to enter exact pixel counts. The preview shows the selected pixels and the resulting print size in millimetres.

- **Neither dimension locked** keeps the current print scale. Trimming makes the printed picture smaller.
- **Lock width** or **Lock height** lets you enter one dimension. The other follows the crop proportions.
- **Lock both** to enter a target size, such as 40 × 30 mm. The frame follows that ratio. Shrink the frame to zoom in or enlarge it to include more of the original.

Choose **Apply crop** to update only that picture. To undo the crop during the session, reopen it, choose **Restore full picture**, check the size and apply. The original file stays unchanged. Cropping is available for pictures only.

### SELPHY CP1300 on Linux

In a physical test on Linux Mint, the printed photos measured the intended dimensions on **100 × 148 mm borderless postcard paper** (`Postcard.Borderless`) with `print-scaling=none`. Bordered and other paper sizes still need physical checks.

If CUPS returns a job ID but nothing prints, check the queue before retrying. If the queue is paused and reports “No destination host name supplied by cups-browsed”, the following steps resolved the issue in our test.

1. Hold the pending job to prevent an unexpected print. In the system printer settings, keep the queue name and change the connection from `implicitclass://` to the printer’s direct IPP address, such as `ipp://<printer-address>:631/ipp/print`.
2. Select a driverless configuration generated from the printer’s capabilities that supports Apple Raster (`image/urf`). The previous queue passed PDFs to a separate service for conversion. Changing only the address would skip that conversion.
3. Enable the queue and resume the original job once. Refresh the printer list in Journal Studio. If the printer’s local hostname is unreliable, use a verified IP address and reserve it in your router.

## Get started with v0.9

| Platform | How to start |
|---|---|
| Linux Mint, Debian, Ubuntu | [Download the .deb](installers/Journal-Studio-0.9-Linux.deb?raw=true). Open it with your package manager, then launch Journal Studio from the applications menu. |
| Windows x64 | [Download the installer](installers/Journal-Studio-0.9-Windows-x64.exe?raw=true). The installer is unsigned. Native Windows testing is pending. See the [test notes](WINDOWS-TEST.md). |
| macOS | [Run from source in a browser](#macos). Experimental and untested. |

### macOS

**Untested on macOS.** There is no Mac installer yet. You can try the same interface in a browser using Python 3.9 or newer. No pip packages are required.

1. On the repository page choose **Code → Download ZIP**. Double-click the ZIP in Finder to extract it. Open the extracted folder and check that `studio.py` and `assets/` are side by side, along with `printing/` for v0.10.
2. Open **Terminal** and run `python3 --version`. If Python is missing or older than 3.9, install a current [Python 3 release for macOS](https://www.python.org/downloads/macos/), then reopen Terminal.
3. In Terminal, type `cd` followed by a space. Drag the extracted folder from Finder into Terminal and press Return. Then run the following command.

   ```sh
   python3 studio.py
   ```

4. Keep Terminal open. The app tries to open a browser automatically. If it doesn't, copy the full address printed in Terminal, including the port, into a recent Chrome or Firefox window. It looks like `http://127.0.0.1:54321`. The port changes each time.
5. For a first test, choose **Save exact-size PDF**. Open the result in Preview, choose **File → Print**, match the paper size, and use **100%** scale. Direct printer discovery and printing on macOS are unverified.
6. Export your work before closing the tab. Press **Control+C** in Terminal to stop the local server. If the page stops responding after the Mac sleeps, rerun the command and use the new address.

If you try it on a Mac, please [share your results](https://github.com/lxwangruc/Journal-Studio/issues) with your macOS version, browser and printer model. A successful launch is useful feedback too.

## Make your first sheet

1. Choose a paper preset or enter the actual sheet width and height in millimetres. For a template, choose **Open PDF as background** and select a page. The PDF sets the sheet dimensions.
2. Hold Ctrl (⌘ on Mac) to select several pictures, or add them one at a time. Drop in pictures, choose a fixed width or height and drag each one into place. **Arrange all** starts at the lower left with a 1 mm gap. Scroll to zoom, drag blank paper to pan and click **Fit** to see the full page.
3. Use **Add or edit text** for titles or captions. Imported fonts last for this session. For Chinese text, choose a font that includes Chinese characters.
4. Export the page or print. **Test sheet only** produces two frames and a 50 mm line so you can check the scale with a ruler.

**Check dimensions before printing.** Use a locked width or height to keep the original proportions. Start with full-resolution images. Changing the paper, guide or template page in v0.9 can shrink or move pictures to fit. Recheck their sizes and positions after these changes. For a new printer or paper, measure the calibration line before using your best paper.

**Save before closing.** Use Save project in the development version or export a PDF in v0.9. Layouts are not auto-saved. Only the selected PDF page is exported. Switching pages keeps the overlays. In v0.9 this may resize them. Added text is rasterized on export. The original PDF is unchanged. Use unlocked, flat PDFs from trusted sources.

## Printer setup

Add the printer in your system settings, refresh the printer list, then save a named profile under **Manage printers & defaults**. Linux direct printing uses CUPS and depends on the sizes reported by the driver. In a system print dialog, confirm the destination, orientation, paper size and 100% scale. Disable extra margins, headers and footers.

The default 3 mm guide keeps pictures away from the edges. **Allow placement to 0 mm** lets you go beyond the guide. Your printer may still clip those areas.

## Development

Run `python3 studio.py` from the project root. The app serves the interface on the loopback address. The local process exits after about five minutes without a browser heartbeat.

On Linux, run `sh package.sh` with `dpkg-deb` installed. For a Windows build, also install NSIS and extract the official Python 3.13.12 Windows x64 embeddable distribution, including its license, into `../win/` before building. Outputs go to `dist/`. Separate [Windows checks](WINDOWS-TEST.md) exercise the current source and the pinned installer in `installers/`. Update the hash and version when replacing the installer.

PDF.js 4.10.38 and pdf-lib 1.17.1 are bundled with their respective [PDF.js](assets/PDFjs-LICENSE) and [pdf-lib](assets/PDFLib-LICENSE) licenses. Avoid attaching personal photos or private journal pages to public issues.
