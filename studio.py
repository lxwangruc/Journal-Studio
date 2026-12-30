#!/usr/bin/env python3
import http.server as http, subprocess, json, secrets, os, re, webbrowser
from urllib.parse import parse_qs,urlsplit
import sys,time,shutil
from pathlib import Path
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
    found={}
    for line in run('lpstat','-v').splitlines():
        m=re.match(r'device for ([\w.\-]+):',line)
        if not m: continue
        name=m[1]
        try: options=run('lpoptions','-p',name,'-l')
        except ValueError: options=''
        found[name]=next((s.split(':',1)[1].replace('*','').split() for s in options.splitlines() if re.match(r'PageSize[/ :]',s) and ':' in s),[])
    queues.clear()
    queues.update(found)
    return found
class App(http.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,status,data,mime='text/plain'):
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.end_headers()
        self.wfile.write(data.encode())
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
            args=parse_qs(u.query)
            name=args['queue'][0]
            media=args['media'][0]
            sizes=queues[name]
            custom=re.fullmatch(r'Custom\.([0-9.]+)x([0-9.]+)mm',media)
            epson=name=='EPSON_ET_2850_Series'
            extra=[]
            if epson:
                if custom and not (54<=float(custom[1])<=215.9 and 86<=float(custom[2])<=1200):
                    raise ValueError('Outside ET-2850 paper limits')
                for key,choices in [('cupsPrintQuality',('Normal','High')),('ColorModel',('RGB','Gray')),('MediaType',('Stationery','PhotographicGlossy','PhotographicMatte','PhotographicSemiGloss','PhotographicHighGloss'))]:
                    val=args[key][0]
                    if val not in choices: raise ValueError('Unknown setting')
                    extra.extend(['-o',key+'='+val])
            if custom and all(1<=float(n)<=2000 for n in custom.groups()) and any(s.startswith('Custom') for s in sizes): pass
            elif media not in ('A4','A5','A6','Letter','Legal') or media.lower() not in [s.lower() for s in sizes]: raise ValueError('Unsupported paper')
            n=int(self.headers.get('Content-Length','0'))
            if u.path!='/print' or not 0<n<=256000000: raise ValueError('Invalid job or larger than 256 MB')
            data=self.rfile.read(n)
            if not data.startswith(b'%PDF-') or len(data)!=n: raise ValueError('Invalid document')
            msg=run('lp','-d',name,'-t','Journal Studio','-n','1','-o','media='+media,'-o','print-scaling=none','-o','sides=one-sided',*extra,'-',data=data)
            self.reply(200,json.dumps(msg or 'Submitted to CUPS'))
        except (ValueError,OSError,KeyError,subprocess.TimeoutExpired) as e: self.reply(400,str(e))

html=r"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Journal Studio</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#273e37;font:14px system-ui;background:#fcfbf7}header,footer,.row{display:flex;align-items:center;justify-content:space-between;gap:12px}header{padding:16px 4%;border-bottom:1px solid #deded5}strong{font:26px Georgia}strong i{color:#a45536}main{display:grid;grid-template-columns:325px 1fr;min-height:calc(100vh - 78px)}aside{padding:8px 26px 24px}section{padding:18px 0;border-bottom:1px solid #deded5}h2{font:21px Georgia;margin:0 0 14px}b{font:12px monospace;color:#ab5936;margin-right:10px}select,input,button{font:inherit;color:inherit;border:1px solid #d3d8ce;background:white;border-radius:8px;padding:10px;width:100%;min-width:0}button{cursor:pointer;font-weight:500}button:hover{border-color:#648577}button:disabled{opacity:.45;cursor:default}header button{width:auto;background:#255445;color:white;padding:11px 24px}label{display:block;flex:1;min-width:0;font-size:13px;margin-top:10px}input{margin-top:5px;font-size:15px}input[type=checkbox]{width:auto;accent-color:#255445}small,footer,p{font-size:12px;line-height:1.55;color:#65746b}article{display:flex;flex-direction:column;background:#ebece5 radial-gradient(#cdd2c7 .8px,transparent 1px) 0 0/16px 16px;padding:22px;min-width:0}footer{font:12px monospace;background:#ebece5;padding:6px}#desk{display:grid;place-items:center;flex:1;position:relative;min-height:450px}#sheet{position:absolute;background:white;box-shadow:0 6px 22px #28372820;overflow:hidden}#guide{position:absolute;outline:1px dashed #c1cbbf}#guide:after{content:'';position:absolute;left:0;bottom:0;width:14px;height:14px;border:solid #bf714d;border-width:0 0 2px 2px}#empty{position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);width:85%;background:none;border:none;font:21px Georgia}#empty span{display:block;font:30px system-ui;color:#ac603f}img{position:absolute;touch-action:none;cursor:move}#note{min-height:36px;color:#914625}#pick{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;background:#edf3ec}#mode{margin-top:12px}article.over{outline:3px solid #668679;outline-offset:-5px}
@media(max-width:690px){main{display:flex;flex-direction:column-reverse}#desk{min-height:340px}header button{padding:10px}strong{font-size:22px}}
@media print{header,aside,footer,#guide,#empty{display:none!important}html,body,main,article,#desk,#sheet{display:block!important;margin:0!important;padding:0!important;background:white!important;min-height:0!important;box-shadow:none!important;outline:none!important}#sheet{position:relative;width:var(--w)!important;height:var(--h)!important}}
@media screen and (min-width:691px){article{position:sticky;top:0;height:100vh;align-self:start}} #info{overflow-wrap:anywhere}@media screen{.chosen{outline:2px solid #388770;z-index:1}.collision{outline:2px solid #cf462c}#tools[hidden]{display:none}}summary{cursor:pointer;margin:10px 0;color:#315d49}details button{margin:5px 0}#feedback{display:block;overflow-wrap:anywhere}#saveDefault{background:#285444;color:white}@media screen{#desk{overflow:hidden;touch-action:none}#zoomBar button{padding:6px 10px;width:auto}#zoomBar{gap:4px;flex-wrap:wrap}#direction{margin-top:8px}button[aria-pressed=true]{background:#285444;color:white}#sheet{user-select:none}#issue{display:block;color:#285444;padding:16px 0}}@media print{#sheet{left:0!important;top:0!important}} header{flex-wrap:wrap;gap:10px}header button,#language{width:auto;white-space:nowrap}html[lang=zh-CN] body,html[lang=zh-CN] h2,html[lang=zh-CN] footer{font-family:system-ui,"Noto Sans CJK SC","Microsoft YaHei",sans-serif}html[lang=zh-CN] small{line-height:1.65}#zoomBar button{white-space:nowrap}</style><style id=page></style>
<header><strong>Journal <i>Studio</i> <small>0.9</small></strong><div class=row><select id=language aria-label="Language" disabled><option value="en" lang="en">English</option><option value="zh-CN" lang="zh-CN">简体中文</option></select><button id=printBtn disabled>Print sheet</button></div></header>
<script src="/assets/pdf-lib.min.js"></script><main><aside>
<section><h2><b>01</b>Paper</h2>
<select id=paper aria-label="Paper size"><option value="215.9,279.4">US Letter</option><option value="210,297">A4</option><option value="148,210">A5</option><option value="110,210">A5 Slim</option><option value="70,99">Journal Mini · 70 × 99</option><option value="77,105">Half strip · 77 × 105</option><option value="77,210">Journal strip</option><option value="">Custom</option></select>
<div class=row id=direction><button id=portrait>Portrait</button><button id=landscape>Landscape</button></div><small id=feed></small><div class=row><label>Width · mm<input id=pw type=number value=215.9></label><label>Height · mm<input id=ph type=number value=279.4></label></div>
<label>Print guide · mm from each edge<input type=number id=m value=3></label>
<label><input type=checkbox id=override> Allow placement to 0 mm</label><small>Unchecked limits placement to the guide. Your printer may clip closer to the edge.</small><p><label><input type=checkbox id=cal> Test sheet only · PDF / CUPS</label></p><small id=hint>Test prints thin frames 3 and 8 mm from each edge and a 50 mm vertical line. Pictures stay in your layout.</small></section>
<section><h2><b>02</b>Picture</h2><input hidden multiple type=file accept="image/*" id=file><button id=pick>＋ Add pictures</button>
<p id=ppi></p><p id=errors></p><select id=list aria-label="Selected picture" hidden></select><div id=tools hidden><button id=rotate style="margin-top:8px">↻ Rotate 90° clockwise</button><div class=row style="margin-top:8px"><button id=arrange>Arrange all</button><button id=remove>Remove</button></div><button id=same style="margin-top:8px">Match locked size &amp; arrange</button><small>Uses selected width or height · 1 mm gap</small></div><p id=warning role=alert style="color:#a32b18"></p><select id=mode aria-label="Sizing mode"><option>Lock width · auto height</option><option>Lock height · auto width</option><option>Free dimensions</option></select>
<div class=row><label>Width · mm<input type=number id=w value=35></label><label>Height · mm<input type=number id=h value=50></label></div></section>
<section><h2><b>03</b>Placement</h2><button id=reset>↙　Align lower left</button>
<div class=row><label>From left · mm<input id=x type=number value=3></label><label>From bottom · mm<input id=y type=number value=3></label></div>
</section><p id=note role=status></p><small>Match the paper size in the print dialog. Use 100% scale, no margins and no headers or footers.</small><a id=issue href="https://github.com/lxwangruc/Journal-Studio/issues" target="_blank" rel="noopener">Report an issue on GitHub ↗</a></aside>
<article><footer><span id=size></span><span id=dimensions></span></footer><footer id=zoomBar><span>Scroll to zoom · drag paper to pan</span><div class=row><button id=minus aria-label="Zoom out">−</button><span id=level></span><button id=plus aria-label="Zoom in">+</button><button id=fitPage>Fit</button></div></footer><div id=desk><div id=sheet><div id=pattern hidden style="position:absolute;inset:0;background:white;z-index:5"></div><div id=guide></div><button id=empty><span>＋</span>Drop pictures here<br><small>or click to browse · Ctrl + V to paste</small></button><img hidden draggable=false id=photo alt="Selected picture"></div></div><footer><span>┄ Printable area estimate</span><span>Drag picture to move</span></footer></article></main>
<script>
const $=id=>document.getElementById(id),[pw,ph,m,w,h,x,y,paper,mode,override,photo,sheet,desk,file,pick,printBtn]= 'pw ph m w h x y paper mode override photo sheet desk file pick printBtn'.split(' ').map($)
let W,H,A,B,X,Y,M,R=0,scale,drag
const round=v=>+v.toFixed(3),clamp=(v,l,u)=>Math.min(u,Math.max(l,v)),num=(e,d)=>Number.isFinite(e.valueAsNumber)?e.valueAsNumber:d
let locale='en'
const zh={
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
function draw(){
scale=zoom*Math.min((desk.clientWidth-24)/W,(desk.clientHeight-28)/H)
sheet.style.width=W*scale+'px';sheet.style.height=H*scale+'px'
viewport()
sheet.style.setProperty('--w',W+'mm');sheet.style.setProperty('--h',H+'mm')
const current=feed()
$('page').textContent='@page{size:'+(current.name==='Custom'?W+'mm '+H+'mm':current.name+(W>H?' landscape':' portrait'))+';margin:0}'
$('guide').style.inset=[m.value/H*100+'%',m.value/W*100+'%'].join(' ')
render()
}
let base=null,doc=null;let items=[],selected=null,blocked=false
const overlaps=(a,b,g=0)=>a.x+a.a+g>b.x+.000001&&b.x+b.a+g>a.x+.000001&&a.y+a.b+g>b.y+.000001&&b.y+b.b+g>a.y+.000001
function place(i,others){
 let xs=[M,...others.map(j=>j.x+j.a+1)].sort((a,b)=>a-b)
 let ys=[M,...others.map(j=>j.y+j.b+1)].sort((a,b)=>a-b)
 for(let v of ys)for(let u of xs){
 if(u+i.a>W-M+.000001||v+i.b>H-M+.000001)continue
 if(!others.some(j=>overlaps({...i,x:u,y:v},j,1))){i.x=u;i.y=v;return true}
 }
 return false
}
function select(i){
 if(i?.label&&i!==selected)editor(i);selected=i;R=i?.r||0
 for(let field of [w,h,x,y])field.removeAttribute("max")
 if(i){w.value=round(i.a);h.value=round(i.b);x.value=round(i.x);y.value=round(i.y);mode.selectedIndex=i.k}
 draw();refresh()
}
function fit(i){
 let f=Math.min(1,(W-2*M)/i.a,(H-2*M)/i.b)
 i.a*=f;i.b*=f;i.x=clamp(i.x,M,W-M-i.a);i.y=clamp(i.y,M,H-M-i.b)
}
function arrange(){
 let done=[]
 for(let i of items){if(!place(i,done)){i.x=M;i.y=M}done.push(i)}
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
 blocked=bad.size>0
 for(let i of items){
 const odd=i.turn%2
 Object.assign(i.img.style,{left:(i.x+i.a/2)/W*100+'%',bottom:(i.y+i.b/2)/H*100+'%',width:(odd?i.b:i.a)/W*100+'%',height:(odd?i.a:i.b)/H*100+'%',transform:'translate(-50%,50%) rotate('+i.turn*90+'deg)'})
 i.img.className=bad.has(i)?'collision':i===selected?'chosen':''
 }
 $('list').replaceChildren(...items.map((i,n)=>new Option((bad.has(i)?'⚠ ':'')+(n+1)+' · '+i.name,n,false,i===selected)))
 $('list').hidden=!R;$('tools').hidden=!R;$('empty').hidden=!!R||!!base
 showMessage($('ppi'),selected?selected.turn*90+'° · '+selected.img.naturalWidth+' × '+selected.img.naturalHeight+' px · '+Math.round(25.4*Math.min(selected.img.naturalWidth/(selected.turn%2?selected.b:selected.a),selected.img.naturalHeight/(selected.turn%2?selected.a:selected.b)))+' ppi at print size':'')
 showMessage($('warning'),blocked?'Pictures overlap. Resize or move the marked pictures, then try Arrange all. Printing is paused.':'')
 printBtn.disabled=$('cal').checked||!R||blocked
 w.disabled=mode.selectedIndex===1;h.disabled=mode.selectedIndex===0
 showMessage($('dimensions'),items.length?items.length+' on sheet · '+round(selected.a)+' × '+round(selected.b)+' mm':'Blank sheet')
 const f=feed()
 $('portrait').disabled=$('landscape').disabled=!!base
 $('portrait').setAttribute('aria-pressed',W<=H)
 $('landscape').setAttribute('aria-pressed',W>H)
 showMessage($('feed'),(base?'PDF orientation locked · ':'')+f.name+' · feed '+f.w+' × '+f.h+' mm')
 showMessage($('size'),f.name+' · '+W+' × '+H+' mm')
}
$('list').onchange=()=>select(items[+$('list').value])
$('remove').onclick=()=>{selected.img.remove();URL.revokeObjectURL(selected.img.src);items.splice(items.indexOf(selected),1);select(items.at(-1))}
$('arrange').onclick=arrange
$('rotate').onclick=()=>{
 const i=selected
 if(!i)return
 i.turn=(i.turn+1)%4
 ;[i.a,i.b]=[i.b,i.a]
 i.r=1/i.r
 if(i.k!==2)i.k=1-i.k
 const before=i.a
 fit(i)
 let rest=items.filter(j=>j!==i)
 if(rest.some(j=>overlaps(i,j)))place(i,rest)
 select(i)
 showMessage($('note'),before>i.a+.000001?'Reduced proportionally to fit the rotated picture.':'')
}
$('same').onclick=()=>{
 for(let i of items){i.k=2===selected.k?0:selected.k
 if(i.k===0){i.a=selected.a;i.b=i.a/i.r}else{i.b=selected.b;i.a=i.b*i.r}fit(i)}
 arrange()
}
function update(anchor=false){
W=clamp(num(pw,215.9),1,2000);H=clamp(num(ph,279.4),1,2000);pw.value=W;ph.value=H
m.value=clamp(num(m,3),0,(Math.min(W,H)-.2)/2);M=override.checked?0:+m.value
let aw=W-2*M,ah=H-2*M,k=mode.selectedIndex
if(!R&&k===1)h.value=num(h,50)
A=Math.max(.01,num(w,35));B=Math.max(.01,num(h,50))
if(R&&k!==2){if(k===0)B=A/R;else A=B*R}
let f=Math.min(1,aw/A,ah/B)
if(k===2||!R){A=Math.min(aw,A);B=Math.min(ah,B)}else{A*=f;B*=f}
w.disabled=k===1;h.disabled=k===0
for(let [e,v,max] of [[w,A,aw],[h,B,ah],[x,X=anchor?M:clamp(num(x,M),M,W-M-A),W-M-A],[y,Y=anchor?M:clamp(num(y,M),M,H-M-B),H-M-B]]){e.value=round(v);e.max=round(max)}
showMessage($('note'),(f<.99999&&R?'Picture reduced to fit. ':'')+(override.checked||+m.value===0?'Your printer may clip artwork near the edges.':'Check the margin against your printer settings.'))
if(selected){
 Object.assign(selected,{a:A,b:B,x:X,y:Y,k})
 if(anchor){items.forEach(fit);arrange()}
}
draw()
}
for(let e of [pw,ph,m,w,h,x,y]){e.step='any';e.onchange=()=>{if(e===pw||e===ph)paper.value='';update([pw,ph,m].includes(e))}}
paper.onchange=()=>{if(paper.value)[pw.value,ph.value]=paper.value.split(',');else pw.focus();update(true)}
override.onchange=()=>{
 M=override.checked?0:+m.value
 items.forEach(fit);select(selected)
 showMessage($('note'),override.checked?'Edge placement enabled. Check printer limits.':'Print guide enforced.')
};$('reset').onclick=()=>{x.value=y.value=M;update()};mode.onchange=()=>update()
pick.onclick=$('empty').onclick=()=>file.click()
let chain=Promise.resolve()
function add(files){
 let batch=Array.from(files)
 if(!batch.length)return
 chain=chain.then(async()=>{
 let a=selected?.label?35:+w.value,b=+h.value,k=selected?.label?0:mode.selectedIndex,failed=[]
 for(let f of batch){
 let img=new Image();img.src=URL.createObjectURL(f);img.draggable=false
 try{await img.decode()}catch{URL.revokeObjectURL(img.src);failed.push(f.name);continue}
 let r=img.naturalWidth/img.naturalHeight
 let i={turn:0,img,r,k,name:f.name,a:k===1?b*r:a,b:k===0?a/r:b,x:M,y:M}
 if(f.label){i.label=f.label;i.a=f.mm;i.b=i.a/r;i.k=0}
 fit(i);place(i,items);items.push(i);sheet.append(img)
 img.onpointerdown=e=>{img.setPointerCapture(e.pointerId);select(i);drag=[e.clientX,e.clientY,i.x,i.y]}
 img.onpointermove=e=>{if(!drag||selected!==i)return;i.x=clamp(drag[2]+(e.clientX-drag[0])/scale,M,W-M-i.a);i.y=clamp(drag[3]-(e.clientY-drag[1])/scale,M,H-M-i.b);select(i)}
 img.onlostpointercapture=()=>drag=null
 select(i)
 }
 showMessage($('errors'),failed.length?'Could not open '+failed.join(', '):'')
 })
}
file.onchange=()=>{add(file.files);file.value=''}
document.onpaste=e=>add(e.clipboardData.files)
const area=document.querySelector('article')
document.ondragover=e=>{e.preventDefault();area.classList.add('over')}
document.ondragleave=e=>{if(!e.relatedTarget)area.classList.remove('over')}
document.ondrop=e=>{e.preventDefault();area.classList.remove('over');add(e.dataTransfer.files)}
printBtn.onclick=()=>{if(!win||!q.value||confirm(cn()?'请在打印对话框中选择“'+q.value+'”，纸张尺寸为 '+W+' × '+H+' 毫米，缩放设为 100%。':'Choose '+q.value+' in the print dialog. Use '+W+' × '+H+' mm and 100% scale.'))window.print()}
update(true);new ResizeObserver(draw).observe(desk)
</script><script>
const bar=document.createElement('section')
bar.innerHTML='<h2><b>04</b>Print at actual size</h2><button id="pdf">Save exact-size PDF</button><p></p><select id="queue" aria-label="Printer"></select><details hidden id="settings"><summary style="margin-top:14px;cursor:pointer">ET-2850 settings</summary><label>Paper stock<select id="MediaType"><option value="Stationery">Plain paper</option><option value="PhotographicGlossy">Glossy photo</option><option value="PhotographicMatte">Matte photo</option><option value="PhotographicSemiGloss">Semi-gloss photo</option><option value="PhotographicHighGloss">High gloss photo</option></select></label><label>Quality<select id="cupsPrintQuality"><option value="High">High</option><option value="Normal">Normal</option></select></label><label>Colour<select id="ColorModel"><option value="RGB">Colour</option><option value="Gray">Grayscale</option></select></label></details><p id="info"></p><button id="send" style="background:#285444;color:white">Print via CUPS</button><p id="result" role="status"></p>'
$('note').after(bar)
printBtn.textContent='Print dialog'
const q=$('queue'),send=$('send'),info=$('info'),result=$('result')
const win=WINDOWS_FLAG
let printers={},busy=false
const epson='EPSON_ET_2850_Series'
function refresh(){
 let ep=q.value===epson
 $('settings').hidden=!ep
 let f=feed(),outside=ep&&(f.w<54||f.w>215.9||f.h<86||f.h>1200)

 let p=Object.hasOwn(printers,q.value)?printers[q.value]:null,ok=p?.some(s=>s.toLowerCase()===media().toLowerCase()||(media().startsWith('Custom.')&&s.startsWith('Custom')))
 let test=$('cal').checked
 let invalid=test?(W<20||H<70):((!R&&!base)||blocked)
 $('pdf').disabled=invalid;send.disabled=invalid||busy||outside||!ok
 printBtn.disabled=test||(!R&&!base)||blocked
 showMessage($('pdf'),test?'Save test PDF':'Save exact-size PDF')
 showMessage(send,test?'Print test via CUPS':'Print via CUPS')
 $('cal').onchange=()=>{pattern();refresh()}
 send.hidden=win||!q.value
 if(win||!q.value){showMessage(info,'Confirm the printer and paper in the system dialog. Use 100% scale or save the PDF.');return}
 if(outside){showMessage(info,'ET-2850 requires width 54–215.9 mm and height 86–1200 mm. Try swapping dimensions.');return}
 if(ep&&ok){showMessage(info,(media().startsWith('Custom')?'Custom size within range. Load one sheet. Margins estimated.':'Standard size · 3 mm printable margins.')+' One-sided · actual size requested.');return}
 if(p)showMessage(info,ok?media().startsWith('Custom')?'Custom paper advertised. Check feed limits and load the exact size.':'Paper listed by queue · one copy · no scaling requested':'Size unverified. Use PDF or browser print. Listed sizes: '+p.join(', '))
}
function media(){
 const f=feed()
 if(f.name!=='Custom'&&printers[q.value]?.some(v=>v.toLowerCase()===f.name.toLowerCase()))return f.name
 return 'Custom.'+f.w+'x'+f.h+'mm'
}
const oldUpdate=update
update=(...a)=>{oldUpdate(...a);refresh()}
q.onchange=refresh
refresh()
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
<small>Includes printer, paper dimensions, margin and available Epson settings. Reuse a name to update it.</small>
<button id="forget">Remove selected profile</button></details>
<small id="feedback" role="status"></small>`
document.querySelector('aside').prepend(control)
$('device').append(q)
m.parentNode.insertAdjacentHTML('afterend','<details><summary>My paper sizes</summary><label>Paper name<input id="paperName" maxlength="60" placeholder="e.g. Cream offcut"></label><button id="savePaper">Save dimensions &amp; margin</button><button id="deletePaper">Remove selected preset</button></details>')
const profiles=$('profiles'),feedback=$('feedback'),stock=['MediaType','ColorModel','cupsPrintQuality']
function message(t){showMessage(feedback,t)}
function snapshot(){return {width:W,height:H,margin:+m.value}}
function applySize(p){
 pw.value=p.width;ph.value=p.height;m.value=p.margin;override.checked=false
 paper.value=Math.min(p.width,p.height)+','+Math.max(p.width,p.height)
 if(paper.selectedIndex<0)paper.value=''
 update(true)
}
function menus(){
 profiles.replaceChildren(new Option(tr('Current setup'),''))
 prefs.profiles.forEach((p,i)=>profiles.add(new Option((p.name===prefs.defaultName?'★ ':'')+p.name,String(i))))
 profiles.value=String(prefs.profiles.findIndex(p=>p.name===prefs.defaultName))
 if(profiles.selectedIndex<0)profiles.selectedIndex=0
 paper.querySelectorAll('[data-saved]').forEach(o=>o.remove())
 prefs.papers.forEach((p,i)=>{let o=new Option(p.name+' · '+p.width+' × '+p.height,'saved'+i);o.dataset.saved=i;paper.add(o,paper.length-1)})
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
 let p={...snapshot(),name:$('profileName').value.trim(),printer:q.value,options:stock.map(id=>$(id).value)}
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
 stock.forEach((id,n)=>$(id).value=p.options[n])
 applySize(p)
 message(p.printer&&!q.value?'Printer unavailable. Refresh or select another.':(p.printer||'PDF')+' · '+W+' × '+H+' mm')
}
$('addPrinter').onclick=()=>api('/manage').catch(e=>message(e.message))
async function scanDevices(){
 let prev=q.value
 q.replaceChildren(new Option(tr('PDF / system dialog'),''))
 try{
 printers=await api('/queues')
 for(let name of Object.keys(printers))q.add(new Option(name,name))
 if(Object.hasOwn(printers,prev))q.value=prev
 else if(!prev&&q.length>1)q.selectedIndex=1
 message((q.length-1)+' printer(s) found.')
 }catch(e){printers={};message(e.message)}
 refresh()
}
$('rescan').onclick=scanDevices
async function initialize(){
 let saved=await api('/prefs')
 if(saved.profiles)prefs=saved
 switchLanguage(saved.language)
 $('language').disabled=false
 $('language').onchange=async()=>{
  switchLanguage($('language').value)
  prefs.language=locale
  try{await api('/save',JSON.stringify(prefs))}catch(e){message('Could not save. '+e.message)}
 }
 menus()
 await scanDevices()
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
async function showPage(n){
 let page=await doc.getPage(n),view=page.getViewport({scale:1})
 let width=view.width*25.4/72,height=view.height*25.4/72
 if(Math.min(width,height)<1||Math.max(width,height)>2000)throw Error('Unsupported page size')
 let vp=page.getViewport({scale:Math.min(4,4600/Math.max(view.width,view.height))})
 let c=document.createElement('canvas');c.width=Math.ceil(vp.width);c.height=Math.ceil(vp.height)
 await page.render({canvasContext:c.getContext('2d'),viewport:vp}).promise
 canvas.width=c.width;canvas.height=c.height;canvas.getContext('2d').drawImage(c,0,0)
 base={n,bytes:doc.baseBytes}
 lockPaper(true)
 let known=stockSize(width,height,.35);if(known){[width,height]=width>height?[known[1],known[0]]:[known[0],known[1]]}
 zoom=1;dx=dy=0
 let snap=v=>Math.abs(v-Math.round(v*10)/10)<.025?Math.round(v*10)/10:round(v)
 pw.value=snap(width);ph.value=snap(height);paper.value=known?known.slice(0,2).join(','):'';if(paper.selectedIndex<0)paper.value=''
 let prev=items.map(i=>({...i}));update(true)
 items.forEach((i,j)=>{Object.assign(i,prev[j]);fit(i)});select(selected)
 $('empty').hidden=true;choice.hidden=doc.numPages===1;$('clearPDF').hidden=false
 showMessage(note,doc.label+' · Only the selected page prints. Keep overlays when switching pages.')
}
$('sourcePDF').onchange=async e=>{
 let f=e.target.files[0];e.target.value='';if(!f)return
 showMessage(note,'Opening…')
 try{
 let lib=await import('/assets/pdf.min.mjs')
 lib.GlobalWorkerOptions.workerSrc='/assets/pdf.worker.min.mjs'
 let bytes=new Uint8Array(await f.arrayBuffer())
 let job=lib.getDocument({data:bytes.slice(),isEvalSupported:false,cMapUrl:location.origin+'/assets/cmaps/',cMapPacked:true,standardFontDataUrl:location.origin+'/assets/standard_fonts/'})
 job.onPassword=()=>job.destroy()
 let next=await job.promise
 next.baseBytes=bytes;next.label=f.name
 doc=next;choice.replaceChildren()
 for(let i=1;i<=doc.numPages;i++)choice.add(new Option(tr('Page '+i+' of '+doc.numPages),i))
 await showPage(1)
 }catch(e){showMessage(note,'Use an unlocked PDF. '+e.message)}
}
choice.onchange=()=>showPage(+choice.value).catch(e=>showMessage(note,e.message))
$('clearPDF').onclick=()=>{canvas.width=1;base=null;doc=null;lockPaper(false);choice.hidden=$('clearPDF').hidden=true;showMessage(note,'');select(selected)}
pick.insertAdjacentHTML('afterend',`<details id=textPanel><summary>＋ Add or edit text</summary><textarea id=words rows=3 placeholder="Book title, author, notes…" style="width:100%;padding:8px;font:inherit"></textarea><div class=row><label>Size · pt<input id=points type=number value=12 min=4 max=144></label><label>Ink<input id=ink style="height:39px" type=color value="#303632"></label></div><select id=font aria-label="Typeface"><option value="serif">Serif</option><option value="sans-serif">Sans serif</option><option value="monospace">Monospace</option></select><input hidden multiple type=file id=fontFile accept=".ttf,.otf,.woff,.woff2"><button id=loadFace>＋ Import fonts</button><small id=faceMsg>Uses local fonts with fallback. Imported fonts last for this session.</small><button id=addText>Add text</button><button id=editText>Update selected text</button><small>Use line breaks for multiple lines. Drag to position.</small></details>`)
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
}
async function writeText(edit){
 let old=edit?selected:null
 if(edit&&!old?.label)return alert(tr('Select a text box first.'))
 let words=$('words').value.trim(),points=clamp(+$('points').value,4,144),font=$('font').value,ink=$('ink').value
 if(!words)return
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
 old.img.remove();URL.revokeObjectURL(old.img.src);items.splice(items.indexOf(old),1);fit(i);select(i)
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
 for(let {img,a,b,x,y,turn} of items.slice()){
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
 if(!$("cal").checked&&(base||layout().some(i=>i.label)))return composite()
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
 if(!confirm(cn()?'使用“'+q.value+'”打印一份吗？\n请放入 '+tr(feed().name)+' 纸张（'+feed().w+' × '+feed().h+' 毫米）。'+($('cal').checked?'仅打印校准页。':'共 '+items.length+' 项。'):'Print one copy on '+q.value+'?\nLoad '+feed().name+' · '+feed().w+' × '+feed().h+' mm paper. '+($('cal').checked?'Test frames only':'Pictures on sheet: '+items.length)))return
 busy=true;refresh();showMessage(result,'Submitting…')
 try{showMessage(result,await api('/print?'+new URLSearchParams({queue:q.value,media:media(),...Object.fromEntries(['MediaType','ColorModel','cupsPrintQuality'].map(id=>[id,$(id).value]))}),await printPDF()))}
 catch(e){showMessage(result,e.message+' Check the queue before retrying.')}
 finally{busy=false;refresh()}
}
bindUI()
initialize().catch(e=>{$('language').disabled=false;message(e.message)})
</script></html>

"""


with http.HTTPServer(('127.0.0.1',0),App) as server:
    host='127.0.0.1:'+str(server.server_port)
    url='http://'+host
    if sys.stdout: print(url,flush=True)
    launch(url)
    server.timeout=3
    while time.monotonic()-last<300:
        server.handle_request()
