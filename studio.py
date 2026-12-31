#!/usr/bin/env python3
import http.server as http, subprocess, json, secrets, os, re, webbrowser
from urllib.parse import parse_qs,urlsplit
import sys,time,shutil
from pathlib import Path
# Windows embedded Python uses an isolated ._pth without the script directory.
if sys.platform == 'win32' and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from printing.cups import discover
from printing.validation import command
windows=sys.platform=='win32'
config=(Path(os.environ['APPDATA']) if windows else Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config'))/'JournalStudio'/'preferences.json'
last=time.monotonic()
def preferences():
    try: return json.loads(config.read_text(encoding='utf8'))
    except (OSError,ValueError): return {}
def saveprefs(body):
    data=json.loads(body)
    if not isinstance(data,dict) or not all(isinstance(data.get(k),list) for k in ('papers','profiles')): raise ValueError('Invalid settings')
    config.parent.mkdir(parents=True,exist_ok=True)
    tmp=config.with_suffix('.'+token+'.tmp')
    tmp.write_text(json.dumps(data),encoding='utf8')
    tmp.replace(config)
    return True
def manage():
    if windows: os.startfile('ms-settings:printers')
    else:
        for cmd in [['system-config-printer'],['gnome-control-center','printers'],['systemsettings','kcm_printer_manager']]:
            if shutil.which(cmd[0]):
                subprocess.Popen(cmd)
                return True
        webbrowser.open('http://localhost:631/admin')
    return True
def launch(url):
    if windows:
        for base in ('ProgramFiles(x86)','ProgramFiles','LOCALAPPDATA'):
            for path in ('Microsoft/Edge/Application/msedge.exe','Google/Chrome/Application/chrome.exe'):
                exe=Path(os.environ.get(base,'C:/Program Files'))/path
                if exe.is_file():
                    subprocess.Popen([str(exe),'--app='+url])
                    return
    else:
        for exe in ('chromium','google-chrome','chromium-browser','brave-browser'):
            if shutil.which(exe):
                subprocess.Popen([exe,'--app='+url])
                return
    webbrowser.open(url)

token=secrets.token_hex(24)
queues={}
def run(*cmd,data=b''):
    try:
        r=subprocess.run(cmd,input=data,capture_output=True,timeout=30,creationflags=0x08000000 if windows else 0,env=dict(os.environ,LC_ALL='C'))
    except FileNotFoundError:
        raise ValueError('Install cups-client to enable direct printing.')
    if r.returncode: raise ValueError(r.stderr.decode(errors='replace') or 'CUPS unavailable')
    return r.stdout.decode(errors='replace').strip()
def scan():
    if windows:
        cmd="[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); Get-Printer | ForEach-Object { $_.Name }"
        names=run(os.path.join(os.environ['SystemRoot'],'System32','WindowsPowerShell','v1.0','powershell.exe'),'-NoProfile','-NonInteractive','-Command',cmd)
        return {n:[] for n in names.splitlines() if n}
    queues.clear()
    found=discover(run)
    queues.update(found)
    return found
class App(http.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,status,data,mime='text/plain'):
        try:
            self.send_response(status)
            self.send_header('Content-Type',mime+'; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Frame-Options','DENY')
            self.end_headers()
            self.wfile.write(data.encode())
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # The browser closed the request during discovery. A second reply cannot succeed.
            self.close_connection=True
    def do_GET(self):
        if self.headers.get('Host')==host and self.path.startswith('/assets/'):
            root=Path(__file__).resolve().parent/'assets'
            file=(root/self.path[8:]).resolve()
            if root not in file.parents or not file.is_file(): return self.reply(404,'Missing')
            self.send_response(200)
            self.send_header('Content-Type','text/javascript' if file.suffix in ('.js','.mjs') else 'application/octet-stream')
            self.end_headers()
            self.wfile.write(file.read_bytes())
            return
        if self.headers.get('Host')!=host or self.path!='/': return self.reply(404,'Missing')
        self.reply(200,html.replace('TOKEN_HERE',token).replace('WINDOWS_FLAG',json.dumps(windows)),'text/html')
    def do_POST(self):
        if self.headers.get('Host')!=host or self.headers.get('X-Studio')!=token or self.headers.get('Origin')!=url:
            return self.reply(403,'Denied')
        try:
            global last
            last=time.monotonic()
            if self.path=='/alive': return self.reply(200,'true')
            if self.path=='/prefs': return self.reply(200,json.dumps(preferences()))
            if self.path=='/save':
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=1000000: raise ValueError('Settings too large')
                return self.reply(200,json.dumps(saveprefs(self.rfile.read(size))))
            if self.path=='/manage': return self.reply(200,json.dumps(manage()))
            if self.path=='/queues': return self.reply(200,json.dumps(scan()))
            u=urlsplit(self.path)
            query=parse_qs(u.query,keep_blank_values=True,max_num_fields=16)
            if any(len(values)!=1 for values in query.values()): raise ValueError('Unknown setting')
            cmd=command(queues,{key:values[0] for key,values in query.items()})
            n=int(self.headers.get('Content-Length','0'))
            if u.path!='/print' or not 0<n<=256000000: raise ValueError('Invalid job or larger than 256 MB')
            data=self.rfile.read(n)
            if not data.startswith(b'%PDF-') or len(data)!=n: raise ValueError('Invalid document')
            msg=run(*cmd,data=data)
            self.reply(200,json.dumps(msg or 'Submitted to CUPS'))
        except (ValueError,OSError,KeyError,subprocess.TimeoutExpired) as e: self.reply(400,str(e))

html=r"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Journal Studio</title>
<style>
[hidden]{display:none!important}*{box-sizing:border-box}body{margin:0;color:#273e37;font:14px system-ui;background:#fcfbf7}header,footer,.row{display:flex;align-items:center;justify-content:space-between;gap:12px}header{padding:16px 4%;border-bottom:1px solid #deded5}strong{font:26px Georgia}strong i{color:#a45536}main{display:grid;grid-template-columns:325px 1fr;min-height:calc(100vh - 78px)}aside{padding:8px 26px 24px}section{padding:18px 0;border-bottom:1px solid #deded5}h2{font:21px Georgia;margin:0 0 14px}b{font:12px monospace;color:#ab5936;margin-right:10px}select,input,button{font:inherit;color:inherit;border:1px solid #d3d8ce;background:white;border-radius:8px;padding:10px;width:100%;min-width:0}button{cursor:pointer;font-weight:500}button:hover{border-color:#648577}button:disabled{opacity:.45;cursor:default}header button{width:auto;background:#255445;color:white;padding:11px 24px}label{display:block;flex:1;min-width:0;font-size:13px;margin-top:10px}input{margin-top:5px;font-size:15px}input[type=checkbox]{width:auto;accent-color:#255445}small,footer,p{font-size:12px;line-height:1.55;color:#65746b}article{display:flex;flex-direction:column;background:#ebece5 radial-gradient(#cdd2c7 .8px,transparent 1px) 0 0/16px 16px;padding:22px;min-width:0}footer{font:12px monospace;background:#ebece5;padding:6px}#desk{display:grid;place-items:center;flex:1;position:relative;min-height:450px}#sheet{position:absolute;background:white;box-shadow:0 6px 22px #28372820;overflow:hidden}#hardware{position:absolute;outline:1px solid #a65a30;pointer-events:none;z-index:3}#guide{pointer-events:none;z-index:3;position:absolute;outline:1px dashed #c1cbbf}#guide:after{content:'';position:absolute;left:0;bottom:0;width:14px;height:14px;border:solid #bf714d;border-width:0 0 2px 2px}#empty{position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);width:85%;background:none;border:none;font:21px Georgia}#empty span{display:block;font:30px system-ui;color:#ac603f}img{position:absolute;touch-action:none;cursor:move}#note{min-height:36px;color:#914625}#pick{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;background:#edf3ec}#mode{margin-top:12px}article.over{outline:3px solid #668679;outline-offset:-5px}
@media(max-width:690px){main{display:flex;flex-direction:column-reverse}#desk{min-height:340px}header button{padding:10px}strong{font-size:22px}}
@media print{header,aside,footer,#hardware,#guide,#empty{display:none!important}html,body,main,article,#desk,#sheet{display:block!important;margin:0!important;padding:0!important;background:white!important;min-height:0!important;box-shadow:none!important;outline:none!important}#sheet{position:relative;width:var(--w)!important;height:var(--h)!important}}
@media screen and (min-width:691px){article{position:sticky;top:0;height:100vh;align-self:start}} #info{overflow-wrap:anywhere}@media screen{.chosen{outline:2px solid #388770;z-index:1}.collision{outline:2px solid #cf462c}#tools[hidden]{display:none}}summary{cursor:pointer;margin:10px 0;color:#315d49}details button{margin:5px 0}#feedback{display:block;overflow-wrap:anywhere}#saveDefault{background:#285444;color:white}@media screen{#desk{overflow:hidden;touch-action:none}#zoomBar button{padding:6px 10px;width:auto}#zoomBar{gap:4px;flex-wrap:wrap}#direction{margin-top:8px}button[aria-pressed=true]{background:#285444;color:white}#sheet{user-select:none}#issue{display:block;color:#285444;padding:16px 0}}@media print{#sheet{left:0!important;top:0!important}} header{flex-wrap:wrap;gap:10px}header button,#language{width:auto;white-space:nowrap}html[lang=zh-CN] body,html[lang=zh-CN] h2,html[lang=zh-CN] footer{font-family:system-ui,"Noto Sans CJK SC","Microsoft YaHei",sans-serif}html[lang=zh-CN] small{line-height:1.65}#zoomBar button{white-space:nowrap}
#cropDialog{width:min(690px,96vw);max-height:94vh;padding:22px;border:none;border-radius:16px;color:inherit;background:#fcfbf7;box-shadow:0 18px 60px #162d2955}
#cropDialog::backdrop{background:#102720a8}
#cropDialog h2{margin:0}
#cropDialog p{font-size:14px}
#cropStage{position:relative;margin:18px auto;touch-action:none;user-select:none;cursor:crosshair;background:#eee}
#cropPreview{display:block;width:100%;height:100%}
#cropMask{position:absolute;inset:0;overflow:hidden;pointer-events:none}
#cropFrame{position:absolute;box-shadow:0 0 0 150vmax #08161899,inset 0 0 0 2px white;cursor:move;pointer-events:auto}
#cropFrame:before{content:'';position:absolute;inset:33.333% 0;border-block:1px solid #ffffff99}
#cropFrame:after{content:'';position:absolute;inset:0 33.333%;border-inline:1px solid #ffffff99}
#cropHandles{position:absolute;pointer-events:none}
#cropHandles i{position:absolute;pointer-events:auto;width:24px;height:24px;transform:translate(-50%,-50%)}
#cropHandles i:after{content:'';position:absolute;inset:6px;background:#fff;border:2px solid #285444;border-radius:3px}
#cropDialog button{width:auto}
#cropApply{background:#285444;color:white}
#cropActions{position:sticky;bottom:-22px;padding:10px 0;background:#fcfbf7;border-top:1px solid #d3d8ce}
#cropDialog output{display:block;margin:4px 0;font-weight:600;font-variant-numeric:tabular-nums}
#cropDialog input{padding:7px}
#cropDialog .row{gap:8px;flex-wrap:wrap}
#cropLocks>div{flex:1;min-width:95px}
#cropLocks label{margin:0}
#cropLocks input:disabled{background:#eee;color:#52685e}
#cropDialog #cropRule{font-size:13px;margin:8px 0}
#cropDialog label{min-width:60px}
@media print{#cropDialog{display:none!important}}

#projectBar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:8px 4%;border-bottom:1px solid #deded5;background:#f4f5ef}
#projectBar button{width:auto;padding:7px 12px}
#projectStatus{flex:1;min-width:12em}
@media screen and (min-width:800px){
 #projectBar{position:sticky;top:0;z-index:10}
 article{top:var(--bar-height);height:calc(100vh - var(--bar-height))}
 html{scroll-padding-top:var(--bar-height)}
}
#frameLabel{margin:4px 0 12px}
#outerSize{display:block;margin-top:4px}
.photoFrame{position:absolute;pointer-events:none}
@media screen{.photoFrame{outline:1px solid #ced6cd}}
@media print{#projectBar{display:none!important}}
</style><style id=page></style>
<header><strong>Journal <i>Studio</i> <small>0.10-dev</small></strong><div class=row><select id=language aria-label="Language" disabled><option value="en" lang="en">English</option><option value="zh-CN" lang="zh-CN">简体中文</option></select><button id=printBtn disabled>Print sheet</button></div></header>
<nav id="projectBar" aria-label="Project and editing">
 <input id="projectFile" type=file hidden accept=".jstudio">
 <button id="openProject">Open project</button><button id="saveProject">Save project</button>
 <button id="undo" disabled>↶ Undo</button><button id="redo" disabled>↷ Redo</button>
 <small id="projectStatus" role=status></small>
</nav>

<script src="/assets/pdf-lib.min.js"></script><main><aside>
<section><h2><b>01</b>Paper</h2>
<select id=paper aria-label="Paper size"><option value="215.9,279.4">US Letter</option><option value="210,297">A4</option><option value="148,210">A5</option><option value="110,210">A5 Slim</option><option value="70,99">Journal Mini · 70 × 99</option><option value="77,105">Half strip · 77 × 105</option><option value="77,210">Journal strip</option><option value="">Custom</option></select>
<div class=row id=direction><button id=portrait>Portrait</button><button id=landscape>Landscape</button></div><small id=feed></small><div class=row><label>Width · mm<input id=pw type=number value=215.9></label><label>Height · mm<input id=ph type=number value=279.4></label></div>
<label hidden id=borderMode><input type=checkbox id=borderless> Borderless</label>
<small id=printArea role=status></small>
<label>Print guide · mm from each edge<input type=number id=m value=3></label>
<details id=sides><summary>Separate guides · mm</summary>
<div class=row><label>Left<input type=number min=0 step=any value=3 id=gLeft></label><label>Right<input type=number min=0 step=any value=3 id=gRight></label></div>
<div class=row><label>Top<input type=number min=0 step=any value=3 id=gTop></label><label>Bottom<input type=number min=0 step=any value=3 id=gBottom></label></div></details>
<label><input type=checkbox id=override> Allow placement to 0 mm</label><small>Unchecked limits placement to the guide. Your printer may clip closer to the edge.</small><p><label><input type=checkbox id=cal> Test sheet only · PDF / CUPS</label></p><small id=hint>Test prints thin frames 3 and 8 mm from each edge and a 50 mm vertical line. Pictures stay in your layout.</small></section>
<section><h2><b>02</b>Picture</h2><input hidden multiple type=file accept="image/*" id=file><button id=pick aria-describedby="pickHint">＋ Add pictures</button><small id="pickHint">Hold Ctrl (⌘ on Mac) to select several pictures, or add them one at a time.</small>
<p id=importStatus role=status></p><p id=errors role=alert style="color:#a32b18;overflow-wrap:anywhere"></p><p id=ppi></p><select id=list aria-label="Selected picture" hidden></select><div id=tools hidden><button id="duplicate" style="margin-bottom:8px">Duplicate</button>
<label id="frameLabel">Picture frame<select id="frame">
 <option value="none">No frame</option><option value="black">Thin black</option>
 <option value="white">White photo border</option><option value="double">Double line</option>
 <option value="instant">Instant photo</option>
</select><small id="outerSize"></small></label>
<button id=crop style="margin-bottom:8px">Crop picture</button><button id=fitPicture>Fit selected picture</button><button id=rotate style="margin-top:8px">↻ Rotate 90° clockwise</button><div class=row style="margin-top:8px"><button id=arrange>Arrange all</button><button id=remove>Remove</button></div><button id=same style="margin-top:8px">Match locked size &amp; arrange</button><small>Uses selected width or height · 1 mm gap</small></div><p id=warning role=alert style="color:#a32b18"></p><select id=mode aria-label="Sizing mode"><option>Lock width · auto height</option><option>Lock height · auto width</option><option>Free dimensions</option></select>
<div class=row><label>Width · mm<input type=number id=w value=35></label><label>Height · mm<input type=number id=h value=50></label></div></section>
<section><h2><b>03</b>Placement</h2><button id=reset>↙　Align lower left</button>
<div class=row><label>From left · mm<input id=x type=number value=3></label><label>From bottom · mm<input id=y type=number value=3></label></div>
</section><p id=note role=status></p><small>Match the paper size in the print dialog. Use 100% scale, no margins and no headers or footers.</small><a id=issue href="https://github.com/lxwangruc/Journal-Studio/issues" target="_blank" rel="noopener">Report an issue on GitHub ↗</a></aside>
<article><footer><span id=size></span><span id=dimensions></span></footer><footer id=zoomBar><span>Scroll to zoom · drag paper to pan</span><div class=row><button id=minus aria-label="Zoom out">−</button><span id=level></span><button id=plus aria-label="Zoom in">+</button><button id=fitPage>Fit</button></div></footer><div id=desk><div id=sheet><div id=pattern hidden style="position:absolute;inset:0;background:white;z-index:5"></div><div id=hardware hidden></div><div id=guide></div><button id=empty><span>＋</span>Drop pictures here<br><small>or click to browse · Ctrl + V to paste</small></button><img hidden draggable=false id=photo alt="Selected picture"></div></div><footer><span>┄ Layout guide · ─ Printer limit</span><span>Drag picture to move</span></footer></article></main>
<dialog id="cropDialog" aria-labelledby="cropTitle" aria-describedby="cropHelp">
 <div class=row><h2 id="cropTitle">Crop picture</h2><button id="cropReset">Restore full picture</button></div>
 <p id="cropHelp">Drag the handles to trim, or drag inside the frame to move it.</p>
 <div id="cropStage">
  <canvas id="cropPreview" aria-label="Crop preview"></canvas>
  <div id="cropMask"><div id="cropFrame"></div></div>
  <div id="cropHandles" aria-hidden="true"></div>
 </div>
 <div class="row" id="cropLocks">
  <div><label><input id="lockCropW" type=checkbox> Lock width · mm</label>
   <input id="cropW" type=number step=any min="0.01" aria-label="Width · mm"></div>
  <div><label><input id="lockCropH" type=checkbox> Lock height · mm</label>
   <input id="cropH" type=number step=any min="0.01" aria-label="Height · mm"></div>
 </div>
 <p id="cropRule"></p>
 <details id="cropPixels"><summary>Trim from each edge · pixels</summary>
 <div class=row>
  <label>Left<input type=number min=0 step=1 id=cropLeft></label>
  <label>Right<input type=number min=0 step=1 id=cropRight></label>
  <label>Top<input type=number min=0 step=1 id=cropTop></label>
  <label>Bottom<input type=number min=0 step=1 id=cropBottom></label>
 </div>
 </details>
 <div id="cropActions" class=row>
  <output id="cropSize" aria-live="polite"></output>
  <div class=row><button id="cropCancel">Cancel</button><button id="cropApply">Apply crop</button></div>
 </div>
</dialog>

<script>
const $=id=>document.getElementById(id),[pw,ph,m,w,h,x,y,paper,mode,override,photo,sheet,desk,file,pick,printBtn]= 'pw ph m w h x y paper mode override photo sheet desk file pick printBtn'.split(' ').map($)
let W,H,R=0,scale,drag
const round=v=>+v.toFixed(3),clamp=(v,l,u)=>Math.min(u,Math.max(l,v)),num=(e,d)=>Number.isFinite(e.valueAsNumber)?e.valueAsNumber:d
let locale='en'
const zh={
 "Project and editing":"项目与编辑","Open project":"打开项目","Save project":"保存项目",
 "↶ Undo":"↶ 撤销","↷ Redo":"↷ 重做","Duplicate":"创建副本",
 "Picture frame":"相框","No frame":"无边框","Thin black":"黑色细边",
 "White photo border":"白色相纸边框","Double line":"双线边框","Instant photo":"拍立得相框",
 "Including frame":"含相框尺寸",
 "No space for a copy at this size. Move or resize pictures first.":"没有足够空间放置同尺寸副本。请先移动图片或调整尺寸。",
 "Could not restore this edit.":"无法恢复这次编辑。",
 "Download started. The project includes uncropped pictures and the entire background PDF.":"已开始下载。项目包含未裁剪的原图和完整的底图 PDF。",
 "Could not save the project. Your layout is still open.":"无法保存项目。当前排版仍然保留。",
 "Open this project and replace the current layout? Save any changes first.":"确定打开此项目并替换当前排版吗？请先保存更改。",
 "Project opened. Check printer and paper before printing.":"项目已打开。打印前请核对打印机和纸张。",
 "Could not open this project. Check the file and version.":"无法打开项目。请检查文件和版本。",
 "Choose a font to edit this saved text.":"请选择字体以编辑已保存的文字。",

 "Free crop · Trim at the current scale.":"自由裁剪 · 保持当前比例，裁去边缘。",
 "Width locked · Height follows the crop.":"宽度已锁定 · 高度随选区比例调整。",
 "Height locked · Width follows the crop.":"高度已锁定 · 宽度随选区比例调整。",
 "Both locked · Resize the frame to zoom, or drag to reposition.":"宽高已锁定 · 缩放选框可调整放大倍数，拖动选区可移动画面。",
 "Enter a valid print size in millimetres.":"请输入有效的打印尺寸（毫米）。",
 "Lock width · mm":"锁定宽度 · 毫米","Lock height · mm":"锁定高度 · 毫米",
 "Crop picture":"裁剪图片","Apply crop":"应用裁剪","Cancel":"取消",
 "Restore full picture":"恢复完整图片","Crop preview":"裁剪预览",
 "Trim from each edge · pixels":"从各边裁去的像素数",
 "Drag the handles to trim, or drag inside the frame to move it.":"拖动边框上的控制点进行裁剪，拖动框内区域可移动选区。",
 "Could not crop this picture. Try a smaller selection.":"无法裁剪这张图片，请尝试缩小选区。",
 "Picture import interrupted. Check the picture list before retrying.":"图片导入中断。请先查看图片列表，再重试。",
 "Hold Ctrl (⌘ on Mac) to select several pictures, or add them one at a time.": "按住 Ctrl（Mac 上为 ⌘）可多选图片，也可以逐张添加。",
 "Add a picture or PDF to print, or select Test sheet only under Paper.":"请添加图片或 PDF 后打印，或在“纸张”中勾选“仅输出校准页”。",
 "For calibration, use Save test PDF or Print test via CUPS. The print dialog is disabled.":"校准时请使用测试 PDF 或通过 CUPS 打印校准页。打印对话框已停用。",
 "For calibration, use Save test PDF. The print dialog is disabled.":"校准时请导出测试 PDF。打印对话框已停用。",
 "Calibration requires a sheet at least 20 mm wide and 70 mm tall.":"校准页的纸张宽度至少为 20 毫米，高度至少为 70 毫米。",
 "Fit selected picture":"适配所选图片",
 "Separate guides · mm":"分别设置参考线 · 毫米",
 "Left":"左","Right":"右","Top":"上","Bottom":"下",
 "Borderless":"无边距","Printer settings":"打印设置",
 "Optimization":"打印内容优化","Rendering intent":"渲染意图",
 "Photo":"照片","Automatic":"自动","Automatic grayscale":"自动灰度",
 "Relative":"相对色度","Relative with black point compensation":"相对色度（黑点补偿）",
 "Outside the guide or sheet. Move the marked pictures or use Fit selected picture.":"图片超出参考线或纸张。请移动标记的图片或点击“适配所选图片”。",
 "Guide insets leave no space. Reduce the guides.":"参考线之间没有空间。请减小参考线边距。",
 "Printer margins unknown. Check the paper and feed limits.":"打印机边距未知，请核对纸张和进纸限制。",
 "Outside printer limits":"超出打印机进纸范围",
 "Actual-size printing unavailable":"无法按实际尺寸打印",
 "Choose supported paper for direct printing.":"请选择打印机支持的纸张以直接打印。",
 "Borderless printing may enlarge or crop the image. Check the scale first.":"无边距打印可能放大或裁切图片，请先校准尺寸。",
 "Artwork extends beyond the printable area.":"内容超出可打印区域。",
 "Printable area":"可打印区域","Postcard":"明信片","Card":"卡片","L size":"L 尺寸",
 "┄ Layout guide · ─ Printer limit":"┄ 排版参考线 · ─ 打印边界",
 "Includes printer, paper, guides and available settings. Reuse a name to update it.":"保存打印机、纸张、参考线及可用设置。输入已有名称即可更新配置。",

 "Language": "语言",
 "Print dialog": "打印…",
 "Printer & paper": "打印机与纸张",
 "Default profiles": "默认配置",
 "Current setup": "当前设置",
 "Manage printers & defaults": "管理打印机与默认设置",
 "Installed printer": "已安装的打印机",
 "Add printer…": "添加打印机…",
 "Refresh": "刷新",
 "Add a device in system settings, then refresh. PDF works without a printer.": "在系统设置中添加打印机后，请点击刷新。没有打印机也可以导出 PDF。",
 "Profile name": "配置名称",
 "e.g. Home · book covers": "例如：家用打印机 · 书封",
 "Save current setup as default": "将当前配置设为默认",
 "Includes printer, paper dimensions, margin and available Epson settings. Reuse a name to update it.": "保存打印机、纸张尺寸、页边距和可用的爱普生设置。输入已有名称即可更新配置。",
 "Remove selected profile": "删除选中的配置",
 "Template": "底图",
 "＋ Open PDF as background": "＋ 导入 PDF 作为底图",
 "Remove background": "移除底图",
 "Template page": "底图页码",
 "Paper": "纸张",
 "Paper size": "纸张尺寸",
 "US Letter": "美式信纸（Letter）",
 "A5 Slim": "A5 窄版",
 "Journal Mini · 70 × 99": "迷你手帐纸 · 70 × 99",
 "Half strip · 77 × 105": "半张余纸 · 77 × 105",
 "Journal strip": "长条余纸",
 "Custom": "自定义",
 "Portrait": "纵向",
 "Landscape": "横向",
 "Width · mm": "宽度 · 毫米",
 "Height · mm": "高度 · 毫米",
 "Print guide · mm from each edge": "打印参考线距纸边 · 毫米",
 "My paper sizes": "我的纸张尺寸",
 "Paper name": "纸张名称",
 "e.g. Cream offcut": "例如：米色余纸",
 "Save dimensions & margin": "保存尺寸和页边距",
 "Remove selected preset": "删除选中的预设",
 "Allow placement to 0 mm": "允许贴边放置（0 毫米）",
 "Unchecked limits placement to the guide. Your printer may clip closer to the edge.": "未勾选时，内容只能放在参考线内。贴边打印可能会裁掉部分内容。",
 "Test sheet only · PDF / CUPS": "仅输出校准页 · PDF / CUPS",
 "Test prints thin frames 3 and 8 mm from each edge and a 50 mm vertical line. Pictures stay in your layout.": "校准页包含距纸边 3 毫米和 8 毫米的两个细框，以及一条 50 毫米的竖线。原有排版会保留。",
 "Picture": "图片与文字",
 "＋ Add pictures": "＋ 添加图片",
 "＋ Add or edit text": "＋ 添加或编辑文字",
 "Book title, author, notes…": "书名、作者、笔记…",
 "Size · pt": "字号 · 磅",
 "Ink": "文字颜色",
 "Typeface": "字体",
 "Serif": "衬线体",
 "Sans serif": "无衬线体",
 "Monospace": "等宽体",
 "Book · Georgia": "书籍体 · Georgia",
 "Classic · Times": "经典衬线体 · Times",
 "Humanist · Trebuchet": "人文体 · Trebuchet",
 "Clean · Arial": "无衬线体 · Arial",
 "Typewriter · Courier": "打字机体 · Courier",
 "Handwriting": "手写体",
 "＋ Import fonts": "＋ 导入字体",
 "Uses local fonts with fallback. Imported fonts last for this session.": "优先使用本机字体，缺失时自动替换。导入的字体仅在本次使用期间有效。",
 "Add text": "添加文字",
 "Update selected text": "更新选中的文字",
 "Use line breaks for multiple lines. Drag to position.": "按回车换行，拖动文字调整位置。",
 "Selected picture": "选中的图片或文字",
 "↻ Rotate 90° clockwise": "↻ 顺时针旋转 90°",
 "Arrange all": "自动排版",
 "Remove": "移除",
 "Match locked size & arrange": "统一锁定的尺寸并排版",
 "Uses selected width or height · 1 mm gap": "按选中项的宽度或高度排列，间距 1 毫米",
 "Sizing mode": "尺寸调整方式",
 "Lock width · auto height": "锁定宽度 · 自动调整高度",
 "Lock height · auto width": "锁定高度 · 自动调整宽度",
 "Free dimensions": "自由调整宽高",
 "Placement": "位置",
 "↙　Align lower left": "↙　左下角对齐",
 "From left · mm": "距左边 · 毫米",
 "From bottom · mm": "距底边 · 毫米",
 "Print at actual size": "按实际尺寸打印",
 "Save exact-size PDF": "导出原尺寸 PDF",
 "Save test PDF": "导出校准页 PDF",
 "Printer": "打印机",
 "PDF / system dialog": "PDF / 系统打印对话框",
 "ET-2850 settings": "ET-2850 打印设置",
 "Paper stock": "纸张类型",
 "Plain paper": "普通纸",
 "Glossy photo": "光面照片纸",
 "Matte photo": "哑光照片纸",
 "Semi-gloss photo": "半光泽照片纸",
 "High gloss photo": "高光泽照片纸",
 "Quality": "打印质量",
 "High": "高",
 "Normal": "标准",
 "Colour": "彩色",
 "Grayscale": "灰度",
 "Print via CUPS": "通过 CUPS 打印",
 "Print test via CUPS": "通过 CUPS 打印校准页",
 "Match the paper size in the print dialog. Use 100% scale, no margins and no headers or footers.": "在打印对话框中选择相同的纸张尺寸，缩放设为 100%，页边距设为无，并关闭页眉和页脚。",
 "Report an issue on GitHub ↗": "在 GitHub 上反馈问题 ↗",
 "Scroll to zoom · drag paper to pan": "滚轮缩放 · 拖动纸张平移",
 "Zoom out": "缩小",
 "Zoom in": "放大",
 "Fit": "整页",
 "Drop pictures here": "将图片拖到这里",
 "or click to browse · Ctrl + V to paste": "或点击选择图片 · 按 Ctrl + V 粘贴",
 "┄ Printable area estimate": "┄ 预计可打印区域",
 "Drag picture to move": "拖动图片调整位置",
 "Blank sheet": "空白纸张",
 "Pictures overlap. Resize or move the marked pictures, then try Arrange all. Printing is paused.": "内容有重叠，已暂停打印。请缩放或移动标记的内容，再试试自动排版。",
 "Reduced proportionally to fit the rotated picture.": "旋转后已按比例缩小，以适应纸张。",
 "Picture reduced to fit.": "图片已缩小以适应纸张。",
 "Your printer may clip artwork near the edges.": "靠近纸边的内容可能被裁掉。",
 "Check the margin against your printer settings.": "请根据打印机设置核对页边距。",
 "Edge placement enabled. Check printer limits.": "已允许贴边放置，请确认打印机的打印范围。",
 "Print guide enforced.": "内容限定在打印参考线内。",
 "Confirm the printer and paper in the system dialog. Use 100% scale or save the PDF.": "请在系统打印对话框中确认打印机和纸张，缩放设为 100%，或直接保存 PDF。",
 "ET-2850 requires width 54–215.9 mm and height 86–1200 mm. Try swapping dimensions.": "ET-2850 支持的宽度为 54–215.9 毫米，高度为 86–1200 毫米。请尝试交换宽高。",
 "Custom size within range. Load one sheet. Margins estimated.": "自定义尺寸在支持范围内。每次放入一张纸。页边距为估计值。",
 "Standard size · 3 mm printable margins.": "标准纸张 · 打印边距 3 毫米。",
 "One-sided · actual size requested.": "单面 · 按实际尺寸打印。",
 "Custom paper advertised. Check feed limits and load the exact size.": "打印机支持自定义纸张。请核对进纸范围，放入对应尺寸的纸张。",
 "Paper listed by queue · one copy · no scaling requested": "打印机支持该纸张 · 一份 · 不缩放",
 "Enter a name first.": "请先输入名称。",
 "Paper saved.": "已保存纸张预设。",
 "Select a saved paper first.": "请先选择已保存的纸张预设。",
 "Paper removed. Profiles keep their dimensions.": "已删除纸张预设。现有配置中的尺寸保持不变。",
 "Profile removed.": "已删除配置。",
 "Printer unavailable. Refresh or select another.": "打印机不可用。请刷新或选择其他打印机。",
 "Connection lost. Reopen Journal Studio.": "连接已断开，请重新打开 Journal Studio。",
 "Opening…": "正在打开…",
 "Select a text box first.": "请先选择文本框。",
 "Image conversion failed. Try browser print.": "图片转换失败，请尝试通过浏览器打印。",
 "Submitting…": "正在提交…",
 "Submitted to CUPS": "已提交至 CUPS",
 "Install cups-client to enable direct printing.": "请安装 cups-client 以启用直接打印。",
 "CUPS unavailable": "CUPS 不可用",
 "Invalid settings": "设置无效",
 "Settings too large": "设置文件过大",
 "Outside ET-2850 paper limits": "纸张尺寸超出 ET-2850 支持范围",
 "Unknown setting": "未知设置",
 "Unsupported paper": "不支持的纸张",
 "Invalid job or larger than 256 MB": "打印任务无效或超过 256 MB",
 "Invalid document": "文档无效"
}
const cn=()=>locale==='zh-CN'
function tr(s){
 if(!cn()||!s)return s
 if(Object.hasOwn(zh,s))return zh[s]
 const patterns=[
 [/^Adding picture (\d+) of (\d+)…$/,'正在添加第 $1 张图片，共 $2 张…'],
 [/^Added (\d+) of (\d+) pictures\.$/,'已添加 $1 张图片，共选择 $2 张。'],
 [/^Could not read (.*)\. Try a PNG or JPEG copy\.$/,'无法读取 $1。请尝试使用 PNG 或 JPEG 副本。'],
 [/^(\d+) printer\(s\) found\.$/,'找到 $1 台打印机。'],
 [/^Page (\d+) of (\d+)$/,'第 $1 页，共 $2 页'],
 [/^Default saved · (.*)$/,'已保存默认配置 · $1'],
 [/^Could not save\. (.*)$/,'保存失败。$1'],
 [/^Could not open (.*)$/,'无法打开 $1'],
 [/^Use an unlocked PDF\. (.*)$/,'请使用未加密的 PDF。$1'],
 [/^Loaded for this session · (.*)$/,'本次已加载 · $1'],
 [/^Cannot load (.*)\. Try TTF, OTF, WOFF or WOFF2\.$/,'无法加载 $1。请使用 TTF、OTF、WOFF 或 WOFF2 文件。'],
 [/^(.*) · Only the selected page prints\. Keep overlays when switching pages\.$/,'$1 · 仅打印所选页面。切换页面时保留已添加的内容。'],
 [/^Size unverified\. Use PDF or browser print\. Listed sizes: (.*)$/,'无法确认尺寸，请导出 PDF 或通过浏览器打印。可用尺寸：$1'],
 [/^(.*) Check the queue before retrying\.$/,'$1 请先检查打印队列，再决定是否重试。'],
 [/^request id is (\S+).*$/,'已提交打印任务 $1'],
 [/^(\d+) on sheet · (.*) mm$/,'共 $1 项 · $2 毫米'],
 [/^(.+) ppi at print size$/,'$1 ppi（实际打印尺寸）'],
 [/^(Update|Remove) (.*)\?$/,(_,action,name)=>(action==='Update'?'更新':'删除')+'“'+name+'”吗？']
 ]
 for(let [pattern,repl] of patterns)if(pattern.test(s))return s.replace(pattern,repl)
 for(let prefix of ['Picture reduced to fit.','Custom size within range. Load one sheet. Margins estimated.','Standard size · 3 mm printable margins.'])
 if(s.startsWith(prefix+' '))return tr(prefix)+tr(s.slice(prefix.length+1))
 if(s.includes(' · feed ')||/^(Custom|Letter|Legal|A[456]) · [0-9]/.test(s))
 return s.replace('PDF orientation locked','PDF 方向已锁定').replace('Custom','自定义').replace(' · feed ',' · 进纸尺寸 ').replace(/ mm$/,' 毫米')
 return s
}
const messages=new Map()
function showMessage(el,en){messages.set(el,en);el.textContent=tr(en)}
const bindings=[]
function bindUI(){
 let walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT)
 while(walker.nextNode()){
  let node=walker.currentNode,tag=node.parentElement
  if(!tag||tag.closest('script,style,#language')||messages.has(tag))continue
  let raw=node.nodeValue,key=raw.trim()
  if(!Object.hasOwn(zh,key))continue
  if(tag.tagName==='OPTION'&&!tag.hasAttribute('value'))tag.value=key
  bindings.push(()=>node.nodeValue=raw.replace(key,tr(key)))
 }
 for(let a of ['placeholder','aria-label','alt'])for(let el of document.querySelectorAll('['+a+']')){
  let key=el.getAttribute(a);bindings.push(()=>el.setAttribute(a,tr(key)))
 }
}
function switchLanguage(code){
 locale=code==='zh-CN'?'zh-CN':'en'
 $('language').value=locale
 document.documentElement.lang=locale
 bindings.forEach(fn=>fn())
 for(let [el,en] of messages)el.textContent=tr(en)
 if(profiles.options[0])profiles.options[0].text=tr('Current setup')
 if(q.options[0]?.value==='')q.options[0].text=tr('PDF / system dialog')
 for(let o of choice.options)o.text=tr('Page '+o.value+' of '+choice.length)
}

let zoom=1,dx=0,dy=0,pan=null
function zoomAt(z,cx=0,cy=0){
 z=clamp(z,1,12)
 dx=cx+(dx-cx)*z/zoom;dy=cy+(dy-cy)*z/zoom
 zoom=z;draw()
}
function viewport(){
 let mx=Math.max(0,(W*scale-desk.clientWidth)/2+12),my=Math.max(0,(H*scale-desk.clientHeight)/2+14)
 dx=clamp(dx,-mx,mx);dy=clamp(dy,-my,my)
 sheet.style.left=((desk.clientWidth-W*scale)/2+dx)+'px'
 sheet.style.top=((desk.clientHeight-H*scale)/2+dy)+'px'
 $('level').textContent=Math.round(zoom*100)+'%'
 desk.style.cursor=zoom>1?'grab':'default'
}
$('plus').onclick=()=>zoomAt(zoom*1.4)
$('minus').onclick=()=>zoomAt(zoom/1.4)
$('fitPage').onclick=()=>zoomAt(1)
desk.addEventListener('wheel',e=>{
 if(!e.deltaY)return
 e.preventDefault()
 let r=desk.getBoundingClientRect()
 zoomAt(zoom*Math.exp(-.002*clamp(e.deltaY,-220,220)),e.clientX-r.left-r.width/2,e.clientY-r.top-r.height/2)
},{passive:false})
desk.onpointerdown=e=>{
 if(zoom===1||e.target.closest('button,img'))return
 desk.setPointerCapture(e.pointerId);pan=[dx-e.clientX,dy-e.clientY]
}
desk.onpointermove=e=>{if(pan){dx=pan[0]+e.clientX;dy=pan[1]+e.clientY;viewport()}}
desk.onlostpointercapture=()=>pan=null
const sizes=[[210,297,'A4'],[148,210,'A5'],[105,148,'A6'],[215.9,279.4,'Letter'],[215.9,355.6,'Legal']]
function stockSize(w,h,tol=.01){return sizes.find(([a,b])=>Math.abs(Math.min(w,h)-a)<tol&&Math.abs(Math.max(w,h)-b)<tol)}
function feed(){
 let s=stockSize(W,H),landscape=W>H
 return {w:Math.min(W,H),h:Math.max(W,H),landscape,name:s?.[2]||'Custom'}
}
function direction(land){
 if(base||land===(W>H))return
 pw.value=H;ph.value=W;zoom=1;dx=dy=0;update(true)
}
$('portrait').onclick=()=>direction(false)
$('landscape').onclick=()=>direction(true)
const edges=['left','right','top','bottom']
const guides=[$('gLeft'),$('gRight'),$('gTop'),$('gBottom')]
const zero={left:0,right:0,top:0,bottom:0}
function rotateInsets({left,right,top,bottom},landscape){
 return landscape?{left:top,right:bottom,top:right,bottom:left}:{left,right,top,bottom}
}
function guideInsets(){
 return Object.fromEntries(edges.map((key,i)=>[key,Math.max(0,num(guides[i],0))]))
}
function setGuides(values){
 guides.forEach((el,i)=>el.value=values?.[edges[i]]??m.value)
 m.value=guides.every(e=>e.value===guides[0].value)?guides[0].value:''
}
function bounds(hardware=null){
 const g=override.checked?zero:guideInsets()
 const edge=k=>Math.max(g[k],hardware?.[k]||0)
 return {l:edge('left'),r:W-edge('right'),b:edge('bottom'),t:H-edge('top')}
}
function outside(i,{l,r,b,t}){
 i=frameBox(i)
 return i.x<l-1e-6||i.y<b-1e-6||i.x+i.a>r+1e-6||i.y+i.b>t+1e-6
}
function inset({left,right,top,bottom}){
 return [top/H,right/W,bottom/H,left/W].map(v=>v*100+'%').join(' ')
}
function draw(){
scale=zoom*Math.min((desk.clientWidth-24)/W,(desk.clientHeight-28)/H)
sheet.style.width=W*scale+'px';sheet.style.height=H*scale+'px'
viewport()
sheet.style.setProperty('--w',W+'mm');sheet.style.setProperty('--h',H+'mm')
const current=feed()
$('page').textContent='@page{size:'+(current.name==='Custom'?W+'mm '+H+'mm':current.name+(W>H?' landscape':' portrait'))+';margin:0}'
$('guide').style.inset=inset(guideInsets())
render();refresh();recordLayout()
}
let base=null,doc=null;let items=[],selected=null,blocked=false
function overlaps(a,b,g=0){
 a=frameBox(a);b=frameBox(b)
 return a.x+a.a+g>b.x+.000001&&b.x+b.a+g>a.x+.000001&&a.y+a.b+g>b.y+.000001&&b.y+b.b+g>a.y+.000001
}
function place(i,others){
 let {l,r,b,t}=bounds()
 let outer=frameBox(i),boxes=others.map(frameBox)
 let xs=[l,...boxes.map(j=>j.x+j.a+1)].sort((a,b)=>a-b)
 let ys=[b,...boxes.map(j=>j.y+j.b+1)].sort((a,b)=>a-b)
 for(let v of ys)for(let u of xs){
 if(u<l||v<b||u+outer.a>r+.000001||v+outer.b>t+.000001)continue
 if(!others.some(j=>overlaps({...i,x:u,y:v},j,1))){i.x=u;i.y=v;return true}
 }
 return false
}
function select(i){
 if(i?.label&&i!==selected)editor(i);selected=i;R=i?.r||0
 for(let field of [w,h,x,y])field.removeAttribute("max")
 if(i){w.value=round(i.a);h.value=round(i.b);x.value=round(i.x);y.value=round(i.y);mode.selectedIndex=i.k}
 draw()
}
function constrain(i,box=bounds()){
 const {l,r,b,t}=box,outer=frameBox(i)
 i.x=Math.max(l,Math.min(i.x,r-outer.a));i.y=Math.max(b,Math.min(i.y,t-outer.b))
}
$('fitPicture').onclick=()=>{
 const box=bounds(hardwareInsets()),i=selected
 const outer=frameBox(i)
 const factor=Math.min(1,(box.r-box.l-outer.a+i.a)/i.a,(box.t-box.b-outer.b+i.b)/i.b)
 if(factor<=0)return showMessage($('note'),'Guide insets leave no space. Reduce the guides.')
 i.a*=factor;i.b*=factor;constrain(i,box);select(i)
}
function arrange(){
 let done=[]
 for(let i of items){if(!place(i,done)){i.x=bounds().l;i.y=bounds().b}done.push(i)}
 select(selected)
}
function pattern(){
 let e=$('pattern');e.hidden=!$('cal').checked
 if(!e.hidden&&W&&H)e.innerHTML='<svg width="100%" height="100%" viewBox="0 0 '+W+' '+H+'" fill="none" stroke="black" stroke-width=".212">'+[3,8].map(d=>'<rect x="'+d+'" y="'+d+'" width="'+(W-2*d)+'" height="'+(H-2*d)+'"/>').join('')+'<path d="M '+W/2+' '+(H/2-25)+' v50 '+[0,10,20,30,40,50].map(j=>'M '+(W/2-2)+' '+(H/2-25+j)+' h4').join(' ')+'"/></svg>'
}
function render(){
 pattern()
 let bad=new Set()
 for(let i of items)for(let j of items)if(i!==j&&overlaps(i,j)){bad.add(i);bad.add(j)}
 const box=bounds(),invalid=box.r<=box.l||box.t<=box.b
 const beyond=items.filter(i=>outside(i,box))
 beyond.forEach(i=>bad.add(i))
 blocked=bad.size>0
 sheet.querySelectorAll('.photoFrame').forEach(node=>node.remove())
 $('frameLabel').hidden=!selected||!!selected.label
 $('frame').value=selected?.frame||'none'
 const outer=selected&&frameBox(selected)
 $('outerSize').textContent=outer?.rings.length?tr('Including frame')+' · '+round(outer.a)+' × '+round(outer.b)+' mm':''
 for(let i of items){
 const odd=i.turn%2,box=frameBox(i)
 framePreview(i,box)
 Object.assign(i.img.style,{left:(i.x+box.left+i.a/2)/W*100+'%',bottom:(i.y+box.bottom+i.b/2)/H*100+'%',width:(odd?i.b:i.a)/W*100+'%',height:(odd?i.a:i.b)/H*100+'%',transform:'translate(-50%,50%) rotate('+i.turn*90+'deg)'})
 i.img.className=bad.has(i)?'collision':i===selected?'chosen':''
 }
 $('list').replaceChildren(...items.map((i,n)=>new Option((bad.has(i)?'⚠ ':'')+(n+1)+' · '+i.name,n,false,i===selected)))
 $('crop').hidden=!selected||!!selected.label
 $('list').hidden=!R;$('tools').hidden=!R;$('empty').hidden=!!R||!!base
 showMessage($('ppi'),selected?selected.turn*90+'° · '+selected.img.naturalWidth+' × '+selected.img.naturalHeight+' px · '+Math.round(25.4*Math.min(selected.img.naturalWidth/(selected.turn%2?selected.b:selected.a),selected.img.naturalHeight/(selected.turn%2?selected.a:selected.b)))+' ppi at print size':'')
 showMessage($('warning'),invalid?'Guide insets leave no space. Reduce the guides.':beyond.length?'Outside the guide or sheet. Move the marked pictures or use Fit selected picture.':blocked?'Pictures overlap. Resize or move the marked pictures, then try Arrange all. Printing is paused.':'')
 printBtn.disabled=$('cal').checked||!R||blocked
 w.disabled=mode.selectedIndex===1;h.disabled=mode.selectedIndex===0
 showMessage($('dimensions'),items.length?items.length+' on sheet · '+round(selected.a)+' × '+round(selected.b)+' mm':'Blank sheet')
 $('portrait').disabled=$('landscape').disabled=!!base
 $('portrait').setAttribute('aria-pressed',W<=H)
 $('landscape').setAttribute('aria-pressed',W>H)

}
$('list').onchange=()=>select(items[+$('list').value])
$('remove').onclick=()=>{selected.img.remove();items.splice(items.indexOf(selected),1);select(items.at(-1))}
$('arrange').onclick=arrange
$('rotate').onclick=()=>{
 const i=selected
 if(!i)return
 i.turn=(i.turn+1)%4
 ;[i.a,i.b]=[i.b,i.a]
 i.r=1/i.r
 if(i.k!==2)i.k=1-i.k
 constrain(i)
 let rest=items.filter(j=>j!==i)
 if(rest.some(j=>overlaps(i,j)))place(i,rest)
 select(i)
 showMessage($('note'),'')
}
$('same').onclick=()=>{
 for(let i of items){i.bothLocked=false;i.k=2===selected.k?0:selected.k
 if(i.k===0){i.a=selected.a;i.b=i.a/i.r}else{i.b=selected.b;i.a=i.b*i.r}}
 arrange()
}
function update(anchor=false,restore=false){
const wasLandscape=W>H
W=clamp(num(pw,215.9),1,2000);H=clamp(num(ph,279.4),1,2000);pw.value=W;ph.value=H
if(anchor){
 if(!restore&&wasLandscape!==(W>H)){
  const g=guideInsets()
  setGuides(W>H?rotateInsets(g,true):{left:g.bottom,right:g.top,top:g.left,bottom:g.right})
 }
 draw();return
}
const k=mode.selectedIndex
let A=Math.max(.01,num(w,35)),B=Math.max(.01,num(h,50))
if(R&&k!==2){if(k===0)B=A/R;else A=B*R}
w.value=round(A);h.value=round(B)
if(selected){
 Object.assign(selected,{a:A,b:B,bothLocked:false,x:num(x,selected.x),y:num(y,selected.y),k})
 constrain(selected);select(selected)
}else draw()
}
for(let e of [pw,ph,m,w,h,x,y]){
 e.step='any'
 e.onchange=()=>{
  if(e===pw||e===ph)paper.value=''
  if(e===m){m.value=Math.max(0,num(m,3));setGuides()}
  if(selected&&(e===x||e===y)){
   selected[e.id]=num(e,selected[e.id]);constrain(selected);select(selected)
  }else update([pw,ph,m].includes(e))
 }
}
for(let el of guides)el.onchange=()=>{setGuides(guideInsets());update(true)}
paper.onchange=()=>{if(paper.value)[pw.value,ph.value]=paper.value.split(',');else pw.focus();update(true)}
override.onchange=()=>{
 update(true)
 showMessage($('note'),override.checked?'Edge placement enabled. Check printer limits.':'Print guide enforced.')
}
$('reset').onclick=()=>{
 const {l,b}=bounds()
 x.value=l;y.value=b
 if(selected){selected.x=l;selected.y=b;select(selected)}
}
mode.onchange=()=>update()
// Give each chooser a fresh selection, including when adding the same file twice.
function pictureChosen(event){
 const input=event.currentTarget
 const files=Array.from(input.files)
 const next=input.cloneNode(false)
 next.value=''
 next.onchange=pictureChosen
 input.replaceWith(next)
 add(files)
}
file.onchange=pictureChosen
pick.onclick=$('empty').onclick=()=>$('file').click()
function attachPicture(i){
 const img=i.img
 img.draggable=false
 img.onpointerdown=e=>{img.setPointerCapture(e.pointerId);select(i);drag=[e.clientX,e.clientY,i.x,i.y];historyButtons()}
 img.onpointermove=e=>{if(!drag||selected!==i)return;i.x=drag[2]+(e.clientX-drag[0])/scale;i.y=drag[3]-(e.clientY-drag[1])/scale;constrain(i);select(i)}
 img.onlostpointercapture=()=>{drag=null;recordLayout();historyButtons()}
}
// Keep crop edges in source pixels. The dialog shows them in sheet orientation.
// Each ring is a filled rectangle inset from the outer edge, in millimetres.
const frameStyles={
 none:{pad:[0,0,0,0],rings:[]},
 black:{pad:[.5,.5,.5,.5],rings:[[0,24]]},
 white:{pad:[3,3,3,3],rings:[[0,255]]},
 double:{pad:[1.6,1.6,1.6,1.6],rings:[[0,24],[.35,255],[1,24],[1.25,255]]},
 instant:{pad:[3,3,10,3],rings:[[0,255]]}
}
function frameBox(i){
 const style=frameStyles[i.frame||'none']
 const [top,right,bottom,left]=rotateEdges(style.pad,i.turn)
 return {x:i.x,y:i.y,a:i.a+left+right,b:i.b+top+bottom,left,bottom,rings:style.rings}
}
function framePreview(i,box){
 if(!box.rings.length)return
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg')
 svg.setAttribute('class','photoFrame')
 svg.setAttribute('viewBox','0 0 '+box.a+' '+box.b)
 svg.setAttribute('preserveAspectRatio','none')
 svg.setAttribute('aria-hidden','true')
 Object.assign(svg.style,{left:i.x/W*100+'%',bottom:i.y/H*100+'%',width:box.a/W*100+'%',height:box.b/H*100+'%'})
 for(const [inset,gray] of box.rings){
  const rect=document.createElementNS(svg.namespaceURI,'rect')
  for(const [key,value] of Object.entries({x:inset,y:inset,width:box.a-2*inset,height:box.b-2*inset,fill:'rgb('+[gray,gray,gray]+')'}))
   rect.setAttribute(key,value)
  svg.append(rect)
 }
 sheet.insertBefore(svg,i.img)
}
$('frame').onchange=()=>{
 if(!selected||selected.label)return
 selected.frame=$('frame').value
 select(selected)
}
const cropDialog=$('cropDialog'),cropStage=$('cropStage'),cropPreview=$('cropPreview')
const cropFields=['Top','Right','Bottom','Left'].map(name=>$('crop'+name))
const rotateEdges=(values,turn)=>values.map((_,n)=>values[(n-turn+4)%4])
const lockW=$('lockCropW'),lockH=$('lockCropH'),cropW=$('cropW'),cropH=$('cropH')
let cropEdit=null
function lockedRatio(){
 return lockW.checked&&lockH.checked?cropW.valueAsNumber/cropH.valueAsNumber:null
}
// Anchor the opposite edge while resizing. Round to the nearest source pixel.
function matchCropRatio(dir=''){
 const ratio=lockedRatio()
 if(!ratio)return
 const {width,height,trim:[t,r,b,l]}=cropEdit
 const cx=(width+l-r)/2,cy=(height+t-b)/2
 const west=dir.includes('w'),east=dir.includes('e'),north=dir.includes('n'),south=dir.includes('s')
 const maxW=west?width-r:east?width-l:2*Math.min(cx,width-cx)
 const maxH=north?height-b:south?height-t:2*Math.min(cy,height-cy)
 const proposed=dir.length===1?(west||east?width-l-r:(height-t-b)*ratio):Math.min(width-l-r,(height-t-b)*ratio)
 const span=Math.min(proposed,maxW,maxH*ratio)
 const w=clamp(Math.round(span),1,width),h=clamp(Math.round(span/ratio),1,height)
 const x=clamp(west?width-r-w:east?l:Math.round(cx-w/2),0,width-w)
 const y=clamp(north?height-b-h:south?t:Math.round(cy-h/2),0,height-h)
 cropEdit.trim=[y,width-x-w,height-y-h,x]
}
function changeCropLocks(){
 cropW.disabled=!lockW.checked
 cropH.disabled=!lockH.checked
 const valid=[cropW,cropH].every(el=>el.disabled||(el.valueAsNumber>=.01&&Number.isFinite(el.valueAsNumber)))
 $('cropApply').disabled=!valid
 $('cropRule').textContent=tr(!valid?'Enter a valid print size in millimetres.':
  lockW.checked&&lockH.checked?'Both locked · Resize the frame to zoom, or drag to reposition.':
  lockW.checked?'Width locked · Height follows the crop.':lockH.checked?'Height locked · Width follows the crop.':
  'Free crop · Trim at the current scale.')
 for(const field of cropFields)field.disabled=!valid
 if(valid){matchCropRatio();showCrop()}
 else $('cropSize').textContent=''
}
for(const lock of [lockW,lockH])lock.onchange=changeCropLocks
for(const field of [cropW,cropH]){
 // Recompute from the same frame for every keystroke, including intermediate values.
 field.onfocus=()=>{cropEdit.beforeTyping=cropEdit.trim.slice()}
 field.oninput=()=>{
  cropEdit.trim=cropEdit.beforeTyping.slice()
  changeCropLocks()
 }
}
for(const dir of ['nw','n','ne','e','se','s','sw','w']){
 const grip=document.createElement('i')
 grip.dataset.dir=dir
 grip.style.left=dir.includes('w')?'0':dir.includes('e')?'100%':'50%'
 grip.style.top=dir.includes('n')?'0':dir.includes('s')?'100%':'50%'
 grip.style.cursor=dir+'-resize'
 $('cropHandles').append(grip)
}
function sizeCropStage(){
 const {width,height}=cropEdit
 const reserved=$('cropPixels').open?455:385
 const scale=Math.min((cropDialog.clientWidth-52)/width,Math.max(130,innerHeight*.94-reserved)/height)
 cropStage.style.width=width*scale+'px'
 cropStage.style.height=height*scale+'px'
}
$('cropPixels').ontoggle=()=>{if(cropDialog.open)sizeCropStage()}
window.addEventListener('resize',()=>{if(cropDialog.open)sizeCropStage()})
$('crop').onclick=()=>{
 const item=selected
 if(!item||item.label)return
 const source=item.original||item.img
 const sw=source.naturalWidth,sh=source.naturalHeight
 const [width,height]=item.turn%2?[sh,sw]:[sw,sh]
 cropEdit={item,source,width,height,trim:rotateEdges(item.trim||[0,0,0,0],item.turn)}
 const scale=Math.min(1,1600/Math.max(width,height))
 cropPreview.width=Math.max(1,Math.round(width*scale))
 cropPreview.height=Math.max(1,Math.round(height*scale))
 const ctx=cropPreview.getContext('2d')
 ctx.scale(cropPreview.width/width,cropPreview.height/height)
 ctx.translate(width/2,height/2)
 ctx.rotate(item.turn*Math.PI/2)
 ctx.drawImage(source,-sw/2,-sh/2,sw,sh)
 lockW.checked=item.k===0||item.bothLocked===true
 lockH.checked=item.k===1||item.bothLocked===true
 cropW.value=round(item.a);cropH.value=round(item.b)
 cropDialog.showModal()
 cropDialog.scrollTop=0
 changeCropLocks()
 sizeCropStage()
}
function showCrop(){
 const {width,height,trim}=cropEdit
 const inset=trim.map((v,n)=>100*v/(n%2?width:height)+'%').join(' ')
 $('cropHandles').style.inset=$('cropFrame').style.inset=inset
 cropFields.forEach((input,n)=>{
  input.max=(n%2?width:height)-trim[(n+2)%4]-1
  input.value=trim[n]
 })
 const [t,r,b,l]=trim,pixels=width-l-r,rows=height-t-b
 const {a,b:h}=cropDimensions(cropEdit)
 if(!lockW.checked)cropW.value=round(a)
 if(!lockH.checked)cropH.value=round(h)
 $('cropSize').textContent=pixels+' × '+rows+' px · '+round(a)+' × '+round(h)+(cn()?' 毫米':' mm')
}
cropFields.forEach((input,n)=>{
 input.onchange=()=>{
  cropEdit.trim[n]=clamp(Math.round(num(input,cropEdit.trim[n])),0,+input.max)
  matchCropRatio('nesw'[n])
  showCrop()
 }
})
function cropPoint(e){
 const rect=cropStage.getBoundingClientRect()
 return [Math.round((e.clientX-rect.left)*cropEdit.width/rect.width),
         Math.round((e.clientY-rect.top)*cropEdit.height/rect.height)]
}
cropStage.onpointerdown=e=>{
 if(!e.isPrimary||e.button!==0||cropEdit.busy)return
 document.activeElement?.blur()
 if($('cropApply').disabled)return
 const [x,y]=cropPoint(e)
 const dir=e.target.dataset.dir||(e.target===$('cropFrame')?'move':'draw')
 cropEdit.drag={dir,x,y,initial:cropEdit.trim.slice(),id:e.pointerId}
 cropStage.setPointerCapture(e.pointerId)
 e.preventDefault()
}
cropStage.onpointermove=e=>{
 const {drag,width,height}=cropEdit
 if(!drag||drag.id!==e.pointerId)return
 const [x,y]=cropPoint(e),[t,r,b,l]=drag.initial,d=drag.dir
 let dx=x-drag.x,dy=y-drag.y
 if(d==='move'){
  dx=clamp(dx,-l,r);dy=clamp(dy,-t,b)
  cropEdit.trim=[t+dy,r-dx,b-dy,l+dx]
 }else if(d==='draw'){
  if(!dx||!dy)return
  const x0=clamp(Math.min(x,drag.x),0,width-1),y0=clamp(Math.min(y,drag.y),0,height-1)
  cropEdit.trim=[y0,width-clamp(Math.max(x,drag.x),x0+1,width),height-clamp(Math.max(y,drag.y),y0+1,height),x0]
 }else{
  cropEdit.trim=[d.includes('n')?clamp(t+dy,0,height-b-1):t,
                 d.includes('e')?clamp(r-dx,0,width-l-1):r,
                 d.includes('s')?clamp(b-dy,0,height-t-1):b,
                 d.includes('w')?clamp(l+dx,0,width-r-1):l]
 }
 if(d!=='move')matchCropRatio(d==='draw'?(dy<0?'n':'s')+(dx<0?'w':'e'):d)
 showCrop()
}
cropStage.onlostpointercapture=()=>{if(cropEdit)cropEdit.drag=null}
$('cropReset').onclick=()=>{
 cropEdit.trim=[0,0,0,0]
 if(lockW.checked&&lockH.checked)lockH.checked=false
 changeCropLocks()
}
$('cropCancel').onclick=()=>cropDialog.close()
cropDialog.onclose=()=>{if(!cropDialog.open){cropEdit=null;cropPreview.width=1}}
function cropDimensions({item,width,height,trim}){
 const [t,r,b,l]=trim,cols=width-l-r,rows=height-t-b
 const ratio=cols/rows
 const a=cropW.valueAsNumber,bh=cropH.valueAsNumber
 if(lockW.checked&&lockH.checked)return {a,b:bh,r:a/bh,k:0,bothLocked:true}
 if(lockW.checked)return {a,b:a/ratio,r:ratio,k:0,bothLocked:false}
 if(lockH.checked)return {a:bh*ratio,b:bh,r:ratio,k:1,bothLocked:false}
 const [ot,or,ob,ol]=rotateEdges(item.trim||[0,0,0,0],item.turn)
 return {a:item.a*cols/(width-ol-or),b:item.b*rows/(height-ot-ob),r:ratio,k:2,bothLocked:false}
}
async function croppedImage(source,[t,r,b,l]){
 const c=document.createElement('canvas')
 c.width=source.naturalWidth-l-r;c.height=source.naturalHeight-t-b
 c.getContext('2d').drawImage(source,l,t,c.width,c.height,0,0,c.width,c.height)
 const blob=await new Promise(resolve=>c.toBlob(resolve,'image/png'))
 if(!blob)throw Error('Crop failed')
 const next=new Image()
 next.src=URL.createObjectURL(blob)
 try{await next.decode();return next}
 catch(e){URL.revokeObjectURL(next.src);throw e}
}
$('cropApply').onclick=async()=>{
 const edit=cropEdit,{item,source}=edit
 const trim=rotateEdges(edit.trim,-item.turn)
 if(trim.every((v,n)=>v===(item.trim?.[n]||0))){
  Object.assign(item,cropDimensions(edit))
  cropDialog.close()
  select(item)
  return
 }
 let next=source
 cropDialog.inert=true
 edit.busy=true
 try{
  if(trim.some(Boolean))next=await croppedImage(source,trim)
  if(!cropDialog.open||cropEdit!==edit||!items.includes(item)){
   if(next!==source)URL.revokeObjectURL(next.src)
   return
  }
  const previous=item.img
  previous.replaceWith(next)
  Object.assign(item,cropDimensions(edit),{original:source,img:next,trim})
  attachPicture(item)
  cropDialog.close()
  select(item)
 }catch{
  if(next!==source&&next!==item.img)URL.revokeObjectURL(next.src)
  $('cropSize').textContent=tr('Could not crop this picture. Try a smaller selection.')
 }finally{
  edit.busy=false
  cropDialog.inert=false
 }
}

let chain=Promise.resolve()
function add(files){
 let batch=Array.from(files)
 if(!batch.length||restoring)return
 beginEdit()
 chain=chain.then(async()=>{
 let a=selected?.label?35:+w.value,b=+h.value,k=selected?.label?0:mode.selectedIndex,failed=[]
 const status=$('importStatus'),errors=$('errors')
 showMessage(errors,'')
 for(const [n,f] of batch.entries()){
 if(!f.label)showMessage(status,'Adding picture '+(n+1)+' of '+batch.length+'…')
 const img=new Image()
 img.draggable=false
 try{
  img.src=URL.createObjectURL(f)
  await img.decode()
  if(!img.naturalWidth||!img.naturalHeight)throw Error('Missing image dimensions')
 }catch{
  URL.revokeObjectURL(img.src);failed.push(f.name);continue
 }
 let r=img.naturalWidth/img.naturalHeight
 let i={turn:0,img,r,k,name:f.name,a:k===1?b*r:a,b:k===0?a/r:b,x:bounds().l,y:bounds().b}
 if(f.label){i.label=f.label;i.a=f.mm;i.b=i.a/r;i.k=0}
 place(i,items);items.push(i);sheet.append(img)
 attachPicture(i)
 select(i)
 }
 showMessage(status,batch[0].label?'':'Added '+(batch.length-failed.length)+' of '+batch.length+' pictures.')
 showMessage(errors,failed.length?'Could not read '+failed.join(', ')+'. Try a PNG or JPEG copy.':'')
 }).catch(error=>{
  // Keep the next import usable even if rendering this batch failed.
  console.error(error)
  showMessage($('importStatus'),'')
  showMessage($('errors'),'Picture import interrupted. Check the picture list before retrying.')
 }).finally(finishEdit)
}
document.onpaste=e=>{if(!cropDialog.open)add(e.clipboardData.files)}
const area=document.querySelector('article')
document.ondragover=e=>{e.preventDefault();area.classList.add('over')}
document.ondragleave=e=>{if(!e.relatedTarget)area.classList.remove('over')}
document.ondrop=e=>{e.preventDefault();area.classList.remove('over');if(!cropDialog.open)add(e.dataTransfer.files)}
printBtn.onclick=()=>{if(printWarning()&&!confirm(printWarning()))return;if(!win||!q.value||confirm(cn()?'请在打印对话框中选择“'+q.value+'”，纸张尺寸为 '+W+' × '+H+' 毫米，缩放设为 100%。':'Choose '+q.value+' in the print dialog. Use '+W+' × '+H+' mm and 100% scale.'))window.print()}
</script><script>
const bar=document.createElement('section')
bar.innerHTML='<h2><b>04</b>Print at actual size</h2><p id="printHint" role="status" hidden></p><button id="pdf">Save exact-size PDF</button><p></p><select id="queue" aria-label="Printer"></select><details hidden id="settings"><summary>Printer settings</summary><div id="driverOptions"></div></details><p id="info"></p><button id="send" style="background:#285444;color:white">Print via CUPS</button><p id="result" role="status"></p>'
$('note').after(bar)
printBtn.textContent='Print dialog'
const q=$('queue'),send=$('send'),info=$('info'),result=$('result')
const win=WINDOWS_FLAG
let printers={},busy=false
const optionLabels={MediaType:'Paper stock',ColorModel:'Colour',cupsPrintQuality:'Quality',
 'print-content-optimize':'Optimization',cupsRenderingIntent:'Rendering intent'}
const valueLabels={Stationery:'Plain paper',PhotographicGlossy:'Glossy photo',PhotographicMatte:'Matte photo',
 PhotographicSemiGloss:'Semi-gloss photo',PhotographicHighGloss:'High gloss photo',RGB:'Colour',Gray:'Grayscale',
 AutoGray:'Automatic grayscale',photo:'Photo',auto:'Automatic',relative:'Relative','relative-bpc':'Relative with black point compensation'}
const mediaLabels={'54x86mm':'Card','89x119mm':'L size',Postcard:'Postcard'}
function capability(){return !win&&Object.hasOwn(printers,q.value)?printers[q.value]:null}
function optionValues(){
 return Object.fromEntries([...$('driverOptions').querySelectorAll('select')].map(el=>[el.id,el.value]))
}
function configurePrinter(options={},native=null){
 const cap=capability(),settings=cap?.settings||{}
 $('driverOptions').replaceChildren()
 $('settings').hidden=!Object.keys(settings).length
 for(const [key,spec] of Object.entries(settings)){
  const label=document.createElement('label'),field=document.createElement('select')
  label.textContent=tr(optionLabels[key]);field.id=key
  for(const v of spec.values)field.add(new Option(tr(valueLabels[v]||v),v))
  field.value=spec.values.includes(options[key])?options[key]:spec.default
  label.append(field);$('driverOptions').append(label)
 }
 const previous=paper.value
 paper.querySelectorAll('[data-native]').forEach(o=>o.remove())
 const fixed=cap?.fixedMedia
 for(const o of paper.options)o.hidden=o.disabled=!!fixed
 $('savePaper').disabled=$('deletePaper').disabled=!!fixed
 const seen=new Set(),firstPreset=paper.options[0]
 for(const v of cap?.media||[]){
  const size=v.width+','+v.height
  if(seen.has(size)||(!fixed&&[...paper.options].some(o=>o.value===size)))continue
  seen.add(size)
  const id=v.id.replace(/\.Borderless$/i,'')
  const o=new Option(tr(mediaLabels[id]||id)+' · '+v.width+' × '+v.height,size)
  o.dataset.native=id
  paper.add(o,firstPreset)
 }
 pw.readOnly=ph.readOnly=!!fixed
 const size=feed().w+','+feed().h
 paper.value=fixed||!previous?size:previous
 if(!fixed&&paper.selectedIndex<0)paper.value=''
 $('borderless').checked=!!cap?.media.find(v=>v.id===native)?.borderless
 refresh()
}
function matching(){
 const f=feed()
 return (capability()?.media||[]).filter(v=>Math.abs(v.width-f.w)<.01&&Math.abs(v.height-f.h)<.01)
}
function currentMedia(){
 return matching().find(v=>v.borderless===$('borderless').checked)
}
function media(){
 const f=feed()
 return currentMedia()?.id||(capability()?.fixedMedia?'':'Custom.'+f.w+'x'+f.h+'mm')
}
function hardwareInsets(){
 const g=currentMedia()?.margins
 return g?rotateInsets(g,W>H):null
}
function printWarning(){
 const g=hardwareInsets()
 const warnings=[]
 if(currentMedia()?.borderless)warnings.push(tr('Borderless printing may enlarge or crop the image. Check the scale first.'))
 if(g&&!$('cal').checked&&items.some(i=>outside(i,{l:g.left,r:W-g.right,b:g.bottom,t:H-g.top})))
  warnings.push(tr('Artwork extends beyond the printable area.'))
 return warnings.join(' ')
}
$('borderless').onchange=refresh
function refresh(){
 const cap=capability(),f=feed(),choices=matching()
 const both=choices.some(v=>v.borderless)&&choices.some(v=>!v.borderless)
 $('borderMode').hidden=!both
 if(!both)$('borderless').checked=!!choices[0]?.borderless
 const g=hardwareInsets()
 const id=currentMedia()?.id
 if(!id){
  showMessage($('feed'),(base?'PDF orientation locked · ':'')+f.name+' · feed '+f.w+' × '+f.h+' mm')
  showMessage($('size'),f.name+' · '+W+' × '+H+' mm')
 }else{
  $('feed').textContent=(base?(cn()?'PDF 方向已锁定 · ':'PDF orientation locked · '):'')+id+' · '+f.w+' × '+f.h+' mm'
  $('size').textContent=id+' · '+W+' × '+H+' mm'
 }
 $('hardware').hidden=!g
 if(g)$('hardware').style.inset=inset(g)
 $('printArea').textContent=g?tr('Printable area')+' · '+round(W-g.left-g.right)+' × '+round(H-g.top-g.bottom)+' mm · '+
  edges.map(k=>tr(k[0].toUpperCase()+k.slice(1))+' '+g[k]).join(' · ')+' mm':''
 const range=cap?.custom
 const outside=range&&!currentMedia()&&(f.w<range[0]||f.w>range[1]||f.h<range[2]||f.h>range[3])
 const ok=cap?.actualSize&&(currentMedia()||range&&!outside)
 const test=$('cal').checked
 const invalid=test?(W<20||H<70):((!R&&!base)||blocked)
 $('pdf').disabled=invalid;send.disabled=invalid||busy||!ok
 printBtn.disabled=test||(!R&&!base)||blocked
 showMessage($('pdf'),test?'Save test PDF':'Save exact-size PDF')
 showMessage(send,test?'Print test via CUPS':'Print via CUPS')
 $('cal').onchange=()=>{pattern();refresh()}
 send.hidden=win||!q.value
 let hint=''
 if(test){
  if(invalid)hint='Calibration requires a sheet at least 20 mm wide and 70 mm tall.'
  else hint=!send.hidden&&ok?'For calibration, use Save test PDF or Print test via CUPS. The print dialog is disabled.':'For calibration, use Save test PDF. The print dialog is disabled.'
 }else if(!items.length&&!base)hint='Add a picture or PDF to print, or select Test sheet only under Paper.'
 $('printHint').hidden=!hint
 showMessage($('printHint'),hint)
 if(!cap){showMessage(info,'Confirm the printer and paper in the system dialog. Use 100% scale or save the PDF.');return}
 messages.delete(info)
 info.textContent=!cap.actualSize?tr('Actual-size printing unavailable'):outside?tr('Outside printer limits')+' · '+range[0]+'–'+range[1]+' × '+range[2]+'–'+range[3]+' mm':
  !ok?tr('Choose supported paper for direct printing.'):
  [media(),tr('One-sided · actual size requested.'),g?'':tr('Printer margins unknown. Check the paper and feed limits.'),printWarning()].filter(Boolean).join(' ')
}
// Images and PDFs are immutable resources. Store only references and editable
// values per history entry, and release unused object URLs when history expires.
const undoStack=[],redoStack=[]
let lastLayout=null,recording=false,editing=0,restoring=false
function state(){
 return {width:W,height:H,guides:guideInsets(),edge:override.checked,
         pdf:base?doc:null,page:base?.n,focus:items.indexOf(selected),
         pictures:items.map(i=>({...i}))}
}
function signature(s){
 return JSON.stringify([s.width,s.height,s.guides,s.edge,s.page,s.pictures],
  (key,v)=>v instanceof HTMLImageElement?v.src:v)
}
function historyButtons(){
 const off=!recording||restoring||editing>0||!!drag
 $('undo').disabled=off||!undoStack.length
 $('redo').disabled=off||!redoStack.length
 $('openProject').disabled=$('saveProject').disabled=off
}
function releaseUnused(expired){
 const urls=new Set(),pdfs=new Set()
 function visit(s,method){
  if(s.pdf)pdfs[method](s.pdf)
  for(const i of s.pictures){
   urls[method](i.img.src)
   if(i.original)urls[method](i.original.src)
  }
 }
 for(const s of expired)visit(s,'add')
 for(const s of [lastLayout,...undoStack,...redoStack])visit(s,'delete')
 for(const url of urls)URL.revokeObjectURL(url)
 for(const pdf of pdfs)pdf.destroy().catch(()=>{})
}
function recordLayout(){
 if(!recording||restoring||editing||drag)return
 const next=state()
 if(lastLayout && (next.pdf!==lastLayout.pdf||signature(next)!==signature(lastLayout))){
  undoStack.push(lastLayout)
  const expired=redoStack.splice(0)
  if(undoStack.length>40)expired.push(undoStack.shift())
  lastLayout=next
  if(expired.length)releaseUnused(expired)
 }else lastLayout=next
 historyButtons()
}
function beginEdit(){editing++;historyButtons()}
function finishEdit(){editing--;recordLayout();historyButtons()}
async function travel(from,to){
 if(restoring||editing||drag||!from.length)return
 projectBusy(true)
 try{
  const next=from.at(-1)
  await restoreLayout(next)
  to.push(lastLayout);lastLayout=from.pop()
 }catch{projectMessage('Could not restore this edit.')}
 finally{projectBusy(false)}
}
$('undo').onclick=()=>travel(undoStack,redoStack)
$('redo').onclick=()=>travel(redoStack,undoStack)
document.addEventListener('keydown',e=>{
 if(!e.ctrlKey&&!e.metaKey||e.altKey||cropDialog.open||e.target.closest('input,textarea,select,[contenteditable]'))return
 const key=e.key.toLowerCase()
 const action=key==='z'?(e.shiftKey?'redo':'undo'):key==='y'?'redo':key==='d'?'duplicate':null
 if(!action||action==='duplicate'&&!selected)return
 e.preventDefault()
 if(!editing&&!restoring&&!drag)$(action).click()
})
$('duplicate').onclick=()=>{
 if(!selected||restoring||editing)return
 const copy={...selected,img:selected.img.cloneNode(false),original:selected.original?.cloneNode(false)}
 if(selected.original===selected.img)copy.original=copy.img
 if(!place(copy,items)){
  projectMessage('No space for a copy at this size. Move or resize pictures first.')
  return
 }
 attachPicture(copy)
 items.push(copy);sheet.append(copy.img);select(copy)
 projectMessage('')
}

// A UTF-8 manifest followed by binary assets avoids base64 expansion on large photos.
// No external file paths, URLs, printer settings or executable markup are accepted.
const magic='JSTUDIO1',maxManifest=8*1024*1024
function projectMessage(text){showMessage($('projectStatus'),text)}
function projectBusy(value){
 restoring=value
 document.querySelector('main').inert=value
 $('printBtn').inert=value
 historyButtons()
}
async function projectBlob(s){
 const assets=[],blobs=[],index=new Map()
 async function addAsset(key,bytes){
  if(index.has(key))return index.get(key)
  const blob=bytes?new Blob([bytes],{type:'application/pdf'}):await (await fetch(key)).blob()
  const n=assets.length
  assets.push({size:blob.size,type:blob.type})
  blobs.push(blob);index.set(key,n)
  return n
 }
 const pictures=[]
 for(const i of s.pictures){
  const {name,a,b,x,y,turn,k,trim,bothLocked,frame}=i
  // A generated session identifier may refer to a different font after reopening.
  const label=i.label&&{...i.label,font:i.label.font.startsWith('UserFace')?'':i.label.font}
  const asset=await addAsset((i.original||i.img).src)
  pictures.push({name,a,b,x,y,turn,k,trim,bothLocked,label,frame,asset})
 }
 const background=s.pdf?{name:s.pdf.label,page:s.page,asset:await addAsset(s.pdf,s.pdf.baseBytes)}:null
 const {width,height,guides,edge,focus}=s
 const json=new TextEncoder().encode(JSON.stringify({width,height,guides,edge,focus,pictures,background,assets}))
 if(json.length>maxManifest)throw Error('Large manifest')
 const size=new DataView(new ArrayBuffer(4))
 size.setUint32(0,json.length,true)
 return new Blob([magic,size,json,...blobs],{type:'application/octet-stream'})
}
function requireProject(ok){if(!ok)throw Error('Invalid project')}
function validatePicture(p){
 const finite=v=>Number.isFinite(v)&&Math.abs(v)<=1e7
 requireProject(p&&typeof p.name==='string'&&[p.x,p.y,p.a,p.b].every(finite)&&p.a>0&&p.b>0)
 requireProject([0,1,2,3].includes(p.turn)&&[0,1,2].includes(p.k))
 requireProject(p.frame===undefined||typeof p.frame==='string'&&Object.hasOwn(frameStyles,p.frame))
 requireProject(p.trim===undefined||Array.isArray(p.trim)&&p.trim.length===4&&p.trim.every(v=>Number.isInteger(v)&&v>=0))
 if(p.label!==undefined){
  const l=p.label
  requireProject(l&&typeof l.words==='string'&&typeof l.font==='string'&&typeof l.ink==='string'&&/^#[0-9a-f]{6}$/i.test(l.ink))
  requireProject(finite(l.points)&&l.points>=4&&l.points<=144&&!p.frame&&!p.trim)
 }
}
async function readProject(file){
 const header=await file.slice(0,12).arrayBuffer()
 requireProject(header.byteLength===12&&new TextDecoder().decode(header.slice(0,8))===magic)
 const length=new DataView(header).getUint32(8,true)
 requireProject(length<=maxManifest&&length+12<=file.size)
 const data=JSON.parse(await file.slice(12,12+length).text())
 const {width,height,guides,edge,focus,pictures,background,assets}=data
 requireProject([width,height].every(v=>Number.isFinite(v)&&v>=1&&v<=2000))
 requireProject(guides&&edges.every(k=>Number.isFinite(guides[k])&&guides[k]>=0)&&typeof edge==='boolean')
 requireProject(Array.isArray(pictures)&&Array.isArray(assets)&&Number.isInteger(focus)&&focus>=-1&&focus<pictures.length)
 let offset=12+length
 const parts=assets.map(({size,type})=>{
  requireProject(Number.isSafeInteger(size)&&size>0&&size<=file.size-offset&&typeof type==='string')
  const blob=file.slice(offset,offset+size,type)
  offset+=size
  return blob
 })
 requireProject(offset===file.size)
 const urls=new Set(),sources=new Map(),loaded=[]
 let pdf=null
 try{
  for(const p of pictures){
   validatePicture(p)
   const part=parts[p.asset]
   requireProject(Number.isInteger(p.asset)&&part instanceof Blob&&(!part.type||part.type.startsWith('image/')||part.type==='application/octet-stream'))
   if(!sources.has(p.asset)){
    const source=new Image()
    source.src=URL.createObjectURL(part);urls.add(source.src)
    await source.decode()
    sources.set(p.asset,source)
   }
   // Copies share file bytes, never a display node (including after crop reset).
   const source=sources.get(p.asset).cloneNode(false)
   await source.decode()
   let img
   if(p.trim?.some(Boolean)){
    const [t,r,b,l]=p.trim
    requireProject(t+b<source.naturalHeight&&l+r<source.naturalWidth)
    img=await croppedImage(source,p.trim);urls.add(img.src)
   }else img=source
   const {name,a,b,x,y,turn,k,trim,label,frame}=p
   if(label&&label.font.startsWith('UserFace'))label.font=''
   const aspect=img.naturalWidth/img.naturalHeight
   const ratio=p.bothLocked?a/b:turn%2?1/aspect:aspect
   loaded.push({img,original:source,name,a,b,x,y,turn,k,trim,label,frame,r:ratio,bothLocked:!!p.bothLocked})
  }
  if(background){
   const part=parts[background.asset]
   requireProject(Number.isInteger(background.asset)&&part?.type==='application/pdf'&&typeof background.name==='string')
   pdf=await loadTemplate(new Uint8Array(await part.arrayBuffer()),background.name)
   requireProject(Number.isInteger(background.page)&&background.page>=1&&background.page<=pdf.numPages)
  }
  await restoreLayout({width,height,guides,edge,focus,pictures:loaded,pdf,page:background?.page})
 }catch(e){
  for(const url of urls)URL.revokeObjectURL(url)
  if(pdf)pdf.destroy()
  throw e
 }
}
$('saveProject').onclick=async()=>{
 projectBusy(true)
 try{
  const blob=await projectBlob(state())
  const link=document.createElement('a')
  link.href=URL.createObjectURL(blob)
  link.download='Journal-'+W+'x'+H+'mm.jstudio'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),60000)
  projectMessage('Download started. The project includes uncropped pictures and the entire background PDF.')
 }catch{projectMessage('Could not save the project. Your layout is still open.')}
 finally{projectBusy(false)}
}
$('openProject').onclick=()=>$('projectFile').click()
$('projectFile').onchange=async e=>{
 const file=e.target.files[0];e.target.value=''
 if(!file||restoring||editing)return
 if((items.length||base)&&!confirm(tr('Open this project and replace the current layout? Save any changes first.')))return
 projectBusy(true)
 projectMessage('Opening…')
 try{
  await readProject(file)
  zoom=1;dx=dy=0;$('cal').checked=false
  if(!selected?.label)$('words').value=''
  for(const id of ['result','errors','importStatus','note'])showMessage($(id),'')
  draw()
  const expired=[...undoStack.splice(0),...redoStack.splice(0),lastLayout].filter(Boolean)
  lastLayout=state();releaseUnused(expired)
  projectMessage('Project opened. Check printer and paper before printing.')
 }catch{projectMessage('Could not open this project. Check the file and version.')}
 finally{projectBusy(false)}
}

q.onchange=()=>configurePrinter()
historyButtons()
update(true)
new ResizeObserver(draw).observe(desk)
new ResizeObserver(([entry])=>{
 document.documentElement.style.setProperty('--bar-height',entry.target.offsetHeight+'px')
}).observe($('projectBar'))
async function api(path,body){
 let r=await fetch(path,{method:'POST',headers:{'X-Studio':'TOKEN_HERE'},body})
 if(!r.ok)throw Error(await r.text())
 return r.json()
}

let prefs={papers:[],profiles:[],defaultName:''}
const control=document.createElement('section')
control.innerHTML=`<h2>Printer &amp; paper</h2><select aria-label="Default profiles" id="profiles"></select>
<details id="edit"><summary>Manage printers &amp; defaults</summary>
<label>Installed printer</label><div id="device"></div>
<div class="row"><button id="addPrinter">Add printer…</button><button id="rescan">Refresh</button></div>
<small>Add a device in system settings, then refresh. PDF works without a printer.</small>
<label>Profile name<input id="profileName" maxlength="60" placeholder="e.g. Home · book covers"></label>
<button id="saveDefault">Save current setup as default</button>
<small>Includes printer, paper, guides and available settings. Reuse a name to update it.</small>
<button id="forget">Remove selected profile</button></details>
<small id="feedback" role="status"></small>`
document.querySelector('aside').prepend(control)
$('device').append(q)
m.parentNode.insertAdjacentHTML('afterend','<details><summary>My paper sizes</summary><label>Paper name<input id="paperName" maxlength="60" placeholder="e.g. Cream offcut"></label><button id="savePaper">Save dimensions &amp; margin</button><button id="deletePaper">Remove selected preset</button></details>')
const profiles=$('profiles'),feedback=$('feedback'),stock=['MediaType','ColorModel','cupsPrintQuality']
function message(t){showMessage(feedback,t)}
function snapshot(){return {width:W,height:H,margin:num(m,3),guides:guideInsets()}}
function applySize(p){
 pw.value=p.width;ph.value=p.height;m.value=p.margin??3;setGuides(p.guides);override.checked=false
 paper.value=Math.min(p.width,p.height)+','+Math.max(p.width,p.height)
 if(paper.selectedIndex<0)paper.value=''
 update(true,true)
}
function menus(){
 profiles.replaceChildren(new Option(tr('Current setup'),''))
 prefs.profiles.forEach((p,i)=>profiles.add(new Option((p.name===prefs.defaultName?'★ ':'')+p.name,String(i))))
 profiles.value=String(prefs.profiles.findIndex(p=>p.name===prefs.defaultName))
 if(profiles.selectedIndex<0)profiles.selectedIndex=0
 paper.querySelectorAll('[data-saved]').forEach(o=>o.remove())
 prefs.papers.forEach((p,i)=>{let o=new Option(p.name+' · '+p.width+' × '+p.height,'saved'+i);o.dataset.saved=i;o.hidden=o.disabled=!!capability()?.fixedMedia;paper.add(o,paper.length-1)})
}
const basePaper=paper.onchange
paper.onchange=()=>{
 let p=prefs.papers[paper.selectedOptions[0]?.dataset.saved]
 if(!p)return basePaper()
 let v=paper.value;applySize(p);paper.value=v;$('paperName').value=p.name
}
async function save(msg){
 try{await api('/save',JSON.stringify(prefs));menus();message(msg)}
 catch(e){message('Could not save. '+e.message)}
}
function upsert(list,p){
 if(!p.name){message('Enter a name first.');return false}
 let i=list.findIndex(v=>v.name===p.name)
 if(i<0)list.push(p);else if(confirm(tr('Update '+p.name+'?')))list[i]=p;else return false
 return true
}
$('savePaper').onclick=async()=>{
 let p={...snapshot(),name:$('paperName').value.trim()}
 if(upsert(prefs.papers,p)){await save('Paper saved.');paper.value='saved'+prefs.papers.indexOf(p)}
}
$('deletePaper').onclick=()=>{
 let i=paper.selectedOptions[0]?.dataset.saved
 if(i===undefined)return message('Select a saved paper first.')
 if(confirm(tr('Remove '+prefs.papers[i].name+'?'))){prefs.papers.splice(i,1);paper.value='';save('Paper removed. Profiles keep their dimensions.')}
}
$('saveDefault').onclick=()=>{
 if(capability()?.fixedMedia&&!currentMedia())return message('Choose supported paper for direct printing.')
 let p={...snapshot(),name:$('profileName').value.trim(),printer:q.value,schemaVersion:2,media:media(),options:optionValues()}
 if(upsert(prefs.profiles,p)){prefs.defaultName=p.name;save('Default saved · '+p.name)}
}
$('forget').onclick=()=>{
 let p=prefs.profiles[profiles.value]
 if(p&&confirm(tr('Remove '+p.name+'?'))){prefs.profiles.splice(+profiles.value,1);if(p.name===prefs.defaultName)prefs.defaultName='';save('Profile removed.')}
}
profiles.onchange=()=>{
 let p=prefs.profiles[profiles.value];if(!p)return
 $('profileName').value=p.name
 q.value=Object.hasOwn(printers,p.printer)?p.printer:''
 applySize(p)
 configurePrinter(p.options,p.media)
 message(p.printer&&!q.value?'Printer unavailable. Refresh or select another.':(p.printer||'PDF')+' · '+W+' × '+H+' mm')
}
$('addPrinter').onclick=()=>api('/manage').catch(e=>message(e.message))
async function scanDevices(initial=false){
 let prev=q.value,options=optionValues(),native=media()
 q.replaceChildren(new Option(tr('PDF / system dialog'),''))
 try{
 printers=await api('/queues')
 for(let name of Object.keys(printers))q.add(new Option(name,name))
 if(Object.hasOwn(printers,prev))q.value=prev
 else if(!prev&&q.length>1)q.selectedIndex=1
 message((q.length-1)+' printer(s) found.')
 }catch(e){printers={};message(e.message)}
 const cap=capability()
 const initialPaper=cap?.media.find(v=>v.id===cap.default)
 const useDefault=initial&&cap?.fixedMedia&&initialPaper&&!prefs.defaultName&&!items.length&&!base&&W===215.9&&H===279.4
 configurePrinter(q.value===prev?options:{},useDefault?initialPaper.id:q.value===prev?native:null)
 if(useDefault){
  paper.value=initialPaper.width+','+initialPaper.height
  paper.onchange()
  $('borderless').checked=initialPaper.borderless
  refresh()
 }
}
$('rescan').onclick=()=>scanDevices()
async function initialize(){
 let saved=await api('/prefs')
 if(saved.profiles)prefs=saved
 for(let p of prefs.profiles)if(Array.isArray(p.options)){
  p.options=Object.fromEntries(stock.map((key,i)=>[key,p.options[i]]))
  p.schemaVersion=2
 }
 switchLanguage(saved.language)
 $('language').disabled=false
 $('language').onchange=async()=>{
  switchLanguage($('language').value)
  configurePrinter(optionValues(),media())
  draw()
  prefs.language=locale
  try{await api('/save',JSON.stringify(prefs))}catch(e){message('Could not save. '+e.message)}
 }
 menus()
 await scanDevices(true)
 if(prefs.defaultName)profiles.onchange()
}

setInterval(()=>api('/alive').catch(()=>message('Connection lost. Reopen Journal Studio.')),20000)
const tpl=document.createElement('section')
tpl.innerHTML=`<h2>Template</h2><input type=file id=sourcePDF hidden accept="application/pdf"><button id=importPDF>＋ Open PDF as background</button><select hidden id=pageChoice aria-label="Template page"></select><button hidden id=clearPDF>Remove background</button><small id=notice role=status></small>`
paper.closest('section').before(tpl)
const canvas=document.createElement('canvas')
canvas.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none'
sheet.prepend(canvas)
const note=$('notice'),choice=$('pageChoice')
$('importPDF').onclick=()=>$('sourcePDF').click()
function lockPaper(v){for(let el of [pw,ph,paper,profiles])el.disabled=v}
async function loadTemplate(bytes,name){
 const lib=await import('/assets/pdf.min.mjs')
 lib.GlobalWorkerOptions.workerSrc='/assets/pdf.worker.min.mjs'
 const job=lib.getDocument({data:bytes.slice(),isEvalSupported:false,cMapUrl:location.origin+'/assets/cmaps/',cMapPacked:true,standardFontDataUrl:location.origin+'/assets/standard_fonts/'})
 job.onPassword=()=>job.destroy()
 const next=await job.promise
 next.baseBytes=bytes;next.label=name
 return next
}
async function previewPage(pdf,n){
 const page=await pdf.getPage(n),view=page.getViewport({scale:1})
 let width=view.width*25.4/72,height=view.height*25.4/72
 if(Math.min(width,height)<1||Math.max(width,height)>2000)throw Error('Unsupported page size')
 const vp=page.getViewport({scale:Math.min(4,4600/Math.max(view.width,view.height))})
 const c=document.createElement('canvas');c.width=Math.ceil(vp.width);c.height=Math.ceil(vp.height)
 await page.render({canvasContext:c.getContext('2d'),viewport:vp}).promise
 const known=stockSize(width,height,.35)
 if(known)[width,height]=width>height?[known[1],known[0]]:[known[0],known[1]]
 const snap=v=>Math.abs(v-Math.round(v*10)/10)<.025?Math.round(v*10)/10:round(v)
 return {pdf,n,c,width:snap(width),height:snap(height)}
}
function installPage(preview){
 const previous=doc
 doc=preview?.pdf||null
 base=doc?{n:preview.n,bytes:doc.baseBytes}:null
 lockPaper(!!doc)
 choice.hidden=!doc||doc.numPages===1
 $('clearPDF').hidden=!doc
 if(previous!==doc){
  choice.replaceChildren()
  if(doc)for(let i=1;i<=doc.numPages;i++)choice.add(new Option(tr('Page '+i+' of '+doc.numPages),i))
 }
 if(doc){
  const {c,n}=preview
  choice.value=String(n)
  canvas.width=c.width;canvas.height=c.height;canvas.getContext('2d').drawImage(c,0,0)
 }else canvas.width=1
 showMessage(note,doc?doc.label+' · Only the selected page prints. Keep overlays when switching pages.':'')
}
async function showPage(n,file=null){
 if(restoring||editing)return
 beginEdit()
 let next=doc
 try{
  showMessage(note,'Opening…')
  if(file)next=await loadTemplate(new Uint8Array(await file.arrayBuffer()),file.name)
  const preview=await previewPage(next,n)
  installPage(preview)
  zoom=1;dx=dy=0
  pw.value=preview.width;ph.value=preview.height
  paper.value=Math.min(+pw.value,+ph.value)+','+Math.max(+pw.value,+ph.value)
  if(paper.selectedIndex<0)paper.value=''
  update(true)
 }catch(e){
  if(next&&next!==doc)next.destroy()
  if(base)choice.value=String(base.n)
  showMessage(note,'Use an unlocked PDF. '+e.message)
 }finally{finishEdit()}
}
$('sourcePDF').onchange=e=>{
 const f=e.target.files[0];e.target.value=''
 if(f)showPage(1,f)
}
choice.onchange=()=>showPage(+choice.value)
$('clearPDF').onclick=()=>{installPage(null);select(selected)}
async function restoreLayout(s){
 const changed=s.pdf!==doc||s.page!==base?.n
 const preview=changed&&s.pdf?await previewPage(s.pdf,s.page):null
 if(preview&&(s.width!==preview.width||s.height!==preview.height))throw Error('Page mismatch')
 if(changed)installPage(preview)
 drag=null
 for(const i of items)i.img.remove()
 items=s.pictures.map(i=>({...i}))
 for(const i of items){attachPicture(i);sheet.append(i.img)}
 W=s.width;H=s.height
 pw.value=W;ph.value=H
 setGuides(s.guides);override.checked=s.edge
 paper.value=Math.min(W,H)+','+Math.max(W,H)
 if(paper.selectedIndex<0)paper.value=''
 select(items[s.focus]||items.at(-1)||null)
}
$('pickHint').insertAdjacentHTML('afterend',`<details id=textPanel><summary>＋ Add or edit text</summary><textarea id=words rows=3 placeholder="Book title, author, notes…" style="width:100%;padding:8px;font:inherit"></textarea><div class=row><label>Size · pt<input id=points type=number value=12 min=4 max=144></label><label>Ink<input id=ink style="height:39px" type=color value="#303632"></label></div><select id=font aria-label="Typeface"><option value="serif">Serif</option><option value="sans-serif">Sans serif</option><option value="monospace">Monospace</option></select><input hidden multiple type=file id=fontFile accept=".ttf,.otf,.woff,.woff2"><button id=loadFace>＋ Import fonts</button><small id=faceMsg>Uses local fonts with fallback. Imported fonts last for this session.</small><button id=addText>Add text</button><button id=editText>Update selected text</button><small>Use line breaks for multiple lines. Drag to position.</small></details>`)
const faceMenu=$('font')
for(let [label,value] of [
 ['宋体 · Noto Serif SC','"Noto Serif CJK SC","Songti SC",SimSun,serif'],
 ['黑体 · Noto Sans SC','"Noto Sans CJK SC","Microsoft YaHei",sans-serif'],
 ['楷体 · Kai','KaiTi,"Kaiti SC","AR PL UKai CN","Noto Serif CJK SC",serif'],
 ['仿宋 · FangSong','FangSong,"STFangsong","Noto Serif CJK SC",serif'],
 ['Book · Georgia','Georgia,"Liberation Serif",serif'],
 ['Classic · Times','"Times New Roman","Liberation Serif",serif'],
 ['Humanist · Trebuchet','"Trebuchet MS","DejaVu Sans",sans-serif'],
 ['Clean · Arial','Arial,"Liberation Sans",sans-serif'],
 ['Typewriter · Courier','"Courier New","Liberation Mono",monospace'],
 ['Handwriting','"Segoe Print","Comic Sans MS",cursive']])faceMenu.add(new Option(label,value))
function previewFont(){$('words').style.fontFamily=faceMenu.value}
faceMenu.onchange=previewFont
$('loadFace').onclick=()=>$('fontFile').click()
$('fontFile').onchange=async e=>{
 for(let f of e.target.files){
 try{
 let family='UserFace'+faceMenu.length
 let face=await new FontFace(family,await f.arrayBuffer()).load()
 document.fonts.add(face)
 faceMenu.add(new Option(f.name,family))
 faceMenu.value=family;previewFont()
 showMessage($('faceMsg'),'Loaded for this session · '+f.name)
 }catch(err){showMessage($('faceMsg'),'Cannot load '+f.name+'. Try TTF, OTF, WOFF or WOFF2.')}
 }
 e.target.value=''
}
function editor(i){
 if(!i?.label)return
 for(let key of ['words','font','ink','points'])$(key).value=i.label[key]
 previewFont()
 if(!faceMenu.value)showMessage($('faceMsg'),'Choose a font to edit this saved text.')
}
async function writeText(edit){
 beginEdit()
 try{await applyText(edit)}finally{finishEdit()}
}
async function applyText(edit){
 let old=edit?selected:null
 if(edit&&!old?.label)return alert(tr('Select a text box first.'))
 let words=$('words').value.trim(),points=clamp(+$('points').value,4,144),font=$('font').value,ink=$('ink').value
 if(!words)return
 if(!font)return showMessage($('faceMsg'),'Choose a font to edit this saved text.')
 let lines=words.split('\n'),c=document.createElement('canvas'),ctx=c.getContext('2d')
 let px=points*6
 ctx.font=px+'px '+font
 let width=Math.ceil(Math.max(...lines.map(l=>ctx.measureText(l).width))+px*.4),height=Math.ceil(lines.length*px*1.4)
 let scale=Math.min(1,8000/Math.max(width,height),Math.sqrt(16000000/(width*height)))
 c.width=Math.ceil(width*scale);c.height=Math.ceil(height*scale)
 ctx.scale(scale,scale);ctx.font=px+'px '+font;ctx.fillStyle=ink
 lines.forEach((l,n)=>ctx.fillText(l,.2*px,(n*1.4+1.06)*px))
 let f=new File([await new Promise(ok=>c.toBlob(ok))],words.slice(0,32),{type:'image/png'})
 f.label={words,points,font,ink};f.mm=width*25.4/432
 add([f]);await chain
 if(old&&selected?.label===f.label){
 let i=selected;i.x=old.x;i.y=old.y;i.turn=old.turn
 if(i.turn%2){[i.a,i.b]=[i.b,i.a];i.r=1/i.r}
 old.img.remove();items.splice(items.indexOf(old),1);select(i)
 }
}
$('addText').onclick=()=>writeText(false);$('editText').onclick=()=>writeText(true)
async function composite(){
 const {PDFDocument,degrees}=PDFLib
 const out=await PDFDocument.create()
 let page,angle=0,ox=0,oy=0,unit=72/25.4
 if(base){
 let src=await PDFDocument.load(base.bytes)
 ;[page]=await out.copyPages(src,[base.n-1]);out.addPage(page)
 angle=(page.getRotation().angle%360+360)%360
 let box=page.getCropBox()
 ox=box.x+([90,180].includes(angle)?box.width:0);oy=box.y+([180,270].includes(angle)?box.height:0)
 unit=(angle%180?box.height:box.width)/W
 }else page=out.addPage([W*unit,H*unit])
 let rad=angle*Math.PI/180
 for(const item of items.slice()){
 let {img,a,b,x,y,turn}=item
 const box=frameBox(item)
 const position=(u,v)=>({x:ox+(u*Math.cos(rad)-v*Math.sin(rad))*unit,y:oy+(u*Math.sin(rad)+v*Math.cos(rad))*unit})
 for(const [inset,gray] of box.rings){
  const g=gray/255
  page.drawRectangle({...position(x+inset,y+inset),width:(box.a-2*inset)*unit,height:(box.b-2*inset)*unit,rotate:degrees(angle),color:PDFLib.rgb(g,g,g)})
 }
 x+=box.left;y+=box.bottom
 let data=await (await fetch(img.src)).blob()
 let bitmap
 if(data.type==='image/png')bitmap=await out.embedPng(await data.arrayBuffer())
 else{
 let c=document.createElement('canvas');c.width=img.naturalWidth;c.height=img.naturalHeight;c.getContext('2d').drawImage(img,0,0)
 bitmap=await out.embedPng(await (await new Promise(ok=>c.toBlob(ok))).arrayBuffer())
 }
 let u=(x+([2,3].includes(turn)?a:0))*unit,v=(y+([1,2].includes(turn)?b:0))*unit
 page.drawImage(bitmap,{x:ox+u*Math.cos(rad)-v*Math.sin(rad),y:oy+u*Math.sin(rad)+v*Math.cos(rad),width:(turn%2?b:a)*unit,height:(turn%2?a:b)*unit,rotate:degrees(angle-turn*90)})
 }
 return new Blob([await out.save()],{type:'application/pdf'})
}

function layout(){return $('cal').checked?[]:items.slice()}
async function pdf(){
 if(!$("cal").checked&&(base||layout().some(i=>i.label||frameBox(i).rings.length)))return composite()
 const items=layout()

 let pt=n=>(n*72/25.4).toFixed(6)
 let ops=items.map(({a,b,x,y,turn},n)=>{
 const matrix=[[a,0,0,b,x,y],[0,-b,a,0,x,y+b],[-a,0,0,-b,x+a,y+b],[0,b,-a,0,x+a,y]][turn]
 return 'q '+matrix.map(pt).join(' ')+' cm /Pic'+n+' Do Q'
 }).join('\n')
 if(!items.length){
 ops='0 G 0.6 w '+[3,8].map(d=>[d,d,W-2*d,H-2*d].map(pt).join(' ')+' re S').join(' ')
 let u=W/2,v=H/2-25
 ops+=' '+pt(u)+' '+pt(v)+' m '+pt(u)+' '+pt(v+50)+' l S'
 for(let j=0;j<=50;j+=10)ops+=' '+pt(u-2)+' '+pt(v+j)+' m '+pt(u+2)+' '+pt(v+j)+' l S'
 }
 let refs=items.map((_,n)=>'/Pic'+n+' '+(4+n)+' 0 R').join(' ')
 let chunks=['%PDF-1.4\n'],offsets=[],len=()=>chunks.reduce((a,b)=>a+b.length,0)
 function obj(...parts){offsets.push(len());chunks.push(offsets.length+' 0 obj\n',...parts,'\nendobj\n')}
 obj('<< /Type /Catalog /Pages 2 0 R /ViewerPreferences << /PrintScaling /None >> >>')
 obj('<< /Type /Pages /Kids [3 0 R] /Count 1 >>')
 obj('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 '+pt(W)+' '+pt(H)+'] /Resources << /XObject << '+refs+' >> >> /Contents '+(4+items.length)+' 0 R >>')
 for(let {img:photo} of items){
 let c=document.createElement('canvas'),ctx=c.getContext('2d')
 c.width=photo.naturalWidth;c.height=photo.naturalHeight
 ctx.fillStyle='white';ctx.fillRect(0,0,c.width,c.height);ctx.drawImage(photo,0,0)
 let raw=ctx.getImageData(0,0,c.width,c.height).data
 let rgb=new Uint8Array(c.width*c.height*3)
 for(let i=0,j=0;i<raw.length;i+=4){rgb[j++]=raw[i];rgb[j++]=raw[i+1];rgb[j++]=raw[i+2]}
 let bytes=new Uint8Array(await new Response(new Blob([rgb]).stream().pipeThrough(new CompressionStream('deflate'))).arrayBuffer())
 obj('<< /Type /XObject /Subtype /Image /Width '+c.width+' /Height '+c.height+' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode /Length '+bytes.length+' >>\nstream\n',bytes,'\nendstream')
}
 obj('<< /Length '+ops.length+' >>\nstream\n'+ops+'\nendstream')
 let start=len()
 chunks.push('xref\n0 '+(offsets.length+1)+'\n0000000000 65535 f \n',...offsets.map(n=>String(n).padStart(10,'0')+' 00000 n \n'),'trailer\n<< /Root 1 0 R /Size '+(offsets.length+1)+' >>\nstartxref\n'+start+'\n%%EOF\n')
 return new Blob(chunks,{type:'application/pdf'})
}
$('pdf').onclick=async()=>{try{let a=document.createElement('a');a.href=URL.createObjectURL(await pdf());a.download='Journal-'+W+'x'+H+'mm.pdf';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)}catch{showMessage(result,'Image conversion failed. Try browser print.')}}
async function printPDF(){
 let blob=await pdf()
 if(W<=H)return blob
 const {PDFDocument,degrees}=PDFLib
 let original=await PDFDocument.load(await blob.arrayBuffer()),p=original.getPage(0)
 let box=p.getCropBox(),angle=(p.getRotation().angle+90)%360
 let out=await PDFDocument.create(),page=out.addPage([H*72/25.4,W*72/25.4])
 let layer=await out.embedPage(p,{left:box.x,bottom:box.y,right:box.x+box.width,top:box.y+box.height})
 let {width,height}=page.getSize()
 page.drawPage(layer,{rotate:degrees(-angle),x:[180,270].includes(angle)?width:0,y:[90,180].includes(angle)?height:0,width:angle%180?height:width,height:angle%180?width:height})
 return new Blob([await out.save()],{type:'application/pdf'})
}
send.onclick=async()=>{
 if(printWarning()&&!confirm(printWarning()))return
 const label=currentMedia()?.id||tr(feed().name)
 if(!confirm(cn()?'使用“'+q.value+'”打印一份吗？\n请放入 '+label+' 纸张（'+feed().w+' × '+feed().h+' 毫米）。'+($('cal').checked?'仅打印校准页。':'共 '+items.length+' 项。'):'Print one copy on '+q.value+'?\nLoad '+label+' · '+feed().w+' × '+feed().h+' mm paper. '+($('cal').checked?'Test frames only':'Pictures on sheet: '+items.length)))return
 busy=true;refresh();showMessage(result,'Submitting…')
 try{showMessage(result,await api('/print?'+new URLSearchParams({queue:q.value,media:media(),...optionValues()}),await printPDF()))}
 catch(e){showMessage(result,e.message+' Check the queue before retrying.')}
 finally{busy=false;refresh()}
}
bindUI()
initialize().catch(e=>{$('language').disabled=false;message(e.message)}).finally(()=>{
 recording=true;recordLayout()
})
</script></html>

"""


if __name__ == '__main__':
    with http.HTTPServer(('127.0.0.1',0),App) as server:
        host='127.0.0.1:'+str(server.server_port)
        url='http://'+host
        if sys.stdout: print(url,flush=True)
        launch(url)
        server.timeout=3
        while time.monotonic()-last<300:
            server.handle_request()
