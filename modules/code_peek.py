"""
code_peek.py : ปุ่ม </> "เบื้องหลังโค้ด" (ใช้ตอนพรีเซนต์ เวลาอาจารย์ถามว่าส่วนนี้เขียนโค้ดยังไง)

- กดปุ่ม </> มุมขวาบน -> มีช่องโค้ดเปิดขึ้นทางขวา
- เลื่อนเมาส์ไปชี้ส่วนไหนของหน้า -> ช่องขวาแสดงโค้ด Python และ SQL ของส่วนนั้น (ส่วนที่ชี้มีกรอบประให้เห็น)
- ส่วนของหน้าที่มีโค้ด = element ที่มี data-code="คีย์" (HTML) หรือ class "code-k-คีย์" (widget)
- โค้ดทั้งหมดดึงจากไฟล์จริงตอนเปิดแอป (inspect.getsource + ไฟล์ .sql) จึงตรงกับที่รันอยู่เสมอ
- ทำงานฝั่งเบราว์เซอร์ทั้งหมด ไม่เรียก Python ระหว่างชี้ จึงไม่หน่วง
"""
import html
import inspect
import os
import re

_KW = ("SELECT|FROM|WHERE|JOIN|LEFT JOIN|GROUP BY|ORDER BY|HAVING|INSERT INTO|UPDATE|DELETE FROM|CREATE TABLE|"
       "VALUES|SET|CASE|WHEN|THEN|ELSE|END|AS|ON|AND|OR|NOT|NULL|IN|IS|LIMIT|OFFSET|WITH|UNION ALL|DISTINCT|"
       "PRIMARY KEY|FOREIGN KEY|REFERENCES|SUM|COUNT|AVG|MIN|MAX|COALESCE|ROUND")
_KW_RE = re.compile(r"\b(" + _KW + r")\b")


def _e(x):
    return html.escape("" if x is None else str(x))


def _sql_html(text):
    """SQL -> HTML ที่คำสั่งหลักเป็นตัวหนา · บรรทัดคอมเมนต์ (--) เป็นสีจาง"""
    out = []
    for line in str(text).splitlines():
        i = line.find("--")
        code, com = (line[:i], line[i:]) if i >= 0 else (line, "")
        code = _KW_RE.sub(r'<b class="kw">\1</b>', _e(code))
        out.append(code + (f'<i class="cm">{_e(com)}</i>' if com else ""))
    return "\n".join(out)


def _py_html(text):
    out = []
    for line in str(text).splitlines():
        s = line.lstrip()
        if s.startswith("#"):
            out.append(f'<i class="cm">{_e(line)}</i>')
        else:
            out.append(re.sub(r"\b(def|return|for|in|if|elif|else|try|except|with|import|from|not|and|or|lambda)\b",
                              r'<b class="kw">\1</b>', _e(line)))
    return "\n".join(out)


def _src(obj):
    try:
        lines, start = inspect.getsourcelines(obj)
        path = os.path.relpath(inspect.getsourcefile(obj), os.getcwd()).replace("\\", "/")
        return f"{path} · บรรทัด {start}", "".join(lines)
    except (OSError, TypeError):
        return getattr(obj, "__name__", "?"), "# อ่านโค้ดไม่ได้"


def part_html(key, label, objs=(), sqls=(), root="."):
    """1 ส่วนของหน้า = SQL ก่อน (ที่มาของตัวเลข) แล้วตามด้วย Python (ดึงมาแสดง/บันทึก)"""
    blocks = []
    for f in sqls:
        try:
            text = open(os.path.join(root, f), encoding="utf-8").read()
        except OSError:
            continue
        blocks.append(f'<section class="cp-sec"><h5><span class="cp-lang sql">SQL</span>{_e(f)}</h5>'
                      f'<pre>{_sql_html(text)}</pre></section>')
    for o in objs:
        where, text = _src(o)
        name = getattr(o, "__qualname__", getattr(o, "__name__", "?"))
        blocks.append(f'<section class="cp-sec"><h5><span class="cp-lang py">Python</span>{_e(name)}()'
                      f'<small>{_e(where)}</small></h5><pre>{_py_html(text)}</pre></section>')
    return f'<div data-part="{_e(key)}" data-label="{_e(label)}">{"".join(blocks)}</div>'


# ---- ฝั่งเบราว์เซอร์ ----
TOGGLE_JS = (
    "var s=this.closest('.ppm-shell');if(!s)return;var on=!s.classList.contains('code-on');"
    "if(window.BlingCode)window.BlingCode.toggle(s,on);else s.classList.toggle('code-on',on);"
)

INSTALL_JS = r"""
if(!window.BlingCode||window.BlingCode.v!==2){window.BlingCode=(function(){
  function keyOf(el){for(var e=el;e&&e.nodeType===1;e=e.parentElement){
    if(e.classList&&e.classList.contains('ppm-codepane'))return null;
    if(e.dataset&&e.dataset.code)return [e,e.dataset.code];
    if(e.classList)for(var i=0;i<e.classList.length;i++){var c=e.classList[i];if(c.indexOf('code-k-')===0)return [e,c.slice(7)];}
    if(e.classList&&e.classList.contains('ppm-shell'))return null;}return null;}
  function vis(e){return !!(e.offsetWidth||e.offsetHeight||e.getClientRects().length);}
  function pane(s){var p=s.__pane;return p&&p.isConnected?p:null;}
  function host(s){return document.fullscreenElement===s?s:document.body;}
  function parts(s){var seen={},out=[];
    s.querySelectorAll('[data-code],[class*="code-k-"]').forEach(function(e){var k=keyOf(e);
      if(!k||k[0]!==e||seen[k[1]]||!vis(e))return;var src=s.querySelector('.ppm-code-store [data-part="'+k[1]+'"]');
      if(!src)return;seen[k[1]]=1;out.push([k[1],src.dataset.label,e]);});return out;}
  function chips(s){var p=pane(s);if(!p)return;var box=p.querySelector('.cp-chips');box.innerHTML='';
    parts(s).forEach(function(x){var b=document.createElement('button');b.type='button';b.className='cp-chip'+(s.__ck===x[0]?' on':'');
      b.textContent=x[1];b.onclick=function(){x[2].scrollIntoView({block:'center',behavior:'smooth'});show(s,x[0],x[2]);};box.appendChild(b);});
    if(!box.children.length)box.innerHTML='<span class="cp-empty">หน้านี้ยังไม่มีส่วนที่ผูกโค้ดไว้</span>';}
  function show(s,key,el){var p=pane(s);if(!p)return;var src=s.querySelector('.ppm-code-store [data-part="'+key+'"]');if(!src)return;
    if(s.__cel)s.__cel.classList.remove('code-hl');if(el){el.classList.add('code-hl');s.__cel=el;}
    s.__ck=key;p.querySelector('.cp-title').textContent=src.dataset.label;
    var body=p.querySelector('.cp-body');body.innerHTML=src.innerHTML;
    var live=s.querySelectorAll('details[data-live="'+key+'"]');
    live.forEach(function(d){var pre=d.querySelector('pre');if(!pre)return;var sec=document.createElement('section');sec.className='cp-sec';
      sec.innerHTML='<h5><span class="cp-lang sql">SQL</span>คำสั่งที่รันจริงตอนนี้ (ตามตัวกรอง)</h5>';
      var pr=document.createElement('pre');pr.textContent=pre.textContent;sec.appendChild(pr);body.insertBefore(sec,body.firstChild);});
    body.scrollTop=0;p.querySelectorAll('.cp-chip').forEach(function(c){c.classList.toggle('on',c.textContent===src.dataset.label);});}
  function build(s){var p=document.createElement('aside');p.className='ppm-codepane';p.setAttribute('aria-label','เบื้องหลังโค้ด');
    p.innerHTML='<div class="cp-head"><b>&lt;/&gt; เบื้องหลังโค้ด</b><button type="button" class="cp-x" title="ปิด">ปิด</button></div>'
      +'<div class="cp-hint">เลื่อนเมาส์ไปชี้ส่วนไหนของหน้า จะเห็นโค้ด SQL และ Python ของส่วนนั้นที่นี่ · หรือกดชื่อส่วนด้านล่าง</div>'
      +'<div class="cp-chips"></div><div class="cp-title">ยังไม่ได้เลือกส่วน</div>'
      +'<div class="cp-body"><div class="cp-empty">ชี้ที่การ์ด กราฟ หรือตารางบนหน้าจอ</div></div>';
    p.querySelector('.cp-x').onclick=function(){toggle(s,false);};
    host(s).appendChild(p);s.__pane=p;return p;}
  function toggle(s,on){var p=pane(s);s.classList.toggle('code-on',on);
    if(!on){if(p)p.remove();if(s.__cel)s.__cel.classList.remove('code-hl');s.__ck=null;clearInterval(s.__ct);return;}
    if(!p)build(s);chips(s);clearInterval(s.__ct);s.__ct=setInterval(function(){var p=pane(s);if(!p){clearInterval(s.__ct);return;}
      if(!s.isConnected){p.remove();clearInterval(s.__ct);return;}if(p.parentNode!==host(s))host(s).appendChild(p);chips(s);},1500);}
  document.addEventListener('fullscreenchange',function(){document.querySelectorAll('.ppm-shell.code-on').forEach(function(s){var p=pane(s);if(p&&p.parentNode!==host(s))host(s).appendChild(p);});});
  document.addEventListener('mouseover',function(ev){var t=ev.target;if(!t||!t.closest)return;var s=t.closest('.ppm-shell.code-on');
    if(!s)return;var k=keyOf(t);if(!k||(s.__ck===k[1]&&s.__cel===k[0]))return;show(s,k[1],k[0]);},true);
  return {v:2,toggle:toggle,show:show};})();}
var s=this.closest('.ppm-shell');if(s&&s.classList.contains('code-on')&&!(s.__pane&&s.__pane.isConnected))window.BlingCode.toggle(s,true);
"""

CSS = """
.ppm-shell.code-on{padding-right:min(500px,40vw) !important;box-sizing:border-box}
.ppm-codepane{position:fixed;top:0;right:0;bottom:0;width:min(500px,40vw);z-index:10050;display:flex;flex-direction:column;
  background:#1E1B18;color:#EDE6DD;box-shadow:-12px 0 32px rgba(0,0,0,.25);font-family:'Sukhumvit Set',Anuphan,Tahoma,sans-serif}
.ppm-codepane .cp-head{display:flex;align-items:center;justify-content:space-between;padding:14px 16px 6px;font-size:15px}
.ppm-codepane .cp-x{background:transparent;color:#EDE6DD;border:1px solid #5A524A;border-radius:999px;padding:4px 12px;cursor:pointer;font:inherit;font-size:12px}
.ppm-codepane .cp-hint{padding:0 16px 8px;font-size:12px;color:#B5AA9D;line-height:1.5}
.ppm-codepane .cp-chips{display:flex;flex-wrap:wrap;gap:6px;padding:0 16px 10px;border-bottom:1px solid #3A342E}
.ppm-codepane .cp-chip{background:#2C2722;color:#EDE6DD;border:1px solid #4A433C;border-radius:999px;padding:4px 10px;font:inherit;font-size:12px;cursor:pointer}
.ppm-codepane .cp-chip.on,.ppm-codepane .cp-chip:hover{background:#F2B544;color:#1E1B18;border-color:#F2B544}
.ppm-codepane .cp-title{padding:10px 16px 4px;font-size:14px;font-weight:700;color:#F2B544}
.ppm-codepane .cp-body{flex:1;overflow:auto;padding:4px 16px 24px}
.ppm-codepane .cp-empty{font-size:12px;color:#8F857A;padding:8px 0}
.ppm-codepane .cp-sec h5{margin:12px 0 6px;font-size:12.5px;font-weight:600;display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
.ppm-codepane .cp-sec h5 small{color:#8F857A;font-weight:400}
.ppm-codepane .cp-lang{font-size:10.5px;padding:1px 7px;border-radius:6px;font-weight:700}
.ppm-codepane .cp-lang.sql{background:#2F6FD8;color:#fff}.ppm-codepane .cp-lang.py{background:#3C9A5F;color:#fff}
.ppm-codepane pre{margin:0;background:#14120F;border:1px solid #332D27;border-radius:10px;padding:10px 12px;font-size:12px;line-height:1.5;
  white-space:pre;overflow:auto;max-height:none;font-family:Consolas,'SFMono-Regular',Menlo,monospace;color:#E8E1D7}
.ppm-codepane pre .kw{color:#7FB2FF;font-weight:700}.ppm-codepane pre .cm{color:#8C8274;font-style:normal}
.ppm-shell.code-on [data-code],.ppm-shell.code-on [class*="code-k-"]{outline:1px dashed rgba(242,181,68,.45);outline-offset:3px}
.ppm-shell.code-on .code-hl{outline:2px solid #F2B544 !important;outline-offset:3px;border-radius:12px}
.ppm-shell.code-on .ppm-modal{right:min(500px,40vw) !important}
.ppm-code-store{display:none !important}
.ppm-shell.code-on .ppm-code-btn{background:#1E1B18 !important;color:#F2B544 !important;border-color:#1E1B18 !important}
.ppm-code-btn .cb-t{font:700 12.5px Consolas,Menlo,monospace;letter-spacing:-.5px}
"""


def store_html(parts, root="."):
    """ที่เก็บโค้ดทุกส่วน (ซ่อน) + ตัวติดตั้ง JS ครั้งเดียว · parts = [(คีย์, ชื่อส่วน, [ฟังก์ชัน], [ไฟล์ sql])]"""
    body = "".join(part_html(k, lab, objs, sqls, root) for k, lab, objs, sqls in parts)
    return (f'<style>{CSS}</style><div class="ppm-code-store">{body}</div>'
            f'<img src="x:" alt="" style="display:none" onerror="{_e(INSTALL_JS)}">')


ICON = '<span class="cb-t">&lt;/&gt;</span>'
