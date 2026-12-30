"""Exercise the local server with synthetic inputs and stubbed CUPS commands."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import fitz
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check(work):
    def stub(name, script):
        path = work / name
        path.write_text('#!/bin/sh\n' + script + '\n')
        path.chmod(0o755)

    stub('chromium', 'exit 0')
    stub('lpstat', 'echo "device for EPSON_ET_2850_Series: mock"')
    stub('lpoptions', 'echo "PageSize/Media: *Letter A4 Custom.WIDTHxHEIGHT"')
    stub('lp', 'echo "$@" > options; cat > job.pdf; echo submitted')
    env = dict(os.environ, PATH=str(work)+':'+os.environ['PATH'],
               XDG_CONFIG_HOME=str(work), BROWSER='true')
    image = work / 'sample.png'
    Image.new('RGB', (200, 300), '#426945').save(image)
    template = work / 'template.pdf'
    with fitz.open() as doc:
        page = doc.new_page(width=297*72/25.4, height=210*72/25.4)
        page.insert_text((100, 110), 'Landscape test')
        doc.save(template)
    server = subprocess.Popen([sys.executable, '-u', str(ROOT/'studio.py')],
                              cwd=work, env=env, stdout=subprocess.PIPE, text=True)
    try:
        url = server.stdout.readline().strip()
        assert url.startswith('http://127.0.0.1:')
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
            t = browser.new_page()
            errors = []
            t.on('pageerror', lambda error: errors.append(str(error)))
            t.set_default_timeout(15000)
            t.goto(url)
            t.wait_for_function('q.value==="EPSON_ET_2850_Series"')
            t.select_option('#paper', '77,105')
            t.set_input_files('#file', [image, image])
            t.wait_for_function('items.length===2 && !blocked')
            t.on('dialog', lambda dialog: dialog.accept())
            t.click('#send')
            t.wait_for_function('result.textContent==="submitted"')
            assert 'media=Custom.77x105mm' in (work/'options').read_text()
            with fitz.open(work/'job.pdf') as doc:
                assert len(doc[0].get_image_info()) == 2
                assert abs(doc[0].rect.width*25.4/72-77) < .01
            t.set_input_files('#sourcePDF', template)
            t.wait_for_function('!!base && W===297 && H===210')
            t.click('#plus')
            t.click('#textPanel summary')
            t.fill('#words', 'Journal · 读书笔记')
            t.click('#addText')
            t.wait_for_function('items.length===3 && !blocked')
            with t.expect_response('**/save'):
                t.select_option('#language','zh-CN')
            assert t.inner_text('#printBtn') == '打印…'
            assert t.evaluate('items.length===3 && zoom>1 && media()==="A4"')
            with t.expect_download() as download:
                t.click('#pdf')
            with fitz.open(download.value.path(), filetype='pdf') as doc:
                assert doc[0].rect.width > doc[0].rect.height
                assert 'Landscape test' in doc[0].get_text()
            t.click('#send')
            t.wait_for_function('result.textContent==="submitted"')
            assert 'media=A4' in (work/'options').read_text()
            with fitz.open(work/'job.pdf') as doc:
                assert doc[0].rect.width < doc[0].rect.height
            t.reload()
            t.wait_for_function('document.documentElement.lang==="zh-CN"')
            assert not errors, errors
            browser.close()
            print('PASS layout, simulated CUPS, PDF template, export and language persistence')
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder))
