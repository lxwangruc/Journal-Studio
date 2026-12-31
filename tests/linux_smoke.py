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


def check_crop(t, work):
    image=work/'halves.png'
    split=Image.new('RGB', (200, 100), '#ff0000')
    split.paste('#0000ff', (100, 0, 200, 100))
    split.save(image)
    t.set_input_files('#file', image)
    t.wait_for_function('items.length===1')
    t.click('#crop')
    stage=t.locator('#cropStage').bounding_box()
    t.mouse.move(stage['x'],stage['y']+stage['height']/2)
    t.mouse.down()
    t.mouse.move(stage['x']+stage['width']/2,stage['y']+stage['height']/2,steps=4)
    t.mouse.up()
    assert abs(int(t.input_value('#cropLeft'))-100)<=1
    t.click('#cropCancel')
    assert t.evaluate('selected.img.naturalWidth===200 && selected.a===35')
    t.click('#crop')
    t.click('#cropDialog summary')
    t.fill('#cropLeft','100')
    t.press('#cropLeft','Tab')
    assert '35 × 35' in t.inner_text('#cropSize')
    t.click('#cropApply')
    t.wait_for_function('!cropDialog.open && selected.img.naturalWidth===100')
    assert t.evaluate('selected.a===35 && selected.b===35 && !blocked')
    with t.expect_download() as dl:
        t.click('#pdf')
    with fitz.open(dl.value.path(), filetype='pdf') as doc:
        picture,=doc[0].get_image_info()
        assert picture['width']==picture['height']==100
        assert abs(fitz.Rect(picture['bbox']).width*25.4/72-35)<.01
        bitmap=doc[0].get_pixmap()
        px,py=fitz.Rect(picture['bbox']).tl
        assert bitmap.pixel(int(px)+10,int(py)+10)==(0,0,255)
    t.click('#rotate')
    t.click('#crop')
    assert t.input_value('#cropTop')=='100'
    t.click('#cropReset')
    t.click('#cropApply')
    t.wait_for_function('!cropDialog.open && selected.img.naturalWidth===200')
    assert t.evaluate('selected.turn===1 && selected.b===35 && selected.a===17.5')
    t.click('#crop')
    t.fill('#cropTop','100')
    t.press('#cropTop','Tab')
    t.click('#cropApply')
    t.wait_for_function('!cropDialog.open && selected.img.naturalWidth===100')
    assert t.evaluate('selected.a===35 && selected.b===35 && selected.turn===1')
    t.click('#crop')
    t.uncheck('#lockCropH')
    t.fill('#cropTop','50')
    t.press('#cropTop','Tab')
    assert '35 × 52.5' in t.inner_text('#cropSize')
    t.click('#cropApply')
    t.wait_for_function('!cropDialog.open && selected.b===52.5')
    t.click('#crop')
    t.check('#lockCropW')
    t.fill('#cropW','40')
    t.press('#cropW','Tab')
    t.check('#lockCropH')
    t.fill('#cropH','30')
    t.press('#cropH','Tab')
    assert '40 × 30' in t.inner_text('#cropSize')
    assert '100 × 75 px' in t.inner_text('#cropSize')
    t.fill('#cropLeft','20')
    t.press('#cropLeft','Tab')
    assert '80 × 60 px' in t.inner_text('#cropSize')
    t.click('#cropApply')
    t.wait_for_function('!cropDialog.open && selected.a===40 && selected.b===30')
    assert t.evaluate('selected.img.naturalWidth===60 && selected.img.naturalHeight===80')
    with t.expect_download() as dl:
        t.click('#pdf')
    with fitz.open(dl.value.path(), filetype='pdf') as doc:
        picture,=doc[0].get_image_info()
        box=fitz.Rect(picture['bbox'])
        assert abs(box.width*25.4/72-40)<.01 and abs(box.height*25.4/72-30)<.01
    t.click('#crop')
    assert t.is_checked('#lockCropW') and t.is_checked('#lockCropH')
    t.fill('#cropW','0')
    assert t.is_disabled('#cropApply')
    t.press('#cropW','Escape')
    assert t.evaluate('selected.a===40 && selected.b===30')
    t.set_input_files('#sourcePDF',work/'template.pdf')
    t.wait_for_function('!!base && W===297 && H===210')
    with t.expect_response('**/print?**') as response:
        t.click('#send')
    assert response.value.ok
    with fitz.open(work/'job.pdf') as doc:
        page=doc[0]
        assert 'Landscape test' in page.get_text()
        picture,=page.get_image_info()
        assert picture['width']==60 and picture['height']==80
        box=fitz.Rect(picture['bbox'])
        assert abs(box.width*25.4/72-30)<.01 and abs(box.height*25.4/72-40)<.01
    t.click('#remove')
    assert t.evaluate('items.length===0')
    print('PASS crop drag, cancel, exact pixels, size locks, rotation, restore and PDF')


def check_projects(t, work):
    t.reload()
    t.wait_for_function('!!lastLayout && !items.length && !editing')
    t.set_input_files('#sourcePDF', work/'template.pdf')
    t.wait_for_function('!!base && !editing')
    t.set_input_files('#file',work/'sample.png')
    t.wait_for_function('items.length===1 && !editing')
    assert t.is_disabled('#redo')
    t.click('#crop')
    t.locator('#cropPixels').evaluate('el=>el.open=true')
    t.fill('#cropTop','100')
    t.press('#cropTop','Tab')
    t.click('#cropApply')
    t.wait_for_function('selected.img.naturalHeight===200')
    t.click('#undo')
    assert t.evaluate('selected.img.naturalHeight===300')
    t.click('#redo')
    assert t.evaluate('selected.img.naturalHeight===200')
    t.select_option('#frame','instant')
    assert t.evaluate('frameBox(selected).a===41 && frameBox(selected).b===48')
    t.click('#duplicate')
    assert t.evaluate('items.length===2 && !blocked && items[1].x===45')
    t.select_option('#frame','double')
    t.click('#rotate')
    assert t.evaluate('items[0].turn===0 && items[0].frame==="instant" && items[1].turn===1')
    t.keyboard.press('Control+z')
    assert t.evaluate('items[1].turn===0')
    t.keyboard.press('Control+Shift+z')
    assert t.evaluate('items[1].turn===1')
    t.click('#textPanel summary')
    t.fill('#words','Saved · 手帐')
    t.click('#addText')
    t.wait_for_function('items.length===3 && !editing')
    assert t.is_hidden('#frame')
    with t.expect_download() as download:
        t.click('#saveProject')
    project=work/'sample.jstudio'
    download.value.save_as(project)
    raw=project.read_bytes()
    assert raw.startswith(b'JSTUDIO1')
    header=json.loads(raw[12:12+int.from_bytes(raw[8:12],"little")])
    assert len(header['assets'])==3
    assert b'EPSON_ET' not in raw
    t.reload()
    t.wait_for_function('!!lastLayout && !editing')
    t.set_input_files('#projectFile',project)
    t.wait_for_function('items.length===3 && !!base && !restoring')
    assert t.evaluate('W===297 && H===210 && !blocked && undoStack.length===0')
    assert t.evaluate('selected.label.words==="Saved · 手帐" && items[1].turn===1')
    assert t.evaluate('items[0].original.naturalHeight===300 && items[0].img.naturalHeight===200')
    assert t.evaluate('items[1].frame==="double" && items[0].frame==="instant"')
    assert t.input_value('#words')=='Saved · 手帐'
    t.click('#textPanel summary')
    t.fill('#words','Edited')
    t.click('#editText')
    t.wait_for_function('selected.label.words==="Edited" && !editing')
    t.click('#undo')
    assert t.evaluate('items.length===3 && selected.label.words==="Saved · 手帐"')
    with t.expect_download() as download:
        t.click('#pdf')
    with fitz.open(download.value.path(),filetype='pdf') as doc:
        page=doc[0]
        assert 'Landscape test' in page.get_text()
        assert len(page.get_image_info())==3
        frame=page.get_drawings()[0]['rect']
        assert abs(frame.width*25.4/72-41)<.01 and abs(frame.height*25.4/72-48)<.01
    t.click('#clearPDF')
    assert t.evaluate('!base')
    t.click('#undo')
    t.wait_for_function('!!base && !restoring')
    t.select_option('#list','1')
    t.click('#remove')
    assert t.is_disabled('#redo')
    t.click('#undo')
    assert t.evaluate('items.length===3 && selected.turn===1')
    broken=work/'invalid.jstudio'
    broken.write_bytes(raw[:-50])
    t.set_input_files('#projectFile',broken)
    t.wait_for_function('!restoring && $("projectStatus").textContent.includes("Could not open")')
    assert t.evaluate('items.length===3 && !!base')
    t.click('#clearPDF')
    with t.expect_download() as download:
        t.click('#saveProject')
    plain=work/'no-background.jstudio'
    download.value.save_as(plain)
    t.set_input_files('#projectFile',plain)
    t.wait_for_function('!restoring && !base && !undoStack.length')
    for index in ['0','1']:
        t.select_option('#list',index)
        t.click('#crop')
        t.click('#cropReset')
        t.click('#cropApply')
        t.wait_for_function('!cropDialog.open && selected.img.naturalHeight===300')
    assert t.evaluate('items[0].img!==items[1].img && items.every(i=>i.img.isConnected)')
    assert t.evaluate('W===297 && H===210 && items.length===3')
    print('PASS projects, editable text, PDF restoration, frame geometry, duplication, undo and redo')


def check_frames_and_history(t,work):
    t.reload()
    t.wait_for_function('!!lastLayout && !editing')
    t.click('#edit summary')
    t.select_option('#queue','')
    t.select_option('#paper','210,297')
    t.fill('#m','3')
    t.press('#m','Tab')
    t.set_input_files('#file',[work/'sample.png', work/'second.jpg'])
    t.wait_for_function('items.length===2 && !editing')
    t.click('#undo')
    assert t.evaluate('!items.length')
    t.click('#redo')
    assert t.evaluate('items.length===2')
    t.click('#remove')
    t.select_option('#frame','black')
    t.click('#duplicate')
    assert t.evaluate('items.length===2 && selected.x===40 && !blocked')
    t.click('#remove')
    t.select_option('#frame','white')
    t.select_option('#paper','77,105')
    assert t.evaluate('frameBox(selected).a===41 && selected.a===35')
    t.click('#duplicate')
    assert t.evaluate('items.length===1 && selected.a===35')
    assert 'No space' in t.inner_text('#projectStatus')
    t.select_option('#paper','210,297')
    t.fill('#m','3')
    t.press('#m','Tab')
    t.locator('#sheet img.chosen').scroll_into_view_if_needed()
    box=t.locator('#sheet img.chosen').bounding_box()
    x,y=box['x']+box['width']/2,box['y']+box['height']/2
    t.mouse.move(x,y)
    t.mouse.down()
    t.mouse.move(x+30,y-20,steps=7)
    t.mouse.up()
    t.wait_for_function('!drag && selected.x>3 && selected.y>3')
    t.click('#undo')
    assert t.evaluate('selected.x===3 && selected.y===3 && W===210')
    t.select_option('#frame','instant')
    assert t.is_disabled('#redo')
    t.click('#rotate')
    assert t.evaluate('frameBox(selected).a===65.5 && frameBox(selected).b===41')
    t.select_option('#language','zh-CN')
    assert t.inner_text('#saveProject')=='保存项目'
    assert t.inner_text('#duplicate')=='创建副本'
    assert '含相框尺寸' in t.inner_text('#outerSize')
    t.select_option('#language','en')
    print('PASS batch undo, drag coalescing, frame spacing, unavailable copy and bilingual labels')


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
            assert t.is_hidden('#crop')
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
            check_crop(t,work)
            check_projects(t,work)
            check_frames_and_history(t,work)
            assert not errors, errors
            browser.close()
            print('PASS layout, simulated CUPS, PDF template, export, language persistence, legacy profiles, SELPHY, guide rotation and explicit fit')
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder))
