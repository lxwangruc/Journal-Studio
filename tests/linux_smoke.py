"""Exercise the local server with synthetic inputs and stubbed CUPS commands."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import pymupdf as fitz
import json
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check(work):
    def stub(name, script):
        path = work / name
        path.write_text('#!/bin/sh\n' + script + '\n')
        path.chmod(0o755)

    stub('chromium', 'exit 0')
    stub('lpstat', 'echo "device for EPSON_ET_2850_Series: mock"; echo "device for Canon_SELPHY_CP1300: mock"')
    for name in ('epson', 'canon'):
        (work/name).write_bytes((ROOT/'tests'/'fixtures'/(name+'.txt')).read_bytes())
    stub('lpoptions', 'test "$3" = -l || exit 0; case "$2" in Canon*) cat canon;; *) cat epson;; esac')
    prefs = work/'JournalStudio'/'preferences.json'
    prefs.parent.mkdir()
    legacy = dict(name='Legacy', printer='EPSON_ET_2850_Series', width=77, height=105,
                  margin=3, options=['PhotographicGlossy', 'Gray', 'Normal'])
    prefs.write_text(json.dumps(dict(defaultName='Legacy', profiles=[legacy], papers=[])))
    stub('lp', 'echo "$@" > options; cat > job.pdf; echo submitted')
    env = dict(os.environ, PATH=str(work)+':'+os.environ['PATH'],
               XDG_CONFIG_HOME=str(work), BROWSER='true')
    image = work / 'sample.png'
    Image.new('RGB', (200, 300), '#426945').save(image)
    second = work / 'second.jpg'
    Image.new('RGB', (240, 180), '#cc7733').save(second)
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
            if os.getenv('STUDIO_TEST_BROWSER') == 'firefox':
                browser = p.firefox.launch()
            else:
                browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
            t = browser.new_page()
            errors = []
            t.on('pageerror', lambda error: errors.append(str(error)))
            t.set_default_timeout(15000)
            t.goto(url)
            t.wait_for_function('q.value==="EPSON_ET_2850_Series"')
            t.wait_for_function('W===77 && H===105 && $("MediaType").value==="PhotographicGlossy"')
            t.select_option('#paper', '77,105')
            with t.expect_file_chooser() as picker:
                t.click('#pick')
            assert picker.value.is_multiple()
            picker.value.set_files([image, second])
            t.wait_for_function('items.length===2 && !blocked')
            t.on('dialog', lambda dialog: dialog.accept())
            t.click('#send')
            t.wait_for_function('result.textContent==="submitted"')
            assert 'media=Custom.77x105mm' in (work/'options').read_text()
            assert 'ColorModel=Gray' in (work/'options').read_text()
            assert 'cupsPrintQuality=Normal' in (work/'options').read_text()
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
            t.wait_for_function('W===77 && H===105')
            t.click('#edit summary')
            t.select_option('#queue', 'Canon_SELPHY_CP1300')
            assert t.evaluate('pw.readOnly && ph.readOnly && send.disabled && W===77')
            assert t.evaluate('[...paper.options].filter(o=>!o.disabled).length===3')
            t.select_option('#paper', '100,148')
            assert t.evaluate('media()==="Postcard" && hardwareInsets().bottom===3.7')
            assert t.evaluate('printBtn.disabled && send.disabled && $("pdf").disabled')
            assert '校准页' in t.inner_text('#printHint')
            t.check('#cal')
            assert t.evaluate('printBtn.disabled && !send.disabled && !$("pdf").disabled')
            t.uncheck('#cal')
            with t.expect_file_chooser() as picker:
                t.click('#empty')
            assert picker.value.is_multiple()
            picker.value.set_files([image, second])
            t.wait_for_function('items.length===2 && !blocked')
            assert t.evaluate('items.map(i=>i.name)') == [image.name, second.name]
            t.click('#remove')
            with t.expect_file_chooser() as picker:
                t.click('#pick')
            picker.value.set_files(second)
            t.wait_for_function('items.length===2 && !blocked')
            assert t.evaluate('items.map(i=>i.name)') == [image.name, second.name]
            t.click('#remove')
            assert t.evaluate('items.length===1')
            assert t.evaluate('selected.a===35 && printWarning().length>0')
            assert t.evaluate('!printBtn.disabled && !send.disabled && $("printHint").hidden')
            t.click('#fitPicture')
            assert t.evaluate('selected.a===35 && selected.y===3.7 && !printWarning()')
            t.click('#sides summary')
            for edge, number in zip(['Left','Right','Top','Bottom'], [1,2,3,4]):
                t.fill('#g'+edge, str(number))
                t.press('#g'+edge, 'Tab')
            t.click('#landscape')
            assert t.evaluate('hardwareInsets().left===3.7 && hardwareInsets().top===2.5')
            assert t.evaluate('Object.values(guideInsets())') == [3,4,2,1]
            assert t.evaluate('selected.a===35 && selected.y===3.7')
            t.click('#portrait')
            assert t.evaluate('Object.values(guideInsets())') == [1,2,3,4]
            t.click('#fitPicture')
            t.fill('#w','75')
            t.press('#w','Tab')
            t.select_option('#paper','54,86')
            assert t.evaluate('blocked && selected.a===75 && selected.b===112.5 && send.disabled')
            t.click('#fitPicture')
            assert t.evaluate('!blocked && Math.abs(selected.a-48.8)<1e-6 && Math.abs(selected.b-73.2)<1e-6 && selected.y===6.4')
            t.select_option('#paper','89,119')
            t.check('#borderless')
            t.click('#settings summary')
            t.select_option('#ColorModel','AutoGray')
            t.select_option('#cupsRenderingIntent','relative-bpc')
            assert t.evaluate('hardwareInsets().left===0 && printWarning().includes("无边距")')
            with t.expect_response('**/save'):
                t.select_option('#language','en')
            assert t.evaluate('media()==="89x119mm.Borderless" && printWarning().includes("crop")')
            geometry = '[selected.x, selected.y, selected.a, selected.b]'
            before = t.evaluate(geometry)
            t.click('#landscape')
            assert t.evaluate(geometry) == before
            assert t.evaluate("blocked && send.disabled && selected.x<3")
            t.click('#fitPicture')
            assert t.evaluate('selected.x===3 && !blocked')
            with t.expect_response('**/print?**') as response:
                t.click('#send')
            assert response.value.ok
            options=(work/'options').read_text()
            for value in ['media=89x119mm.Borderless','ColorModel=AutoGray','cupsRenderingIntent=relative-bpc',
                          'print-content-optimize=photo','print-scaling=none']:
                assert value in options, options
            with fitz.open(work/'job.pdf') as doc:
                assert abs(doc[0].rect.width*25.4/72-89)<.01
                assert abs(doc[0].rect.height*25.4/72-119)<.01
            t.fill('#profileName','Test card')
            with t.expect_response('**/save'):
                t.click('#saveDefault')
            t.reload()
            t.wait_for_function('W===119 && H===89 && media()==="89x119mm.Borderless"')
            assert t.evaluate('Object.values(guideInsets())') == [3,4,2,1]
            assert t.evaluate('$("ColorModel").value==="AutoGray"')
            t.click('#edit summary')
            t.select_option('#queue','')
            assert t.evaluate('!pw.readOnly && !ph.readOnly && W===119 && H===89')
            t.select_option('#queue','EPSON_ET_2850_Series')
            assert t.evaluate('media()==="Custom.89x119mm"')
            assert not errors, errors
            browser.close()
            print('PASS layout, simulated CUPS, PDF template, export, language persistence, legacy profiles, SELPHY, guide rotation and explicit fit')
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder))
