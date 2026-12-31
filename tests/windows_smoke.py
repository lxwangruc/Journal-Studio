"""Exercise the pinned installer, current Windows source or simulated Windows UI."""
import hashlib, os, subprocess, time, sys
from pathlib import Path
import pymupdf as fitz
from PIL import Image
from playwright.sync_api import sync_playwright

results=Path('results').resolve()
results.mkdir(exist_ok=True)
def layout(url, simulate=False, source=False):
    Image.new('RGB',(140,210),'#245549').save(results/'picture.png')
    with fitz.open() as template:
        page=template.new_page(width=297*72/25.4,height=210*72/25.4)
        page.insert_text((100,110),'Journal Studio test template')
        template.save(results/'template.pdf')
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel=None if simulate else 'msedge')
        t=browser.new_page(viewport={'width':1360,'height':880})
        t.set_default_timeout(15000)
        t.on('pageerror',lambda e:errors.append(str(e)))
        try:
            t.goto(url)
            t.wait_for_function('win===true && document.querySelector("#send").hidden')
            t.wait_for_function('document.querySelector("#feedback").textContent.length>0',timeout=40000)
            print('Printer discovery:',t.inner_text('#feedback'))
            assert 'printer(s) found' in t.inner_text('#feedback')
            if source:
                assert t.evaluate('printBtn.disabled && !$("printHint").hidden')
                with t.expect_file_chooser() as chooser:
                    t.click('#pick')
                assert chooser.value.is_multiple()
                chooser.value.set_files([results/'picture.png', results/'picture.png'])
                t.wait_for_function('items.length===2 && !blocked')
                assert t.evaluate('!printBtn.disabled && send.hidden')
                t.click('#remove')
                t.click('#remove')
                print('PASS source blank-sheet controls and multiple pictures')
            t.select_option('#paper','77,105')
            t.click('#edit summary')
            t.fill('#profileName','Windows test')
            t.click('#saveDefault')
            t.wait_for_function('feedback.textContent.includes("Default saved")')
            t.reload()
            t.wait_for_function('W===77 && H===105')
            print('PASS saved settings restored')
            t.set_input_files('#sourcePDF',results/'template.pdf')
            t.wait_for_function('!!base && W===297 && H===210')
            t.click('#plus')
            t.wait_for_function('zoom>1')
            t.click('#fitPage')
            t.set_input_files('#file',results/'picture.png')
            t.wait_for_selector('img.chosen')
            t.click('#rotate')
            assert t.evaluate('selected.turn===1 && selected.a===52.5')
            t.click('#textPanel summary')
            t.fill('#words','Journal · 读书笔记')
            t.click('#addText')
            t.wait_for_function('items.length===2 && !blocked')
            with t.expect_response('**/save'):
                t.select_option('#language','zh-CN')
            assert t.inner_text('#printBtn')=='打印…' and t.evaluate('items.length===2')
            t.screenshot(path=results/'chinese.png',full_page=True)
            with t.expect_response('**/save'):
                t.select_option('#language','en')
            assert t.inner_text('#printBtn')=='Print dialog' and t.evaluate('items.length===2')
            t.screenshot(path=results/'layout.png',full_page=True)
            with t.expect_download() as dl:t.click('#pdf')
            dl.value.save_as(results/'export.pdf')
            with fitz.open(results/'export.pdf') as doc:
                assert len(doc)==1 and abs(doc[0].rect.width-841.89)<0.1
                assert abs(doc[0].rect.height-595.28)<0.1
                assert 'Journal Studio test template' in doc[0].get_text()
                assert len(doc[0].get_image_info())==2
                doc[0].get_pixmap().save(results/'render.png')
            print('PASS A4 import, zoom, rotation, mixed text and PDF export')
            t.evaluate('window.print=()=>window.dialogRequested=true')
            t.on('dialog',lambda d:d.accept())
            t.click('#printBtn')
            assert t.evaluate('window.dialogRequested===true')
            print('PASS print button requested dialog (stub only)')
            assert not errors,errors
        finally:
            (results/'errors.txt').write_text(str(errors),encoding='utf8')
            browser.close()

def wait_for_removal(paths, timeout=30):
    """NSIS can hand off to a temporary uninstaller before the launcher exits."""
    deadline = time.monotonic() + timeout
    while True:
        remaining = [str(path) for path in paths if path.exists()]
        if not remaining:
            return
        if time.monotonic() >= deadline:
            raise AssertionError('Uninstall left these paths: ' + ', '.join(remaining))
        time.sleep(.25)


def windows():
    import psutil
    assert sys.platform=='win32' and os.getenv('STUDIO_RUNNER')=='github-hosted'
    installer=Path('installers/Journal-Studio-0.9-Windows-x64.exe').resolve()
    assert hashlib.sha256(installer.read_bytes()).hexdigest()=='fcf28c254712be4eb5841fabe0b3fd7c7e02e9f6e34bad9aad09ebdf1fba3e84'
    root=Path(os.environ['LOCALAPPDATA'])/'Programs'/'Journal Studio'
    assert not root.exists()
    subprocess.run([str(installer),'/S'],check=True,timeout=90)
    shortcut=Path(os.environ['APPDATA'])/'Microsoft/Windows/Start Menu/Programs/Journal Studio.lnk'
    assert shortcut.exists()
    app=root/'runtime/pythonw.exe'
    assert app.exists() and (root/'assets/pdf.worker.min.mjs').exists()
    print('PASS installation and Start menu entry')
    proc=None
    try:
        os.startfile(str(shortcut))
        url=None
        for _ in range(60):
            for pr in psutil.process_iter(['name','exe']):
                if pr.info['exe'] and Path(pr.info['exe'])==app:
                    proc=pr
                    for conn in pr.net_connections(kind='tcp'):
                        if conn.status=='LISTEN' and conn.laddr.ip=='127.0.0.1':
                            url='http://127.0.0.1:'+str(conn.laddr.port)
            if url:break
            time.sleep(.5)
        assert url,'Shortcut did not start a listening pythonw.exe process'
        print('PASS shortcut started the embedded runtime')
        layout(url)
    finally:
        if proc and proc.is_running():
            proc.terminate()
            proc.wait(15)
        subprocess.run([str(root/'Uninstall.exe'), '/S'], check=True, timeout=90)
        wait_for_removal([app, shortcut, root/'studio.py'])
        print('PASS removal of app files and shortcut')

def source_test(simulate):
    """Serve the checkout with disposable settings and no desktop browser launch."""
    import tempfile
    from http.server import HTTPServer
    from threading import Thread

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import studio
    if simulate:
        print('Simulated Windows UI with Chromium and one synthetic queue')
        studio.windows = True
        studio.scan = lambda: {'Test printer': []}
    elif not studio.windows:
        raise SystemExit('Native source checks require Windows. Use --simulate on Linux.')
    with tempfile.TemporaryDirectory() as work, HTTPServer(('127.0.0.1', 0), studio.App) as server:
        studio.config = Path(work)/'preferences.json'
        studio.host = '127.0.0.1:' + str(server.server_port)
        studio.url = 'http://' + studio.host
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            layout(studio.url, simulate=simulate, source=True)
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--source', action='store_true')
    modes.add_argument('--simulate', action='store_true')
    args = parser.parse_args()
    if args.source or args.simulate:
        source_test(args.simulate)
    else:
        windows()
