"""
ih_app.py : แอป "Inventory Health · Inventory Class" (Jupyter + ipywidgets) สำหรับส่งงานและนำเสนอ DADS4002
หน้าตาตาม Design System "Inventory Health" (modules/ih_theme.css) · ธีมโทนไม้ / Liquid Glass

ปัญหา: หน้าร้านว่าของขาด คลังว่าของล้น
เมนูเรียงตามลำดับนำเสนอ: ภาพรวม → ข้อมูล & ER → คำนวณด้วย SQL → Insight → KPI → จัดการข้อมูล (CRUD) → ค้นสินค้า → อัปโหลด → เกณฑ์ → AI
ตัวเลขทุกตัวมาจาก SQL (sql/32_inv_calc.sql, sql/insights/inv_*.sql) ผ่าน modules/inv_class.py

เปิด:  from modules import ih_app; ih_app.start()
"""
import base64
import html
import json
import math
import os
import re
import time

from modules import code_peek as _CP
from modules.ih_i18n import IH_UI_JS as _IH_UI_JS
from modules.ih_motion import MOTION_CSS as _MOTION_CSS, MOTION_JS as _MOTION_JS
from modules import inv_class as IC
from modules.db import DB, split_sql, _to_sqlite
from modules.importer import no_to_ym
from modules.settings import CFG, path
from modules.textlog import log

_DB = None
# ตารางที่ใช้จริงในงานนี้ (ฐานข้อมูลที่ส่งอาจารย์มีเฉพาะชุดนี้) · ลำดับ แม่ก่อนลูก
CORE_TABLES = ["calendar", "category", "blf_class", "product", "sales_month", "stock_month", "stock_now", "repeat_order", "product_cost"]
INV_TABLES = ["inv_setting", "inv_group_rule", "inv_kpi_target", "inv_action_rule", "inv_stock_month", "inv_result", "inv_action_log"]
TABLE_TH = {
    "calendar": "ปฏิทินเดือน", "category": "หมวดสินค้า MCH / MCH1 / MCH2", "blf_class": "Class ตามชีตบริษัท (ใช้เทียบความถูกต้อง)",
    "product": "สินค้า", "sales_month": "ยอดขายรายเดือน", "stock_month": "สต็อกต้นเดือนย้อนหลัง", "stock_now": "สต็อกวันนี้ (สำรอง)",
    "product_cost": "ทุนต่อชิ้น (แปลงตัวเลขแล้ว)", "repeat_order": "ใบสั่งซื้อซ้ำ (ใช้ประมาณของกำลังมาย้อนหลัง)", "inv_setting": "เกณฑ์ + เหตุผล", "inv_group_rule": "หมวดขายเร็ว/ช้า + จุดแบ่งราคา",
    "inv_kpi_target": "KPI + เป้า + เหตุผล", "inv_action_rule": "action 16 แบบ + คนทำ + คนอนุมัติ",
    "inv_stock_month": "สต็อกสิ้นเดือน + ของกำลังมา", "inv_result": "ผลจัด 3 Step ต่อสินค้า ต่อเดือน", "inv_action_log": "บันทึกงาน action (CRUD)",
}
INV_TH = IC.INV_TH
CHIP = {"Stock Out": "stockout", "Balanced": "normal", "Over Stock": "over", "Inactive": "transit"}


# ---------------------------------------------------------------- ตัวช่วยสร้าง HTML
def e(v):
    return html.escape("" if v is None else str(v))


def n(v, d=0):
    try:
        return f"{float(v):,.{d}f}"
    except (TypeError, ValueError):
        return "-"


def mb(v, d=1):
    try:
        return f"{float(v) / 1e6:,.{d}f}"
    except (TypeError, ValueError):
        return "-"


def chip(s):
    return f'<span class="ih-chip {CHIP.get(s, "transit")}">{e(INV_TH.get(s, s))}</span>' if s else ""


def cls(c):
    return f'<span class="ih-class {str(c).lower()}">{e(c)}</span>' if c else ""


def card(title, body, drill=None, step=None, code=None, tools=""):
    """code = คีย์โค้ดเบื้องหลัง (ปุ่ม </>) · tools = ปุ่มไอคอนมุมขวาบนของการ์ด"""
    d = f'<div class="ih-drill">{e(drill)}</div>' if drill else ""
    no = f'<span class="ic-stepn">{step}</span>' if step else ""     # วงกลมดำเลขขั้นตอน 1 2 3
    dc = f' data-code="{e(code)}"' if code else ""
    tl = f'<span class="ic-ctools">{tools}</span>' if tools else ""
    return (f'<div class="ih-card"{dc}><div class="ih-card-title"><span class="ic-ctt">{no}{e(title)}</span>{tl}</div>'
            f'{d}<div class="ic-body">{body}</div></div>')


def kpi(label, value, foot_l="", foot_r="", tone=""):
    return (f'<div class="ih-card ih-kpi"><div class="ih-kpi-top"><div><div class="ih-kpi-label">{e(label)}</div>'
            f'<div class="ih-kpi-value ih-num {tone}">{e(value)}</div></div></div>'
            f'<div class="ih-kpi-foot"><div>{foot_l}</div><div>{foot_r}</div></div></div>')


def table(rows, cols, right=()):
    """cols = [(key, หัว)] หรือ [(key, หัว, fn -> html)]"""
    th = "".join(f'<th class="{"r" if c[0] in right else ""}">{e(c[1])}</th>' for c in cols)
    body = ""
    for r in rows:
        tds = ""
        for c in cols:
            v = r.get(c[0])
            v = c[2](v) if len(c) > 2 else e(v)
            tds += f'<td class="{"r" if c[0] in right else ""}">{v}</td>'
        body += f"<tr>{tds}</tr>"
    return f'<div class="ic-scroll"><table class="ih-table"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


U_SKU = '<i class="u"> SKU</i>'


def nw(v):
    return f'<span style="white-space:nowrap">{e(v)}</span>'


def wraptxt(v):
    return f'<div class="ic-why" style="color:var(--ink)">{e(v)}</div>'


def finding(txt):
    return f'<div class="ic-find">{txt}</div>'


def plan(items, head="แผนทำต่อ"):
    return f'<div class="ic-plan-h">{e(head)}</div><ol class="ic-plan">' + "".join(f"<li>{i}</li>" for i in items) + "</ol>"


def code_box(title, text, lang="SQL"):
    return (f'<details class="ic-code"><summary><span class="ic-lang">{e(lang)}</span>{e(title)}</summary>'
            f'<pre>{e(text)}</pre></details>')


def sql_file(rel, title=None):
    try:
        return code_box(title or rel, open(path(*rel.split("/")), encoding="utf-8").read())
    except OSError:
        return ""


def py_box(objs, title="โค้ด Python ที่ใช้"):
    import inspect
    import textwrap
    parts = []
    for o in objs:
        try:
            parts.append(f"# {os.path.relpath(inspect.getsourcefile(o), path())} · {o.__qualname__}\n"
                         + textwrap.dedent(inspect.getsource(o)))
        except (OSError, TypeError):
            pass
    return code_box(title, "\n".join(parts), "Python") if parts else ""


def rank(rows, label_key, val_key, fmt=lambda v: mb(v, 1)):
    top = max([float(r[val_key] or 0) for r in rows] + [1])
    out = ""
    for i, r in enumerate(rows):
        w = max(3, 78 * float(r[val_key] or 0) / top)
        out += (f'<div class="ic-rk"><span class="lb" title="{e(r[label_key])}">{e(r[label_key])}</span>'
                f'<span class="br"><i class="ih-rank-bar d{min(4, i + 1)}" style="width:{w:.0f}%"></i><b>{fmt(r[val_key])}</b></span></div>')
    return f'<div class="ic-rank">{out}</div>'


def line_svg(rows, keys, labels, colors, w=760, h=230):
    if not rows:
        return ""
    vals = [float(r.get(k) or 0) for r in rows for k in keys]
    raw = max(vals + [1]) / 4                    # เส้นแกนเป็นเลขกลม
    mag = 10 ** math.floor(math.log10(raw))
    step = next(f * mag for f in (1, 2, 2.5, 5, 10) if f * mag >= raw)
    top = step * 4
    pl, pr, pt, pb = 40, 18, 12, 30
    X = lambda i: pl + (w - pl - pr) * i / max(1, len(rows) - 1)  # noqa: E731
    Y = lambda v: pt + (h - pt - pb) * (1 - float(v or 0) / top)  # noqa: E731
    g = "".join(f'<line x1="{pl}" x2="{w - pr}" y1="{Y(top * t / 4):.1f}" y2="{Y(top * t / 4):.1f}" stroke="var(--hairline)"/>'
                f'<text x="{pl - 5}" y="{Y(top * t / 4) + 4:.1f}" font-size="10" text-anchor="end" fill="var(--ink-muted)">{top * t / 4:,.0f}</text>'
                for t in range(5))
    last = len(rows) - 1
    xl = "".join(f'<text x="{X(i):.1f}" y="{h - 10}" font-size="9.5" text-anchor="{"end" if i == last else "middle"}" '
                 f'fill="var(--ink-muted)">{e(r["ym"][2:])}</text>'
                 for i, r in enumerate(rows) if (i % 3 == 0 and i < last - 1) or i == last)
    ln = ""
    for k, c in zip(keys, colors):
        pts = " ".join(f"{X(i):.1f},{Y(r.get(k)):.1f}" for i, r in enumerate(rows) if r.get(k) is not None)
        ln += f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="2.2"/>'
    lg = "".join(f'<span style="--c:{c}">{e(lb)}</span>' for lb, c in zip(labels, colors))
    return f'<div class="ic-lg">{lg}</div><svg viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px">{g}{xl}{ln}</svg>'


def bars_svg(rows, key, w=520, h=150, color="var(--data-2)"):
    if not rows:
        return ""
    top = max([float(r.get(key) or 0) for r in rows] + [1])
    bw = (w - 20) / len(rows)
    out = ""
    for i, r in enumerate(rows):
        v = float(r.get(key) or 0)
        bh = (h - 34) * v / top
        x = 10 + i * bw
        out += (f'<rect x="{x + 3:.1f}" y="{h - 22 - bh:.1f}" width="{bw - 6:.1f}" height="{bh:.1f}" rx="3" fill="{color}"/>'
                f'<text x="{x + bw / 2:.1f}" y="{h - 26 - bh:.1f}" font-size="9.5" text-anchor="middle" fill="var(--ink)">{v:,.0f}</text>'
                f'<text x="{x + bw / 2:.1f}" y="{h - 8}" font-size="9" text-anchor="middle" fill="var(--ink-muted)">{e(r["ym"][2:])}</text>')
    return f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px">{out}</svg>'


# ---------------------------------------------------------------- CSS เพิ่มสำหรับ ipywidgets
def _font_faces():
    faces = []
    for f, wt in (("Text", 400), ("Medium", 500), ("SemiBold", 600), ("Bold", 700)):
        p = path("fonts", "sukhumvit_set", f"SukhumvitSet-{f}.ttf")       # ใช้ในเครื่องเท่านั้น (ไม่ขึ้น GitHub)
        if os.path.exists(p):
            faces.append("@font-face{font-family:'Sukhumvit Set';font-weight:%d;src:url(data:font/ttf;base64,%s) format('truetype')}"
                         % (wt, base64.b64encode(open(p, "rb").read()).decode()))
    for f, wt in (("Rg", 400), ("Bd", 700)):          # สำรอง: LINE Seed Sans TH (OFL)
        p = path("fonts", "line_seed_sans_th", f"LINESeedSansTH_W_{f}.woff2")
        if os.path.exists(p):
            faces.append("@font-face{font-family:'LINE Seed Sans TH';font-weight:%d;src:url(data:font/woff2;base64,%s) format('woff2')}"
                         % (wt, base64.b64encode(open(p, "rb").read()).decode()))
    return "".join(faces)


APP_CSS = """
.ih{--font-sans:"Sukhumvit Set","LINE Seed Sans TH","Anuphan",Tahoma,sans-serif;--font-serif:"Sukhumvit Set","LINE Seed Sans TH",Georgia,serif;
 --font-mono:"Sukhumvit Set","LINE Seed Sans TH",Tahoma,sans-serif}
.ih-shell .ih-num,.ih-shell .ih-table .r,.ih-shell .ih-kpi-value,.ih-shell .ih-kpi-foot b{font-variant-numeric:tabular-nums}
.ih-shell pre,.ih-shell pre *{font-family:Consolas,"Courier New",monospace !important}
.ih-topw{background:var(--nav);align-items:center !important;padding-right:20px !important}
.ih-topw>.widget-html{flex:1 1 auto}
.ih-shell .ih-topw>.widget-html:nth-child(1){flex:1 1 auto !important;min-width:0 !important}
.ih-shell .ih-topw>.widget-html:nth-child(2){flex:0 0 auto !important;margin:0 !important}
.ih-shell .ih-wmain{overflow-x:hidden !important}
.ih-shell .ih-table th{white-space:normal;vertical-align:bottom;line-height:1.3}
.ih-shell .ih-table td:not(.r){white-space:normal}
.ih-shell .ih-table td .ih-chip,.ih-shell .ih-table td .ih-class{white-space:nowrap}
.ih-shell .ih-table .ic-why{min-width:260px}
.ih-shell .ih-kpi-foot>div{min-width:0}
.ih-shell .ih-kpi-foot b{white-space:nowrap}
.ih-shell .ih-wbody{container-type:inline-size}
@container (max-width:1000px){.ic-grid2{grid-template-columns:1fr !important}.ic-flow .st small{display:none}}
.ih-shell .ih-wnav>.ih-theme-switch{display:inline-flex !important;align-items:center;align-self:flex-start !important;gap:2px;
  width:fit-content !important;max-width:100% !important;padding:2px !important;margin:18px 0 0 4px !important;
  border:1px solid var(--nav-raised);border-radius:7px;background:var(--nav) !important}
.ih-shell .ih-wnav .ih-theme-switch.ih-theme-switch .btn-group{display:inline-flex !important;flex:0 0 auto !important;width:auto !important;gap:2px;
  background:transparent !important;padding:0 !important;margin:0 !important;border:0;box-shadow:none}
.ih-shell .ih-wnav .ih-theme-switch.ih-theme-switch .widget-label{display:none}
.ih-shell .ih-wnav .ih-theme-switch.ih-theme-switch .jupyter-button{flex:0 0 auto !important;background:transparent !important;color:var(--on-nav-muted) !important;
  border:0 !important;box-shadow:none !important;height:22px !important;line-height:22px !important;font-size:11px !important;
  margin:0 !important;border-radius:5px !important;padding:0 8px !important;width:auto !important;min-width:0 !important;white-space:nowrap !important}
.ih-shell .ih-wnav .ih-theme-switch.ih-theme-switch .jupyter-button:hover{color:var(--on-nav) !important}
.ih-shell .ih-wnav .ih-theme-switch.ih-theme-switch .jupyter-button:is(.mod-active,[aria-pressed="true"]){
  background:var(--nav-raised) !important;color:var(--on-nav) !important;font-weight:600 !important}
.ih-shell .ih-wnav .ih-theme-switch.ih-theme-switch .jupyter-button:focus-visible{outline:1px solid var(--on-nav);outline-offset:-2px}
.ih-shell .ih-wnav>.ih-ctrl-wrap{align-self:flex-start !important;width:fit-content !important;margin:6px 0 0 4px !important;padding:0 !important}
.ih-ctrl{display:inline-flex;align-items:center;gap:2px;padding:2px;border:1px solid var(--nav-raised);border-radius:7px;background:var(--nav)}
.ih-ctrlb{display:inline-flex;align-items:center;gap:4px;height:22px;padding:0 8px;border:0;border-radius:5px;background:transparent;
  color:var(--on-nav-muted);font:inherit;font-size:11px;line-height:1;cursor:pointer;white-space:nowrap;transition:background .15s,color .15s}
.ih-ctrlb:hover{color:var(--on-nav);background:rgba(255,255,255,.06)}
.ih-ctrlb.on{background:var(--nav-raised);color:var(--on-nav);font-weight:600}
.ih-ctrlb .ih-ci{display:inline-flex;align-items:center;justify-content:center}
.ih-shell.ih-navmin .ih-theme-switch,.ih-shell.code-on .ih-theme-switch,
.ih-shell.ih-navmin .ih-ctrl-wrap,.ih-shell.code-on .ih-ctrl-wrap{display:none !important}
.ih-top details.ic-sub summary{cursor:pointer;list-style:none;color:var(--on-nav-muted);font-size:12px;margin-top:2px;width:max-content}
.ih-top details.ic-sub summary::-webkit-details-marker{display:none}
.ih-top details.ic-sub summary::after{content:" ▾"}
.ih-top details.ic-sub[open] summary::after{content:" ▴"}
.ih-top details.ic-sub summary:hover{color:var(--on-nav)}
.ih-top details.ic-sub>span{display:block;margin-top:3px}
.ih-liquid .ih-wmain{background:linear-gradient(180deg,#f5f5f7,#eceef2)}
.ih-liquid .ih-card{backdrop-filter:blur(18px)}
.ih-shell{display:flex !important;flex-direction:row !important;align-items:stretch !important;background:var(--app-bg);border-radius:16px;
 overflow:hidden;box-shadow:var(--shadow-frame);min-height:880px;font-family:var(--font-sans);color:var(--ink);margin:6px 0 30px}
.ih-shell *{font-family:var(--font-sans)}
.ih-shell pre,.ih-shell pre *,.ih-shell .ih-num{font-family:var(--font-mono)}
.ih-wnav{background:var(--nav);color:var(--on-nav);width:216px;min-width:216px;padding:18px 12px !important;gap:2px}
.ic-brand{display:flex;gap:9px;align-items:center;font-size:13px;line-height:16px;color:var(--on-nav);padding:0 6px 16px;
 border-bottom:1px solid var(--nav-raised);margin-bottom:10px}
.ic-brand svg{width:28px;height:28px;flex:none}
.ic-brand .ic-logo{display:block;width:146px;max-width:100%;height:auto;filter:brightness(0) invert(1);opacity:.95}
.ic-brand .ic-logo-min{display:none;align-items:center;justify-content:center}
.ih-shell.ih-navmin .ic-brand .ic-logo,.ih-shell.code-on .ic-brand .ic-logo{display:none !important}
.ih-shell.ih-navmin .ic-brand .ic-logo-min,.ih-shell.code-on .ic-brand .ic-logo-min{display:inline-flex !important}
.ic-subbrand{display:flex;gap:9px;align-items:center;font-size:13px;line-height:16px;color:var(--on-nav);padding:6px 6px 12px;
 border-bottom:1px solid var(--nav-raised);margin-bottom:4px}
.ic-subbrand svg{width:28px;height:28px;flex:none}
.ih-shell.ih-navmin .ih-subbrand,.ih-shell.code-on .ih-subbrand{display:none !important}
.ih-shell .ih-navb.jupyter-button{background:transparent !important;color:var(--on-nav) !important;border:0 !important;box-shadow:none !important;
 text-align:left !important;justify-content:flex-start !important;height:34px !important;border-radius:6px !important;width:100% !important;
 font-size:13px !important;padding:0 10px !important;margin:0 !important}
.ih-shell .ih-navb.jupyter-button:hover{background:var(--nav-raised) !important}
.ih-shell .ih-navb.ih-on.jupyter-button{background:var(--nav-raised) !important;font-weight:600 !important}
.ic-h4{color:var(--on-nav-muted);font-size:10.5px;letter-spacing:.08em;margin:14px 8px 4px}
.ih-shell .ih-themeb.jupyter-button{background:var(--nav-raised) !important;color:var(--on-nav) !important;border:0 !important;border-radius:999px !important;
 height:30px !important;font-size:12px !important;width:100% !important}
.ic-foot{color:var(--on-nav-muted);font-size:11px;margin:14px 8px 0;line-height:16px}
.ih-wmain{flex:1 1 auto;min-width:0;background:var(--app-bg)}
.ih-wbody{padding:22px 26px !important;gap:16px}
.ih-top .ic-sub{display:block;font-family:var(--font-sans);font-size:12px;color:var(--on-nav-muted);line-height:16px;font-weight:400}
.ic-grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.ic-grid3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px;margin-top:16px}
.ih-bus{display:none !important}
.ic-th{display:inline-flex;align-items:center;justify-content:center;border-radius:8px;overflow:hidden;background:#fff;
 border:1px solid var(--hairline);vertical-align:middle;flex:none}
.ic-th img{width:100%;height:100%;object-fit:contain}
.ic-th.none{background:var(--surface-sunk);color:var(--ink-muted)}
.ic-ptab td{vertical-align:middle}
.ic-ptab tr.sel td{background:var(--accent-tint) !important}
.ic-one{display:grid;grid-template-columns:auto 1fr;gap:20px;align-items:start}
.ic-onepic{width:200px}
.ic-pic{width:200px;height:200px;object-fit:contain;border-radius:10px;border:1px solid var(--hairline);background:#fff;cursor:zoom-in;
 transition:all .2s ease}
.ic-pic.big{width:min(560px,70vw);height:auto;max-height:70vh;cursor:zoom-out;box-shadow:0 12px 40px rgba(0,0,0,.25)}
.ic-onepic:has(.ic-pic.big){width:auto}
.ic-modal{position:fixed;inset:0;z-index:9999;background:rgba(20,16,12,.45);display:flex;align-items:center;justify-content:center;
 padding:24px;animation:icfade .15s ease}
.ic-mbox{position:relative;width:min(1000px,94vw);max-height:90vh;overflow:auto;border-radius:18px;background:var(--surface);
 box-shadow:0 24px 70px rgba(0,0,0,.35)}
.ic-mbox>.ih-card{margin:0 !important;background:var(--surface) !important;backdrop-filter:none !important}
.ic-x{position:absolute;top:12px;right:12px;z-index:2;width:34px;height:34px;border-radius:50%;border:1px solid var(--hairline);
 background:var(--surface-sunk);color:var(--ink);font-size:16px;line-height:1;cursor:pointer}
.ic-x:hover{background:var(--accent-tint)}
.ic-ibar{display:flex;gap:10px;align-items:center;margin:0 0 6px}
.ic-ibtn{position:relative;width:32px;height:32px;border-radius:9px;border:1px solid color-mix(in srgb,#fff 55%,var(--hairline));cursor:pointer;
 display:inline-flex;align-items:center;justify-content:center;color:var(--ink);
 background:linear-gradient(180deg,color-mix(in srgb,var(--surface) 94%,transparent),color-mix(in srgb,var(--surface) 78%,transparent));
 -webkit-backdrop-filter:blur(18px) saturate(1.6);backdrop-filter:blur(18px) saturate(1.6);
 box-shadow:inset 0 1px 0 rgba(255,255,255,.9),0 1px 2px rgba(0,0,0,.05),0 8px 20px rgba(0,0,0,.07);
 transition:transform .25s cubic-bezier(.2,.8,.2,1),box-shadow .25s ease}
.ic-ibtn:hover{transform:translateY(-2px);box-shadow:inset 0 1px 0 rgba(255,255,255,.95),0 10px 22px rgba(0,0,0,.12)}
.ic-st{display:inline-flex;align-items:center;gap:5px;padding:3px 10px;border-radius:6px;font-size:12px;font-weight:600;white-space:nowrap;line-height:1.3}
.ic-st::before{content:"";width:6px;height:6px;border-radius:50%;background:currentColor;flex:none}
.ic-st.doing{background:#fef3c7;color:#92400e;border:1px solid #f59e0b}
.ic-st.todo{background:#e0f2fe;color:#075985;border:1px solid #7dd3fc}
.ic-st.done{background:#dcfce7;color:#166534;border:1px solid #4ade80}
.ic-st.skip{background:#f3f4f6;color:#4b5563;border:1px solid #d1d5db}
.ic-ibadge{position:absolute;top:-6px;right:-6px;min-width:18px;height:18px;padding:0 5px;border-radius:999px;background:#1d1d1f;color:#fff;
 font-size:10.5px;font-weight:700;line-height:18px;text-align:center}
.ic-mbox .ih-card-title{padding-right:44px}
.ih-card-title:has(.ic-ctools){display:flex;align-items:center;justify-content:space-between;gap:10px}
.ic-ctools{display:inline-flex;gap:6px;flex:0 0 auto}
.ic-tbtn{width:34px;height:34px;border-radius:10px;border:1px solid color-mix(in srgb,#fff 55%,var(--hairline));cursor:pointer;
 display:inline-flex;align-items:center;justify-content:center;color:var(--ink);padding:0;
 background:linear-gradient(180deg,color-mix(in srgb,var(--surface) 94%,transparent),color-mix(in srgb,var(--surface) 78%,transparent));
 box-shadow:inset 0 1px 0 rgba(255,255,255,.9),0 4px 12px rgba(0,0,0,.07);transition:transform .2s ease,box-shadow .2s ease,background .2s}
.ic-tbtn:disabled,.ic-tbtn.del:disabled:hover{opacity:.45;cursor:default;transform:none;box-shadow:none}
.ic-task-check{width:16px;height:16px;accent-color:var(--ink);cursor:pointer}
.ih-table tr:has(.ic-task-check:checked){background:var(--surface-sunk)}
.ic-tbtn:not(:disabled):hover{transform:translateY(-2px);box-shadow:inset 0 1px 0 rgba(255,255,255,.95),0 10px 22px rgba(0,0,0,.12)}
.ic-tbtn.add{background:#1d1d1f;color:#fff;border-color:#1d1d1f}
.ic-tbtn.del:not(:disabled):hover{background:#d93025;color:#fff;border-color:#d93025}
.ih-shell .ih-card.ic-max.ic-max.ic-max{position:fixed !important;inset:16px;z-index:9990;overflow:auto;transform:none !important;margin:0 !important;
 background:var(--surface) !important;box-shadow:0 0 0 100vmax rgba(20,16,12,.45),0 24px 70px rgba(0,0,0,.35) !important}
.ih-shell .ic-wmodal{position:fixed !important;inset:0;z-index:9999;background:rgba(20,16,12,.45);align-items:center !important;
 justify-content:center !important;padding:24px;animation:icfade .15s ease}
.ih-shell .ic-wmbox{width:min(560px,94vw) !important;max-height:90vh;overflow-y:auto !important;overflow-x:hidden !important;border-radius:18px;background:var(--surface);
 box-shadow:0 24px 70px rgba(0,0,0,.35);padding:18px 20px 20px !important;gap:10px}
.ih-shell .ic-wmbox>.widget-hbox:first-child{justify-content:space-between;align-items:flex-start}
.ih-shell .ic-wmbox>.widget-hbox:first-child>.widget-html{flex:1 1 auto}
.ic-wm-title{font-size:16px;font-weight:700;color:var(--ink)}
.ic-wm-hint{font-size:12.5px;color:var(--ink-muted);margin-top:3px;line-height:1.5}
.ic-wm-sum{font-size:13px;padding:10px 12px;border-radius:10px;background:var(--surface-sunk);color:var(--ink);line-height:1.6}
.ih-shell .ic-wx.jupyter-button{border-radius:50% !important;border:1px solid var(--hairline) !important;background:var(--surface-sunk) !important;
 color:var(--ink) !important;padding:0 !important;flex:0 0 auto}
.ih-shell .ic-wmbox .widget-text input,.ih-shell .ic-wmbox select{border-radius:8px !important;height:32px}
.ih-shell .ic-wmbox .widget-label{color:var(--ink)}
.ih-shell .ic-wmbox .ic-btn{align-self:flex-end;margin-top:6px !important}
.ppm-shell.code-on .ic-modal,.ppm-shell.code-on .ic-wmodal,.ppm-shell.code-on .ih-card.ic-max{right:min(500px,40vw) !important}
.ih-shell .ppm-code-btn{margin-right:8px}
.ih-shell .ic-cmp td.ic-big{font-size:19px;font-variant-numeric:tabular-nums}
.ih-shell .ic-cmp th{white-space:normal}
.ih-shell .ih-navb.jupyter-button.ih-nb{position:relative;overflow:visible !important}
.ih-shell .ih-navb.jupyter-button.ih-nb::after{position:absolute;right:8px;top:50%;transform:translateY(-50%);min-width:20px;height:20px;padding:0 5px;box-sizing:border-box;border-radius:999px;background:#ff1f1f;color:#fff;font:700 11.5px/20px Tahoma,sans-serif;text-align:center;box-shadow:0 0 0 2px var(--nav),0 2px 8px rgba(255,31,31,.55);animation:icpop .35s cubic-bezier(.2,1.6,.4,1)}
.ih-shell.ih-navmin .ih-navb.jupyter-button.ih-nb::after,.ih-shell.code-on .ih-navb.jupyter-button.ih-nb::after{right:-4px;top:-4px;transform:none}
.ih-navb.ih-nb-1::after{content:"1"}.ih-navb.ih-nb-2::after{content:"2"}.ih-navb.ih-nb-3::after{content:"3"}.ih-navb.ih-nb-4::after{content:"4"}.ih-navb.ih-nb-5::after{content:"5"}.ih-navb.ih-nb-6::after{content:"6"}.ih-navb.ih-nb-7::after{content:"7"}.ih-navb.ih-nb-8::after{content:"8"}.ih-navb.ih-nb-9::after{content:"9"}.ih-navb.ih-nb-10::after{content:"9+"}
@keyframes icpop{0%{transform:translateY(-50%) scale(0)}100%{transform:translateY(-50%) scale(1)}}
.ic-acth-done{display:inline-flex;align-items:center;gap:4px;padding:2px 12px;border-radius:999px;background:#1f9d55;color:#fff;font-weight:700}
.ih-shell.code-on .ic-grid3f,.ih-shell.code-on .ic-grid3,.ih-shell.code-on .ic-grid2{grid-template-columns:1fr !important}
.ih-shell.code-on .ih-kpis{grid-template-columns:repeat(auto-fit,minmax(190px,1fr)) !important}
.ih-shell.code-on .ic-grps{grid-template-columns:repeat(auto-fit,minmax(200px,1fr)) !important}
.ih-pop{margin:0 !important;height:0;overflow:visible}
@keyframes icfade{from{opacity:0}to{opacity:1}}
.ih-shell .ih-navb.jupyter-button{display:flex !important;align-items:center;gap:10px}
.ih-shell .ih-navb.jupyter-button::before{content:"";width:18px;height:18px;flex:none;background:currentColor;
 -webkit-mask-size:contain;mask-size:contain;-webkit-mask-repeat:no-repeat;mask-repeat:no-repeat}
.ic-grp{margin:16px 8px 4px !important}
.ih-navhead{padding:0 0 12px !important;margin-bottom:6px;border-bottom:1px solid var(--nav-raised)}
.ih-navhead .ic-brand{border:0;padding:0 4px;margin:0}
.ih-shell .ih-navtog.jupyter-button{width:30px !important;min-width:30px;height:30px !important;padding:0 !important;border:0 !important;
 border-radius:8px !important;background:transparent !important;color:var(--on-nav) !important}
.ih-shell .ih-navtog.jupyter-button:hover{background:var(--nav-raised) !important}
.ih-shell .ih-navtog.jupyter-button::before{content:"«";font-size:18px;line-height:30px}
.ih-shell.ih-navmin .ih-navtog.jupyter-button::before{content:"»"}
.ih-shell.ih-navmin .ih-wnav,.ih-shell.code-on .ih-wnav{width:66px !important;min-width:66px !important;padding:18px 8px !important}
.ih-shell.ih-navmin .ic-brand .bt,.ih-shell.ih-navmin .ih-fbox,.ih-shell.ih-navmin .ic-foot,.ih-shell.ih-navmin .ih-grph,.ih-shell.code-on .ic-brand .bt,.ih-shell.code-on .ih-fbox,.ih-shell.code-on .ic-foot,.ih-shell.code-on .ih-grph{display:none !important}
.ih-shell.ih-navmin .ih-navhead,.ih-shell.code-on .ih-navhead{flex-direction:column !important;gap:8px}
.ih-shell.ih-navmin .ih-navb.jupyter-button,.ih-shell.code-on .ih-navb.jupyter-button{font-size:0 !important;justify-content:center !important;padding:0 !important}
.ih-shell.ih-navmin .ih-navb.jupyter-button::before,.ih-shell.code-on .ih-navb.jupyter-button::before{width:20px;height:20px}
.ih-wnav,.ih-wnav *{transition:width .18s ease}
.ic-sec{font-size:15px;font-weight:600;margin:22px 0 10px;display:flex;align-items:center;gap:10px}
.ic-sec::after{content:"";flex:1;height:1px;background:var(--hairline)}
@media (max-width:1500px){.ic-grid3f{grid-template-columns:1fr 1fr 1fr !important}}
@media (max-width:1250px){.ic-grid3f{grid-template-columns:1fr !important}}
.ic-fbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;font-size:12.5px;margin-bottom:12px}
.ic-chipf{background:var(--nav);color:var(--on-nav);border-radius:999px;padding:3px 12px;cursor:pointer;font-size:12px}
.ic-chipf.clr{background:transparent;color:var(--negative);border:1px solid var(--negative-mid)}
.ic-stack{display:flex;height:14px;border-radius:999px;overflow:hidden;background:var(--surface-sunk);margin:2px 0 12px}
.ic-stack i{display:block;height:100%}
.ih-shell .ih-card{container-type:inline-size}
.ic-bdh,.ic-bd{display:grid;grid-template-columns:12px minmax(0,1fr) 66px 40px 70px;gap:8px;align-items:center}
.ic-bd{background:linear-gradient(90deg,var(--surface-sunk) var(--w,0%),transparent var(--w,0%)) !important}
.ic-bd.on{background:linear-gradient(90deg,var(--accent-tint) var(--w,0%),transparent var(--w,0%)) !important}
@container (max-width:420px){.ih-shell .ic-bdh,.ih-shell .ic-bd{grid-template-columns:10px minmax(0,1fr) 50px 40px;gap:6px}.ic-bd .n .u{display:none}.ic-bd .v,.ic-bd .n,.ic-bdh span{white-space:nowrap}.ic-bdh span:last-child{font-size:0}.ic-bdh span:last-child:after{content:"SKU";font-size:10.5px}.ic-bdh span:nth-child(4),.ic-bd .p{display:none}
 .ic-bd .lb{white-space:normal !important;overflow:visible !important}.ic-bd .n{font-size:11px}}
.ic-inc{display:flex;height:26px;border-radius:8px;overflow:hidden;margin:6px 0 4px}
.ic-inc i{display:flex;align-items:center;justify-content:center;color:#fff;font-style:normal;font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden}
.ic-incl{display:flex;justify-content:space-between;font-size:12px;color:var(--ink-muted);margin-bottom:10px}
.ic-tname{display:flex;align-items:center;gap:8px;min-width:0}.ic-tname span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ic-tname small{display:block;color:var(--ink-muted);font-size:11px}
.ic-bd .lb{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ic-take{font-size:12.5px;line-height:19px;background:var(--surface-sunk);border-radius:6px;padding:7px 10px;margin:0 0 12px}
.ic-take b{color:var(--ink);font-weight:600}
.ic-take .tg{display:inline-block;background:var(--nav);color:var(--on-nav);border-radius:4px;font-size:10.5px;padding:0 6px;margin-right:8px}
.ih-shell .ih-card-title{font-size:14.5px;font-weight:600}
.ic-bd.sub{padding-top:3px;padding-bottom:3px;font-size:12px}.ic-bd.sub .lb{padding-left:14px;position:relative}.ic-bd.sub .lb:before{content:'';position:absolute;left:3px;top:50%;width:7px;border-top:1px solid var(--ink-muted)}.ic-bd.sub .lb{color:var(--ink-muted)}.ic-bd.sub .v{font-weight:500}
.ic-bdsub{font-size:11.5px;color:var(--ink-muted);padding:0 8px 6px 28px;line-height:16px}
.ic-bdsub b{color:var(--negative)}
.ih-shell [onclick]{cursor:pointer}
.ic-bdh{font-size:10.5px;color:var(--ink-muted);padding:0 8px 4px;border-bottom:1px solid var(--hairline)}
.ic-bdh span:nth-child(n+3),.ic-bd .v,.ic-bd .p,.ic-bd .n{text-align:right}
.ic-bd{padding:7px 8px;border-radius:6px;cursor:pointer;font-size:12.5px}
.ic-bd:hover{background:var(--surface-sunk)}
.ic-bd.on{background:var(--accent-tint);box-shadow:inset 0 0 0 1px var(--accent)}
.ic-bd.off{opacity:.45}
/* แถบสีหลังแต่ละแถว: สีตามกลุ่มของแถว แบบ Liquid Glass (เงาใสด้านบน + ขอบสว่าง) ยาวตามสัดส่วนมูลค่า */
.ih-shell .ic-bd{margin:3px 0;border-radius:10px;
 background:linear-gradient(180deg,rgba(255,255,255,.65) 0%,rgba(255,255,255,.12) 55%,rgba(255,255,255,0) 100%),
  linear-gradient(90deg,color-mix(in srgb,var(--c,#888) 34%,rgba(255,255,255,.4)) var(--w,0%),rgba(120,120,128,.06) var(--w,0%)) !important;
 box-shadow:inset 0 1px 0 rgba(255,255,255,.9),inset 0 0 0 1px rgba(0,0,0,.05),0 1px 2px rgba(0,0,0,.04);backdrop-filter:blur(8px)}
.ih-shell .ic-bd.sub{background:linear-gradient(180deg,rgba(255,255,255,.65) 0%,rgba(255,255,255,0) 100%),
  linear-gradient(90deg,color-mix(in srgb,var(--c,#888) 22%,rgba(255,255,255,.4)) var(--w,0%),rgba(120,120,128,.04) var(--w,0%)) !important}
.ih-shell .ic-bd:hover{box-shadow:inset 0 1px 0 rgba(255,255,255,.9),inset 0 0 0 1px color-mix(in srgb,var(--c,#888) 55%,transparent),0 2px 6px rgba(0,0,0,.06)}
.ih-shell .ic-bd.on{box-shadow:inset 0 1px 0 rgba(255,255,255,.9),inset 0 0 0 2px var(--c,var(--accent))}
.ih-shell .ic-stack{height:16px;box-shadow:inset 0 1px 2px rgba(0,0,0,.12)}
.ih-shell .ic-stack i{background-image:linear-gradient(180deg,rgba(255,255,255,.45),rgba(255,255,255,0) 60%) !important;background-blend-mode:normal}
.ic-bd .dot{width:10px;height:10px;border-radius:3px}
.ic-bd .n i{font-style:normal}.ic-bd .v{font-weight:600}.ic-bd .p{color:var(--ink-muted)}.ic-bd .n{color:var(--ink-muted);font-size:11.5px}
.ic-lgs{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:6px}
.ic-lgi{display:inline-flex;gap:6px;align-items:center;font-size:12px;padding:3px 10px;border-radius:999px;border:1px solid var(--hairline);cursor:pointer}
.ic-lgi i{width:10px;height:10px;border-radius:3px}
.ic-lgi.on{background:var(--accent-tint);border-color:var(--accent)}.ic-lgi.off{opacity:.45}
.ic-heat>div{cursor:pointer;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:6px 2px !important;line-height:1.25}
.ic-heat>div.hd,.ic-heat>div.rl{cursor:default}
.ic-heat b{font-size:12px;font-weight:600}.ic-heat small{font-size:10px;opacity:.8}
.ic-heat .sel{outline:2px solid var(--accent);outline-offset:1px}
.ic-click tbody tr{cursor:pointer}
.ic-spark-l{font-size:9.5px;color:var(--ink-muted);text-align:right;margin-top:-2px}
.ih-shell .ic-seg .jupyter-button{border-radius:999px !important;height:28px !important;font-size:12px !important;padding:0 12px !important;
 background:var(--surface) !important;color:var(--ink) !important;border:1px solid var(--hairline) !important;margin-right:4px !important;width:auto !important}
.ih-shell .ic-seg .jupyter-button.mod-active{background:var(--nav) !important;color:var(--on-nav) !important}
.ih-shell:fullscreen{width:100vw !important;height:100vh !important;max-width:none !important;margin:0 !important;border-radius:0 !important;
 overflow:hidden !important;background:var(--app-bg)}
.ih-shell:fullscreen>.ih-wmain{flex:1 1 0% !important;width:auto !important;min-width:0;height:100vh !important;overflow-y:auto !important}
.ih-shell:fullscreen>.ih-wnav{height:100vh !important;overflow-y:auto !important}
.ih-wnav>*,.ih-wmain>*,.ih-fbox>*,.ih-topw>*{flex-shrink:0 !important}
.ih-navhead,.ih-topw,.ih-navhead *{overflow:visible !important}
.ih-topw{min-height:64px}
.ih-shell:fullscreen .ih-wbody{padding:24px 28px !important}

.ih-shell::backdrop{background:var(--app-bg)}
@media (max-width:1500px){.ic-grid3{grid-template-columns:1fr 1fr}}
.ih-shell .ih-kpi{padding:14px 16px}
.ih-shell .ih-kpi-top{flex-direction:column;gap:2px}
.ih-shell .ih-kpi-label{white-space:normal;overflow:visible;max-width:100%;min-height:32px;line-height:16px}
.jp-mod-outputsScrolled .jp-Cell-outputArea,.jp-OutputArea-child,.jp-OutputArea-output,.output_scroll{max-height:none !important;height:auto !important;overflow-y:visible !important;box-shadow:none !important}
.ih-shell .ih-kpi-value{white-space:nowrap;font-size:26px;line-height:32px}
.ih-shell .ih-kpi-spark{width:100%;height:26px;margin-top:4px}
.ih-shell .ih-kpi-foot{grid-template-columns:1fr 1fr}
.ic-rank{display:grid;gap:10px}
.ic-rk{display:grid;grid-template-columns:minmax(90px,42%) 1fr;gap:10px;align-items:center;font-size:12.5px}
.ic-rk .lb{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ic-rk .br{display:flex;align-items:center;gap:8px}
.ic-rk .br i{display:block;height:16px;border-radius:4px;padding:0}
.ic-rk .br b{font-weight:600;font-size:12px;white-space:nowrap}
.ih-shell:fullscreen{width:100vw !important;height:100vh !important;max-width:none !important;margin:0 !important;border-radius:0 !important;
 overflow:hidden !important;box-shadow:none !important}
.ih-shell:fullscreen>.ih-wnav{height:100vh;overflow-y:auto}
.ih-shell:fullscreen>.ih-wmain{height:100vh;overflow-y:auto !important;overflow-x:hidden !important}
.ih-shell:fullscreen .ih-wbody{padding:24px 28px !important}
.ic-sec{font-weight:600;font-size:14px;margin:22px 2px 10px}
.ic-split{display:grid;grid-template-columns:minmax(280px,1fr) 2fr;gap:28px;margin-top:12px !important}
.ic-sbar{display:flex;height:14px;border-radius:999px;overflow:hidden;margin:12px 0 10px;background:var(--hairline)}
.ic-sbar i{display:block;height:100%}
.ic-sl{display:grid;grid-template-columns:1fr auto 44px 64px;gap:8px;align-items:center;font-size:12.5px;padding:5px 0;border-bottom:1px solid var(--hairline)}
.ic-sl:last-child{border-bottom:0}
.ic-sl span i,.ic-leg i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:7px;vertical-align:-1px}
.ic-sl b{font-weight:600;text-align:right}.ic-sl em{font-style:normal;color:var(--ink-muted);text-align:right}
.ic-sl small{color:var(--ink-muted);text-align:right;font-size:11.5px}
.ic-leg{display:flex;flex-wrap:wrap;gap:14px;font-size:11.5px;color:var(--ink-muted);margin-top:4px}
@media (max-width:1100px){.ic-split{grid-template-columns:1fr}}
.ih-fsi,.ih-tbtn{background:transparent;color:var(--on-nav-muted);border:1px solid var(--nav-raised);border-radius:8px;width:34px;height:34px;padding:0;
 display:inline-flex;align-items:center;justify-content:center;cursor:pointer;vertical-align:middle}
.ih-fsi:hover,.ih-tbtn:hover{background:var(--on-nav-muted);color:var(--nav)}
.ih .ih-kpis{grid-template-columns:repeat(5,1fr)}
.ic-sec .ic-secp{display:inline-flex;align-items:center;background:#1d1d1f;color:#fff;border-radius:999px;padding:6px 16px;font-size:13.5px;font-weight:600;line-height:18px}
.ih-shell .ih-kpi-foot.ic-kfoot{display:flex !important;flex-direction:column;gap:7px;padding-top:10px}
.ic-kfoot>div{display:flex;justify-content:space-between;align-items:center;gap:8px;min-width:0}
.ic-kfoot .ic-kf-l{font-size:11.5px;color:var(--ink-muted);white-space:nowrap}
.ih-shell .ic-kfoot b.ic-kf-py{font-size:15px;font-weight:700;color:var(--ink);margin:0}
.ic-yoy{display:flex;flex-wrap:wrap;align-items:baseline;column-gap:6px;row-gap:0;padding:4px 8px;border-radius:8px;line-height:16px;min-width:0}
.ic-kfoot>div:last-child{flex-direction:column;align-items:stretch;gap:4px}
.ic-yoy .ic-yoy-v{font-size:13px;font-weight:700;white-space:nowrap}
.ic-yoy .ic-yoy-v i{font-style:normal;font-size:15px;font-weight:800;margin-right:3px}
.ic-yoy .ic-yoy-t{font-size:11px;font-weight:600;white-space:nowrap}
.ic-yoy.up{background:rgba(31,122,58,.10);color:#1f7a3a}
.ic-yoy.down{background:rgba(176,58,46,.10);color:#b03a2e}
.ih .ih-kpis>.ih-card,.ih .ic-grid3>.ih-card,.ih .ic-grid2>.ih-card{margin-top:0 !important}
.ih-shell .ih-hfilt{display:flex !important;flex-wrap:wrap !important;gap:10px 18px !important;align-items:flex-start !important;
 background:var(--surface);border:1px solid var(--hairline);border-radius:14px;padding:12px 16px !important;margin:0 0 14px !important;width:auto !important}
.ih-shell .ih-hfilt .ih-fg{gap:5px !important;width:auto !important;flex:0 0 auto !important}
.ih-shell .ih-hfilt .widget-dropdown{margin:0 !important;height:30px !important}
.ih-shell .ih-hfilt,.ih-shell .ih-hfilt .ih-fg,.ih-shell .ih-hfilt .widget-dropdown,.ih-shell .ih-hfilt .widget-html,
.ih-shell .ih-hfilt .widget-html-content{overflow:visible !important;height:auto;min-height:0 !important}
.ih-shell .ih-hfilt .widget-html,.ih-shell .ih-hfilt .widget-html-content{margin:0 !important;line-height:16px !important}
.ih-shell .ih-hfilt .ih-fpills{margin:0 !important}
.ic-fl{font-size:11.5px;color:var(--ink-muted);font-weight:600}
.ih-shell .ih-hfilt .ih-fpills,.ih-shell .ih-hfilt .ih-fpills .widget-toggle-buttons,.ih-shell .ih-hfilt .ih-fpills .btn-group{
 display:flex !important;flex-wrap:wrap !important;gap:5px !important;width:auto !important;margin:0 !important}
.ih-shell .ih-hfilt .ih-fpills .jupyter-button{background:var(--surface) !important;color:var(--ink) !important;border:1px solid var(--hairline) !important;
 border-radius:999px !important;height:30px !important;line-height:28px !important;font-size:12px !important;padding:0 10px !important;margin:0 !important;
 width:auto !important;min-width:0 !important;box-shadow:none !important}
.ih-shell .ih-hfilt .ih-fpills .jupyter-button:hover{border-color:var(--ink-muted) !important}
.ih-shell .ih-hfilt .ih-fpills .jupyter-button.mod-active{background:var(--nav) !important;color:var(--on-nav) !important;border-color:var(--nav) !important;font-weight:600 !important}
.ih-shell .ih-hfilt select{height:30px !important;border-radius:999px !important;border:1px solid var(--hairline) !important;background:var(--surface) !important;
 color:var(--ink) !important;padding:0 12px !important;font-size:12.5px !important}
.ic-grps{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:12px}
.ic-gcard{background:var(--surface);border:1px solid var(--hairline);border-top:4px solid var(--gc);border-radius:14px;padding:12px 14px;
 cursor:pointer;display:flex;flex-direction:column;gap:6px;transition:box-shadow .15s ease}
.ih-liquid .ic-gcard{background:var(--glass-fill);backdrop-filter:blur(18px)}
.ic-flow{display:flex;align-items:stretch;gap:4px;flex-wrap:nowrap;margin:0 0 12px}
.ic-flow .st{flex:1 1 0;min-width:0;background:var(--surface-sunk);border-radius:10px;padding:8px 12px;font-size:12.5px;line-height:1.35}
.ic-flow .st b{display:block;font-size:13px}
.ic-flow .st small{display:block;color:var(--ink-muted);font-size:11px;margin-top:2px}
.ic-flow .st.end{background:var(--nav);color:var(--on-nav)}.ic-flow .st.end small{color:var(--on-nav-muted)}
.ic-flow i{font-style:normal;align-self:center;color:var(--ink-muted)}
.ic-flow .st.ic-flow-end{display:flex;align-items:center;justify-content:center;text-align:center}
.ic-flow .st.ic-flow-end b{font-size:15px}
.ic-gcard .gls{border-top:1px dashed var(--hairline);margin-top:4px;padding-top:6px}
.ic-gcard .glh{font-size:10.5px;color:var(--ink-muted);margin-bottom:2px}
.ic-gcard .gl{font-size:11px;line-height:1.5;color:var(--ink)}.ic-gcard .gl b{color:var(--gc)}
.ic-gcard:hover{box-shadow:0 6px 20px rgba(0,0,0,.08)}
.ic-gcard.on{outline:2px solid var(--gc);outline-offset:1px}
.ic-gcard.off{opacity:.45}
.ic-gcard .gh{display:flex;align-items:center;gap:8px;font-weight:600;font-size:14px}
.ic-gcard .gn{width:22px;height:22px;border-radius:50%;background:var(--gc);color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:12px;flex:none}
.ic-gcard .gv{font-size:24px;font-weight:600;line-height:1.1}.ic-gcard .gv small{font-size:12px;font-weight:400;color:var(--ink-muted)}
.ic-gcard .gm{font-size:13px;font-weight:600}
.ic-gcard .gp{font-size:12.5px;line-height:19px;color:var(--ink);min-height:57px}
.ic-gcard .gr{font-size:12px;line-height:17px;color:var(--ink)}.ic-gcard .gr span{color:var(--ink-muted);display:inline-block;width:44px}
.ic-gcard .ga{font-size:11px;color:var(--ink-muted);margin-top:auto}
.ic-tctl{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:0 0 12px}
.ic-seg1{padding:4px 13px;border-radius:999px;border:1px solid var(--hairline);font-size:12.5px;cursor:pointer;background:var(--surface);color:var(--ink)}
.ic-seg1:hover{border-color:var(--ink-muted)}
.ic-seg1.on{background:var(--nav);color:var(--on-nav);border-color:var(--nav);font-weight:600}
.ih-fbox{gap:2px;padding:10px 4px 0 !important;margin-top:12px;border-top:1px solid var(--nav-raised);overflow:hidden !important;width:100% !important}
.ih-fbox .ic-h4{margin:10px 4px 6px !important}
.ih-shell .ih-wnav .ih-fpills,.ih-shell .ih-wnav .ih-fpills .widget-toggle-buttons,.ih-shell .ih-wnav .ih-fpills .btn-group{
 width:100% !important;max-width:100% !important;overflow:visible !important;display:flex !important;flex-wrap:wrap !important;gap:5px !important;margin:0 !important}
.ih-shell .ih-wnav .ih-fpills .widget-toggle-button.jupyter-button,.ih-shell .ih-wnav .ih-fpills .jupyter-button{
 background:transparent !important;color:var(--on-nav-muted) !important;border:1px solid var(--nav-raised) !important;border-radius:999px !important;
 height:26px !important;line-height:24px !important;font-size:11.5px !important;padding:0 11px !important;margin:0 !important;width:auto !important;
 min-width:0 !important;flex:0 0 auto !important;box-shadow:none !important}
.ih-shell .ih-wnav .ih-fpills .jupyter-button:hover{color:var(--on-nav) !important;border-color:var(--on-nav-muted) !important}
.ih-shell .ih-wnav .ih-fpills .jupyter-button.mod-active{background:var(--on-nav) !important;color:var(--nav) !important;
 border-color:var(--on-nav) !important;font-weight:600 !important}
.ih-shell .ih-wnav .ih-fbox .widget-dropdown,.ih-shell .ih-wnav .ih-fbox .widget-dropdown select{width:100% !important}
.ih-shell .ih-wnav .ih-fbox select{height:30px !important;font-size:12.5px !important;padding:0 12px !important}
.ih-shell .ih-wnav{overflow-x:hidden !important}
.ih-shell .ih-fbox select{background:var(--nav-raised) !important;color:var(--on-nav) !important;border:0 !important;border-radius:999px !important}
.ih-shell .ih-fpills .widget-toggle-buttons{flex-wrap:wrap !important;gap:4px}
.ih-shell .ih-fpills .jupyter-button{background:transparent !important;color:var(--on-nav) !important;border:1px solid var(--nav-raised) !important;
 border-radius:999px !important;height:26px !important;font-size:11.5px !important;padding:0 10px !important;margin:0 4px 4px 0 !important;width:auto !important}
.ih-shell .ih-fpills .jupyter-button.mod-active{background:var(--on-nav) !important;color:var(--nav) !important;font-weight:600 !important}
.ih .ih-kpis.k4{grid-template-columns:repeat(4,1fr)}
.ih-kpi-value.bad{color:var(--negative)} .ih-kpi-value.ok{color:var(--positive)}
.ic-body{margin-top:10px}
.ih .ih-card+.ih-card,.ih .ih-kpis+.ih-card,.ih .ic-grid2+.ih-card,.ih .ih-card+details{margin-top:16px}
.ih .ih-kpis>.ih-card,.ih .ic-grid2>.ih-card{margin-top:0 !important}
.ic-scroll{overflow-x:auto}
.ic-find{border-left:3px solid var(--accent);background:var(--accent-tint);padding:10px 14px;border-radius:6px;margin:2px 0 14px;font-size:13px;line-height:21px}
.ic-plan-h{font-weight:600;font-size:12px;margin-top:12px;color:var(--ink-muted)}
.ic-plan{margin:4px 0 0 0;padding-left:20px;font-size:13px;line-height:21px}
.ic-code{margin-top:10px;border:1px solid var(--hairline);border-radius:8px;background:var(--surface)}
.ic-code summary{cursor:pointer;padding:8px 12px;font-size:12px;color:var(--ink-muted)}
.ic-code pre{margin:0;padding:12px 14px;max-height:420px;overflow:auto;font-size:11.5px;line-height:17px;background:var(--surface-sunk);
 border-top:1px solid var(--hairline);white-space:pre}
.ic-lang{display:inline-block;font-size:10px;font-weight:700;border-radius:4px;padding:0 6px;margin-right:8px;background:var(--data-1);color:var(--on-data)}
.ic-lg{display:flex;gap:14px;font-size:11.5px;margin-bottom:4px}
.ic-lg span::before{content:"";display:inline-block;width:14px;height:3px;background:var(--c);margin-right:5px;vertical-align:3px}
.ic-why{color:var(--ink-muted);font-size:12px;line-height:18px;white-space:normal;min-width:260px}
.ic-ok{color:var(--positive);font-weight:600}.ic-bad{color:var(--negative);font-weight:600}
.ic-rank-row{grid-template-columns:170px 1fr !important}
.ic-rank-row>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ic-act{margin-top:12px;padding:10px 12px;border:1px solid var(--hairline);border-radius:10px;background:var(--surface-sunk);font-size:12.5px}
.ic-acth{font-weight:600;margin-bottom:6px}
.ic-actrow{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.ic-act label{color:var(--ink-muted)}
.ic-acti{height:30px;border:1px solid var(--hairline);border-radius:8px;padding:0 8px;background:var(--surface);color:var(--ink);font:inherit;min-width:0}
.ic-actb{height:30px;border:0;border-radius:999px;padding:0 14px;background:var(--nav);color:var(--on-nav);font:inherit;font-weight:600;cursor:pointer}
.ic-actb:hover{opacity:.85}
.ic-acthist{margin-top:6px;line-height:1.6}
.ih-shell .ic-msg{font-size:13.5px;font-weight:600;padding:11px 16px;border-radius:10px;background:#1f9d55;color:#fff;
 border:1px solid #17824a;box-shadow:0 6px 18px rgba(31,157,85,.25);line-height:1.5}
.ih-shell .ic-msg.bad{background:#d93025;border-color:#b3261e;box-shadow:0 6px 18px rgba(217,48,37,.25)}
.ih-shell .ic-msg.bad::before{content:"✕ ";font-weight:800}
.ih-shell .ic-msg .ih-num,.ih-shell .ic-msg b{color:#fff}
.ic-info{font-size:13px;padding:8px 12px;border-radius:6px;background:var(--surface-sunk);color:var(--ink)}
.ic-step{display:grid;grid-template-columns:34px 1fr;gap:12px;align-items:start;padding:12px 0;border-bottom:1px solid var(--hairline)}
.ic-step b.no{display:grid;place-items:center;width:28px;height:28px;border-radius:999px;background:var(--data-1);color:var(--on-data);font-size:12px}
.ic-muted{color:var(--ink-muted);font-size:12px}
.ic-form{flex-wrap:wrap !important;gap:8px;align-items:center;background:var(--surface);border:1px solid var(--hairline);
 border-radius:8px;padding:10px 14px !important}
.ih-shell .widget-label,.ih-shell .widget-inline-hbox .widget-label{color:var(--ink-muted);font-size:12px}
.ih-shell .jupyter-button.ic-btn{border-radius:999px !important;background:var(--surface) !important;color:var(--ink) !important;
 border:1px solid var(--hairline) !important;height:32px !important;font-size:12.5px !important;padding:0 14px !important}
.ih-shell .jupyter-button.ic-pri{background:var(--nav) !important;color:var(--on-nav) !important;border-color:var(--nav) !important}
.ih-shell .jupyter-button.ic-danger{color:var(--negative) !important;border-color:var(--negative-mid) !important}
.ih-shell .widget-toggle-buttons .jupyter-button{border-radius:999px !important;background:var(--surface) !important;color:var(--ink) !important;
 border:1px solid var(--hairline) !important;height:32px !important;font-size:12.5px !important;margin-right:6px !important;width:auto !important;padding:0 14px !important}
.ih-shell .widget-toggle-buttons .jupyter-button.mod-active{background:var(--nav) !important;color:var(--on-nav) !important}
.ih-shell input,.ih-shell select{border-radius:6px !important;border-color:var(--hairline) !important;background:var(--surface) !important;color:var(--ink) !important}
.ih-shell .widget-upload.jupyter-button{border-radius:999px !important;background:var(--surface) !important;color:var(--ink) !important;
 border:1px dashed var(--ink-muted) !important;height:34px !important;padding:0 14px !important}
.ih-liquid .ih-wnav{background:linear-gradient(180deg,#2c2c2e,#1d1d1f)}
.ih-shell a{color:var(--accent)}
/* ---------- Liquid Glass: ใช้สีเดิมของแต่ละธีม (var(--surface)) แค่ทำให้โปร่งแสง + เบลอ + มีแสงขอบ ---------- */
.ih-shell .ih-card:not(.ic-mbox>.ih-card),.ih-shell .ic-gcard,.ih-shell .ih-hfilt,.ih-shell .ic-form{
 background:linear-gradient(180deg,color-mix(in srgb,var(--surface) 94%,transparent) 0%,color-mix(in srgb,var(--surface) 78%,transparent) 100%) !important;
 -webkit-backdrop-filter:blur(22px) saturate(1.6);backdrop-filter:blur(22px) saturate(1.6);
 border-color:color-mix(in srgb,#ffffff 55%,var(--hairline)) !important;
 box-shadow:inset 0 1px 0 rgba(255,255,255,.9),inset 0 -1px 0 rgba(0,0,0,.025),0 1px 2px rgba(0,0,0,.04),0 10px 28px rgba(0,0,0,.06) !important}
.ih-shell .ic-flow .st:not(.end),.ih-shell .ic-take{
 background:linear-gradient(180deg,color-mix(in srgb,var(--surface-sunk) 96%,#fff 4%),color-mix(in srgb,var(--surface-sunk) 100%,transparent)) !important;
 box-shadow:inset 0 1px 0 rgba(255,255,255,.75),inset 0 0 0 1px rgba(0,0,0,.035)}
.ih-shell .ic-flow .st.end{box-shadow:inset 0 1px 0 rgba(255,255,255,.18),0 6px 16px rgba(0,0,0,.18)}
/* ---------- กล่องทุกกล่องลอยขึ้นนุ่ม ๆ เมื่อเอาเมาส์ชี้ (ยกเว้นหน้าต่างที่เปิดขยาย) ---------- */
.ih-shell .ih-card:not(.ic-mbox>.ih-card),.ih-shell .ic-gcard,.ih-shell .ih-hfilt,.ih-shell .ic-form,.ih-shell .ic-flow .st{
 transition:transform .28s cubic-bezier(.2,.8,.2,1),box-shadow .28s ease !important;will-change:transform}
.ih-shell .ih-card:not(.ic-mbox>.ih-card):hover,.ih-shell .ic-gcard:hover,.ih-shell .ic-form:hover{transform:translateY(-4px);
 box-shadow:inset 0 1px 0 rgba(255,255,255,.95),0 2px 4px rgba(0,0,0,.05),0 18px 40px rgba(0,0,0,.10) !important}
.ih-shell .ih-hfilt:hover{transform:translateY(-2px)}
.ih-shell .ic-flow .st:hover{transform:translateY(-3px)}
.ih-shell:fullscreen .ih-card:hover{transform:translateY(-3px)}
@media (prefers-reduced-motion:reduce){.ih-shell .ih-card,.ih-shell .ic-gcard,.ih-shell .ih-hfilt,.ih-shell .ic-form,.ih-shell .ic-flow .st{transition:none !important}
 .ih-shell .ih-card:hover,.ih-shell .ic-gcard:hover,.ih-shell .ih-hfilt:hover,.ih-shell .ic-form:hover,.ih-shell .ic-flow .st:hover{transform:none}}
/* ---------- วงกลมเลขขั้นตอนหน้าหัวการ์ด ---------- */
.ih-card-title .ic-stepn{display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:50%;
 background:#1d1d1f;color:#fff;font-size:12.5px;font-weight:700;margin-right:8px;vertical-align:1px;flex:none;
 box-shadow:inset 0 1px 0 rgba(255,255,255,.25),0 2px 6px rgba(0,0,0,.2)}
/* ---------- Dark Mode (ใช้ได้ทั้ง Liquid Glass และโทนไม้) ---------- */
.ih.theme-dark{--app-bg:#161311;--frame:#2c2621;--surface:#211d19;--surface-sunk:#2a241f;--hairline:#38302a;
 --ink:#f2ece4;--ink-muted:#a89c90;--nav:#120f0d;--nav-raised:rgba(255,255,255,.11);--on-nav:#f2ece4;--on-nav-muted:#9f9387;
 --data-1:#e8dfd4;--data-2:#b89778;--data-3:#7a6552;--data-4:#38302a;--on-data:#161311;
 --positive:#52c77b;--negative:#ef6b64;--negative-tint:rgba(239,107,100,.16);--negative-mid:rgba(239,107,100,.42);
 --accent:#76a9d6;--accent-tint:rgba(118,169,214,.16);
 --glass-fill:rgba(34,29,25,.76);--glass-edge:rgba(255,255,255,.11);
 --shadow-card:0 2px 12px rgba(0,0,0,.35);--shadow-frame:0 30px 80px rgba(0,0,0,.55)}
.ih.ih-liquid.theme-dark{--app-bg:#101013;--frame:#27272c;--surface:#1a1a1f;--surface-sunk:#232329;--hairline:#2e2e36;
 --ink:#f5f5f7;--ink-muted:#9c9ca5;--nav:#141417;--nav-raised:rgba(255,255,255,.12);--on-nav:#f5f5f7;--on-nav-muted:#9898a2;
 --data-1:#f5f5f7;--data-2:#9e9ea8;--data-3:#5a5a64;--data-4:#2c2c34;--on-data:#101013;
 --positive:#52d17c;--negative:#ff6b63;--negative-tint:rgba(255,107,99,.16);--negative-mid:rgba(255,107,99,.42);
 --accent:#7cb4f0;--accent-tint:rgba(124,180,240,.16);
 --glass-fill:rgba(28,28,34,.74);--glass-edge:rgba(255,255,255,.12)}
.ih.ih-liquid.theme-dark .ih-wmain{background:linear-gradient(180deg,#121216,#0b0b0e)}
.ih.ih-liquid.theme-dark .ih-wnav{background:linear-gradient(180deg,#19191d,#111114)}
.ih.theme-dark .ih-wmain{background:var(--app-bg)}
.ih.theme-dark .ih-card,.ih.theme-dark .ic-gcard,.ih.theme-dark .ih-hfilt,.ih.theme-dark .ic-form{
 background:var(--glass-fill) !important;border-color:rgba(255,255,255,.10) !important;
 box-shadow:inset 0 1px 0 rgba(255,255,255,.10),0 8px 28px rgba(0,0,0,.38) !important}
.ih.theme-dark .ih-card:hover,.ih.theme-dark .ic-gcard:hover{
 box-shadow:inset 0 1px 0 rgba(255,255,255,.16),0 16px 38px rgba(0,0,0,.52) !important}
.ih.theme-dark .ic-take,.ih.theme-dark .ic-flow .st:not(.end){
 background:var(--surface-sunk) !important;box-shadow:inset 0 1px 0 rgba(255,255,255,.08),inset 0 0 0 1px rgba(255,255,255,.06) !important}
.ih.theme-dark .ic-flow .st.end{background:var(--accent) !important;color:#0e1217 !important}
.ih.theme-dark .ic-flow .st.end small{color:rgba(14,18,23,.78) !important}
.ih.theme-dark .ic-sec .ic-secp{background:rgba(255,255,255,.14);color:var(--ink);border:1px solid rgba(255,255,255,.14)}
.ih.theme-dark .ih-card-title .ic-stepn{background:rgba(255,255,255,.16);color:#fff;box-shadow:inset 0 1px 0 rgba(255,255,255,.22)}
.ih.theme-dark .ic-bd{
 background:linear-gradient(180deg,rgba(255,255,255,.07) 0%,rgba(255,255,255,.02) 55%,rgba(255,255,255,0) 100%),
 linear-gradient(90deg,color-mix(in srgb,var(--c,#888) 42%,rgba(255,255,255,.06)) var(--w,0%),rgba(255,255,255,.04) var(--w,0%)) !important;
 box-shadow:inset 0 1px 0 rgba(255,255,255,.09),inset 0 0 0 1px rgba(255,255,255,.06) !important}
.ih.theme-dark .ic-bd.sub{
 background:linear-gradient(180deg,rgba(255,255,255,.05) 0%,rgba(255,255,255,0) 100%),
 linear-gradient(90deg,color-mix(in srgb,var(--c,#888) 28%,rgba(255,255,255,.05)) var(--w,0%),rgba(255,255,255,.03) var(--w,0%)) !important}
.ih.theme-dark .ic-yoy.up{background:rgba(82,209,124,.15);color:#6be394}
.ih.theme-dark .ic-yoy.down{background:rgba(255,107,99,.16);color:#ff847d}
.ih.theme-dark .ic-ibtn,.ih.theme-dark .ic-tbtn{background:var(--surface-sunk);color:var(--ink);
 border-color:rgba(255,255,255,.12);box-shadow:inset 0 1px 0 rgba(255,255,255,.10),0 6px 16px rgba(0,0,0,.35)}
.ih.theme-dark .ic-tbtn.add{background:var(--ink);color:var(--app-bg);border-color:var(--ink)}
.ih.theme-dark .ic-ibadge{background:var(--ink);color:var(--app-bg)}
.ih.theme-dark .ic-st.doing{background:rgba(245,158,11,.22);color:#fbbf24;border-color:rgba(251,191,36,.45)}
.ih.theme-dark .ic-st.todo{background:rgba(56,189,248,.18);color:#7dd3fc;border-color:rgba(125,211,252,.35)}
.ih.theme-dark .ic-st.done{background:rgba(34,197,94,.20);color:#4ade80;border-color:rgba(74,222,128,.40)}
.ih.theme-dark .ic-st.skip{background:rgba(156,163,175,.16);color:#d1d5db;border-color:rgba(156,163,175,.32)}
.ih.theme-dark .ic-heat .d1c{background:var(--data-2);color:#fff}
.ih.theme-dark .ic-heat .d3c{background:rgba(255,255,255,.09);color:var(--ink)}
.ih.theme-dark .ic-heat .d4c{background:rgba(255,255,255,.04);color:var(--ink-muted)}
.ih.theme-dark .ic-heat .n1{background:rgba(239,107,100,.16);color:#ff9e98}
.ih.theme-dark .ic-heat .n2{background:rgba(239,107,100,.34);color:#ffd2cf}
.ih.theme-dark .ic-heat .n3{background:rgba(239,107,100,.58);color:#fff}
.ih.theme-dark input,.ih.theme-dark select,.ih.theme-dark textarea,
.ih.theme-dark .widget-dropdown>select,.ih.theme-dark .widget-text input{
 background:var(--surface-sunk) !important;color:var(--ink) !important;border-color:var(--hairline) !important}
.ih.theme-dark .ih-fpills .jupyter-button,.ih.theme-dark .ic-seg .jupyter-button,.ih.theme-dark .ic-seg1{
 background:var(--surface-sunk) !important;color:var(--ink-muted) !important;border-color:var(--hairline) !important}
.ih.theme-dark .ih-fpills .jupyter-button:is(.mod-active,[aria-pressed="true"]),
.ih.theme-dark .ic-seg .jupyter-button:is(.mod-active,[aria-pressed="true"]),
.ih.theme-dark .ic-seg1.on{background:var(--ink) !important;color:var(--app-bg) !important;border-color:var(--ink) !important}
.ih.theme-dark .ic-btn.jupyter-button,.ih.theme-dark .ic-actb{
 background:var(--surface-sunk) !important;color:var(--ink) !important;border:1px solid var(--hairline) !important}
.ih.theme-dark .ic-pri.jupyter-button{background:var(--ink) !important;color:var(--app-bg) !important;border-color:var(--ink) !important}
.ih.theme-dark .ih-table th{color:var(--ink-muted);border-bottom-color:var(--hairline)}
.ih.theme-dark .ih-table td{border-bottom-color:rgba(255,255,255,.06);color:var(--ink)}
.ih.theme-dark .ih-table tbody tr:hover td{background:rgba(255,255,255,.04)}
.ih.theme-dark .ic-chipf{background:var(--surface-sunk);color:var(--ink);border-color:var(--hairline)}
.ih.theme-dark .ic-modal-box,.ih.theme-dark .ic-wmodal-box{background:var(--surface) !important;color:var(--ink) !important;border:1px solid var(--hairline)}
.ih.theme-dark .ic-er-img{background:#faf7f2;padding:10px;border-radius:10px}
.ih.theme-dark pre{background:#121215 !important;color:#e8e3dc !important;border-color:var(--hairline) !important}
.ih.theme-dark .widget-label{color:var(--ink-muted) !important}
"""

ICON = ('<svg viewBox="0 0 26 26" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="13" cy="13" r="12"/>'
        '<path d="M8 17V11l5-3 5 3v6M8 11l5 3 5-3M13 14v5"/></svg>')

NAV = [  # key, menu label, page title, page subtitle
    ("home", "ภาพรวม", "ภาพรวม: ของขาด ของเกิน และต้องทำอะไร", ""),
    ("data", "ข้อมูล & ER", "ข้อมูลที่ใช้: ตาราง คีย์ และ ER Diagram", "ฐานข้อมูล MySQL 16 ตาราง เชื่อมกันด้วย Primary Key และ Foreign Key"),
    ("ins", "Insight", "Insight: คำถามธุรกิจ สถิติ และแผนทำต่อ", "คนละ 1 เรื่อง และเรื่องที่ทำร่วมกันทั้งกลุ่ม"),
    ("kpi", "KPI & Goal", "KPI: ตอนนี้เท่าไร เป้าเท่าไร ภายในเมื่อไร และทำไม", "ติดตามได้ทุกเดือนจากผลที่เก็บไว้ในฐานข้อมูล"),
    ("crud", "จัดการสินค้า", "จัดการสินค้า: เพิ่ม ดู แก้ ลบ", "งาน action คนทำ คนอนุมัติ เกณฑ์ และเป้า KPI พร้อมคำสั่ง SQL ที่รันจริง"),
    ("prod", "ค้นหาสินค้า", "ค้นหาสินค้า: ดูทีละตัว", "สินค้าตัวนี้อยู่ Step ไหน เพราะอะไร และต้องทำอะไร"),
    ("up", "อัปโหลดข้อมูล", "อัปโหลดยอดขายและสต็อก แล้วคำนวณใหม่", "มีแบบฟอร์มให้ และระบบตรวจข้อมูลก่อนนำเข้า"),
    ("ai", "AI", "บทเรียนจากการใช้ Agentic AI", "ใช้ AI ช่วยอะไร ตรวจงาน AI อย่างไร และ AI พลาดตรงไหน"),
]


# จัดกลุ่มเมนูซ้าย: ใช้งานประจำ → ทำงานกับข้อมูล → เบื้องหลังระบบ
NAV_GROUPS = [   # เรียงตามลำดับนำเสนอ: กดไล่จากบนลงล่างได้เลย
    ("ภาพรวม", ["home", "prod"]),
    ("การจัดการข้อมูล", ["crud", "up"]),
    ("ข้อมูล", ["data"]),
    ("ผลวิเคราะห์", ["ins", "kpi"]),
    ("บทเรียน", ["ai"]),
]


def _icon_css():
    paths = {
        "home": "M3 9.5 10 4l7 5.5V17H3z M8 17v-5h4v5", "prod": "M9 4a5 5 0 1 0 0 10A5 5 0 0 0 9 4z M13 13l4 4",
        "ins": "M4 16V9 M8 16V5 M12 16v-6 M16 16V7", "kpi": "M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14z M10 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
        "crud": "M4 16h3l9-9-3-3-9 9z M12 5l3 3", "up": "M10 14V4 M6 8l4-4 4 4 M4 16h12",
        "data": "M4 5c0-1 2.7-2 6-2s6 1 6 2-2.7 2-6 2-6-1-6-2z M4 5v10c0 1 2.7 2 6 2s6-1 6-2V5 M4 10c0 1 2.7 2 6 2s6-1 6-2",
        "sql": "M7 6l-4 4 4 4 M13 6l4 4-4 4", "rule": "M5 3h8l3 3v11H5z M8 9h6 M8 12h6",
        "ai": "M10 3l1.6 4.4L16 9l-4.4 1.6L10 15l-1.6-4.4L4 9l4.4-1.6z"}
    out = ""
    for k, d in paths.items():
        svg = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 20 20' fill='none' stroke='black' stroke-width='1.6' "
               f"stroke-linecap='round' stroke-linejoin='round'><path d='{d}'/></svg>")
        url = "url(\"data:image/svg+xml," + svg.replace("<", "%3C").replace(">", "%3E").replace("#", "%23").replace('"', "'") + "\")"
        out += f".ih-ic-{k}::before{{-webkit-mask-image:{url};mask-image:{url}}}\n"
    return out


_PHOTO = {}


def _real():
    return not str(CFG.get("DB_NAME", "")).endswith("_team")


def photo_src(pid, size=120):
    """รูปสินค้า: รูปที่เพิ่มในเครื่องก่อน ถ้าไม่มีใช้รูปจากระบบ MKT (Google Drive) · ไม่มีเลย = None"""
    try:
        from modules import product_photos
        local = product_photos.source(pid, _real(), 120 if size <= 120 else 480)
        if local:
            return local
    except Exception:  # noqa: BLE001
        pass
    if not _PHOTO:
        f = path("data", "raw_private", "product_photo_private.csv")
        if os.path.exists(f):
            import csv
            with open(f, encoding="utf-8-sig") as fh:
                _PHOTO.update({r["product_id"]: r.get("drive_id") for r in csv.DictReader(fh)})
        _PHOTO.setdefault("__loaded__", "")
    d = _PHOTO.get(pid)
    return f"https://lh3.googleusercontent.com/d/{d}=w{size}" if d else None


def thumb(pid, name, size=40):
    src = photo_src(pid, 120 if size <= 60 else 480)
    if src:
        return (f'<span class="ic-th" style="width:{size}px;height:{size}px"><img src="{src}" loading="lazy" '
                f'referrerpolicy="no-referrer" alt=""></span>')
    ch = next((c for c in str(name or "") if c.isalnum() and not ("เ" <= c <= "ไ")), "·").upper()
    return f'<span class="ic-th none" style="width:{size}px;height:{size}px;font-size:{int(size * .4)}px">{e(ch)}</span>'


# 16 action รวมเป็น 5 กลุ่มตามสิ่งที่ต้องทำ (ใช้เล่าเรื่องในหน้าภาพรวม)
GROUPS = [
    ("g1", "เติมด่วน", (1, 2, 4), "lost", "var(--negative)",
     "สั่งเติม Class A ก่อน เรียงตามกำไรที่เสีย สินค้าใหม่ที่เปิดตัวดีสั่งรอบสอง"),
    ("g2", "งดสั่ง", (9, 12), "excess", "var(--data-1)",
     "ไม่เปิดใบสั่งใหม่จนสต็อกกลับมาพอดี สินค้าใหม่ยังไม่ลดราคา รอดูอีก 3 เดือน"),
    ("g3", "ระบายของ", (10, 11, 13, 14), "excess", "var(--class-c)",
     "ลดราคา ขายยกล็อต หรือย้ายตัวโชว์ไปสาขาที่ขายได้ ช่วงเซลปลายปี"),
    ("g4", "รักษาระดับ", (6, 7, 8), "stock", "var(--positive)",
     "สั่งเมื่อถึงจุดสั่งซื้อ ตัวที่ขายช้าไม่สั่งเพิ่ม เฝ้าดูยอดขาย"),
    ("g5", "ไม่ต้องเติม / ปิดการขาย", (3, 5, 15, 16), "stock", "var(--class-inactive)",
     "ไม่ลงเงินเพิ่ม ขายแบบสั่งตามออเดอร์ หรือเสนอรุ่นทดแทน"),
]
GROUP_OF = {no: g[0] for g in GROUPS for no in g[2]}
# กล่องบันทึกเร็วในหน้ารายละเอียดสินค้า: action ไหนบันทึกแบบไหน
QUICK_KIND = {"order": (1, 2, 4, 6), "hold": (7, 9, 12), "clear": (10, 11, 13, 14)}     # ที่เหลือ = รับทราบ

CLS_WHY = {"A": "ขายดีในกลุ่ม (สินค้าที่ขายน้อยกว่ารวมกันได้ตั้งแต่ 51% ของยอดกลุ่ม)",
           "B": "ขายปานกลางในกลุ่ม (ตัวที่ขายน้อยกว่ารวมกันได้ 21-51%)",
           "C": "ขายน้อยเมื่อเทียบกับกลุ่ม (ตัวที่ขายน้อยกว่ารวมกันได้ไม่ถึง 21%)",
           "Dead": "ไม่มียอดขายเลยใน 12 เดือน", "New": "รับเข้ายังไม่ถึง 6 เดือน ยังไม่จัด A/B/C"}
DEMAND_TH = {"Healthy": "ขายสม่ำเสมอ", "Regular": "ขายบ่อยพอสมควร", "Risky": "ขายห่าง ๆ", "Coma": "แทบไม่ขาย",
             "Dead": "ไม่มียอด", "New": "สินค้าใหม่"}


def member(no):
    return CFG.get(f"MEMBER_{no}", "") if no else "ทั้งกลุ่ม"


def page_css():
    return ("<style>" + _font_faces() + open(path("modules", "ih_theme.css"), encoding="utf-8").read() + APP_CSS + _MOTION_CSS + _icon_css() + "</style>")


# ---------------------------------------------------------------- เริ่มแอป
def start(db_name="product_health_real", engine=None):
    """เชื่อมฐานข้อมูล (ถามรหัส MySQL) → เตรียมตาราง Inventory Class → เปิดแอป"""
    global _DB
    from IPython.display import display, HTML
    CFG["DB_NAME"] = db_name
    display(HTML(page_css()))
    _DB = DB(engine).connect()
    from modules.importer import keep_core_status
    keep_core_status(_DB)
    IC.ensure(_DB)
    if not IC.result_months(_DB):
        IC.run(_DB)
    if len(IC.result_months(_DB)) < 13:          # ครั้งแรก: คำนวณย้อนหลัง 24 เดือน ให้ KPI มีแนวโน้มและเทียบปีก่อน
        msg = display(HTML('<div style="font:14px Tahoma;padding:8px">กำลังคำนวณย้อนหลัง 24 เดือน (ครั้งแรกครั้งเดียว · MySQL ใช้ราว 10 วินาทีต่อเดือน รวมประมาณ 4-5 นาที)…</div>'),
                      display_id=True)
        IC.backfill(_DB, 24)
        msg.update(HTML(""))
    IC.drop_prelaunch(_DB)                       # เดือนย้อนหลังไม่นับสินค้าที่ยังไม่เข้าคลัง
    log("เปิดแอป Inventory Class", f"{CFG.get('DB_ENGINE')} · {db_name}")
    display(build(_DB))
    return _DB


def build(db):
    import ipywidgets as W
    pages, renders, done = {}, {}, set()
    open_ref, go_ref, pick_ref, close_ref, act_ref = {}, {}, {}, {}, {}

    def open_product(pid, month):
        open_ref["fn"](pid, month)

    def wrap(body):
        return f'<div class="ih-in">{body}</div>'

    def btn(text, kind=""):
        b = W.Button(description=text, layout=W.Layout(width="auto"))
        b.add_class("ic-btn")
        if kind:
            b.add_class(kind)
        return b

    def form(children):
        f = W.HBox(children)
        f.add_class("ic-form")
        return f

    def safe(w, fn):
        """รันฟังก์ชันสร้างหน้า ถ้าพลาดแสดงการ์ดแดงแทน error ยาว ๆ"""
        try:
            fn()
        except Exception as ex:  # noqa: BLE001
            try:
                db.conn.rollback()
            except Exception:  # noqa: BLE001
                pass
            w.value = wrap(card("ทำไม่สำเร็จ", f'<div class="ic-msg bad">{e(type(ex).__name__)}: {e(ex)}</div>'))

    # ============================================================ หน้า: ภาพรวมคลัง (กดกราฟเพื่อกรองได้ทุกจุด)
    INV_ORDER = ["Over Stock", "Balanced", "Stock Out", "Inactive"]
    INV_COL = {"Over Stock": "var(--data-1)", "Balanced": "var(--positive)", "Stock Out": "var(--negative)", "Inactive": "var(--class-inactive)"}
    PST_ORDER = ["ACTIVE", "Discontinued"]
    PST_TH = {"ACTIVE": "ACTIVE", "Discontinued": "Discontinued"}
    PST_COL = {"ACTIVE": "var(--data-1)", "Discontinued": "var(--data-3)"}
    CLS_COL = {"A": "var(--class-a)", "B": "var(--class-b)", "C": "var(--class-c)", "Dead": "var(--class-dead)", "New": "var(--class-new)"}
    DIMS = {"inv": ("r.inv_status", INV_ORDER, INV_COL, lambda k: INV_TH.get(k, k)),
            "pst": ("r.product_status", PST_ORDER, PST_COL, lambda k: PST_TH.get(k, k)),
            "cls": ("r.class_code", IC.CLASS_ORDER, CLS_COL, lambda k: f"Class {k}")}

    # กราฟมูลค่าในคลังแยกส่วนที่เกินในคลังออกจากส่วนที่ไม่เกิน
    # และกลุ่ม "ของขาด" แยกเป็น ยังขาย (ต้องเติม) / เลิกขายแล้ว (หมดแล้ว ไม่ต้องเติม) เพื่อไม่ให้ตัวเลขของขาดดูเกินจริง
    SO_DISC = "color-mix(in srgb, var(--negative) 38%, var(--surface))"
    SPLIT = [("Over Stock#ex", "เกินในคลัง", "var(--data-1)"), ("Over Stock#need", "ในคลังส่วนที่ไม่เกิน", "var(--data-3)"),
             ("Balanced", "พอดี", INV_COL["Balanced"]),
             ("Stock Out#act", "ของขาด ACTIVE (ต้องเติม)", INV_COL["Stock Out"]),
             ("Stock Out#disc", "ของขาด Discontinued (ไม่ต้องเติม)", SO_DISC),
             ("Inactive", "ไม่เคลื่อนไหว", INV_COL["Inactive"])]
    SPLIT_N = [("Over Stock", "ของเกิน", INV_COL["Over Stock"])] + SPLIT[2:]          # นับ SKU: ของเกินไม่แยก
    SHORT = {"Over Stock#ex": "เกินในคลัง", "Over Stock#need": "ในคลังส่วนที่ไม่เกิน",
             "Stock Out#act": "ACTIVE ต้องเติม", "Stock Out#disc": "Discontinued ไม่ต้องเติม"}
    HEAD = {"Over Stock#ex": ("Over Stock", "ของเกิน (รวม)", "var(--data-1)"),
            "Stock Out#act": ("Stock Out", "ของขาด (รวม)", INV_COL["Stock Out"])}
    SPLIT_COLS = ("SUM(CASE WHEN r.product_status = 'ACTIVE' THEN 1 ELSE 0 END) AS na, "
                  "SUM(CASE WHEN r.product_status = 'ACTIVE' THEN COALESCE(r.coi_stock, 0) ELSE 0 END) AS va")

    def split_val(k, r, cnt=False):
        v = float(r.get("n") or 0) if cnt else float(r.get("v") or 0)
        a = float(r.get("na") or 0) if cnt else float(r.get("va") or 0)
        ex = float(r.get("warehouse_excess") or 0)
        return {"#ex": ex, "#need": v - ex, "#act": a, "#disc": v - a}.get(k[k.find("#"):] if "#" in k else "", v)

    def split_n(k, r):          # จำนวน SKU ของแถวย่อย (ของเกินแยกตามเงิน จึงไม่มีจำนวน)
        return None if "Over Stock#" in k else int(split_val(k, r, True))

    h_home = W.HTML()
    bus_id = format(int(time.time() * 1000) % 10 ** 8, "x")
    bus = W.Text(value="")
    bus.add_class("ih-bus")
    bus.add_class(f"ih-bus-{bus_id}")
    f_month = W.Dropdown(options=[], layout=W.Layout(width="100%"))
    cats = [r["c"] for r in db.query("SELECT DISTINCT c.mch2_name AS c FROM category c JOIN product p ON p.mch_code = c.mch_code "
                                     "ORDER BY c.mch2_name") if r["c"]]
    f_cat = W.Dropdown(options=[("ทุกหมวด", "")] + [(c, c) for c in cats], value="", layout=W.Layout(width="100%"))
    f_inv = W.ToggleButtons(options=[("ทั้งหมด", ""), ("ของเกิน", "Over Stock"), ("พอดี", "Balanced"), ("ของขาด", "Stock Out"),
                                     ("ไม่เคลื่อนไหว", "Inactive")], value="", tooltips=["", "", "", "", "Discontinued ไม่มียอด ไม่มีของ"])
    f_pst = W.ToggleButtons(options=[("ทั้งหมด", ""), ("ACTIVE", "ACTIVE"), ("Discontinued", "Discontinued")], value="")
    f_cls = W.ToggleButtons(options=[("ทั้งหมด", "")] + [(c, c) for c in IC.CLASS_ORDER], value="")
    f_dim = W.ToggleButtons(options=[("ตามสถานะสต็อก", "inv"), ("ตามสถานะสินค้า", "pst"), ("ตาม Class", "cls")], value="inv")
    f_meas = W.ToggleButtons(options=[("มูลค่า (ทุน)", "v"), ("จำนวน SKU", "n")], value="v")
    for w_ in (f_inv, f_pst, f_cls):
        w_.add_class("ih-fpills")
    for w_ in (f_dim, f_meas):
        w_.add_class("ic-seg")
    def fgrp(label, w_):
        g_ = W.VBox([W.HTML(value=f'<div class="ic-fl">{label}</div>'), w_])
        g_.add_class("ih-fg")
        return g_
    f_month.layout.width, f_cat.layout.width = "112px", "160px"
    fbox = W.HBox([fgrp("เดือน", f_month), fgrp("หมวดสินค้า", f_cat), fgrp("สถานะสต็อก", f_inv),
                   fgrp("สถานะสินค้า", f_pst), fgrp("Class", f_cls)])       # ตัวกรองหน้าภาพรวม อยู่บนสุดของหน้า
    fbox.add_class("ih-hfilt")

    def busjs(msg, suffix=""):
        return (f"var i=document.querySelector('.ih-bus-{bus_id} input');"
                f"if(i){{i.value={json.dumps(msg)}{suffix}+'|'+Date.now();i.dispatchEvent(new Event('input',{{bubbles:true}}));}}")

    def click(msg):
        return f'onclick="{html.escape(busjs(msg))}"'

    gsel = {"g": ""}          # กลุ่มที่เลือกในส่วน "จัดกลุ่มเพื่อจัดการ"
    hooks = {}                # ปุ่ม HTML ของหน้าอื่นที่ส่งข้อความผ่าน bus (เช่น "cm:add" เปิด pop-up เพิ่มงาน)

    def filt(skip=(), month=True):
        skip = (skip,) if isinstance(skip, str) else tuple(skip or ())
        w, a = [], []
        if "grp" not in skip and gsel["g"]:
            nos = next(g[2] for g in GROUPS if g[0] == gsel["g"])
            w.append("r.rule_no IN (" + ", ".join(str(x) for x in nos) + ")")
        if month and f_month.value:
            w.append("r.month_no = ?")
            a.append(f_month.value)
        for k, wid, col in (("inv", f_inv, "r.inv_status"), ("pst", f_pst, "r.product_status"), ("cls", f_cls, "r.class_code")):
            if k not in skip and wid.value:
                w.append(f"{col} = ?")
                a.append(wid.value)
        if f_cat.value:
            w.append("r.product_id IN (SELECT p.product_id FROM product p JOIN category c ON c.mch_code = p.mch_code WHERE c.mch2_name = ?)")
            a.append(f_cat.value)
        return (" AND ".join(w) or "1 = 1"), a

    def spark(vals):
        v = [float(x) for x in vals if x is not None][-12:]
        if len(v) < 2:
            return ""
        lo, hi = min(v), max(v)
        rng = (hi - lo) or 1
        pts = " ".join(f"{100 * i / (len(v) - 1):.1f},{26 - 22 * (x - lo) / rng:.1f}" for i, x in enumerate(v))
        return (f'<svg class="ih-kpi-spark" viewBox="0 0 100 28" preserveAspectRatio="none" aria-hidden="true">'
                f'<polygon points="0,28 {pts} 100,28" fill="var(--data-4)"/><polyline points="{pts}" fill="none" stroke="var(--data-2)" '
                f'stroke-width="1.6" vector-effect="non-scaling-stroke"/></svg><div class="ic-spark-l">แนวโน้ม 12 เดือน</div>')

    def tile(label, cur, py, fmt, up_good, series, tip="", details=()):
        yoy = None if (cur is None or not py) else (cur - py) / abs(py) * 100
        c_ = "" if yoy is None else ("up" if (yoy >= 0) == up_good else "down")
        detail_html = "".join(f'<div class="ic-muted">{e(line)}</div>' for line in details)
        if yoy is None:
            cmp_ = '<span class="ic-yoy-v">-</span>'
        else:
            # ลูกศรบอกทิศของตัวเลข (เพิ่ม/ลด) ส่วนสีและป้ายบอกว่าดีหรือแย่
            dir_ = ("↑", "เพิ่มขึ้น") if yoy > 0 else (("↓", "ลดลง") if yoy < 0 else ("→", "เท่าเดิม"))
            cmp_ = (f'<span class="ic-yoy {c_}"><span class="ic-yoy-v"><i>{dir_[0]}</i>{dir_[1]} {abs(yoy):,.1f}%</span>'
                    f'<span class="ic-yoy-t">{"ดีขึ้น" if c_ == "up" else "แย่ลง"}</span></span>')
        return (f'<div class="ih-card ih-kpi" title="{e(tip)}"><div class="ih-kpi-top"><div><div class="ih-kpi-label">{e(label)}</div>'
                f'<div class="ih-kpi-value ih-num">{fmt(cur)}</div></div>{spark(series)}</div>{detail_html}'
                f'<div class="ih-kpi-foot ic-kfoot"><div><span class="ic-kf-l">ปีก่อน</span><b class="ic-kf-py">{fmt(py) if py is not None else "-"}</b></div>'
                f'<div><span class="ic-kf-l">เทียบปีก่อน</span>{cmp_}</div></div></div>')

    def breakdown(dim, title, drill, take="", step=None):
        col, order, colors, lab = DIMS[dim]
        w, a = filt(skip=dim)
        rows = {r["k"]: r for r in db.query(f"SELECT {col} AS k, COUNT(*) AS n, SUM(COALESCE(r.coi_stock, 0)) AS v, SUM({IC.WAREHOUSE_EXCESS_SQL}) AS warehouse_excess, "
                                            f"{SPLIT_COLS} FROM inv_result r WHERE {w} GROUP BY {col}", tuple(a))}
        stock_total = sum(float(r["v"] or 0) for r in rows.values())
        tv = stock_total or 1
        tn = sum(int(r["n"]) for r in rows.values())
        sel = {"inv": f_inv, "pst": f_pst, "cls": f_cls}[dim].value
        if dim == "inv":
            bar, lines = "", ""
            for k, lb, colr in SPLIT:
                base = k.split("#")[0]
                r = rows.get(base) or {"n": 0, "v": 0, "ex": 0, "na": 0, "va": 0}
                v = split_val(k, r)
                bar += f'<i title="{e(lb)}" {click("inv:" + base)} style="width:{100 * v / tv:.2f}%;background:{colr}"></i>'
                on = " on" if sel == base else (" off" if sel else "")
                if k in HEAD:                 # หัวกลุ่ม (รวม 2 ส่วน)
                    _, hl, hc = HEAD[k]
                    lines += (f'<div class="ic-bd{on}" style="--w:{100 * float(r["v"] or 0) / tv:.1f}%;--c:{hc}" title="{n(r["n"])} SKU" {click("inv:" + base)}><span class="dot" style="background:{hc}"></span>'
                              f'<span class="lb">{hl}</span><span class="v">฿{mb(r["v"])}M</span>'
                              f'<span class="p">{100 * float(r["v"] or 0) / tv:,.0f}%</span><span class="n">{n(r["n"])}<i class="u"> SKU</i></span></div>')
                if k in SHORT:
                    sn = split_n(k, r)
                    lines += (f'<div class="ic-bd sub{on}" style="--w:{100 * v / tv:.1f}%;--c:{colr}" title="{e(lb)}" {click("inv:" + base)}><span class="dot" style="background:{colr}"></span>'
                              f'<span class="lb" title="{e(lb)}">{SHORT[k]}</span><span class="v">฿{mb(v)}M</span>'
                              f'<span class="p">{100 * v / tv:,.0f}%</span><span class="n">{"" if sn is None else n(sn) + U_SKU}</span></div>')
                else:
                    lines += (f'<div class="ic-bd{on}" style="--w:{100 * v / tv:.1f}%;--c:{colr}" title="{n(r["n"])} SKU" {click("inv:" + base)}><span class="dot" style="background:{colr}"></span>'
                              f'<span class="lb">{e(lb)}</span><span class="v">฿{mb(v)}M</span>'
                              f'<span class="p">{100 * v / tv:,.0f}%</span><span class="n">{n(r["n"])}<i class="u"> SKU</i></span></div>')
            warehouse_excess = sum(float(r["warehouse_excess"] or 0) for r in rows.values())
            take = (f'<div class="ic-take"><span class="tg">สรุป</span>เกินในคลัง <b>฿{mb(warehouse_excess)}M '
                    f'({100 * warehouse_excess / tv:,.1f}% ของมูลค่าในคลัง)</b></div>') if rows else ""
            return card(title, take + f'<div class="ic-stack">{bar}</div><div class="ic-bdh"><span></span><span>ประเภท</span><span>มูลค่า ฿</span>'
                               f'<span>%</span><span>จำนวน</span></div>' + lines
                        + f'<div class="ih-drill" style="margin-top:6px">รวมในคลัง ฿{mb(stock_total)}M จาก {n(tn)} SKU · จัดสถานะโดยรวมของกำลังเข้า</div>',
                        drill, step=step, code="home-inv")
        bar = "".join(f'<i title="{e(lab(k))}" {click(f"{dim}:{k}")} style="width:{100 * float((rows.get(k) or {}).get("v") or 0) / tv:.2f}%;'
                      f'background:{colors[k]};cursor:pointer"></i>' for k in order)
        lines = ""
        for k in order:
            r = rows.get(k) or {"n": 0, "v": 0, "ex": 0}
            on = " on" if sel == k else (" off" if sel else "")
            lines += (f'<div class="ic-bd{on}" style="--w:{100 * float(r["v"] or 0) / tv:.1f}%;--c:{colors[k]}" title="{n(r["n"])} SKU" {click(f"{dim}:{k}")}><span class="dot" style="background:{colors[k]}"></span>'
                      f'<span class="lb" title="{e(lab(k))}">{e(lab(k))}</span><span class="v">฿{mb(r["v"])}M</span>'
                      f'<span class="p">{100 * float(r["v"] or 0) / tv:,.0f}%</span><span class="n">{n(r["n"])}<i class="u"> SKU</i></span></div>')
        return card(title, take + f'<div class="ic-stack">{bar}</div><div class="ic-bdh"><span></span><span>ประเภท</span><span>มูลค่า ฿</span>'
                           f'<span>%</span><span>จำนวน</span></div>' + lines
                    + f'<div class="ih-drill" style="margin-top:6px">รวมในคลัง ฿{mb(stock_total)}M จาก {n(tn)} SKU</div>', drill, step=step,
                    code="home-" + dim)

    def trend():
        dim = f_dim.value
        col, order, colors, lab = DIMS[dim]
        w, a = filt(month=False)
        q = db.query(f"SELECT r.month_no AS m, {col} AS k, COUNT(*) AS n, SUM(COALESCE(r.coi_stock, 0)) AS v, SUM({IC.WAREHOUSE_EXCESS_SQL}) AS warehouse_excess, "
                     f"{SPLIT_COLS} FROM inv_result r WHERE {w} GROUP BY r.month_no, {col} ORDER BY r.month_no", tuple(a))
        months = sorted({r["m"] for r in q})
        if not months:
            return '<div class="ic-muted">ไม่มีข้อมูลในตัวกรองนี้</div>'
        if dim == "inv":            # แยกของเกิน (เกินจริง / ต้องมี) และของขาด (ยังขาย / เลิกขายแล้ว)
            cnt = f_meas.value != "v"
            sp = SPLIT_N if cnt else SPLIT
            order = [k for k, _, _ in sp]
            colors = {k: c for k, _, c in sp}
            names = {k: lb for k, lb, _ in sp}
            lab = lambda k: names[k]  # noqa: E731
            val = {}
            for r in q:
                for k in order:
                    if k.split("#")[0] == r["k"]:
                        val[(r["m"], k)] = split_val(k, r, cnt)
        else:
            val = {(r["m"], r["k"]): float(r["v"] or 0) if f_meas.value == "v" else int(r["n"]) for r in q}
        tot = {m: sum(val.get((m, k), 0) for k in order) for m in months}
        top = max(tot.values()) or 1
        unit_ = 1e6 if f_meas.value == "v" else 1
        raw = top / unit_ / 4                         # เส้นแกน 4 ช่อง เป็นเลขกลม (1 / 2 / 2.5 / 5 x 10^k)
        mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
        step = next(f * mag for f in (1, 2, 2.5, 5, 10) if f * mag >= raw)
        nt = max(1, math.ceil(top / unit_ / step - 1e-9))
        top = step * nt * unit_
        W_, H_, pl, pb, pt = 1000, 300, 52, 34, 22
        bw = (W_ - pl - 10) / len(months)
        fmt = (lambda v: f"{v / 1e6:,.0f}") if f_meas.value == "v" else (lambda v: f"{v:,.0f}")
        g = "".join(f'<line x1="{pl}" x2="{W_ - 10}" y1="{pt + (H_ - pt - pb) * (1 - t / nt):.1f}" y2="{pt + (H_ - pt - pb) * (1 - t / nt):.1f}" '
                    f'stroke="var(--hairline)"/><text x="{pl - 6}" y="{pt + (H_ - pt - pb) * (1 - t / nt) + 4:.1f}" font-size="11" '
                    f'text-anchor="end" fill="var(--ink-muted)">{fmt(top * t / nt)}</text>' for t in range(nt + 1))
        bars = ""
        for i, m in enumerate(months):
            x = pl + i * bw + bw * .14
            y = H_ - pb
            on = m == f_month.value
            for k in order:
                v = val.get((m, k), 0)
                h = (H_ - pt - pb) * v / top
                if h <= 0:
                    continue
                y -= h
                bars += (f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw * .72:.1f}" height="{h:.1f}" fill="{colors[k]}" '
                         f'{click(f"m:{m}")}><title>{no_to_ym(m)} · {lab(k)}: {fmt(v)}</title></rect>')
            if on:
                bars += (f'<rect x="{x - 3:.1f}" y="{y - 3:.1f}" width="{bw * .72 + 6:.1f}" height="{H_ - pb - y + 3:.1f}" fill="none" '
                         f'stroke="var(--accent)" stroke-width="2" rx="3"/>'
                         f'<text x="{x + bw * .36:.1f}" y="{y - 8:.1f}" font-size="12" font-weight="600" text-anchor="middle" fill="var(--ink)">{fmt(tot[m])}</text>')
            if i % 2 == 0 or on:
                bars += (f'<text x="{x + bw * .36:.1f}" y="{H_ - 12}" font-size="10.5" text-anchor="middle" '
                         f'fill="var({"--ink" if on else "--ink-muted"})" font-weight="{600 if on else 400}">{no_to_ym(m)[2:]}</text>')
        sel = {"inv": f_inv, "pst": f_pst, "cls": f_cls}[dim].value
        lg = "".join(f'<span class="ic-lgi{" on" if sel == k.split("#")[0] else (" off" if sel else "")}" {click(dim + ":" + k.split("#")[0])}>'
                     f'<i style="background:{colors[k]}"></i>{e(lab(k))}</span>' for k in order)
        unit = "ล้านบาท (ทุน)" if f_meas.value == "v" else "จำนวน SKU"
        ctl = ('<div class="ic-tctl"><span class="ic-muted">แบ่งสีตาม</span>'
               + "".join(f'<span class="ic-seg1{" on" if f_dim.value == k_ else ""}" {click("dim:" + k_)}>{lb_}</span>'
                         for k_, lb_ in (("inv", "สถานะสต็อก"), ("pst", "สถานะสินค้า"), ("cls", "Class")))
               + '<span class="ic-muted" style="margin-left:16px">แสดงเป็น</span>'
               + "".join(f'<span class="ic-seg1{" on" if f_meas.value == k_ else ""}" {click("meas:" + k_)}>{lb_}</span>'
                         for k_, lb_ in (("v", "มูลค่า (ทุน)"), ("n", "จำนวน SKU")))
               + "</div>")
        return ctl + (f'<div class="ic-lgs">{lg}<span class="ic-muted" style="margin-left:auto">หน่วย {unit}{' · มูลค่าเฉพาะในคลัง' if f_meas.value == "v" else ""}</span></div>'
                f'<svg viewBox="0 0 {W_} {H_}" width="100%" role="img"><text x="{pl - 6}" y="10" font-size="11" text-anchor="end" '
                f'fill="var(--ink-muted)">{"ล้าน ฿" if f_meas.value == "v" else "SKU"}</text>{g}{bars}</svg>')

    def heat():
        w2, a2 = filt(skip=("cls", "inv"))       # ตารางนี้ต้องเห็นทุกเกรด ทุกสถานะ
        q = {(r["c"], r["s"]): r for r in db.query(f"SELECT r.class_code AS c, r.inv_status AS s, COUNT(*) AS n, SUM(COALESCE(r.coi_stock, 0)) AS v, SUM({IC.WAREHOUSE_EXCESS_SQL}) AS ex "
                                                    f"FROM inv_result r WHERE {w2} GROUP BY r.class_code, r.inv_status", tuple(a2))}
        mx = max([float(r["ex" if s == "Over Stock" else "v"] or 0) for (_, s), r in q.items()] + [1])
        out = '<div class="ih-heat ic-heat" style="grid-template-columns:70px repeat(4,1fr)"><div class="hd"></div>' + "".join(
            f'<div class="hd">{"เกินในคลัง" if s == "Over Stock" else e(INV_TH[s])}</div>' for s in INV_ORDER)
        for c in IC.CLASS_ORDER:
            out += f'<div class="rl">{cls(c)}</div>'
            for s in INV_ORDER:
                r = q.get((c, s))
                v = (float(r["ex"] or 0) if s == "Over Stock" else float(r["v"] or 0)) if r else 0
                lv = v / mx
                css = ("n3" if lv > .45 else "n2" if lv > .15 else "n1") if s == "Over Stock" and v else \
                      ("d1c" if lv > .45 else "d3c" if lv > .1 else "d4c")
                on = " sel" if (f_cls.value == c and f_inv.value == s) else ""
                out += (f'<div class="{css}{on}" {click(f"cell:{c}|{s}")} title="Class {c} · {INV_TH[s]}">'
                        f'<b>{("฿" + mb(v) + "M") if v else "-"}</b><small>{n(r["n"]) if r else 0} SKU</small></div>')
        return out + '</div><div class="ih-drill" style="margin-top:8px">ทุกคอลัมน์ใช้มูลค่าเฉพาะในคลัง คอลัมน์ของเกินแสดงเฉพาะส่วนที่เกิน ตารางแสดงทุก Class และสถานะสต็อก</div>'

    def r_home():
        months = IC.result_months(db)
        if [v for _, v in f_month.options] != list(reversed(months)):
            f_month.options = [(no_to_ym(x), x) for x in reversed(months)]
            f_month.value = IC.current_month(db) if IC.current_month(db) in months else months[-1]
        m = f_month.value
        def series(w, a):
            return db.query(
            f"SELECT r.month_no AS m, SUM(COALESCE(r.coi_stock, 0)) AS stock, SUM(r.excess_coi) AS excess, "
            f"SUM({IC.INCOMING_COST_SQL}) AS incoming, SUM({IC.WAREHOUSE_EXCESS_SQL}) AS warehouse_excess, "
            f"SUM(CASE WHEN COALESCE(r.coi_unit, 0) = 0 AND (r.stock_qty > 0 OR r.repeat_qty > 0) THEN 1 ELSE 0 END) AS no_cost, "
            f"SUM(CASE WHEN r.product_status = 'ACTIVE' AND r.inv_status = 'Stock Out' THEN 1 ELSE 0 END) AS outn, "
            f"100.0 * SUM(CASE WHEN r.product_status = 'ACTIVE' AND r.inv_status = 'Balanced' THEN 1 ELSE 0 END) "
            f"  / NULLIF(SUM(CASE WHEN r.product_status = 'ACTIVE' THEN 1 ELSE 0 END), 0) AS bal, "
            f"SUM(CASE WHEN r.product_status = 'ACTIVE' THEN r.profit_restock ELSE 0 END) AS lost "
            f"FROM inv_result r WHERE {w} GROUP BY r.month_no ORDER BY r.month_no", tuple(a))
        ser = series(*filt(month=False))                                  # ตามตัวกรองทั้งหมด (ใช้กับกราฟแนวโน้ม)
        sk = series(*filt(skip=("inv", "pst", "grp"), month=False)) if (f_inv.value or f_pst.value or gsel["g"]) else ser   # การ์ดตัวเลข: ไม่กรองสถานะ
        by = {r["m"]: r for r in sk}
        cur, py = by.get(m, {}), by.get(m - 12) or {}
        upto = [r for r in sk if r["m"] <= m]
        by_f = {r["m"]: r for r in ser}
        mbv = lambda v: "-" if v is None else f"฿{v / 1e6:,.1f}M"  # noqa: E731
        stock_details, excess_details = (), ()
        if cur:
            # การ์ด 1 กับ 2 ต้องใช้ฐานเดียวกัน (ของที่อยู่ในคลังแล้ว) คนดูจะเทียบสองการ์ดตรง ๆ ได้
            # ของที่สั่งไว้แต่ยังไม่เข้าคลัง แยกเป็นบรรทัดเตือนใต้การ์ด ไม่เอามาบวกในตัวเลขใหญ่
            stock_ = float(cur["stock"] or 0)
            wex_ = float(cur["warehouse_excess"] or 0)
            pct_ = f"{wex_ / stock_ * 100:,.0f}%" if stock_ else "-"
            stock_details = (f'ส่วนที่เกิน {mbv(wex_)} · ส่วนที่ควรมีไว้ขาย {mbv(stock_ - wex_)}',
                             f'สั่งซื้อไว้ ยังไม่เข้าคลัง {mbv(cur["incoming"])} (ไม่รวมในตัวเลขนี้)')
            excess_details = (f'= {pct_} ของสต็อกในคลัง {mbv(stock_)}',
                              f'⚠ ของที่สั่งไว้ ถ้าเข้ามาจะเกินเพิ่มอีก {mbv(cur["excess"] - wex_)}',
                              f'รวมทั้งหมด {mbv(cur["excess"])} = ตัวเลข K1 หน้า KPI')
        kp = ('<div class="ih-kpis">'
              + tile("มูลค่าสต็อกในคลัง (ทุน)", cur.get("stock"), py.get("stock"), mbv, False,
                     [r["stock"] for r in upto], "มูลค่าของที่อยู่ในคลังตอนนี้ หลังหักของติดจอง ไม่รวมของที่สั่งไว้แต่ยังไม่เข้า", stock_details)
              + tile("มูลค่าของเกินในคลัง (ทุน)", cur.get("warehouse_excess"), py.get("warehouse_excess"), mbv, False,
                     [r["warehouse_excess"] for r in upto],
                     "ส่วนของการ์ดซ้ายที่เกินช่วงพอดี ฐานเดียวกับการ์ดซ้าย ของที่สั่งไว้แต่ยังไม่เข้าแยกแสดงในบรรทัดเตือน", excess_details)
              + tile("สินค้า ACTIVE ที่ของขาด", cur.get("outn"), py.get("outn"), lambda v: "-" if v is None else f"{v:,.0f} SKU", False,
                     [r["outn"] for r in upto])
              + tile("สินค้า ACTIVE ในสต๊อกที่ Balance", cur.get("bal"), py.get("bal"), lambda v: "-" if v is None else f"{v:,.1f}%", True,
                     [r["bal"] for r in upto])
              + tile("กำไรที่สูญเสีย (เดือน) เนื่องจากของขาด", cur.get("lost"), py.get("lost"), mbv, False, [r["lost"] for r in upto]) + "</div>")
        chips = []
        for k, wid, lab in (("inv", f_inv, lambda v: INV_TH.get(v, v)), ("pst", f_pst, lambda v: PST_TH.get(v, v)), ("cls", f_cls, lambda v: f"Class {v}"),
                            ("cat", f_cat, lambda v: v)):
            if wid.value:
                chips.append(f'<span class="ic-chipf" {click("x:" + k)}>{e(lab(wid.value))} ✕</span>')
        if gsel["g"]:
            chips.append(f'<span class="ic-chipf" {click("x:grp")}>กลุ่ม {e(next(g[1] for g in GROUPS if g[0] == gsel["g"]))} ✕</span>')
        # แถบ "กำลังดู" โชว์เฉพาะตอนมีตัวกรองจากการกดกราฟ/ตาราง (มีปุ่ม ✕ ไว้ยกเลิก) ปกติซ่อน
        fbar = ('<div class="ic-fbar"><b>ตัวกรอง:</b> ' + "".join(chips)
                + f'<span class="ic-chipf clr" {click("clr")}>ล้างทั้งหมด</span>'
                + ('<span class="ic-muted" style="margin-left:auto">การ์ดตัวเลขไม่กรองตามสถานะ เพื่อให้เห็นภาพรวมเสมอ</span>'
                   if (f_inv.value or f_pst.value or gsel["g"]) else "") + "</div>") if chips else ""
        wn, an = filt()
        tk_ = lambda t: f'<div class="ic-take"><span class="tg">สรุป</span>{t}</div>' if t else ""  # noqa: E731

        def pname(r):
            return (f'<div class="ic-tname">{thumb(r["product_id"], r["product_name"], 34)}<span>{e((r["product_name"] or "")[:26])}'
                    f'<small>{e(r["product_id"])}</small></span></div>')
        base_q = ("SELECT r.product_id, p.product_name, r.class_code, r.stock_qty, r.repeat_qty, r.trim_qty, r.cover_month, "
                  "r.excess_coi, r.profit_restock FROM inv_result r JOIN product p ON p.product_id = r.product_id ")
        sunk = db.query(base_q + f"WHERE {wn} AND r.excess_coi > 0 ORDER BY r.excess_coi DESC LIMIT 8", tuple(an))
        miss = db.query(base_q + f"WHERE {wn} AND r.product_status = 'ACTIVE' AND r.profit_restock > 0 "
                                 f"ORDER BY r.profit_restock DESC LIMIT 8", tuple(an))
        tb_sunk = (f'<div class="ic-scroll"><table class="ih-table ic-click"><thead><tr><th>สินค้า</th><th>Class</th><th class="r">คงเหลือ</th>'
                   f'<th class="r">กำลังมา</th><th class="r">ขายได้อีก (เดือน)</th><th class="r">เกินรวมกำลังเข้า ฿</th></tr></thead><tbody>'
                   + "".join(f'<tr {click("p:" + r["product_id"])}><td>{pname(r)}</td><td>{cls(r["class_code"])}</td>'
                             f'<td class="r">{n(r["stock_qty"])}</td><td class="r">{n(r["repeat_qty"]) if r["repeat_qty"] else "-"}</td>'
                             f'<td class="r">{"-" if r["cover_month"] is None else n(r["cover_month"], 1)}</td>'
                             f'<td class="r"><b>฿{mb(r["excess_coi"], 2)}M</b></td></tr>' for r in sunk)
                   + "</tbody></table></div>") if sunk else '<div class="ic-muted">ไม่มีของเกินในตัวกรองนี้</div>'
        tb_miss = (f'<div class="ic-scroll"><table class="ih-table ic-click"><thead><tr><th>สินค้า</th><th>Class</th><th class="r">ขาย/เดือน</th>'
                   f'<th class="r">คงเหลือ</th><th class="r">กำลังมา</th><th class="r">กำไรที่เสีย/เดือน</th></tr></thead><tbody>'
                   + "".join(f'<tr {click("p:" + r["product_id"])}><td>{pname(r)}</td><td>{cls(r["class_code"])}</td>'
                             f'<td class="r">{n(r["trim_qty"], 1)}</td><td class="r">{n(r["stock_qty"])}</td>'
                             f'<td class="r">{n(r["repeat_qty"]) if r["repeat_qty"] else "-"}</td>'
                             f'<td class="r"><b>฿{n(r["profit_restock"])}</b></td></tr>' for r in miss)
                   + "</tbody></table></div>") if miss else '<div class="ic-muted">ไม่มีสินค้า ACTIVE ที่ของขาดในตัวกรองนี้</div>'
        # ---- ของในคลัง vs ของกำลังมา (เงินที่สั่งไปแล้ว ยังไม่เข้าคลัง) ----
        inc = {r["k"]: r for r in db.query(f"SELECT r.inv_status AS k, SUM(COALESCE(r.coi_stock, 0)) AS st, "
                                           f"SUM({IC.INCOMING_COST_SQL}) AS rp, "
                                           f"SUM(CASE WHEN r.repeat_qty > 0 THEN 1 ELSE 0 END) AS rn "
                                           f"FROM inv_result r WHERE {wn} GROUP BY r.inv_status", tuple(an))}
        st_t = sum(float(r["st"] or 0) for r in inc.values())
        rp_t = sum(float(r["rp"] or 0) for r in inc.values()) or 0
        incoming_total = st_t + rp_t
        allv = incoming_total or 1
        rows_inc = ""
        for k in INV_ORDER:
            r = inc.get(k) or {"rp": 0, "rn": 0}
            v = float(r["rp"] or 0)
            rows_inc += (f'<div class="ic-bd" style="--w:{100 * v / (rp_t or 1):.1f}%" {click("inv:" + k)}><span class="dot" style="background:{INV_COL[k]}"></span>'
                         f'<span class="lb">{"<b>เกินเมื่อรวมกำลังเข้า</b>" if k == "Over Stock" else {"Balanced": "พอดี", "Stock Out": "ขาดอยู่", "Inactive": "ไม่เคลื่อนไหว"}[k]}</span>'
                         f'<span class="v">฿{mb(v)}M</span><span class="p">{100 * v / (rp_t or 1):,.0f}%</span><span class="n">{n(r["rn"])}<i class="u"> SKU</i></span></div>')
        ovr = float((inc.get("Over Stock") or {}).get("rp") or 0)
        t_inc = ((f"ของที่สั่งไว้แล้วกำลังเข้ามาอีก ฿{mb(rp_t)}M และ <b>{100 * ovr / rp_t:,.0f}% อยู่ในสินค้าที่เกินเมื่อรวมของกำลังเข้า</b> "
                  f"ควรทบทวนรอบสั่งถัดไปก่อนเงินจมเพิ่ม") if rp_t else "ไม่มีของกำลังมาในตัวกรองนี้")
        incard = card("ของที่สั่งไว้แล้ว กำลังจะไปเพิ่มตรงไหน?", tk_(t_inc)
                      + f'<div class="ic-inc"><i style="width:{100 * st_t / allv:.1f}%;background:var(--data-2)">ในคลัง ฿{mb(st_t)}M</i>'
                        f'<i style="width:{100 * rp_t / allv:.1f}%;background:var(--accent)">กำลังมา ฿{mb(rp_t)}M</i></div>'
                      + f'<div class="ic-incl"><span>ในคลังรวมกับกำลังมา ฿{mb(incoming_total)}M</span><span>เป็นของกำลังมา {100 * rp_t / allv:,.0f}%</span></div>'
                      + '<div class="ic-bdh"><span></span><span>ของกำลังมา เป็นของสินค้าที่</span><span>มูลค่า ฿</span><span>%</span><span>จำนวน</span></div>'
                      + rows_inc, "ใบสั่งซื้อซ้ำ (repeat order) ที่ยังไม่เข้าคลัง คิดเป็นทุน แยกตามสถานะสต็อกของสินค้า", code="home-inc")
        # ---- ประโยคสรุป 1 บรรทัดต่อการ์ด (คำนวณสดตามตัวกรอง) ----
        tk = tk_
        def agg(col):
            return {r["k"]: r for r in db.query(f"SELECT {col} AS k, COUNT(*) AS n, SUM(COALESCE(r.coi_stock, 0)) AS v, SUM(r.excess_coi) AS ex "
                                                f"FROM inv_result r WHERE {wn} GROUP BY {col}", tuple(an))}
        gi, gp, gc = agg("r.inv_status"), agg("r.product_status"), agg("r.class_code")
        V = lambda g, k, f="v": float((g.get(k) or {}).get(f) or 0)  # noqa: E731
        tv = sum(V(gi, k) for k in gi) or 1
        dsk = db.one(f"SELECT COUNT(*) AS n FROM inv_result r WHERE {wn} AND r.product_status = 'Discontinued' AND r.stock_qty > 0",
                     tuple(an))["n"]
        t_pst = (f"เงิน <b>{100 * V(gp, 'ACTIVE') / tv:,.0f}%</b> อยู่ในสินค้า ACTIVE ส่วนสินค้า Discontinued ยังมีของค้าง ฿{mb(V(gp, 'Discontinued'))}M "
                 f"ใน {n(dsk)} ตัว (อีก {n(((gp.get('Discontinued') or {}).get('n') or 0) - dsk)} ตัวของหมดแล้ว)")
        ab = V(gc, "A") + V(gc, "B")
        t_cls = (f"<b>เงิน {100 * ab / tv:,.0f}% อยู่ใน Class A และ B</b> ส่วน Dead (ขายไม่ออก) มี ฿{mb(V(gc, 'Dead'))}M "
                 f"และ New (สินค้าใหม่) ฿{mb(V(gc, 'New'))}M")
        pk = max(ser, key=lambda r: r["stock"] or 0) if ser else None
        t_trend = ((f"มูลค่าคลังเดือนนี้ ฿{mb(by_f.get(m, {}).get('stock'))}M เดือนเดียวกันปีก่อน ฿{mb((by_f.get(m - 12) or {}).get('stock'))}M "
                    f"สูงสุดในช่วงนี้คือ {no_to_ym(pk['m'])} ฿{mb(pk['stock'])}M") if pk and by_f.get(m - 12) else "")

        # ---- จัดกลุ่มเพื่อจัดการ: 5 กลุ่ม (ตามตัวกรองอื่น ยกเว้นกลุ่มเอง) ----
        wg, ag = filt(skip="grp")
        byr = {r["k"]: r for r in db.query(
            f"SELECT r.rule_no AS k, COUNT(*) AS n, SUM(COALESCE(r.coi_stock, 0)) AS v, SUM(r.excess_coi) AS ex, "
            f"SUM(CASE WHEN r.product_status = 'ACTIVE' THEN r.profit_restock ELSE 0 END) AS lost "
            f"FROM inv_result r WHERE {wg} GROUP BY r.rule_no", tuple(ag))}
        rules_ = {r["rule_no"]: r for r in db.query("SELECT rule_no, inv_status, product_status, class_list, action_th, owner_team, "
                                                    "approver, kpi_code FROM inv_action_rule")}

        def layers(no):          # 3 ชั้นของ action นี้: สถานะสต็อก · สถานะสินค้า · Class
            r_ = rules_.get(no, {})
            return (f'<div class="gl"><b>#{no}</b> {e(INV_TH.get(r_.get("inv_status"), r_.get("inv_status") or ""))} → '
                    f'{e(r_.get("product_status") or "")} → {e((r_.get("class_list") or "").replace(",", ", "))}</div>')

        def uniq(xs):
            out_ = []
            for x in xs:
                for y in re.split(r"\s*(?:·|\+|/)\s*", str(x or "")):
                    if y and y not in ("-", "ระบบ") and y not in out_:
                        out_.append(y)
            return ", ".join(out_) or "-"
        gcards, gsum = "", {}
        for i_, (gk, gname, nos, met, colr, plan_) in enumerate(GROUPS, 1):
            rs = [byr.get(no) or {} for no in nos]
            sku = sum(int(r.get("n") or 0) for r in rs)
            val = {"lost": sum(float(r.get("lost") or 0) for r in rs), "excess": sum(float(r.get("ex") or 0) for r in rs),
                   "stock": sum(float(r.get("v") or 0) for r in rs)}
            gsum[gk] = (gname, sku, val)
            money = {"lost": f"กำไรที่เสีย ฿{mb(val['lost'], 2)}M/เดือน", "excess": f"ของเกินรวมกำลังเข้า ฿{mb(val['excess'])}M",
                     "stock": f"มูลค่าสต็อก ฿{mb(val['stock'])}M"}[met]
            kpis = sorted({rules_[no]["kpi_code"] for no in nos if rules_.get(no, {}).get("kpi_code")})
            on = " on" if gsel["g"] == gk else (" off" if gsel["g"] else "")
            gcards += (f'<div class="ic-gcard{on}" style="--gc:{colr}" {click("g:" + gk)}>'
                       f'<div class="gh"><span class="gn">{i_}</span>{e(gname)}</div>'
                       f'<div class="gv">{n(sku)} <small>SKU</small></div><div class="gm">{money}</div>'
                       f'<div class="gp">{e(plan_)}</div>'
                       f'<div class="gr"><span>คนทำ</span>{e(uniq(rules_.get(no, {}).get("owner_team") for no in nos))}</div>'
                       f'<div class="gr"><span>อนุมัติ</span>{e(uniq(rules_.get(no, {}).get("approver") for no in nos))}</div>'
                       f'<div class="gr"><span>วัดผล</span>{e(" ".join(kpis) or "-")}</div>'
                       f'<div class="gls"><div class="glh">มาจาก 3 Step (สต็อก → สินค้า → Class)</div>{"".join(layers(x) for x in nos)}</div></div>')
        exg = sum(v_[2]["excess"] for v_ in gsum.values()) or 1
        t_grp = (f"ของเกินรวมกำลังเข้าอยู่ในกลุ่ม <b>งดสั่ง ฿{mb(gsum['g2'][2]['excess'])}M ({100 * gsum['g2'][2]['excess'] / exg:,.0f}%)</b> "
                 f"และกลุ่มระบายของ ฿{mb(gsum['g3'][2]['excess'])}M ส่วนกลุ่มเติมด่วน {n(gsum['g1'][1])} ตัว "
                 f"ทำให้เสียกำไรเดือนละ ฿{mb(gsum['g1'][2]['lost'], 2)}M")
        sel_g = gsel["g"]
        if sel_g:
            gname_ = gsum[sel_g][0]
            rows_g = db.query("SELECT r.product_id, p.product_name, r.class_code, r.inv_status, r.product_status, r.stock_qty, r.repeat_qty, "
                              "r.trim_qty, r.cover_month, r.excess_coi, r.profit_restock, r.coi_stock, r.rule_no FROM inv_result r "
                              f"JOIN product p ON p.product_id = r.product_id WHERE {wn} "
                              "ORDER BY r.excess_coi + 12 * r.profit_restock DESC, r.coi_stock DESC LIMIT 12", tuple(an))
            mcol = {"g1": ("กำไรที่เสีย/เดือน", lambda r: "฿" + n(r["profit_restock"])),
                    "g2": ("เกินรวมกำลังเข้า ฿", lambda r: "฿" + mb(r["excess_coi"], 2) + "M"),
                    "g3": ("เกินรวมกำลังเข้า ฿", lambda r: "฿" + mb(r["excess_coi"], 2) + "M")}.get(sel_g, ("มูลค่าสต็อก", lambda r: "฿" + n(r["coi_stock"])))
            tb_g = (f'<div class="ic-scroll"><table class="ih-table ic-click"><thead><tr><th>สินค้า</th><th>Class</th><th>สถานะ</th>'
                    f'<th class="r">ขาย/เดือน</th><th class="r">คงเหลือ</th><th class="r">กำลังมา</th><th class="r">ขายได้อีก (เดือน)</th>'
                    f'<th class="r">{mcol[0]}</th><th>action</th></tr></thead><tbody>'
                    + "".join(f'<tr {click("p:" + r["product_id"])}><td>{pname(r)}</td><td>{cls(r["class_code"])}</td><td>{chip(r["inv_status"])}</td>'
                              f'<td class="r">{n(r["trim_qty"], 1)}</td><td class="r">{n(r["stock_qty"])}</td>'
                              f'<td class="r">{n(r["repeat_qty"]) if r["repeat_qty"] else "-"}</td>'
                              f'<td class="r">{"-" if r["cover_month"] is None else n(r["cover_month"], 1)}</td>'
                              f'<td class="r"><b>{mcol[1](r)}</b></td><td>#{r["rule_no"]}</td></tr>' for r in rows_g)
                    + "</tbody></table></div>") if rows_g else '<div class="ic-muted">ไม่มีสินค้าในกลุ่มนี้ตามตัวกรอง</div>'
            prod_sec = card(f"สินค้าในกลุ่ม {gname_} (12 อันดับแรก)", tb_g,
                            "เรียงตามเงินที่เกี่ยวข้องมากสุด กดแถวเพื่อดูรายละเอียด กดการ์ดกลุ่มอีกครั้งเพื่อกลับไปดูทุกกลุ่ม")
        else:
            prod_sec = ('<div class="ic-grid2">'
                        + card("ของเกินสูงสุด (รวมของกำลังเข้า)", tb_sunk, "8 อันดับแรก เรียงตามทุนส่วนเกินรวมของกำลังเข้า กดแถวเพื่อดูรายละเอียด")
                        + card("เสียโอกาสขายมากสุด (ACTIVE ที่ของขาด)", tb_miss,
                               "8 อันดับแรก เรียงตามกำไรที่เสียต่อเดือน (ถ้าเติมของทันจะได้คืน) กดแถวเพื่อดูรายละเอียด")
                        + "</div>")

        cost_note = (f'<div class="ic-muted">การ์ดมูลค่าเดือนนี้มี {n(cur["no_cost"])} รุ่นที่มีของแต่ไม่มีทุน จึงยังคิดมูลค่าของรุ่นเหล่านี้ไม่ได้</div>'
                     if cur.get("no_cost") else "")
        h_home.value = wrap(
            fbar + f'<div data-code="home-kpi">{kp}</div>' + cost_note
            + '<div class="ic-sec"><span class="ic-secp">สถานการณ์ตอนนี้ · ' + e(no_to_ym(m)) + '</span></div><div class="ic-grid3 ic-grid3f">'
            + breakdown("inv", "สถานะเงินในคลัง", "แบ่งตามสถานะสต็อก (Inventory Status) คิดเป็นทุน", step=1)
            + breakdown("pst", "สถานะสินค้า", "ACTIVE = ยังขายอยู่ · Discontinued = เลิกขาย (รวม Clearance)", tk(t_pst), step=2)
            + breakdown("cls", "Class ของสินค้า", "A ขายดี B ปานกลาง C ขายช้า Dead ขายไม่ออก New สินค้าใหม่", tk(t_cls), step=3)
            + "</div>"
            + '<div class="ic-sec"><span class="ic-secp">จัด 3 Step แล้วแบ่งเป็น 5 กลุ่มเพื่อจัดการ</span></div>'
            + '<div data-code="home-groups"><div class="ic-flow"><span class="st"><b>Step 1</b> สถานะสต็อก<small>ของขาด · พอดี · ของเกิน · ไม่เคลื่อนไหว</small></span><i>→</i>'
              '<span class="st"><b>Step 2</b> สถานะสินค้า<small>ACTIVE · Discontinued</small></span><i>→</i>'
              '<span class="st"><b>Step 3</b> Class<small>A · B · C · Dead · New</small></span><i>→</i>'
              '<span class="st"><b>16 action</b> ต้องทำอะไร<small>ใครทำ ใครอนุมัติ วัดด้วย KPI ไหน</small></span><i>→</i>'
              '<span class="st end ic-flow-end"><b>5 Group manage</b></span></div>'
            + tk(t_grp) + f'<div class="ic-grps">{gcards}</div>'
            + '<div class="ih-drill" style="margin:6px 0 16px">สินค้าทุกตัวผ่าน 3 Stepแล้วได้ action 1 แบบ จึงอยู่ในกลุ่มเดียวเสมอ '
              'กดการ์ดเพื่อดูสินค้าในกลุ่มนั้น (ทั้งหน้าจะกรองตามกลุ่ม)</div></div>'
            + '<div class="ic-sec"><span class="ic-secp">ควรดูสินค้าตัวไหนก่อน?</span></div><div data-code="home-top">' + prod_sec + '</div>'
            + '<div class="ic-sec"><span class="ic-secp">ดูเพิ่มเติม: ที่มาของปัญหาและแนวโน้ม</span></div><div class="ic-grid2">'
            + card("ของเกินในคลังอยู่ใน Class ไหน?", heat(), "แถวคือ Class คอลัมน์คือสถานะสต็อก สีเข้มคือเงินมาก", code="home-heat")
            + incard
            + "</div>"
            + card("มูลค่าคลังเปลี่ยนไปอย่างไรในแต่ละเดือน?", tk(t_trend) + trend(),
                   "แท่งละ 1 เดือน ความสูงคือมูลค่าคลังทั้งหมด กดปุ่มในการ์ดนี้เพื่อเปลี่ยนการแบ่งสีหรือหน่วย", code="home-trend")
            + '<div class="ih-drill" style="margin-top:12px">หมายเหตุ: "ปีก่อน" คือเดือนเดียวกันของปีที่แล้ว เดือนย้อนหลังใช้สต็อกต้นเดือนถัดไป และประมาณของกำลังมาจากใบสั่งซื้อซ้ำ '
              'เดือนล่าสุดใช้ไฟล์สต็อกและของกำลังมาจริง ส่วนสถานะสินค้าและเวลารอของใช้ค่าปัจจุบันทุกเดือน (ไม่มีประวัติ)</div>')

    def on_bus(ch):
        msg = (ch["new"] or "").rsplit("|", 1)[0]
        if not msg:
            return
        k, _, v = msg.partition(":")
        wid = {"inv": f_inv, "pst": f_pst, "cls": f_cls}.get(k)
        hold["busy"] = True
        try:
            if wid is not None:
                wid.value = "" if wid.value == v else v
            elif k == "cell":
                c, s = v.split("|") if "|" in v else (v, "")
                same = f_cls.value == c and f_inv.value == s
                f_cls.value, f_inv.value = ("", "") if same else (c, s)
            elif k == "m":
                f_month.value = int(v)
            elif k == "x" and v == "grp":
                gsel["g"] = ""
            elif k == "x":
                {"inv": f_inv, "pst": f_pst, "cls": f_cls, "cat": f_cat}[v].value = ""
            elif k == "clr":
                f_inv.value = f_pst.value = f_cls.value = f_cat.value = ""
                gsel["g"] = ""
            elif k == "g":
                gsel["g"] = "" if gsel["g"] == v else v
            elif k == "p":
                open_product(v, f_month.value)
                return
            elif k == "pp":
                pick_ref["fn"](v)
                return
            elif k == "dim":
                f_dim.value = v
            elif k == "meas":
                f_meas.value = v
            elif k == "pc":
                close_ref["fn"]()
                return
            elif k == "act":
                act_ref["fn"](v)
                return
            elif k in hooks:
                hooks[k](v)
                return
        finally:
            hold["busy"] = False
        safe(h_home, r_home)

    hold = {"busy": False}
    bus.observe(on_bus, names="value")
    for w_ in (f_month, f_cat, f_inv, f_pst, f_cls, f_dim, f_meas):
        w_.observe(lambda ch: None if hold["busy"] else safe(h_home, r_home), names="value")
    pages["home"] = W.VBox([fbox, h_home])
    renders["home"] = lambda: safe(h_home, r_home)

    # ============================================================ หน้า: ข้อมูล & ER
    h_er, h_data, m_data = W.HTML(), W.HTML(), W.HTML()
    b_er, b_dump, b_csv = btn("บันทึกรูป ER (PNG)"), btn("ส่งออกฐานข้อมูล .sql (16 ตาราง)", "ic-pri"), btn("สำรองทุกตารางเป็น CSV")

    def r_data():
        from modules.er_diagram import parse_schema, draw_inventory
        sch = parse_schema()
        rows = []
        for t in CORE_TABLES + INV_TABLES:
            info = sch.get(t, {"pk": set(), "fks": []})
            cnt = (db.one(f"SELECT COUNT(*) AS n FROM {t}") or {}).get("n") if db.table_exists(t) else None
            rows.append({"t": t, "th": TABLE_TH.get(t, ""), "kind": "ตารางใหม่ของงานนี้" if t.startswith("inv_") else "ข้อมูลบริษัท",
                         "pk": ", ".join(sorted(info["pk"])), "fk": ", ".join(f"{c} → {r}" for c, r in info["fks"]) or "-",
                         "nfk": len(info["fks"]), "n": cnt})
        p = draw_inventory(path("output", "15-6_Bling_ER.png"))
        img = base64.b64encode(open(p, "rb").read()).decode()
        big = [r for r in rows if (r["n"] or 0) >= 30]
        h_er.value = wrap(
            finding(f"ฐานข้อมูลมี <b>{len(rows)} ตาราง</b> ทุกตารางมี Primary Key มี Foreign Key {sum(r['nfk'] for r in rows)} เส้น "
                    f"และมี {len(big)} ตารางที่มีข้อมูลตั้งแต่ 30 แถวขึ้นไป ทั้งหมดเป็นข้อมูลจริงของบริษัท (ทุนแปลงตัวเลขแล้ว)")
            + card("ER Diagram", f'<img class="ic-er-img" src="data:image/png;base64,{img}" style="width:100%;border-radius:6px">'))
        h_data.value = wrap(
            card("ตารางทั้งหมด คีย์ และจำนวนแถว (นับสดจากฐานข้อมูล)",
                   table(rows, [("t", "ตาราง", lambda v: f'<span class="ih-num">{e(v)}</span>'), ("th", "เก็บอะไร"), ("kind", "ประเภท"),
                                ("pk", "Primary Key"), ("fk", "Foreign Key"), ("n", "แถว", n)], right=("n",)))
            + sql_file("sql/30_inv_schema.sql", "SQL สร้างตารางใหม่ 7 ตาราง (CREATE TABLE พร้อม PK และ FK)")
            + sql_file("sql/01_schema.sql", "SQL ตารางข้อมูลบริษัท"))

    def do_er(_):
        from modules.er_diagram import draw_inventory
        p = draw_inventory(path("output", "15-6_Bling_ER.png"))
        log("ส่งออก ER Diagram", p)
        m_data.value = wrap(f'<div class="ic-msg">✓ บันทึกแล้ว: {e(os.path.relpath(p, path()))}</div>')

    def do_dump(_):
        p, k = export_dump(db)
        m_data.value = wrap(f'<div class="ic-msg">✓ ส่งออกแล้ว: {e(os.path.relpath(p, path()))} · {n(k)} แถว · 16 ตาราง (นำไปรันใน MySQL ได้ทันที)</div>')

    def do_csv(_):
        from modules.textlog import backup_tables
        folder, k = backup_tables(db, CORE_TABLES + INV_TABLES)
        m_data.value = wrap(f'<div class="ic-msg">✓ สำรองแล้ว {n(k)} แถว → {e(os.path.relpath(folder, path()))}</div>')
    b_er.on_click(do_er)
    b_dump.on_click(do_dump)
    b_csv.on_click(do_csv)

    # ============================================================ หน้า: คำนวณด้วย SQL ทีละขั้น
    h_sql = W.HTML()
    b_run = btn("▶ รันทีละขั้น (SQL ผ่าน Python)", "ic-pri")
    STEP_TBL = {"A": "calc_inv_month", "B": "calc_inv_base", "C": "calc_inv_class", "D": "inv_result"}
    STEP_COL = {   # อธิบายชื่อคอลัมน์ในตัวอย่างผล
        "A": "qty = จำนวนที่ขายในเดือนนั้น · in_avg = 1 ถ้านับเดือนนั้นในค่าเฉลี่ย (นับตั้งแต่เดือนที่รับเข้า)",
        "B": "price_band = ช่วงราคา (ถูก/แพง) · speed = หมวดขายเร็วหรือช้า · age_day = อายุสินค้า (วัน) · sold_months = ขายได้กี่เดือนใน 12 · "
             "trim_qty = ขายปกติต่อเดือน · demand = ความถี่การขาย",
        "C": "m1 m2 m3 = ยอดของสินค้าที่ขายน้อยกว่าตัวนี้ คิดเป็นสัดส่วนของกลุ่ม (1 = หมวดย่อยและช่วงราคา, 2 = ทั้งหมวดย่อย, 3 = ทั้งหมวดใหญ่) · "
             "n1 n2 = จำนวนสินค้าในกลุ่ม · group_level = กลุ่มที่ใช้จริง · star_code = Class ที่สินค้าใหม่จะได้ถ้าเทียบกลุ่มแล้ว",
        "D": "trim_qty = ขายปกติต่อเดือน · cover_month = ขายได้อีกกี่เดือน · ตัวอย่างนี้เรียงตามเงินของเกินมากสุด",
    }

    def steps():
        txt = open(IC.CALC, encoding="utf-8").read()
        out = []
        for p in re.split(r"(?m)^-- ---------- ขั้น ", txt)[1:]:
            name = p.split("\n", 1)[0].strip(" -")
            out.append((name[:1], name, "-- ---------- ขั้น " + p))
        return out

    def r_sql(run=False):
        body = ""
        m = int(IC.latest_sales_month(db))
        if run:
            db.execute("UPDATE inv_setting SET setting_value = ? WHERE setting_key = 'as_of_month_no'", (m,))
        for key, name, text in steps():
            t = time.time()
            if run:
                for stmt in split_sql(text):
                    cur = db.conn.cursor()
                    cur.execute(_to_sqlite(stmt) if db.engine == "sqlite" else stmt)
                    cur.close()
                db.conn.commit()
            tb = STEP_TBL.get(key)
            cnt = (db.one(f"SELECT COUNT(*) AS n FROM {tb}") or {}).get("n") if tb else None
            if tb == "inv_result":           # ตัวอย่างผลของเดือนที่คำนวณ เรียงตามเงินของเกิน
                sample = db.query("SELECT * FROM inv_result WHERE month_no = ? ORDER BY excess_coi DESC LIMIT 3", (m,))
            elif tb == "calc_inv_class":
                sample = db.query("SELECT * FROM calc_inv_class ORDER BY m1 DESC LIMIT 3")
            elif tb == "calc_inv_base":
                sample = db.query("SELECT * FROM calc_inv_base ORDER BY avg_qty DESC LIMIT 3")
            elif tb == "calc_inv_month":
                sample = db.query("SELECT * FROM calc_inv_month ORDER BY qty DESC LIMIT 3")
            else:
                sample = db.query(f"SELECT * FROM {tb} LIMIT 3") if tb else []
            sample = [{k_: (round(v_, 2) if isinstance(v_, float) else v_) for k_, v_ in r_.items()} for r_ in sample]
            body += (f'<div class="ic-step"><b class="no">{e(key)}</b><div><b>{e(name)}</b>'
                     f'<div class="ic-muted">ผลอยู่ในตาราง <span class="ih-num">{e(tb)}</span> · {n(cnt)} แถว'
                     f'{(" · ใช้เวลา " + n((time.time() - t) * 1000) + " ms") if run else ""}</div>'
                     + (table(sample, [(c, c) for c in list(sample[0].keys())[:12]]) if sample else "")
                     + (f'<div class="ic-muted" style="margin-top:4px">{STEP_COL[key]}</div>' if key in STEP_COL else "")
                     + code_box(f"SQL ขั้น {key}", text) + "</div></div>")
        if run:
            log("Inventory Class: คำนวณทีละขั้น (SQL)", f"เดือน {no_to_ym(m)}")
            done.clear()
            done.add("sql")
        h_sql.value = wrap(finding("ลำดับ: <b>A</b> ยอดขาย 12 เดือน → <b>B</b> ยอดขายปกติ (ตัดเดือนที่ผิดปกติ) และความถี่การขาย → <b>C</b> Class "
                                   "(สะสมยอดแบบ Pareto ในกลุ่มเดียวกัน กลุ่มเล็กไปจะรวมกลุ่ม) → <b>D</b> ขายได้อีกกี่เดือน สถานะสต็อก เงิน และ action<br>"
                                   "ทุกขั้นเป็น SQL โดย Python แค่ส่งคำสั่งเข้า MySQL ตรวจแล้วผลตรงกับ Python ต้นแบบทุกสินค้า (3,846 ตัว)")
                           + card(f"ขั้นตอนคำนวณ เดือนข้อมูล {no_to_ym(m)}" + (" (เพิ่งรันใหม่)" if run else ""), body,
                                  "กดปุ่มด้านบนเพื่อรันใหม่ทีละขั้น")
                           + py_box([IC.run], "โค้ด Python ที่สั่งรัน SQL"))
    def run_sql(_):
        b_run.description, b_run.disabled = "กำลังรัน… รอประมาณ 10 วินาที", True
        try:
            safe(h_sql, lambda: r_sql(True))
        finally:
            b_run.description, b_run.disabled = "▶ รันทีละขั้น (SQL ผ่าน Python)", False
    b_run.on_click(run_sql)
    pages["sql"], renders["sql"] = W.VBox([form([b_run]), h_sql]), (lambda: safe(h_sql, r_sql))

    # ---- 1A: ทำไมดูแค่สต็อกไม่พอ? เทียบกลุ่ม SKU ที่ของเหลือเท่ากัน + ค่อยๆ เปิดทีละ Step (0 → 1 → 2 → 3) ----
    h_cmp = W.HTML()
    c_grp = W.Dropdown(options=[("คงเหลือ 14 ชิ้นเท่ากัน (แนะนำ)", "14"),
                                ("คงเหลือ 10–20 ชิ้น", "10-20"),
                                ("คู่เดิม 2 ตัว (L031101 vs L033010)", "pair")],
                       value="14", description="กลุ่มข้อมูล", layout=W.Layout(width="270px"))
    c_m = W.Dropdown(options=[], description="เดือน", layout=W.Layout(width="165px"))
    c_view = W.ToggleButtons(options=[("ตัวแทนครบทุกกลุ่ม", "sample"), ("ดูทั้งหมด", "all")], value="sample")
    c_view.add_class("ic-seg")
    c_step = W.ToggleButtons(options=[("0. ข้อมูลดิบ", 0), ("1. +Step 1 สต็อก", 1),
                                      ("2. +Step 2 สินค้า", 2), ("3. +Step 3 Class → Action", 3)], value=0)
    c_step.add_class("ic-seg")
    c_next = btn("ขั้นถัดไป →", "ic-pri")

    CMP_BASE_SQL = ("SELECT r.product_id, p.product_name, r.stock_qty, r.repeat_qty, r.trim_qty, r.cover_month,\n"
                    "       r.inv_status, r.product_status, r.class_code, r.rule_no, a.action_th, a.owner_team\n"
                    "FROM inv_result r JOIN product p ON p.product_id = r.product_id\n"
                    "JOIN inv_action_rule a ON a.rule_no = r.rule_no\n")

    def _pick_diverse(rows, limit=8):
        """คัดตัวแทนให้ครบทุกสถานะ/action (ดึง L031101 กับ L033010 ขึ้นมาก่อนถ้ามี เพื่อต่อเข้าเดโม CRUD)"""
        if len(rows) <= limit:
            return rows
        by_id = {r["product_id"]: r for r in rows}
        picked, seen_ids, seen_keys = [], set(), set()
        for pid in ("L031101", "L033010"):
            if pid in by_id:
                r = by_id[pid]
                picked.append(r)
                seen_ids.add(pid)
                seen_keys.add((r["inv_status"], r["product_status"], r["rule_no"]))
        for r in rows:
            if len(picked) >= limit:
                break
            k = (r["inv_status"], r["product_status"], r["rule_no"])
            if r["product_id"] not in seen_ids and k not in seen_keys:
                picked.append(r)
                seen_ids.add(r["product_id"])
                seen_keys.add(k)
        for r in rows:
            if len(picked) >= limit:
                break
            if r["product_id"] not in seen_ids:
                picked.append(r)
                seen_ids.add(r["product_id"])
        return sorted(picked, key=lambda r: (999999 if r["cover_month"] is None else float(r["cover_month"]), r["product_id"]))

    def r_cmp():
        months = IC.result_months(db)
        if [v for _, v in c_m.options] != list(reversed(months)):
            c_m.options = [(no_to_ym(x), x) for x in reversed(months)]
            c_m.value = IC.current_month(db) if IC.current_month(db) in months else months[-1]
        m_val, mode_g, stp = c_m.value, c_grp.value, int(c_step.value)
        fallback_note = ""
        if mode_g == "14":
            sql_q = CMP_BASE_SQL + "WHERE r.month_no = ? AND r.stock_qty = 14 AND r.repeat_qty = 0\nORDER BY (r.cover_month IS NULL), r.cover_month, r.product_id"
            all_rows = db.query(sql_q, (m_val,))
            sql_shown = sql_q + f";\n-- ค่า: ({m_val},)"
            grp_desc = "คงเหลือ 14 ชิ้นเท่ากัน (ไม่มีของกำลังมา)"
            if len(all_rows) < 3:
                # ฐานทดสอบขนาดเล็กหรือเดือนอื่นที่ไม่มี 14 ชิ้นพอ: หาจำนวนคงเหลือที่มีหลายสถานะมากที่สุดอัตโนมัติ
                best = db.one("SELECT stock_qty, COUNT(*) AS n, COUNT(DISTINCT inv_status) AS ns FROM inv_result "
                              "WHERE month_no = ? AND stock_qty > 0 AND repeat_qty = 0 GROUP BY stock_qty "
                              "ORDER BY ns DESC, n DESC LIMIT 1", (m_val,))
                if best and best["n"] >= 2:
                    sq = int(best["stock_qty"])
                    sql_q = CMP_BASE_SQL + "WHERE r.month_no = ? AND r.stock_qty = ? AND r.repeat_qty = 0\nORDER BY (r.cover_month IS NULL), r.cover_month, r.product_id"
                    all_rows = db.query(sql_q, (m_val, sq))
                    sql_shown = sql_q + f";\n-- ค่า: ({m_val}, {sq})"
                    grp_desc = f"คงเหลือ {sq} ชิ้นเท่ากัน (ไม่มีของกำลังมา)"
                    fallback_note = f"เดือนนี้มีสินค้าเหลือ 14 ชิ้นไม่ถึง 3 ตัว ระบบจึงเลือกกลุ่มที่เหลือ {sq} ชิ้นเท่ากันแทน · "
                else:
                    sql_q = CMP_BASE_SQL + "WHERE r.month_no = ? AND r.stock_qty > 0\nORDER BY (r.cover_month IS NULL), r.cover_month, r.product_id LIMIT 30"
                    all_rows = db.query(sql_q, (m_val,))
                    sql_shown = sql_q + f";\n-- ค่า: ({m_val},)"
                    grp_desc = "สินค้าที่มีสต็อกในคลัง"
        elif mode_g == "10-20":
            sql_q = CMP_BASE_SQL + "WHERE r.month_no = ? AND r.stock_qty BETWEEN 10 AND 20\nORDER BY (r.cover_month IS NULL), r.cover_month, r.product_id"
            all_rows = db.query(sql_q, (m_val,))
            sql_shown = sql_q + f";\n-- ค่า: ({m_val},)"
            grp_desc = "คงเหลือ 10–20 ชิ้น"
        else:
            sql_q = CMP_BASE_SQL + "WHERE r.month_no = ? AND r.product_id IN ('L031101', 'L033010')\nORDER BY (r.cover_month IS NULL), r.cover_month"
            all_rows = db.query(sql_q, (m_val,))
            sql_shown = sql_q + f";\n-- ค่า: ({m_val},)"
            grp_desc = "คู่เดิม 2 ตัว (L031101 vs L033010)"

        rows = _pick_diverse(all_rows, 8) if (c_view.value == "sample" and mode_g != "pair") else all_rows[:50]
        n_all = len(all_rows)
        n_act = len({r["rule_no"] for r in all_rows})
        covs = [float(r["cover_month"]) for r in all_rows if r["cover_month"] is not None]
        cov_range = f"{min(covs):,.1f} – {max(covs):,.1f} เดือน" if covs else "-"
        c_next.description = "กลับไปข้อมูลดิบ ↺" if stp >= 3 else f"เปิด Step {stp + 1} →"

        # ประโยคส่งไม้ต่อเปลี่ยนตามขั้นที่กดเปิด
        if stp == 0:
            take = (f"<b>จังหวะ 0 (ข้อมูลดิบ):</b> ทั้ง {n(n_all)} SKU มีของเหลือในคลังระดับเดียวกัน ({grp_desc}) "
                    f"ถ้าดูแค่จำนวนคงเหลือ เรา<b>ไม่รู้เลยว่าต้องจัดการแต่ละตัวยังไง</b> → กด <b>เปิด Step 1 →</b>")
        elif stp == 1:
            take = (f"<b>+ Step 1 (สต็อก):</b> พอหารด้วยยอดขายจริง กลุ่มเดียวกันนี้พอขายต่างกันตั้งแต่ <b>{cov_range}</b> "
                    f"(มีทั้งของขาด พอดี และของเกิน) แต่รู้แค่นี้ยังสั่งงานไม่ได้ ต้องรู้ก่อนว่า<b>ยังขายอยู่ไหม</b> → กด <b>เปิด Step 2 →</b>")
        elif stp == 2:
            take = ("<b>+ Step 2 (สถานะสินค้า):</b> แยกได้แล้วว่าตัวไหน <b>ACTIVE</b> (ยังขาย) และตัวไหน <b>DISCONTINUED</b> (เลิกขาย) "
                    "แต่ของขาด/ของเกินหลายตัวควรทำตัวไหนก่อน? ต้องดู <b>Class</b> → กด <b>เปิด Step 3 →</b>")
        else:
            take = (f"<b>+ Step 3 (Class → Action):</b> ครบ 3 Step แล้ว {n(n_all)} ตัวที่สต็อกใกล้กันนี้ แตกเป็นถึง <b>{n_act} วิธีจัดการ</b> "
                    f"ที่ระบุคนทำได้ชัด — คลิกแถวใดก็ได้เพื่อดูรายละเอียด (เช่น L031101) หรือไปหน้า <b>ภาพรวม</b> เพื่อดูภาพทั้งคลัง 5 กลุ่ม")

        ths = ["<th>รหัสสินค้า</th>", '<th class="r">คงเหลือ (ตัว)</th>']
        if stp >= 1:
            ths += ['<th class="r">ขายปกติ/เดือน</th>', '<th class="r">พอขายอีก (เดือน)</th>', "<th>Step 1 สต็อก</th>"]
        if stp >= 2:
            ths += ["<th>Step 2 สินค้า</th>"]
        if stp >= 3:
            ths += ["<th>Step 3 Class</th>", "<th>Action ที่ต้องทำ</th>"]

        body = ""
        for r in rows:
            cv = "ไม่มียอดขาย" if r["cover_month"] is None else n(r["cover_month"], 1)
            tds = [
                f'<td><b class="ih-num">{e(r["product_id"])}</b><div class="ic-muted" style="font-size:11.5px">{e((r["product_name"] or "")[:36])}</div></td>',
                f'<td class="r ic-big"><b>{n(r["stock_qty"])}</b></td>',
            ]
            if stp >= 1:
                tds += [f'<td class="r ic-big">{n(r["trim_qty"], 1)}</td>', f'<td class="r ic-big"><b>{cv}</b></td>', f'<td>{chip(r["inv_status"])}</td>']
            if stp >= 2:
                st_cls = "good" if r["product_status"] == "ACTIVE" else "muted"
                tds += [f'<td><span class="ih-chip {st_cls}">{e(r["product_status"])}</span></td>']
            if stp >= 3:
                tds += [f'<td>{cls(r["class_code"])}</td>', f'<td><b>#{r["rule_no"]}</b> {e(r["action_th"])}</td>']
            body += f'<tr {click("p:" + r["product_id"])}>{"".join(tds)}</tr>'

        tbl = (f'<div class="ic-scroll"><table class="ih-table ic-click ic-cmp"><thead><tr>{"".join(ths)}</tr></thead>'
               f'<tbody>{body}</tbody></table></div>')
        shown_note = (f"แสดงตัวแทน {len(rows)} ตัวครบทุกกลุ่ม จากทั้งหมด {n(n_all)} SKU" if len(rows) < n_all
                      else f"แสดงครบทั้ง {n(len(rows))} SKU")
        h_cmp.value = wrap(card(f"ทำไมดูแค่สต็อกไม่พอ? · {grp_desc} · เดือน {no_to_ym(m_val)}",
                                f'<div class="ic-take"><span class="tg">ขั้นที่ {stp}/3</span>{take}</div>'
                                + (tbl if rows else '<div class="ic-muted">ไม่มีสินค้าในเงื่อนไขนี้</div>')
                                + f'<div class="ic-muted" style="margin-top:8px">{e(fallback_note)}{shown_note} · กดแถวเพื่อเปิดรายละเอียดสินค้า</div>'
                                + code_box("SQL ที่รันจริง (ดึงกลุ่ม SKU ที่สต็อกเท่ากันจาก inv_result)", sql_shown),
                                "เริ่มจากข้อมูลดิบ (0) แล้วกดไล่เปิดทีละ Step เพื่อให้เห็นว่าทำไมต้องจัด 3 Step ก่อนสั่งงาน",
                                code="data-cmp"))

    def cmp_next(_):
        c_step.value = 0 if int(c_step.value) >= 3 else int(c_step.value) + 1
    c_next.on_click(cmp_next)
    for _w in (c_grp, c_m, c_view, c_step):
        _w.observe(lambda ch: safe(h_cmp, r_cmp), names="value")

    def sec(t):
        return W.HTML(value=wrap(f'<div class="ic-sec"><span class="ic-secp">{e(t)}</span></div>'))
    f_run = form([b_run])
    f_cmp = W.VBox([form([c_grp, c_m, c_view]), form([c_step, c_next])])
    f_run.add_class("code-k-page-sql")
    h_sql.add_class("code-k-page-sql")
    f_cmp.add_class("code-k-data-cmp")
    pages["data"] = W.VBox([h_er, sec("รัน SQL ผ่าน Python: ขายได้อีกกี่เดือน"), f_run, h_sql,
                            sec("ทำไมดูแค่สต็อกไม่พอ? (เทียบกลุ่ม SKU ที่ของเหลือเท่ากัน)"), f_cmp, h_cmp,
                            sec("ตารางทั้งหมด และไฟล์ SQL"), h_data, form([b_er, b_dump, b_csv]), m_data])
    renders["data"] = lambda: (safe(h_data, r_data), safe(h_sql, r_sql), safe(h_cmp, r_cmp))

    # ============================================================ หน้า: Insight
    ins_tabs = W.ToggleButtons(options=[("IC-1 เงินจมตรงไหน", 1), ("IC-2 ของขาดเสียกำไร", 2), ("IC-3 สต็อกรายเดือน", 3),
                                        ("IC-4 กลุ่มเทียบเล็กไป", 4)], value=1)
    h_ins = W.HTML()

    def refill_top(m, k=5):
        """ตัวขายดี (A) ที่ของขาด เรียงตามกำไรที่เสียต่อเดือน · กดแถวเพื่อเปิดสินค้าแล้วบันทึกงาน"""
        rs = db.query("SELECT r.product_id, p.product_name, r.stock_qty, r.repeat_qty, r.trim_qty, r.cover_month, r.need_month, r.profit_restock "
                      "FROM inv_result r JOIN product p ON p.product_id = r.product_id WHERE r.month_no = ? AND r.product_status = 'ACTIVE' "
                      "AND r.inv_status = 'Stock Out' AND r.class_code = 'A' AND r.profit_restock > 0 "
                      "ORDER BY r.profit_restock DESC LIMIT " + str(int(k)), (m,))
        if not rs:
            return ""
        body = "".join(f'<tr {click("p:" + r["product_id"])}><td>{i}</td><td><b class="ih-num">{e(r["product_id"])}</b></td>'
                       f'<td>{e((r["product_name"] or "")[:34])}</td><td class="r">{n(r["stock_qty"])}</td>'
                       f'<td class="r">{n(r["repeat_qty"]) if r["repeat_qty"] else "-"}</td><td class="r">{n(r["trim_qty"], 1)}</td>'
                       f'<td class="r">{"-" if r["cover_month"] is None else n(r["cover_month"], 1)}</td><td class="r">{n(r["need_month"], 1)}</td>'
                       f'<td class="r"><b>฿{n(r["profit_restock"])}</b></td></tr>' for i, r in enumerate(rs, 1))
        return ('<div class="ic-h4" style="margin:14px 0 6px;font-weight:600">ควรเติมก่อน: ตัวขายดี (A) ที่ของขาด เรียงตามกำไรที่เสียต่อเดือน '
                '<span class="ic-muted" style="font-weight:400">· กดแถวเพื่อเปิดสินค้าและบันทึกงาน</span></div>'
                '<div class="ic-scroll"><table class="ih-table ic-click"><thead><tr><th>#</th><th>รหัส</th><th>ชื่อ</th><th class="r">คงเหลือ</th>'
                '<th class="r">กำลังมา</th><th class="r">ขายปกติ/เดือน</th><th class="r">พอขายอีก (เดือน)</th><th class="r">ต้องมีอย่างน้อย (เดือน)</th>'
                '<th class="r">กำไรที่เสีย/เดือน</th></tr></thead><tbody>' + body + '</tbody></table></div>')

    def r_ins():
        no = ins_tabs.value
        m = IC.current_month(db)
        if no == 1:
            r1 = IC.insight(db, 1)
            tot = IC.summary(db, m)["excess_coi"]
            t = r1[0] if r1 else {}
            clear = db.one(f"SELECT SUM({IC.WAREHOUSE_EXCESS_SQL}) AS total FROM inv_result r "
                           "WHERE r.month_no = ? AND r.rule_no IN (10, 11, 13)", (m,))["total"]
            headline = (f"ของเกินรวมของกำลังเข้า <b>฿{mb(tot)}M</b> กลุ่มที่มูลค่าสูงสุดคือ action #{t['rule_no']} ({e(t['action_th'])}) "
                        f"<b>฿{n(t['excess_m'], 1)}M หรือ {n(t['excess_pct'], 1)}%</b> ใน {n(t['sku'])} ตัว "
                        f"เมื่อรวมของกำลังเข้า กลุ่มนี้มีของพอขายเฉลี่ย {n(t['cover_avg'], 1)} เดือน"
                        if t and tot else "ไม่มีมูลค่าของเกินในเดือนนี้")
            body = (finding(headline)
                    + table(r1, [("rule_no", "#"), ("inv_status", "สต็อก", chip), ("product_status", "สินค้า"), ("class_list", "Class"),
                                 ("action_th", "ต้องทำอะไร"), ("sku", "จำนวน (ตัว)", n), ("stock_m", "ในคลัง ฿M"), ("excess_m", "เกินรวมกำลังเข้า ฿M"),
                                 ("excess_pct", "% ของเกิน"), ("cover_avg", "ขายได้อีก เฉลี่ย (เดือน)"), ("cover_sd", "SD")],
                            right=("sku", "stock_m", "excess_m", "excess_pct", "cover_avg", "cover_sd"))
                    + plan(["จัดซื้อ: งดเปิดใบสั่งใหม่ใน #9 จนกลับมาพอดี (ใบที่ส่งออกไปแล้วเลื่อนไม่ได้ เพราะมีค่าฝากของ) → อนุมัติ: หัวหน้าจัดซื้อ",
                            f"การตลาด: ระบาย #10 #11 #13 (Class C, Dead และสินค้า Discontinued) เฉพาะของเกินในคลัง ฿{mb(clear)}M ในช่วงเซลปลายปี → อนุมัติ: ผู้จัดการฝ่ายการตลาด",
                            "VM และสาขา: #14 สินค้า Discontinued ที่ยังขายดี ไม่ต้องลดราคา ย้ายตัวโชว์ไปสาขาที่ขายได้",
                            "วัดผลด้วย K1 (ของเกินรวมของกำลังเข้า) ตามเป้าในหน้า KPI"])
                    + sql_file("sql/insights/inv_i1_money_stuck.sql", "SQL Insight IC-1"))
            title = "IC-1 เงินจมอยู่ตรงไหนใน 3 Step และ action ไหนแก้ได้มากที่สุด"
        elif no == 2:
            r2 = IC.insight(db, 2)
            a = next((r for r in r2 if r["class_code"] == "A"), {})
            new = next((r for r in r2 if r["class_code"] == "New"), {})
            back = sum(r["profit_back_month"] or 0 for r in r2)
            fixed = sum(r["profit_lost_fixed"] or 0 for r in r2)
            body = (finding(f"สินค้า ACTIVE ที่ของขาด <b>{n(sum(r['sku'] for r in r2))} ตัว</b> เป็นตัวขายดี (A) {n(a.get('sku'))} ตัว "
                            f"และ<b>ใน A ไม่มีของกำลังมาเลย {n((a.get('sku') or 0) - (a.get('sku_with_repeat') or 0))} ตัว</b> "
                            f"กำไรที่เสียไปแล้ว (ถึงสั่งวันนี้ของก็มาไม่ทัน) ฿{fixed / 1e6:,.2f}M "
                            f"และจะเสียต่อไป <b>เดือนละ ฿{back / 1e6:,.2f}M</b> ถ้าไม่เติม โดย {n(100 * (new.get('profit_back_month') or 0) / (back or 1))}% มาจากสินค้าใหม่ที่เปิดตัวดี")
                    + table(r2, [("class_code", "Class", cls), ("sku", "จำนวน (ตัว)"), ("sku_with_repeat", "มีของกำลังมา"), ("sku_zero_stock", "ไม่มีของเลย"),
                                 ("lost_sales_month", "ยอดขายที่หาย/เดือน", n), ("profit_lost_fixed", "กำไรที่เสียไปแล้ว", n),
                                 ("profit_back_month", "กำไรที่เสีย/เดือน", n), ("short_avg", "ขาดเฉลี่ย (เดือน)"), ("normal_qty_avg", "ขายปกติ/เดือน")],
                            right=("sku", "sku_with_repeat", "sku_zero_stock", "lost_sales_month", "profit_lost_fixed", "profit_back_month",
                                   "short_avg", "normal_qty_avg"))
                    + '<div class="ic-muted" style="margin-top:8px">สูตร: กำไรที่เสียไปแล้ว = (เวลารอของ − ขายได้อีกกี่เดือน) × ขายปกติ × (ราคาขายจริง − ทุน) '
                      'และ กำไรที่เสียต่อเดือน = ขายปกติ × (ราคาขายจริง − ทุน)</div>'
                    + refill_top(m)
                    + plan(["จัดซื้อ: สั่งเติม A (#1) ทันที โดยเรียงตามกำไรที่เสียต่อเดือน ไม่ใช่ตามจำนวนชิ้น → อนุมัติ: หัวหน้าจัดซื้อ",
                            "ทีมสินค้า: สินค้าใหม่ (#4) ดูยอดช่วงเปิดตัวเทียบกับกลุ่ม ถ้าขายได้ระดับ A หรือ B ให้สั่งรอบสอง → อนุมัติ: ผู้จัดการหมวดสินค้า",
                            "Class C และ Dead ที่ของขาด (#3) ไม่ต้องเติม ขายแบบสั่งตามออเดอร์ เพื่อไม่ให้เงินจมเพิ่ม",
                            "วัดผลด้วย K2 (A ของขาด 14.2% → ไม่เกิน 7%) และ K4 (กำไรที่เสีย ฿0.67M → ไม่เกิน ฿0.40M ต่อเดือน)"])
                    + sql_file("sql/insights/inv_i2_stockout_money.sql", "SQL Insight IC-2"))
            title = "IC-2 ของขาดทำให้เสียกำไรเท่าไร และถ้าเติมจะได้คืนเท่าไร"
        elif no == 3:
            r3 = IC.insight(db, 3)
            if r3 and any(r["stock_all_m"] for r in r3):
                flow = [r for r in r3 if r["inflow_a_m"] is not None]
                last6, prev6 = flow[-6:], flow[-12:-6]
                ia, sa = sum(r["inflow_a_m"] for r in last6), sum(r["sold_a_m"] for r in last6)
                ip, sp = sum(r["inflow_a_m"] for r in prev6), sum(r["sold_a_m"] for r in prev6)
                f0, f1 = r3[0], r3[-1]
                body = (finding(f"6 เดือนล่าสุด ตัวขายดี (A) <b>รับเข้า ฿{ia:,.1f}M แต่ขายออกแค่ ฿{sa:,.1f}M</b> คือรับเข้ามากกว่าที่ขาย {ia / (sa or 1):,.2f} เท่า "
                                f"(6 เดือนก่อนหน้านั้น {ip / (sp or 1):,.2f} เท่า) สต็อก A {'เพิ่ม' if (f1['stock_a_m'] or 0) >= (f0['stock_a_m'] or 0) else 'เปลี่ยน'}จาก ฿{n(f0['stock_a_m'], 1)}M ({e(f0['ym'])}) เป็น ฿{n(f1['stock_a_m'], 1)}M ({e(f1['ym'])}) "
                                f"ตัวเลขรับเข้าเป็นค่าประมาณจากการเปลี่ยนแปลงของสต็อก และใช้เทียบกับยอดขายในช่วงเดียวกัน")
                        + line_svg(r3, ["stock_a_m", "inflow_a_m", "sold_a_m"], ["สต็อก A ต้นเดือน (฿M)", "A รับเข้าโดยประมาณ", "A ขายออกในเดือน"],
                                   ["var(--class-a)", "var(--class-c)", "var(--negative)"])
                        + table(r3, [("ym", "เดือน"), ("stock_all_m", "สต็อกทั้งหมด"), ("stock_a_m", "สต็อก A"), ("sold_all_m", "ขายออกทั้งหมด"),
                                     ("sold_a_m", "ขายออก A"), ("inflow_all_m", "รับเข้าทั้งหมด"), ("inflow_a_m", "รับเข้า A")],
                                right=("stock_all_m", "stock_a_m", "sold_all_m", "sold_a_m", "inflow_all_m", "inflow_a_m"))
                        + '<div class="ic-muted" style="margin-top:8px">หน่วยล้านบาท (ทุน) ประมาณการรับเข้า = สต็อกต้นเดือนถัดไป − สต็อกต้นเดือนนี้ + ขายออก การคืนหรือปรับยอดสต็อกอาจทำให้ค่าต่างจากยอดรับเข้าจริง</div>'
                        + plan(["จัดซื้อ: ดู \"รับเข้า ÷ ขายออก\" ของ Class A ทุกเดือน ถ้าเกิน 1.2 เท่าสองเดือนติดกัน ให้ทบทวนใบสั่งถัดไปก่อนเปิด",
                                "ก่อนเปิดใบสั่ง ดู \"ขายได้อีกกี่เดือน\" ของแต่ละตัว ถ้าเกินที่ต้องมีไปแล้ว 2 เดือน ให้งดสั่ง (#9)",
                                "อัปโหลดสต็อกสิ้นเดือนทุกเดือน แล้วติดตามผลในหน้า KPI"])
                        + sql_file("sql/insights/inv_i3_stock_month.sql", "SQL Insight IC-3"))
            else:
                body = '<div class="ic-info">ฐานข้อมูลนี้ไม่มีทุนต่อชิ้น จึงคิดมูลค่าไม่ได้</div>'
            title = "IC-3 มูลค่าสต็อกรายเดือน: ตอนยอดขายตก เรายังรับของเข้าต่อหรือไม่"
        else:
            lv = db.query("SELECT group_level, COUNT(*) AS n, SUM(CASE WHEN class_code IN ('A','B','C') THEN 1 ELSE 0 END) AS ranked "
                          "FROM inv_result WHERE month_no = ? GROUP BY group_level ORDER BY group_level", (m,))
            bt = [{"g": "2 ตัว", "before": 50, "after": 50, "rnd": 50}, {"g": "3-4 ตัว", "before": 65, "after": 78, "rnd": 50},
                  {"g": "5-9 ตัว", "before": 65, "after": 88, "rnd": 50}, {"g": "10 ตัวขึ้นไป", "before": 85, "after": 85, "rnd": 50}]
            sheet = db.one("SELECT COUNT(*) AS n, SUM(CASE WHEN r.class_code = p.blf_class THEN 1 ELSE 0 END) AS same FROM inv_result r "
                           "JOIN product p ON p.product_id = r.product_id WHERE r.month_no = ? AND r.class_code IN ('A','B','C') "
                           "AND p.blf_class IN ('A','B','C')", (m,))
            body = (finding("ถ้ากลุ่มที่ใช้เทียบมีสินค้าน้อย Class จะเพี้ยน เช่น กลุ่มที่มี 2 ตัว จะมีตัวหนึ่งได้ A เสมอ แม้ขายได้เดือนละชิ้น "
                            "เราทดสอบย้อนหลัง (ใช้ Class ของปีที่แล้วทายว่าปีนี้ยังขายดีไหม) แล้ว<b>ตั้งขั้นต่ำไว้ 10 ตัว</b> "
                            "ถ้ากลุ่มเล็กกว่านั้น ให้ขยายไปเทียบทั้งหมวดย่อย (MCH1) หรือหมวดใหญ่ (MCH2)")
                    + '<div class="ic-grid2"><div>'
                    + table(bt, [("g", "ขนาดกลุ่มที่ใช้เทียบ"), ("before", "ทายถูก แบบเดิม (%)"), ("after", "ทายถูก เมื่อรวมกลุ่ม (%)"), ("rnd", "ถ้าสุ่มเดา (%)")],
                            right=("before", "after", "rnd"))
                    + '<div class="ic-muted" style="margin-top:6px">ตรวจซ้ำได้ด้วยไฟล์ work/inventory_class/backtest_group_size.py</div></div><div>'
                    + table([{"lv": IC.LEVEL_TH.get(r["group_level"]), "n": r["n"], "ranked": r["ranked"]} for r in lv],
                            [("lv", "เดือนนี้ใช้กลุ่มเทียบแบบ"), ("n", "จำนวนสินค้า", n), ("ranked", "จัดเป็น A/B/C ได้", n)], right=("n", "ranked"))
                    + (f'<div class="ic-muted" style="margin-top:6px">เทียบกับ Class ในชีตบริษัท (ตาราง blf_class): ตรงกัน '
                       f'{n(100 * (sheet["same"] or 0) / (sheet["n"] or 1))}% จาก {n(sheet["n"])} ตัว</div>' if sheet and sheet["n"] else "")
                    + "</div></div>"
                    + plan(["ใช้ขั้นต่ำ 10 ตัวเป็นค่าเริ่มต้น (เกณฑ์ min_peer) แก้ได้ในหน้าจัดการข้อมูล",
                            "ทดสอบย้อนหลังซ้ำทุกไตรมาส ถ้ากลุ่ม 10 ตัวขึ้นไปทายถูกต่ำกว่า 80% ให้ทบทวนเกณฑ์ 51% และ 21%"])
                    + sql_file("sql/32_inv_calc.sql", "SQL ขั้น C (window function: SUM OVER PARTITION BY)"))
            title = "IC-4 กลุ่มที่ใช้เทียบเล็กเกินไปทำให้ Class เพี้ยน จึงต้องรวมกลุ่ม"
        own = {1: 1, 2: 2, 3: 3, 4: 0}[no]
        h_ins.value = wrap(card(title, body, f"ผู้นำเสนอ: {member(own)} · เดือนข้อมูล {no_to_ym(m)}") + py_box([IC.insight], "โค้ด Python ที่สั่งรันไฟล์ SQL"))
    ins_tabs.observe(lambda ch: safe(h_ins, r_ins), names="value")
    pages["ins"], renders["ins"] = W.VBox([ins_tabs, h_ins]), (lambda: safe(h_ins, r_ins))

    # ============================================================ หน้า: KPI
    h_kpi = W.HTML()

    def r_kpi():
        m = IC.current_month(db)
        rows = IC.kpi_board(db, m)
        for r in rows:
            if r["kpi_code"] == "K1":
                r["kpi_name"] = "มูลค่าของเกินรวมของกำลังเข้า (ทุน)"
            r["now"] = "-" if r["current"] is None else f'{r["current"]:,.2f}'
            r["res"] = ('<span class="ic-ok">ถึงเป้าแล้ว</span>' if r["ok"] else '<span class="ic-bad">ยังไม่ถึง</span>') if r["ok"] is not None else "-"
            r["dir"] = "ยิ่งน้อยยิ่งดี" if r["direction"] == "down" else "ยิ่งมากยิ่งดี"
        tiles = '<div class="ih-kpis k4">' + "".join(
            kpi(f'{r["kpi_code"]} · {r["kpi_name"]}', r["now"], f'ค่าตั้งต้น ({r["baseline_ym"]})<b>{n(r["baseline_value"], 2)}</b>',
                f'เป้าภายใน {r["due_ym"]}<b>{"≤" if r["direction"] == "down" else "≥"} {n(r["target_value"], 2)} {e(r["unit_th"])}</b>',
                "ok" if r["ok"] else "bad") for r in rows) + "</div>"
        hist = IC.insight(db, 4)
        h_kpi.value = wrap(
            tiles
            + card("วัดอะไร และทำไมตั้งเป้านี้", table(rows, [("kpi_code", "KPI"), ("kpi_name", "วัดอะไร", lambda v: f'<div style="min-width:110px">{e(v)}</div>'), ("dir", "ทิศทาง", nw),
                                                               ("baseline_value", "ค่าตั้งต้น", lambda v: n(v, 2)), ("target_value", "เป้า", lambda v: n(v, 2)),
                                                               ("due_ym", "ภายใน", nw), ("now", "ตอนนี้"), ("res", "ผล", lambda v: f'<span style="white-space:nowrap">{v}</span>'),
                                                               ("owner_team", "ผู้รับผิดชอบ", lambda v: f'<div style="min-width:72px">{e(v)}</div>'),
                                                               ("why_th", "ทำไมตั้งเป้านี้", lambda v: f'<div style="min-width:190px">{e(v)}</div>')],
                                                       right=("baseline_value", "target_value", "now")),
                   "ค่าตั้งต้นมาจากข้อมูลจริงเดือน ต.ค. 2569 ค่าตอนนี้คำนวณสดด้วย SQL แก้เป้าได้ในหน้าจัดการข้อมูล")
            + card("ติดตามรายเดือน", table(hist, [("ym", "เดือน"), ("sku", "จำนวนสินค้า", n), ("k1", "K1 ของเกินรวมกำลังเข้า ฿M"), ("k2", "K2 A ของขาด %"),
                                                   ("k3", "K3 พอดี %"), ("k4", "K4 กำไรที่เสีย ฿M/เดือน")], right=("sku", "k1", "k2", "k3", "k4"))
                   + '<div class="ic-muted" style="margin-top:6px">ทุกเดือนเมื่ออัปโหลดยอดขายและสต็อกสิ้นเดือน แล้วกดคำนวณ จะมีแถวใหม่ขึ้นที่นี่ '
                     '(ตาราง inv_result มีเดือนอยู่ใน Primary Key จึงไม่ทับเดือนเก่า)</div>', "แถวละ 1 เดือน")
            + sql_file("sql/insights/inv_i4_kpi_track.sql", "SQL ติดตาม KPI"))
    pages["kpi"], renders["kpi"] = W.VBox([h_kpi]), (lambda: safe(h_kpi, r_kpi))

    # ============================================================ หน้า: CRUD
    h_crud, m_crud = W.HTML(), W.HTML()
    WIDE = W.Layout(width="100%")
    DSTY = {"description_width": "92px"}
    t_pid = W.Text(description="รหัสสินค้า", placeholder="เช่น L031705", layout=WIDE, style=DSTY)
    t_owner = W.Text(description="คนรับงาน", placeholder="ชื่อคนรับงาน", layout=WIDE, style=DSTY)
    t_note = W.Text(description="หมายเหตุ", placeholder="ไม่ใส่ก็ได้", layout=WIDE, style=DSTY)
    t_add = btn("เพิ่มงาน (INSERT)", "ic-pri")
    e_info = W.HTML()
    e_month = W.Dropdown(description="เดือน", options=[], layout=WIDE, style=DSTY)
    e_pid = W.Text(description="รหัสสินค้า", layout=WIDE, style=DSTY)
    e_rule = W.Dropdown(description="action #", options=[], layout=WIDE, style=DSTY)
    e_state = W.Dropdown(description="สถานะ", options=IC.STATES, layout=WIDE, style=DSTY)
    e_owner = W.Text(description="คนรับงาน", layout=WIDE, style=DSTY)
    e_note = W.Text(description="หมายเหตุ", layout=WIDE, style=DSTY)
    e_save = btn("บันทึกการแก้ไข (UPDATE)", "ic-pri")
    d_info = W.HTML()
    d_btn = btn("ลบงานนี้ (DELETE)", "ic-danger")
    t_filter = W.Dropdown(options=["ทั้งหมด"] + IC.STATES, value="ทั้งหมด", description="ดูสถานะ", layout=W.Layout(width="190px"))

    def wmodal(title, hint, children):
        """pop-up แบบ widget (ช่องกรอกจริง) · เปิดจากไอคอนบนการ์ด ปิดด้วย ✕"""
        x = W.Button(description="✕", tooltip="ปิด", layout=W.Layout(width="34px", height="34px"))
        x.add_class("ic-wx")
        msg = W.HTML()
        head = W.HTML(value=f'<div class="ic-wm-title">{e(title)}</div><div class="ic-wm-hint">{e(hint)}</div>')
        box = W.VBox([W.HBox([head, x]), *children, msg])
        box.add_class("ic-wmbox")
        m = W.Box([box])
        m.add_class("ic-wmodal")
        m.layout.display = "none"
        x.on_click(lambda _: setattr(m.layout, "display", "none"))
        return m, msg
    mo_add, mm_add = wmodal("เพิ่มงาน (Create)", "ใส่รหัสสินค้า ระบบจะเลือก action ให้เองตามผล 3 Step · รหัสที่ไม่มีจริงระบบจะไม่ยอม",
                            [t_pid, t_owner, t_note, t_add])
    mo_edit, mm_edit = wmodal("แก้ไขงาน (Update)", "แก้ข้อมูลของงานที่เลือก แล้วกดบันทึก",
                              [e_info, e_pid, e_month, e_rule, e_state, e_owner, e_note, e_save])
    mo_del, mm_del = wmodal("ลบงาน (Delete)", "ตรวจรายละเอียดก่อนยืนยัน ระบบจะสำรองงานก่อนลบ",
                            [d_info, d_btn])
    modals = {"add": (mo_add, mm_add), "edit": (mo_edit, mm_edit), "del": (mo_del, mm_del)}

    selected = {"edit": None, "del": None}
    visible_task_ids = set()

    def open_modal(v):
        action, _, raw_id = v.partition(":")
        if action not in modals:
            return
        mo, mm = modals[action]
        mm.value = ""
        if action == "add":
            mo.layout.display = "flex"
            return
        if not raw_id.isdecimal() or int(raw_id) not in visible_task_ids:
            return
        log_id = int(raw_id)
        row = db.one("SELECT l.*, p.product_name FROM inv_action_log l JOIN product p ON p.product_id = l.product_id "
                     "WHERE l.log_id = ?", (log_id,))
        if not row:
            m_crud.value = wrap('<div class="ic-msg bad">ไม่พบงานที่เลือก งานอาจถูกลบแล้ว</div>')
            safe(h_crud, r_crud)
            return
        selected[action] = log_id
        if action == "edit":
            if not e_rule.options:
                e_rule.options = [(f"{r['rule_no']}. {r['action_th']}", int(r["rule_no"]))
                                  for r in db.query("SELECT rule_no, action_th FROM inv_action_rule ORDER BY rule_no")]
            if not e_month.options:
                e_month.options = [(r["ym"], int(r["month_no"]))
                                   for r in db.query("SELECT ym, month_no FROM calendar ORDER BY month_no DESC")]
            e_info.value = f'<div class="ic-wm-sum">#{log_id} · {e(row["product_name"] or "")}</div>'
            e_pid.value, e_month.value, e_rule.value = row["product_id"], int(row["month_no"]), int(row["rule_no"])
            e_state.value = row["task_state"] if row["task_state"] in IC.STATES else IC.STATES[0]
            e_owner.value, e_note.value = row["owner_name"] or "", row["note"] or ""
        else:
            d_info.value = (f'<div class="ic-wm-sum"><b>#{log_id} · {e(row["product_id"])}</b> {e(row["product_name"] or "")}<br>'
                            f'{no_to_ym(row["month_no"])} · {e(row["task_state"])} · {e(row["owner_name"] or "-")}<br>'
                            f'{e(row["note"] or "-")}</div>')
        mo.layout.display = "flex"
    hooks["cm"] = open_modal

    def r_crud():
        rows = IC.task_list(db, t_filter.value)
        visible_task_ids.clear()
        visible_task_ids.update(int(r["log_id"]) for r in rows)
        for r in rows:
            r["ym"] = no_to_ym(r["month_no"])
            r["task_check"] = int(r["log_id"])
        rules = db.query("SELECT rule_no, inv_status, product_status, class_list, action_th, owner_team, approver, kpi_code "
                         "FROM inv_action_rule ORDER BY rule_no")
        sv = ('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.9" '
              'stroke-linecap="round" stroke-linejoin="round">')
        i_add = sv + '<path d="M12 5v14M5 12h14"/></svg>'
        i_edit = sv + '<path d="M4 20h4L19 9l-4-4L4 16v4z"/><path d="M13.5 6.5l4 4"/></svg>'
        i_del = sv + '<path d="M4 7h16M9 7V4.5h6V7M6.5 7l1 13h9l1-13M10 11v6M14 11v6"/></svg>'
        i_max = sv + '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/></svg>'
        max_js = ("var c=this.closest('.ih-card');var on=!c.classList.contains('ic-max');c.classList.toggle('ic-max',on);"
                  "this.title=on?'ย่อกลับ':'ขยายเต็มหน้า';")

        def tb(title, svg, js, kind="", requires_row=False):
            disabled = " data-task-action disabled" if requires_row else ""
            return (f'<button type="button" class="ic-tbtn {kind}" title="{e(title)}" aria-label="{e(title)}"'
                    f'{disabled} onclick="{html.escape(js)}">{svg}</button>')

        def row_action(action):
            return ("var row=this.closest('.ih-card').querySelector('.ic-task-check:checked');if(!row)return;"
                    + busjs(f"cm:{action}:", "+row.value"))

        def row_check(log_id):
            js = ("var c=this.closest('.ih-card');"
                  "if(this.checked){c.querySelectorAll('.ic-task-check:checked').forEach(x=>{if(x!==this)x.checked=false;});}"
                  "var picked=this.checked;c.querySelectorAll('[data-task-action]').forEach(b=>b.disabled=!picked);")
            return (f'<input type="checkbox" class="ic-task-check" value="{log_id}" aria-label="งาน #{log_id}" '
                    f'onchange="{html.escape(js)}">')

        def state_chip(s):
            k_ = {"กำลังทำ": "doing", "รอทำ": "todo", "เสร็จ": "done", "ไม่ทำ": "skip"}.get(s, "todo")
            return f'<span class="ic-st {k_}">{e(s or "-")}</span>'

        tools = (tb("เพิ่มงาน", i_add, busjs("cm:add"), "add")
                 + tb("แก้ไขงาน (ทุกช่อง)", i_edit, row_action("edit"), requires_row=True)
                 + tb("ลบงาน", i_del, row_action("del"), "del", requires_row=True)
                 + tb("ขยายเต็มหน้า", i_max, max_js))
        task_card = card(f"งานที่สั่งให้ทีมทำ ({len(rows)} งาน)",
                         (table(rows, [("task_check", "", row_check), ("log_id", "#"), ("product_id", "รหัส"), ("product_name", "ชื่อ", lambda v: e((v or "")[:40])),
                                       ("ym", "เดือน"), ("rule_no", "action"), ("action_th", "ต้องทำอะไร"), ("approver", "คนอนุมัติ"),
                                       ("task_state", "สถานะ", state_chip), ("owner_name", "คนรับ"), ("note", "หมายเหตุ"), ("updated_at", "แก้ล่าสุด"),
                                       ("inv_now", "สต็อกตอนนี้", chip)])
                          if rows else '<div class="ic-muted">ยังไม่มีงาน กดไอคอน + มุมขวาบนเพื่อเพิ่มงาน</div>'),
                         code="crud-task", tools=tools)
        rule_card = card("ใครทำ ใครอนุมัติ (ตาราง inv_action_rule เป็นข้อเสนอของกลุ่ม)",
                         table(rules, [("rule_no", "#"), ("inv_status", "สต็อก", chip), ("product_status", "สินค้า"), ("class_list", "Class"),
                                       ("action_th", "ต้องทำอะไร"), ("owner_team", "คนทำ"), ("approver", "คนอนุมัติ"), ("kpi_code", "วัดผลด้วย")]),
                         "หลักคิด: งานที่ใช้เงินเพิ่ม (สั่งของ) ให้หัวหน้าจัดซื้ออนุมัติ ลดราคาให้ผู้จัดการการตลาด เปลี่ยนสถานะสินค้าให้ผู้จัดการหมวด "
                         "ส่วนตัดจำหน่ายหรือเปิดขายใหม่ที่กระทบงบ ให้ผู้บริหารอนุมัติ", code="crud-rule")
        # ตารางคนทำ/คนอนุมัติ ซ่อนในไอคอน กดแล้วเปิดเป็น pop-up (ปิดด้วย ✕ หรือคลิกพื้นหลัง)
        hide = "this.closest('.ic-modal').style.display='none'"
        bg_close = "if(event.target===this)this.style.display='none'"
        open_js = "var m=this.closest('.ih-in').querySelector('.ic-pop-rule');if(m)m.style.display='flex';"
        svg_book = ('<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
                    '<path d="M2 5.5A2.5 2.5 0 0 1 4.5 3H10a2 2 0 0 1 2 2v14a1.5 1.5 0 0 0-1.5-1.5H4.5A2.5 2.5 0 0 1 2 15V5.5z"/>'
                    '<path d="M22 5.5A2.5 2.5 0 0 0 19.5 3H14a2 2 0 0 0-2 2v14a1.5 1.5 0 0 1 1.5-1.5h6A2.5 2.5 0 0 0 22 15V5.5z"/></svg>')
        h_crud.value = wrap(
            task_card
            + f'<div class="ic-ibar" style="margin-top:10px"><button type="button" class="ic-ibtn" title="ใครทำ ใครอนุมัติ" aria-label="ใครทำ ใครอนุมัติ" '
              f'onclick="{html.escape(open_js)}">{svg_book}</button></div>'
            + f'<div class="ic-modal ic-pop-rule" style="display:none" onclick="{html.escape(bg_close)}">'
              f'<div class="ic-mbox"><button class="ic-x" title="ปิด" onclick="{html.escape(hide)}">✕</button>{rule_card}</div></div>')

    def crud_do(fn, ok, where):
        """รันคำสั่ง แล้วแสดงแถบเขียว (สำเร็จ) หรือแดง (ไม่สำเร็จ) · where = pop-up ที่กดมา: สำเร็จแล้วปิด ไม่สำเร็จแสดงในนั้น"""
        db.start_trace()
        try:
            fn()
            tr = db.stop_trace()
            sql = "\n".join(f"{s_.strip()};   -- ค่า: {p_}" for s_, p_ in tr)
            m_crud.value = wrap(f'<div class="ic-msg">✓ {e(ok)}</div>' + code_box("คำสั่ง SQL ที่รันจริงเมื่อกี้", sql))
            modals[where][0].layout.display = "none"
            safe(h_crud, r_crud)
        except Exception as ex:  # noqa: BLE001
            db.stop_trace()
            try:
                db.conn.rollback()
            except Exception:  # noqa: BLE001
                pass
            msg = str(ex)
            if "foreign key" in msg.lower():
                msg = "Foreign Key ไม่ยอม: ไม่มีรหัสนี้ในตารางแม่ · " + msg
            bad = wrap(f'<div class="ic-msg bad">ไม่สำเร็จ · {e(type(ex).__name__)}: {e(msg)}</div>')
            modals[where][1].value = bad

    t_add.on_click(lambda _: crud_do(lambda: IC.task_create(db, t_pid.value, t_owner.value, t_note.value),
                                     f"เพิ่มงาน {t_pid.value.strip()} แล้ว", "add"))
    e_save.on_click(lambda _: crud_do(
        lambda: IC.task_edit(db, selected["edit"], e_pid.value, e_rule.value, e_state.value,
                             e_owner.value, e_note.value, month=e_month.value),
        f"แก้ไขงาน #{selected['edit']} แล้ว", "edit"))
    d_btn.on_click(lambda _: crud_do(lambda: IC.task_delete(db, selected["del"]),
                                    f"ลบงาน #{selected['del']} แล้ว · สำรองแถวที่ลบไว้ในไฟล์ backup/deleted_rows.txt", "del"))
    t_filter.observe(lambda ch: safe(h_crud, r_crud), names="value")
    pages["crud"] = W.VBox([m_crud, form([t_filter]), h_crud, mo_add, mo_edit, mo_del])
    renders["crud"] = lambda: safe(h_crud, r_crud)

    # ============================================================ หน้า: ค้นสินค้า (พิมพ์แล้วกรองทันที · กดแถวเพื่อดูรายละเอียด)
    p_txt = W.Text(placeholder="พิมพ์รหัสหรือชื่อสินค้า ตารางจะกรองทันที", continuous_update=True, layout=W.Layout(width="320px"))
    p_inv = W.Dropdown(options=[("สต็อก: ทั้งหมด", "")] + [(INV_TH[k], k) for k in INV_TH], layout=W.Layout(width="170px"))
    p_cls = W.Dropdown(options=[("Class: ทั้งหมด", "")] + [(c, c) for c in IC.CLASS_ORDER], layout=W.Layout(width="150px"))
    h_prod, h_one = W.HTML(), W.HTML()
    pst = {"pid": None}

    def r_prod():
        m = IC.current_month(db)
        rows = IC.products(db, m, p_inv.value, None, p_cls.value, None, p_txt.value.strip(), limit=40)
        body = ""
        for r in rows:
            on = " class=\"sel\"" if r["product_id"] == pst["pid"] else ""
            body += (f'<tr{on} {click("pp:" + r["product_id"])}><td>{thumb(r["product_id"], r["product_name"], 40)}</td>'
                     f'<td class="ih-num">{e(r["product_id"])}</td><td>{e((r["product_name"] or "")[:40])}</td><td>{e(r["mch1_name"])}</td>'
                     f'<td>{cls(r["class_code"])}</td><td>{chip(r["inv_status"])}</td><td class="r">{n(r["trim_qty"], 1)}</td>'
                     f'<td class="r">{n(r["stock_qty"])}</td><td class="r">{n(r["repeat_qty"])}</td>'
                     f'<td class="r">{"ไม่มียอด" if r["cover_month"] is None else n(r["cover_month"], 1)}</td>'
                     f'<td class="r">{n(r["excess_coi"]) if r["excess_coi"] else "-"}</td>'
                     f'<td class="r">{n(r["profit_restock"]) if r["profit_restock"] else "-"}</td></tr>')
        tbl = (f'<div class="ic-scroll"><table class="ih-table ic-click ic-ptab"><thead><tr><th></th><th>รหัส</th><th>ชื่อ</th><th>หมวด</th>'
               f'<th>Class</th><th>สต็อก</th><th class="r">ขาย/เดือน</th><th class="r">คงเหลือ</th><th class="r">กำลังมา</th>'
               f'<th class="r">ขายได้อีก (เดือน)</th><th class="r">ของเกินรวมกำลังเข้า ฿</th><th class="r">กำไรที่เสีย/เดือน</th></tr></thead><tbody>{body}</tbody></table></div>'
               if rows else '<div class="ic-muted">ไม่พบสินค้าที่ตรงกับคำค้น</div>')
        h_prod.value = wrap(card(f"ผลค้นหา {len(rows)} ตัว" + (" (แสดง 40 ตัวแรก เรียงตามเงินของเกินและกำไรที่เสีย)" if len(rows) == 40 else ""),
                                 tbl, "กดแถวเพื่อเปิดรายละเอียด แล้วกดรูปเพื่อขยาย"))

    def r_one():
        pid = pst["pid"]
        if not pid:
            h_one.value = ""
            return
        h_one.value = pop(pid, r_one_body(pid))

    def pop(pid, inner):
        """หน้าต่างลอย (pop-up) · ปิดได้ทั้งปุ่ม × / กดพื้นหลัง / กด Esc"""
        close = "this.closest('.ic-modal').style.display='none';" + busjs("pc:")
        bg = "if(event.target===this){" + close.replace("this.closest('.ic-modal')", "this") + "}"
        esc = ("if(!window.__icEsc){window.__icEsc=1;document.addEventListener('keydown',function(ev){if(ev.key==='Escape'){"
               "var m=document.querySelector('.ic-modal:not([style*=none]) .ic-x');if(m)m.click();}});}")
        return wrap(f'<div class="ic-modal" onclick="{html.escape(bg)}"><div class="ic-mbox" data-code="prod-one">'
                    f'<button class="ic-x" title="ปิด (Esc)" onclick="{html.escape(close)}">✕</button>{inner}</div>'
                    f'<img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" style="display:none" onerror="{html.escape(esc)}"></div>')

    def r_one_body(pid):
        latest = IC.current_month(db)
        m = pst.get("month") or latest
        r = db.one("SELECT r.*, p.product_name, c.mch1_name, c.mch2_name, a.action_th, a.owner_team, a.approver "
                   f", {IC.INCOMING_COST_SQL} AS incoming_cost, {IC.WAREHOUSE_EXCESS_SQL} AS warehouse_excess "
                   "FROM inv_result r JOIN product p ON p.product_id = r.product_id JOIN category c ON c.mch_code = p.mch_code "
                   "JOIN inv_action_rule a ON a.rule_no = r.rule_no WHERE r.product_id = ? AND r.month_no = ?", (pid, m))
        if not r:
            return card("ไม่พบข้อมูล", f'<div class="ic-muted">ไม่มี {e(pid)} ในผลเดือน {no_to_ym(m)}</div>')
        sales = db.query("SELECT c.ym, COALESCE(s.qty, 0) AS qty FROM calendar c LEFT JOIN sales_month s ON s.month_no = c.month_no "
                         "AND s.product_id = ? WHERE c.month_no BETWEEN ? AND ? ORDER BY c.month_no", (pid, m - 11, m))
        ss_ = max(0.0, float(r['need_month'] or 0) - float(r['lead_month'] or 0))
        why = (f"ขายปกติเดือนละ {n(r['trim_qty'], 1)} ชิ้น มีของ {n(r['stock_qty'])} ชิ้น "
               f"{'กำลังมาอีก ' + n(r['repeat_qty']) + ' ชิ้น ' if r['repeat_qty'] else 'ไม่มีของกำลังมา '}"
               f"เมื่อรวมของกำลังเข้า ขายได้อีก {'ไม่คำนวณเป็นเดือน (ยอดขายปกติเป็นศูนย์)' if r['cover_month'] is None else n(r['cover_month'], 1) + ' เดือน'} "
               f"{'แต่ควรมีแค่' if (r['cover_month'] or 0) > (r['need_month'] or 0) else 'แต่ต้องมีอย่างน้อย'} {n(r['need_month'], 1)} เดือน "
               f"(รอของ {n(r['lead_month'], 1)} เดือน{' + ของเผื่อ ' + n(ss_, 1) + ' เดือน' if ss_ else ''}) "
               f"<b>จึงเป็น{e(INV_TH.get(r['inv_status']))}</b>")
        big = photo_src(pid, 480)
        pic = (f'<img class="ic-pic" src="{big}" loading="lazy" referrerpolicy="no-referrer" title="กดเพื่อขยาย / ย่อ" '
               f'onclick="this.classList.toggle(\'big\')">' if big else thumb(pid, r["product_name"], 200))
        return (card(f"{r['product_id']} · {r['product_name']}", (
            f'<div class="ic-one"><div class="ic-onepic">{pic}<div class="ic-muted" style="text-align:center;margin-top:4px">'
            f'{"กดรูปเพื่อขยาย" if big else "ยังไม่มีรูป"}</div></div><div>'
            f'<div style="display:flex;gap:8px;align-items:center;margin-bottom:10px;flex-wrap:wrap">{chip(r["inv_status"])} {cls(r["class_code"])} '
            f'<span class="ih-chip transit">{e(r["product_status"])}</span><span class="ic-muted">{e(r["mch2_name"])} › {e(r["mch1_name"])} · '
            f'เทียบยอดกับ{e(IC.LEVEL_TH.get(r["group_level"]))}</span></div>'
            + finding(why) + '<div class="ic-grid2"><div>'
            + table([{"k": "ทำไมได้ Class นี้", "v": f"{CLS_WHY.get(r['class_code'], '')} ขายได้ {r['sold_months']} จาก 12 เดือน ({DEMAND_TH.get(r['demand'], r['demand'])})"},
                     {"k": "มูลค่าสต็อกในคลัง (ทุน)", "v": "฿" + n(r["coi_stock"])},
                     {"k": "มูลค่าของกำลังเข้า (ทุน)", "v": "฿" + n(r["incoming_cost"])},
                     {"k": "ของเกินรวมกำลังเข้า (ทุน)", "v": "฿" + n(r["excess_coi"])},
                     {"k": "เกินในคลัง / ส่วนเกินจากของกำลังเข้า", "v": f'฿{n(r["warehouse_excess"])} / ฿{n(r["excess_coi"] - r["warehouse_excess"])}'},
                     {"k": "ราคาขายจริงเฉลี่ย / กำไรต่อชิ้น", "v": f"฿{n(r['unit_price_real'])} / ฿{n(r['unit_profit'])}"},
                     {"k": "กำไรที่เสียต่อเดือน (ถ้าของขาด)", "v": ("฿" + n(r["profit_restock"])) if r["profit_restock"] else "ไม่มี (ของไม่ขาด)"},
                     {"k": "ต้องทำอะไร", "v": f"#{r['rule_no']} {r['action_th']}"},
                     {"k": "คนทำ → คนอนุมัติ", "v": f"{r['owner_team']} → {r['approver']}"}], [("k", ""), ("v", "", wraptxt)])
            + (quick_box(r) if m == latest else '<div class="ic-muted">ข้อมูลย้อนหลัง ใช้ดูผลของเดือนที่เลือก</div>')
            + '</div><div><div class="ic-muted">ยอดขาย 12 เดือน (ชิ้น)</div>' + bars_svg(sales, "qty") + "</div></div></div></div>"),
            f"เดือนข้อมูล {no_to_ym(m)}"))

    def quick_box(r):
        """กล่องบันทึกเร็ว: รู้แล้วว่าต้องทำอะไร → ใส่ตัวเลขแล้วกดยืนยัน (เก็บเป็นงานใน inv_action_log)"""
        pid, no = r["product_id"], int(r["rule_no"])
        kind = next((k for k, nos in QUICK_KIND.items() if no in nos), "ack")
        need = float(r["need_month"] or 0) * float(r["trim_qty"] or 0) - float(r["stock_qty"] or 0) - float(r["repeat_qty"] or 0)
        sug = int(math.ceil(need)) if need > 0 else 0
        send = (f"var b=this.closest('.ic-act'),q=b.querySelector('[name=q]'),t=b.querySelector('[name=t]');"
                f"var i=document.querySelector('.ih-bus-{bus_id} input');"
                f"if(i){{i.value='act:'+{json.dumps(pid)}+';{kind};'+encodeURIComponent(q?q.value:'')+';'+encodeURIComponent(t?t.value:'')+'|'+Date.now();"
                f"i.dispatchEvent(new Event('input',{{bubbles:true}}));}}")
        btn_ = lambda lb: f'<button class="ic-actb" onclick="{html.escape(send)}">{lb}</button>'
        note = '<input name="t" class="ic-acti" style="flex:1 1 140px" maxlength="200" placeholder="หมายเหตุ (ไม่ใส่ก็ได้)">'
        if kind == "order":
            hint = f"แนะนำประมาณ {n(sug)} ชิ้น ให้พอขายถึงรอบของถัดไป" if sug else "ตอนนี้ของพอแล้ว ถ้าสั่งเพิ่มให้ใส่จำนวนจริง"
            body = (f'<label>สั่งซื้อแล้วกี่ชิ้น</label><input name="q" type="number" min="1" step="1" class="ic-acti" style="width:90px" '
                    f'value="{sug or ""}">{note}{btn_("ยืนยันสั่งซื้อ")}</div><div class="ic-muted" style="margin-top:4px">{hint}')
        elif kind == "clear":
            body = (f'<label>จะระบายกี่ชิ้น</label><input name="q" type="number" min="1" step="1" class="ic-acti" style="width:90px" '
                    f'placeholder="{n(r["stock_qty"])}">'
                    + note.replace("หมายเหตุ (ไม่ใส่ก็ได้)", "วิธี เช่น ลด 30% / ย้ายไปสาขา…") + btn_("ยืนยันเริ่มระบาย"))
        elif kind == "hold":
            body = note + btn_("ยืนยันงดสั่ง")
        else:
            body = note + btn_("รับทราบ ทำตามนี้")
        past = IC.task_of(db, pid)
        hist = "".join(f'<div>· {e(str(t["updated_at"])[:10])} {e(t["note"] or "")} <span class="ic-muted">({e(t["task_state"])})</span></div>'
                       for t in past)
        msg = ""
        if pst.get("msg"):
            ok, tx = pst["msg"]
            msg = f'<div class="ic-msg{"" if ok else " bad"}" style="margin-top:6px">{"✓ " if ok else ""}{e(tx)}</div>'
        # ไม่แสดงป้ายแคปซูล "✓ เสร็จสิ้น" ด้านบนกล่องเมื่อบันทึกแล้ว
        head_ = "" if past else '<div class="ic-acth">บันทึกว่าทำแล้ว</div>'
        return (f'<div class="ic-act">{head_}<div class="ic-actrow">{body}</div>{msg}'
                + (f'<div class="ic-acthist">{hist}</div>' if hist else "")
                + '<div class="ic-muted" style="margin-top:4px">เก็บเป็นงานในตาราง inv_action_log ดู/แก้ได้ที่หน้าจัดการสินค้า '
                  'ตัวเลขวิเคราะห์จะเปลี่ยนเมื่ออัปโหลดใบสั่งซื้อหรือสต็อกเดือนถัดไป</div></div>')

    def do_act(v):
        from urllib.parse import unquote
        pid, kind, q, t = (v.split(";") + ["", "", "", ""])[:4]
        try:
            no = IC.task_quick(db, pid, kind, unquote(q), unquote(t))
            pst["msg"] = (True, f"เสร็จสิ้น · บันทึกเป็นงานเลขที่ {no}")
            done.discard("crud")
            notif["crud"] = notif.get("crud", 0) + 1       # เด้งเลขแดงที่เมนู "จัดการสินค้า" จนกว่าจะเปิดหน้านั้น
            set_badge("crud")
        except Exception as ex:  # noqa: BLE001
            pst["msg"] = (False, str(ex))
        pst["pid"] = pid
        safe(h_one, r_one)
    act_ref["fn"] = do_act

    def pick_product(pid, month=None):
        pst["pid"], pst["msg"], pst["month"] = pid, None, month
        safe(h_one, r_one)
        if "prod" in done:
            safe(h_prod, r_prod)

    def close_product():
        pst["pid"] = None
        h_one.value = ""
        if "prod" in done:
            safe(h_prod, r_prod)
    close_ref["fn"] = close_product

    def open_product_(pid, month):          # กดสินค้าจากหน้าไหนก็ได้ → เด้ง pop-up ในหน้านั้นเลย
        pick_product(pid, month)
    open_ref["fn"] = open_product_
    pick_ref["fn"] = pick_product
    for w_ in (p_txt, p_inv, p_cls):
        w_.observe(lambda ch: None if hold["busy"] else safe(h_prod, r_prod), names="value")
    pages["prod"] = W.VBox([form([p_txt, p_inv, p_cls]), h_prod])
    renders["prod"] = lambda: safe(h_prod, r_prod)

    # ============================================================ หน้า: อัปโหลด
    u_prod = W.FileUpload(accept=".csv", multiple=False, description="1) สินค้าใหม่ (ถ้ามี)")
    u_sales = W.FileUpload(accept=".csv", multiple=False, description="2) ยอดขายเดือนใหม่")
    u_stock = W.FileUpload(accept=".csv", multiple=False, description="3) สต็อกสิ้นเดือน")
    u_ord = W.FileUpload(accept=".csv", multiple=False, description="4) ใบสั่งซื้อ Repeat")
    u_rep = W.FileUpload(accept=".csv", multiple=False, description="5) ของกำลังมาแบบสรุป (ไม่บังคับ)")
    for u in (u_prod, u_sales, u_stock, u_ord, u_rep):
        u.icon = ""
        u.layout = W.Layout(width="auto")
    u_ym = W.Text(placeholder="เดือนสต็อก เช่น 2026-11 (ว่าง = ดูจาก updated_at)", layout=W.Layout(width="320px"))
    u_go, c_go = btn("นำเข้าไฟล์ที่เลือก", "ic-pri"), btn("คำนวณ 3 Stepใหม่")
    h_up, m_up = W.HTML(), W.HTML()

    def files_of(v):
        items = list(v.values()) if isinstance(v, dict) else list(v or [])
        return [((f.get("name") or f.get("metadata", {}).get("name", "")), bytes(f["content"])) for f in items]

    def r_up():
        sm = IC.latest_sales_month(db)
        st_ = db.query("SELECT month_no, COUNT(*) AS n, SUM(repeat_qty) AS rep FROM inv_stock_month GROUP BY month_no ORDER BY month_no")
        links = []
        for nm in ("inv_product_template.csv", "sales_month.csv", "inv_stock_template.csv", "inv_order_template.csv", "inv_repeat_template.csv"):
            f = path("data_templates", nm)
            if os.path.exists(f):
                links.append(f'<a download="{nm}" href="data:text/csv;base64,{base64.b64encode(open(f, "rb").read()).decode()}">{nm}</a>')
        h_up.value = wrap(card("อัปโหลดข้อมูลเดือนใหม่ แล้วคำนวณ", (
            f'<div class="ic-muted">ยอดขายล่าสุดในฐาน: <b>{e(no_to_ym(sm) if sm else "-")}</b> · สต็อกสิ้นเดือนที่มี: '
            + (f'{len(st_)} เดือน ({no_to_ym(st_[0]["month_no"])} ถึง {no_to_ym(st_[-1]["month_no"])}) · เดือนล่าสุด {n(st_[-1]["n"])} ตัว '
               f'กำลังมา {n(st_[-1]["rep"])} ชิ้น' if st_ else "-") + "</div>"
            + plan(["<b>สินค้าใหม่</b> (ถ้ามี) ไฟล์ inv_product_template.csv มีคอลัมน์ product_id, product_name, mch_code (หมวด), status "
                    "(ACTIVE / Discontinued / Clearance), price, lead_time_month (รอของกี่เดือน), blf_class (สินค้าใหม่ใส่ N), first_in (เดือนที่รับเข้าครั้งแรก) "
                    "รหัสใหม่จะถูกเพิ่ม รหัสเดิมจะแก้เป็นค่าใหม่ เช่น เปลี่ยนสถานะเป็น Discontinued",
                    "<b>ยอดขายเดือนใหม่</b> (เช่น พ.ย.) ไฟล์ sales_month.csv มีคอลัมน์ product_id, ym, qty, sales_baht ... ข้อมูลจะต่อท้ายของเดิม ถ้าแถวซ้ำจะแก้เป็นค่าใหม่",
                    "<b>สต็อกสิ้นเดือน</b> มีคอลัมน์ product_id, stock_qty (คงคลังหักของติดจอง), reserved_qty, display_qty, coi (ทุนต่อชิ้น), updated_at",
                    "<b>ใบสั่งซื้อ Repeat</b> 1 แถวต่อ 1 รอบสั่ง มีคอลัมน์ product_id, order_qty, first_eta (วันกำหนดถึง), received_date (วันรับจริง ว่าง = ยังไม่เข้า) "
                    "ระบบรวมรอบที่ยังไม่เข้าเป็น <b>ของกำลังมา</b> ให้เอง ถ้ามีไฟล์สรุปของกำลังมา (5) ระบบจะใช้ไฟล์สรุปแทน",
                    "กด <b>คำนวณ 3 Stepใหม่</b> ผลแต่ละเดือนเก็บแยกกัน ดูความเปลี่ยนแปลงได้ในหน้า KPI"], "ขั้นตอน")
            + plan(["ใส่สินค้าใหม่ด้วยไฟล์ (1) ถ้าหมวดยังไม่มีในระบบ ระบบจะไม่รับและบอกแถวที่ผิด",
                    "สินค้าใหม่ที่ยังไม่มีของ ไม่ต้องใส่สต็อก ถ้าสั่งแล้วให้ใส่ในใบสั่งซื้อ (4) จะนับเป็นของกำลังมา ถ้ามีของแล้วใส่ในสต็อก (3) พร้อมทุนต่อชิ้น",
                    "กดคำนวณ สินค้าที่รับเข้ายังไม่ถึง 6 เดือนจะได้ <b>Class New</b> ยังไม่ถูกจัด A/B/C แต่เทียบยอดกับสินค้าหมวดเดียวกันให้เห็นว่าเปิดตัวดีไหม",
                    "ครบ 6 เดือนระบบจะจัด A / B / C ให้เองในรอบคำนวณถัดไป"], "มีสินค้าใหม่ ต้องทำอย่างไร")
            + '<div class="ic-muted" style="margin-top:8px">ก่อนนำเข้า ระบบตรวจว่าคอลัมน์ครบ ตัวเลขถูกต้อง และรหัสสินค้ามีจริง (รหัสที่ไม่มีจะข้ามและแจ้งจำนวน) '
              'สต็อกติดลบจะแยกไว้เป็น "ต้องตรวจข้อมูล" และเก็บสำเนาไฟล์สต็อกไว้ใน data/raw_private/inventory</div>'
            + f'<div style="margin-top:8px;font-size:12px">แบบฟอร์ม: {" · ".join(links)}</div>')))

    def do_upload(_):
        msgs = []
        try:
            pf = files_of(u_prod.value)
            if pf:
                r = IC.load_products(db, IC.read_csv(pf[0][1]))
                msgs.append(f'สินค้า: เพิ่มใหม่ {n(r["new"])} ตัว · แก้ข้อมูล {n(r["updated"])} ตัว')
            fs = files_of(u_sales.value)
            if fs:
                import tempfile
                from modules import importer as imp
                tmp = tempfile.mkdtemp(prefix="ic_month_")
                with open(os.path.join(tmp, "sales_month.csv"), "wb") as fh:
                    fh.write(fs[0][1])
                cnt = imp.import_folder(db, tmp, replace=False)
                msgs.append(f'ยอดขาย: นำเข้า {n(cnt.get("sales_month", 0))} แถว · ยอดขายล่าสุดตอนนี้ {no_to_ym(IC.latest_sales_month(db))}')
            of = files_of(u_ord.value)
            if of:
                r = IC.load_orders(db, IC.read_csv(of[0][1]))
                msgs.append(f'ใบสั่งซื้อ: {n(r["rows"])} รอบ · ยังไม่เข้า {n(r["open_qty"])} ชิ้น · ข้ามรหัสที่ไม่มี {n(r["skipped"])}')
            st_ = files_of(u_stock.value)
            rp = files_of(u_rep.value)
            if rp and not st_:
                raise ValueError("ไฟล์ของกำลังมาแบบสรุป ต้องอัปโหลดคู่กับสต็อกสิ้นเดือน")
            if st_:
                r = IC.load_stock(db, IC.read_csv(st_[0][1]), IC.read_csv(rp[0][1]) if rp else None, u_ym.value.strip() or None, save_copy=True)
                msgs.append(f'สต็อก {r["ym"]}: {n(r["rows"])} สินค้า · ของกำลังมา {n(r["repeat_qty"])} ชิ้น (จาก{r["repeat_src"]}) · '
                            f'ข้ามรหัสที่ไม่มี {n(r["skipped"])} · สต็อกติดลบ {r["negative"]}')
            if not msgs:
                raise ValueError("ยังไม่ได้เลือกไฟล์")
            m_up.value = wrap('<div class="ic-msg">✓ ' + "<br>✓ ".join(e(x) for x in msgs) + '<br>ต่อไป: กด "คำนวณ 3 Stepใหม่"</div>')
            safe(h_up, r_up)
        except Exception as ex:  # noqa: BLE001
            m_up.value = wrap(f'<div class="ic-msg bad">นำเข้าไม่สำเร็จ: {e(ex)}</div>')

    def do_calc(_):
        try:
            r = IC.run(db)
            done.clear()
            done.add("up")
            m_up.value = wrap(f'<div class="ic-msg">✓ คำนวณแล้ว เดือน {e(r["month"])} · {n(r["products"])} สินค้า · '
                              f'สต็อกจาก{"ไฟล์สิ้นเดือน" if r["stock_from_file"] else "สต็อกวันนี้"}</div>')
        except Exception as ex:  # noqa: BLE001
            m_up.value = wrap(f'<div class="ic-msg bad">คำนวณไม่สำเร็จ: {e(ex)}</div>')
    u_go.on_click(do_upload)
    c_go.on_click(do_calc)
    pages["up"] = W.VBox([h_up, form([u_prod, u_sales, u_stock, u_ord, u_rep]), form([u_ym, u_go, c_go]), m_up])
    renders["up"] = lambda: safe(h_up, r_up)

    # ============================================================ หน้า: เกณฑ์ & คำศัพท์
    h_rule = W.HTML()

    def r_rule():
        rows = db.query("SELECT setting_key, setting_value, unit_th, label_th, why_th FROM inv_setting "
                        "WHERE setting_key <> 'as_of_month_no' ORDER BY setting_key")
        gl = [("ของขาด (Stock Out)", "ของที่มีรวมกับของกำลังมา ขายได้ไม่ถึงตอนที่ของรอบใหม่จะมาถึง"),
              ("พอดี (Balanced)", "มีพอขายจนของรอบใหม่มาถึง และเกินจากนั้นไม่เกิน 2 เดือน"),
              ("ของเกิน (Over Stock)", "มูลค่าของเกินคิดจากคงคลังบวกของกำลังเข้า หักจำนวนที่ควรมีตามเพดานของแต่ละรุ่น"),
              ("ไม่เคลื่อนไหว (Inactive)", "สินค้า Discontinued ที่ไม่มียอดขาย และไม่มีของ จึงไม่ต้องทำอะไร"),
              ("ขายปกติต่อเดือน", "ค่าเฉลี่ย 12 เดือน หลังตัดเดือนที่ยอดสูงหรือต่ำผิดปกติออก (กันยอดโปรเจกต์ก้อนใหญ่)"),
              ("ขายได้อีกกี่เดือน", "(สต็อก + ของกำลังมา) ÷ ขายปกติต่อเดือน (ในระบบเดิมเรียก Cover)"),
              ("ต้องมีพอขายกี่เดือน", "เวลารอของ (Lead Time ตั้งแต่สั่งจนของเข้าคลัง) + ของเผื่อ (A 1.5 เดือน B 1 เดือน)"),
              ("Class A / B / C", "เทียบกับสินค้าในกลุ่มเดียวกัน ดูว่าสินค้าที่ขายน้อยกว่าตัวนี้รวมกันได้กี่ % ของยอดกลุ่ม ตั้งแต่ 51% = A, 21-51% = B, ต่ำกว่า 21% = C"),
              ("Dead (ขายไม่ออก)", "ไม่มียอดขายเลยใน 12 เดือน ให้หยุดสั่ง ระบาย หรือเปลี่ยนเป็น Discontinued"),
              ("New (สินค้าใหม่)", "รับเข้ายังไม่ถึง 6 เดือน ยังไม่ตัดสินเป็น A/B/C ดูยอดช่วงเปิดตัวเทียบกับกลุ่มแทน ถ้าเปิดตัวดีจะได้ของเผื่อเหมือน A หรือ B"),
              ("กำไรที่เสียไปแล้ว", "ช่วงที่ต่อให้สั่งวันนี้ของก็มาไม่ทัน × ขายปกติ × กำไรต่อชิ้น"),
              ("กำไรที่เสียต่อเดือน", "ขายปกติ × (ราคาขายจริงเฉลี่ย 12 เดือน − ทุน) ถ้าเติมของทันจะได้คืน"),
              ("ACTIVE / Discontinued", "ACTIVE = สินค้าที่ยังขายอยู่ · Discontinued = สินค้าเลิกขาย (รวมสินค้า Clearance)")]
        h_rule.value = wrap(
            card("เกณฑ์ทุกตัว และทำไมใช้ค่านี้ (ตาราง inv_setting)",
                 table(rows, [("setting_key", "ชื่อเกณฑ์", lambda v: f'<span class="ih-num">{e(v)}</span>'), ("label_th", "ความหมาย", wraptxt),
                              ("setting_value", "ค่า", lambda v: f"{float(v):g}"), ("unit_th", "หน่วย"),
                              ("why_th", "ทำไม", lambda v: f'<div class="ic-why">{e(v)}</div>')], right=("setting_value",)),
                 "ค่าเกือบทั้งหมดใช้ตามระบบเดิมของฝ่ายการตลาด (MKT) แก้ได้ในหน้าจัดการข้อมูล แล้วกดคำนวณใหม่")
            + card("คำศัพท์", table([{"a": a, "b": b} for a, b in gl], [("a", "คำ"), ("b", "ความหมาย", wraptxt)])))
    pages["rule"], renders["rule"] = W.VBox([h_rule]), (lambda: safe(h_rule, r_rule))

    # ============================================================ หน้า: AI & Version Control
    h_ai = W.HTML()

    def r_ai():
        lp = path("logs", "activity_log.txt")
        lines = open(lp, encoding="utf-8").read().splitlines()[-12:] if os.path.exists(lp) else []
        lines = [re.sub(r"(?:[A-Za-z]:)?[\\/][^\s|]*[\\/]([^\\/\s|]+)", r"\1", x) for x in lines]   # โชว์แค่ชื่อไฟล์ ไม่โชว์ path เครื่อง
        two = [("a", "วิธี"), ("b", "ผล", wraptxt)]
        h_ai.value = wrap(
            card("เราใช้ Agentic AI ทำอะไร", plan([
                "ออกแบบหน้าตาแอป (Design System \"Inventory Health\") จากรูปแดชบอร์ดตัวอย่าง แล้วปรับเป็นโทนไม้และ Liquid Glass",
                "แปลงสูตรของฝ่ายการตลาด (dcf.js) เป็น Python ก่อน แล้วย้ายเป็น SQL ทีละขั้น (A → D)",
                "ช่วยตั้งคำถามธุรกิจ เขียน SQL Insight ตั้ง KPI พร้อมเหตุผล และทำแบบฟอร์มอัปโหลด",
                "ทุกครั้งที่แก้โค้ด ให้ AI รันชุดทดสอบ (tests/run_all_tests.py) ให้ผ่านก่อน แล้วคนในกลุ่มตรวจอีกรอบ"], "สิ่งที่ AI ช่วย"))
            + card("เราตรวจงานของ AI อย่างไร", table([
                {"a": "เทียบ SQL กับ Python ต้นแบบ", "b": "Class สถานะ action และเงิน ตรงกันทุกสินค้า 3,846 ตัว (tests/verify_inv_class.py)"},
                {"a": "เทียบ MySQL กับ SQLite", "b": "ผลทุกคอลัมน์ตรงกัน ไม่มีจุดต่าง"},
                {"a": "เทียบ Class กับชีตบริษัท", "b": "ตรงกัน 84% ส่วนที่ต่างมาจากกลุ่มเล็กและสินค้าใหม่ จึงนำไปสู่ IC-4"},
                {"a": "ทดสอบย้อนหลัง", "b": "ตั้งขั้นต่ำกลุ่ม 10 ตัว เพราะกลุ่ม 5-9 ตัวทายถูกเพิ่มจาก 65% เป็น 88%"},
                {"a": "ชุดทดสอบอัตโนมัติ", "b": "ตรวจตาราง PK/FK, CRUD, ตัวเลขไม่ขัดกับสถานะ และไฟล์ผิดรูปแบบต้องถูกปฏิเสธ"}], two))
            + card("AI พลาดตรงไหน และเราจับได้อย่างไร", table([
                {"a": "รหัสสินค้าในไฟล์ของกำลังมามีขึ้นบรรทัดซ่อนอยู่", "b": "ของกำลังมาหายไป 1 ตัว จับได้ตอนเทียบยอดรวมในไฟล์กับผล แก้โดยตัดช่องว่างออกจากทุกรหัส"},
                {"a": "สินค้าที่มีแต่ของกำลังมา ไม่มีแถวสต็อก ถูกตัดทิ้ง", "b": "หายไป 4 ตัว 76 ชิ้น แก้แล้ว ของเกินตั้งต้นเปลี่ยนจาก 90.1 เป็น 90.4 ล้าน"},
                {"a": "SQLite หารเลขจำนวนเต็มแล้วปัดเศษทิ้ง", "b": "ราคาขายจริงผิด 8 ตัว จับได้ตอนเทียบกับ Python แก้โดยคูณ 1.0 ก่อนหาร"},
                {"a": "ตั้งชื่อคอลัมน์ชนคำสงวนของ MySQL และมีจุดที่หารด้วยศูนย์", "b": "เพิ่มตัวตรวจคำสงวนในชุดทดสอบ และบังคับให้ตัวหารมี NULLIF ทุกจุด"},
                {"a": "กราฟเดือนย้อนหลังนับสินค้าที่ยังไม่เคยเข้าคลัง", "b": "ของขาดเดือนเก่าสูงเกินจริง เจอตอนคนในกลุ่มอ่านกราฟ แก้โดยไม่นับสินค้าก่อนรับเข้าครั้งแรก และเพิ่มชุดทดสอบ"}],
                [("a", "สิ่งที่พลาด", wraptxt), ("b", "ผลกระทบและวิธีแก้", wraptxt)]))
            + card("Version Control", plan([
                "เก็บโค้ดใน GitHub ผ่าน GitHub Desktop และ commit ทุกครั้งที่แก้ พร้อมชื่อคนแก้",
                ".gitignore กันข้อมูลจริงไม่ให้ขึ้น GitHub (data/raw_private, backup, logs, work, ฟอนต์ที่มีลิขสิทธิ์)",
                "ไม่เก็บรหัส MySQL ในไฟล์ ต้องพิมพ์เองทุกครั้งที่เปิดแอป",
                "บทเรียน: AI ช่วยให้ทำงานเร็วขึ้น แต่ต้องมีตัวเลขไว้เทียบทุกครั้ง (ต้นแบบ ชุดทดสอบ และยอดรวม)"], "วิธีทำงาน"))
            + card("ไฟล์ text ที่ระบบเขียน (logs/activity_log.txt 12 บรรทัดล่าสุด)",
                   f'<pre style="font-size:11.5px;white-space:pre-wrap;margin:0">{e(chr(10).join(lines))}</pre>'))
    pages["ai"], renders["ai"] = W.VBox([h_ai]), (lambda: safe(h_ai, r_ai))

    # ============================================================ ประกอบแอป
    head = W.HTML()
    holder = W.VBox([])
    holder.add_class("ih-wbody")
    navs = {}
    notif = {}

    def set_badge(key):
        """วงกลมแดงเลขจำนวนงานใหม่บนปุ่มเมนู (9 ขึ้นไปแสดง 9+)"""
        b_ = navs.get(key)
        if b_ is None:
            return
        for c_ in [c for c in b_._dom_classes if c.startswith("ih-nb")]:
            b_.remove_class(c_)
        k_ = notif.get(key, 0)
        if k_:
            b_.add_class("ih-nb")
            b_.add_class(f"ih-nb-{min(k_, 10)}")

    def go(key, render=True):
        if notif.get(key):                  # เปิดหน้าแล้ว = อ่านแจ้งเตือนแล้ว
            notif[key] = 0
            set_badge(key)
        if h_one.value:                     # เปลี่ยนหน้า = ปิด pop-up สินค้า
            pst["pid"], h_one.value = None, ""
        for k_, b_ in navs.items():
            (b_.add_class if k_ == key else b_.remove_class)("ih-on")
        _, _, title, sub = next(x for x in NAV if x[0] == key)
        subtitle = ""
        if sub:
            m = IC.current_month(db)
            subtitle = (f'<details class="ic-sub"><summary>ดูรายละเอียดเพิ่มเติม</summary>'
                        f'<span>{e(sub)} · เดือนข้อมูล {e(no_to_ym(m) if m else "-")}</span></details>')
        top_js = ("var w=this.closest('.ih-wmain');if(w)w.scrollTop=0;var s=this.closest('.ih-shell');"
                  "if(s&&!document.fullscreenElement){var r=s.getBoundingClientRect();if(r.top<0)s.scrollIntoView({block:'start'});}")
        head.value = wrap(f'<img src="data:," alt="" style="display:none" onerror="{html.escape(top_js)}">'
                          f'<div class="ih-top"><div>{e(title)}{subtitle}</div></div>')
        holder.children = [pages[key]]
        if render and (key not in done or key in ("crud", "up", "ai")):
            done.add(key)
            renders[key]()

    tog = W.Button(description="", tooltip="ย่อ / ขยายแถบเมนู")
    tog.add_class("ih-navtog")
    logo_f = path("images", "brand", "bling_logo_tight.png")
    if os.path.exists(logo_f):
        logo_src = "data:image/png;base64," + base64.b64encode(open(logo_f, "rb").read()).decode()
        brand_html = (f'<div class="ic-brand"><img class="ic-logo" src="{logo_src}" alt="BLING · Product Performance Management">'
                      f'<span class="ic-logo-min">{ICON}</span></div>')
    else:
        brand_html = f'<div class="ic-brand">{ICON}<div class="bt">Inventory Health</div></div>'
    brand = W.HTML(value=brand_html)
    items = [W.HBox([brand, tog], layout=W.Layout(align_items="center", justify_content="space-between"))]
    items[0].add_class("ih-navhead")
    if os.path.exists(logo_f):
        subbrand = W.HTML(value=f'<div class="ic-subbrand">{ICON}<div class="bt">Inventory Health</div></div>')
        subbrand.add_class("ih-subbrand")
        items.append(subbrand)
    for grp, keys in NAV_GROUPS:
        h_ = W.HTML(value=f'<div class="ic-h4 ic-grp">{e(grp)}</div>')
        h_.add_class("ih-grph")
        items.append(h_)
        for key in keys:
            label = next(x[1] for x in NAV if x[0] == key)
            b = W.Button(description=label, tooltip=label, layout=W.Layout(width="100%"))
            b.add_class("ih-navb")
            b.add_class(f"ih-ic-{key}")
            b.on_click(lambda _b, k=key: go(k))
            navs[key] = b
            items.append(b)
    mode = W.ToggleButtons(options=[("Liquid Glass", "liquid"), ("โทนไม้", "light")], value="liquid", tooltips=["โหมด Liquid Glass (โทนเทาดำ)", "โหมดโทนไม้"])
    mode.add_class("ih-theme-switch")
    items.append(mode)                                  # ปุ่มเปลี่ยนธีมแบบกะทัดรัดอยู่ล่างสุดของแถบเมนูซ้าย
    _uv = format(abs(hash(_IH_UI_JS)) % 10 ** 8, "x")
    ih_ui = ("(window.BlingIHUI_" + _uv + "=window.BlingIHUI_" + _uv
             + "||new Function(decodeURIComponent(escape(atob('"
             + base64.b64encode(_IH_UI_JS.encode("utf-8")).decode() + "'))))())")
    _globe = ('<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5">'
              '<circle cx="8" cy="8" r="6.3"/><path d="M1.8 8h12.4M8 1.7c1.8 1.8 2.6 4 2.6 6.3S9.8 12.5 8 14.3M8 1.7C6.2 3.5 5.4 5.7 5.4 8s.8 4.5 2.6 6.3"/></svg>')
    _moon = ('<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" '
             'stroke-linecap="round" stroke-linejoin="round"><path d="M13.5 9.6A5.8 5.8 0 0 1 6.4 2.5a5.8 5.8 0 1 0 7.1 7.1z"/></svg>')
    ctrl = W.HTML(value=(
        '<div class="ih-ctrl">'
        f'<button type="button" class="ih-ctrlb ih-lang-btn" title="เปลี่ยนภาษา / Language" onclick="{ih_ui}.lang(this)"><span class="ih-ci">{_globe}</span><span class="ih-cl">EN</span></button>'
        f'<button type="button" class="ih-ctrlb ih-dark-btn" title="โหมดมืด / สว่าง" onclick="{ih_ui}.mode(this)"><span class="ih-ci">{_moon}</span><span class="ih-cl">Dark</span></button>'
        f'<img src="x:" alt="" style="display:none" onerror="{ih_ui}.restore(this)"></div>'))
    ctrl.add_class("ih-ctrl-wrap")
    items.append(ctrl)
    nav = W.VBox(items)
    nav.add_class("ih-wnav")

    def toggle_nav(_):
        (shell.remove_class if "ih-navmin" in shell._dom_classes else shell.add_class)("ih-navmin")
    tog.on_click(toggle_nav)
    fs_in = ('<svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">'
             '<path d="M3 7V3h4M13 3h4v4M17 13v4h-4M7 17H3v-4"/></svg>')
    fs_out = ('<svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">'
              '<path d="M7 3v4H3M13 3v4h4M17 13h-4v4M3 13h4v4"/></svg>')
    # เลือกเฉพาะปุ่มเต็มจอที่มี data-in/data-out ไม่ให้ไปทับปุ่ม </> จนขึ้น undefined
    fs_js = ("var s=this.closest('.ih-shell');if(!s)return;"
             "if(!window.__ihFsIcon2){window.__ihFsIcon2=1;document.addEventListener('fullscreenchange',function(){"
             "document.querySelectorAll('.ih-fsi[data-in]').forEach(function(b){if(!b.dataset.in||!b.dataset.out)return;"
             "var f=!!document.fullscreenElement,en=!!(b.closest('.ih-shell')&&b.closest('.ih-shell').classList.contains('lang-en'));"
             "b.innerHTML=f?b.dataset.out:b.dataset.in;b.title=f?(en?'Exit fullscreen (Esc)':'ออกจากเต็มจอ (Esc)'):(en?'Fullscreen':'เต็มจอ');});});}"
             "if(document.fullscreenElement){document.exitFullscreen();}else{s.requestFullscreen().catch(function(){});}")
    # แสดงคำว่า Discontinued เป็นตัวใหญ่ทั้งระบบ (เปลี่ยนเฉพาะที่แสดงบนจอ ค่าในฐานข้อมูลและโค้ด SQL ไม่เปลี่ยน)
    up_js = ("if(!window.__ihDiscUp){window.__ihDiscUp=1;var R=/Discontinued/g;"
             "var skip=function(el){return !el||el.closest('pre,code,textarea,input')||!el.closest('.ih-shell');};"
             "var fx=function(t){if(t.nodeValue&&t.nodeValue.indexOf('Discontinued')>=0&&!skip(t.parentElement))t.nodeValue=t.nodeValue.replace(R,'DISCONTINUED');};"
             "var walk=function(r){if(r.nodeType===3){fx(r);return;}if(r.nodeType!==1)return;"
             "var w=document.createTreeWalker(r,4),n,a=[];while((n=w.nextNode()))a.push(n);a.forEach(fx);};"
             "document.querySelectorAll('.ih-shell').forEach(walk);"
             "new MutationObserver(function(ms){ms.forEach(function(m){if(m.type==='characterData')fx(m.target);"
             "else m.addedNodes.forEach(walk);});}).observe(document.body,{childList:true,subtree:true,characterData:true});}")
    # เปิดแผงโค้ด: เว้นขอบขวาเท่าที่แผงบังจริง (ในโน้ตบุ๊กไม่ต้องเว้นเต็ม 500px) + ย่อเมนูซ้ายให้เหลือไอคอน
    code_pad_js = ("if(!window.__ihCodePad){window.__ihCodePad=function(s){if(!s.classList.contains('code-on')){s.style.removeProperty('padding-right');return;}"
                   "var p=s.__pane,pw=p&&p.isConnected?p.getBoundingClientRect().width:Math.min(500,innerWidth*.4),r=s.getBoundingClientRect();"
                   "s.style.setProperty('padding-right',Math.max(0,Math.ceil(r.right-(innerWidth-pw)))+12+'px','important');};"
                   "var f=function(){document.querySelectorAll('.ih-shell').forEach(function(x){window.__ihCodePad(x);});};"
                   "document.addEventListener('fullscreenchange',function(){setTimeout(f,80);});window.addEventListener('resize',f);"
                   "document.addEventListener('click',function(ev){if(ev.target.closest&&ev.target.closest('.ppm-codepane .cp-x'))setTimeout(f,30);},true);}"
                   "var s2=this.closest('.ih-shell');setTimeout(function(){window.__ihCodePad(s2);},60);")
    fsb = W.HTML(value=f'<img src="data:," alt="" style="display:none" onerror="{html.escape(up_js)}">'
                       f'<img src="data:," alt="" style="display:none" onerror="{html.escape(_MOTION_JS)}">'
                       f'<button type="button" class="ih-tbtn ppm-code-btn" title="ดูโค้ด Python / SQL ของแต่ละกล่อง" aria-label="ดูโค้ด" '
                       f'onclick="{html.escape(_CP.TOGGLE_JS + code_pad_js)}">{_CP.ICON}</button>'
                       f'<button type="button" class="ih-fsi" title="เต็มจอ" aria-label="เต็มจอ" data-in="{html.escape(fs_in)}" '
                       f'data-out="{html.escape(fs_out)}" onclick="{html.escape(fs_js)}">{fs_in}</button>')
    topw = W.HBox([head, fsb])
    topw.add_class("ih-topw")
    h_one.add_class("ih-pop")
    main = W.VBox([bus, h_one, topw, holder])          # ช่องลับรับการคลิกจากกราฟ/ตาราง อยู่ทุกหน้า
    main.add_class("ih-wmain")
    # ---- ปุ่ม </> : เลื่อนเมาส์ไปชี้กล่องไหน แผงขวาโชว์โค้ด SQL + Python ของกล่องนั้น ----
    S32, S33, S31, S30 = "sql/32_inv_calc.sql", "sql/33_inv_text.sql", "sql/31_inv_seed.sql", "sql/30_inv_schema.sql"
    INS = "sql/insights/"
    code_parts = [
        ("home-kpi", "ภาพรวม: การ์ดตัวเลข 5 ใบ (เทียบปีก่อน)", [r_home, tile, spark], [S32]),
        ("home-inv", "ภาพรวม: Step 1 สถานะเงินในคลัง", [breakdown, split_val, filt], [S32]),
        ("home-pst", "ภาพรวม: Step 2 สถานะสินค้า", [breakdown, filt], [S32]),
        ("home-cls", "ภาพรวม: Step 3 Class ของสินค้า", [breakdown, filt], [S32]),
        ("home-groups", "ภาพรวม: 3 Step → 5 Group manage", [r_home], [S31, S32]),
        ("home-top", "ภาพรวม: สินค้าที่ควรดูก่อน", [r_home], [S32]),
        ("home-heat", "ภาพรวม: ของเกินอยู่ใน Class ไหน", [heat], [S32]),
        ("home-inc", "ภาพรวม: ของที่สั่งไว้แล้ว กำลังมา", [r_home], [S32]),
        ("home-trend", "ภาพรวม: มูลค่าคลังรายเดือน", [trend], [S32]),
        ("page-home", "ภาพรวม: ตัวกรองและการกดกราฟ", [filt, on_bus], []),
        ("page-prod", "ค้นหาสินค้า: ตาราง + รายละเอียด + บันทึกว่าทำแล้ว",
         [r_prod, r_one_body, quick_box, do_act, IC.products, IC.task_quick], [S32]),
        ("prod-one", "รายละเอียดสินค้า (pop-up) + บันทึกว่าทำแล้ว", [r_one_body, quick_box, do_act, IC.task_quick, IC.task_of], [S32]),
        ("crud-task", "จัดการสินค้า: งานที่สั่งให้ทีมทำ (เพิ่ม ดู แก้ ลบ)",
         [r_crud, crud_do, open_modal, IC.task_list, IC.task_create, IC.task_edit, IC.task_delete], [S30]),
        ("crud-rule", "จัดการสินค้า: ใครทำ ใครอนุมัติ", [r_crud], [S31]),
        ("page-up", "อัปโหลดข้อมูล: นำเข้าไฟล์ + คำนวณใหม่",
         [r_up, do_upload, do_calc, IC.load_products, IC.load_stock, IC.load_orders, IC.run], [S32]),
        ("page-data", "ตารางข้อมูล + ER Diagram + ส่งออก", [r_data, export_dump], [S30]),
        ("page-sql", "รัน SQL ผ่าน Python: คำนวณทีละขั้น A → D", [r_sql, run_sql, IC.run], [S32]),
        ("data-cmp", "เทียบกลุ่ม SKU สต็อกเท่ากัน: ไล่เปิดทีละ Step 0 → 3", [r_cmp, _pick_diverse], [S32]),
        ("page-ins", "ผลวิเคราะห์ (Insight)", [r_ins, IC.insight],
         [INS + "inv_i1_money_stuck.sql", INS + "inv_i2_stockout_money.sql", INS + "inv_i3_stock_month.sql"]),
        ("page-kpi", "KPI ติดตามผล", [r_kpi, IC.kpi_board], [INS + "inv_i4_kpi_track.sql"]),
        ("page-ai", "บทเรียน", [r_ai], []),
    ]
    for k_, w_ in pages.items():
        w_.add_class("code-k-page-" + k_)
    code_store = W.HTML(value=_CP.store_html(code_parts, root=path()))
    code_store.layout.display = "none"
    shell = W.HBox([nav, main, code_store])
    for c in ("ih", "ih-shell", "ih-liquid", "ppm-shell"):          # ธีมเริ่มต้น = Liquid Glass (ขาว-ดำ-เทา)
        shell.add_class(c)

    def set_mode(ch):
        (shell.add_class if ch["new"] == "liquid" else shell.remove_class)("ih-liquid")
    mode.observe(set_mode, names="value")
    go_ref["go"] = go
    shell._ic_go = go            # ใช้ในชุดทดสอบ
    go("home")
    return shell


# ---------------------------------------------------------------- ส่งออกฐานข้อมูลที่ส่งอาจารย์ (เฉพาะ 16 ตาราง)
def _create_blocks(sql_text, names):
    return {m.group(1): m.group(0) for m in re.finditer(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+) \((.*?)\n\);", sql_text, re.S)
            if m.group(1) in names}


def export_dump(db, filename="15-6_Bling_inventory_class.sql"):
    """ไฟล์ .sql: สร้าง 16 ตาราง (PK/FK) + ข้อมูลทั้งหมด → นำไปรันใน MySQL ได้ทันที"""
    from modules.textlog import _sql_value
    out = path("output", filename)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    core = _create_blocks(open(path("sql", "01_schema.sql"), encoding="utf-8").read(), set(CORE_TABLES))
    inv = open(path("sql", "30_inv_schema.sql"), encoding="utf-8").read()
    k = 0
    with open(out, "w", encoding="utf-8") as f:
        f.write("-- 15-6 Bling · Inventory Class (DADS4002) · ฐานข้อมูล 16 ตาราง\n")
        f.write(f"-- สร้างเมื่อ {time.strftime('%Y-%m-%d %H:%M')} · ข้อมูลจริงของบริษัท ทุนแปลงตัวเลขแล้ว\n")
        f.write("SET NAMES utf8mb4;\nSET FOREIGN_KEY_CHECKS = 0;\n")
        for t in reversed(CORE_TABLES + INV_TABLES + ["calc_inv_month", "calc_inv_base", "calc_inv_class"]):
            f.write(f"DROP TABLE IF EXISTS {t};\n")
        for t in CORE_TABLES:
            f.write("\n" + core[t] + "\n")
        f.write("\n" + inv + "\n")
        for t in CORE_TABLES + INV_TABLES:
            if not db.table_exists(t):
                continue
            rows = db.query(f"SELECT * FROM {t}")
            if not rows:
                continue
            cols = ", ".join(rows[0].keys())
            for i in range(0, len(rows), 500):
                vals = ",\n".join("(" + ", ".join(_sql_value(v) for v in r.values()) + ")" for r in rows[i:i + 500])
                f.write(f"INSERT INTO {t} ({cols}) VALUES\n{vals};\n")
            k += len(rows)
        f.write("SET FOREIGN_KEY_CHECKS = 1;\n")
    log("ส่งออกฐานข้อมูล Inventory Class", f"{out} ({k} แถว · 16 ตาราง)")
    return out, k
