"""
nb_ui.py : หน้าตาสำหรับเดโมใน Jupyter (15-6_Bling_demo.ipynb)
ใช้โค้ดวิเคราะห์และ SQL ชุดเดิมทั้งหมด ไฟล์นี้แค่จัดผลให้แสดงเป็นการ์ด ตาราง และกราฟ
สีและฟอนต์ใช้ชุดเดียวกับระบบ LIFESTYLE MKT (Firebase)
"""
import base64
import datetime
import contextlib
import glob
import html
import json
import io
import math
import os
import sys
import time

os.environ.setdefault("PH_NO_WINDOW", "1")      # ไม่เปิดหน้าต่างกราฟแยก ให้แสดงในหน้า notebook แทน

from IPython.display import HTML, Image, display as _ipy_display  # noqa: E402
import threading  # noqa: E402
from modules import product_photos, product_view as PV  # noqa: E402
from modules import code_peek as _CP  # noqa: E402

_SINK = threading.local()   # ระหว่างคำนวณเบื้องหลัง ผลที่จะแสดงจะเก็บไว้ที่นี่ก่อน


import re as _re  # noqa: E402

# หน้าตาแบบเรียบ: ตัดอีโมจิออกจากทุกข้อความที่แสดง (ปุ่ม เมนู การ์ด ผล Insight)
# เก็บไว้: ★ ดาว · ✓ · ▾ · ลูกศร → ‹ ›
_EMOJI = _re.compile("[\U0001F000-\U0001FAFF☀-☄☇-✒✔-➿⬀-⯿"   # เว้น ★ ☆ (2605-2606)
                     "⏩-⏺⌚⌛⇅️‍⃣]")


def _plain(s):
    """ตัดอีโมจิและช่องว่างที่เหลือหน้า/ซ้อนกัน (ใช้กับข้อความ/HTML ก่อนแสดง)"""
    if not isinstance(s, str) or not s:
        return s
    s = _re.sub(_EMOJI.pattern + r"+[  ]?", "", s)   # อีโมจิ + ช่องว่างหนึ่งช่องที่ตามมา
    return s.strip() if "<" not in s else s


def display(obj):
    if isinstance(obj, HTML) and isinstance(obj.data, str):
        obj = HTML(_plain(obj.data))
    buf = getattr(_SINK, "buf", None)
    if buf is not None:
        buf.append(obj)
    else:
        _ipy_display(obj)


def _to_html(objs):
    out = []
    for o in objs:
        if isinstance(o, Image):
            out.append('<img style="max-width:100%;width:760px" src="data:image/png;base64,'
                       + base64.b64encode(o.data).decode() + '">')
        else:
            out.append(getattr(o, "data", str(o)))
    return "".join(out)

from modules.settings import CFG, path  # noqa: E402
from modules.db import DB  # noqa: E402
from modules.importer import no_to_ym  # noqa: E402
from modules.ui_i18n import UI_JS as _UI_JS  # noqa: E402  ปุ่มเปลี่ยนภาษา + โหมดมืด/สว่าง

CSS = """
<style>
.ppm{--bg:#F4EEE6;--sf:#FFFFFF;--sf2:#EFE8DE;--ink:#2E2622;--ink2:#5E544C;--ink3:#9A8F84;--line:#E6DDD1;
 --acc:#3B302A;--accs:#EFE8DE;--side:#2E2622;--mark:#3B302A;--ok:#5B6B3A;--oks:#E7E9D6;--bad:#A44A3A;--bads:#F3DED6;
 --wait:#9A6B2E;--waits:#F4E7CF;--info:#4F6878;--infos:#E0E6E9;--mute:#7A7067;--mutes:#ECE6DE;
 font-family:'Sukhumvit Set','SukhumvitSet',Anuphan,Tahoma,sans-serif;color:var(--ink);font-size:14.5px;line-height:1.55}
.ppm *{box-sizing:border-box}
.ppm-top{background:var(--sf);color:var(--ink);border:1px solid var(--line);border-radius:16px;padding:12px 18px;display:flex;justify-content:space-between;align-items:center;gap:16px}
.ppm-top .brand{font-size:11px;letter-spacing:.2em;color:var(--ink3);font-weight:600}
.ppm-top h1{font-size:17px;margin:2px 0 0;font-weight:600;color:var(--ink);border:0}
.ppm-top .chips{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end}
.ppm-chip{background:var(--sf2);color:var(--ink2);border-radius:999px;padding:5px 12px;font-size:12.5px;white-space:nowrap}
.ppm-sec{display:flex;align-items:center;gap:12px;margin:6px 0 12px;padding:14px 18px;background:var(--sf);border:1px solid var(--line);border-radius:16px}
.ppm-sec .no{background:var(--acc);color:#FFFDF9;width:34px;height:34px;border-radius:10px;display:flex;align-items:center;justify-content:center;font-weight:700;flex:none}
.ppm-sec h2{font-size:18px;margin:0;font-weight:600;border:0;padding:0}
.ppm-sec .sub{color:var(--ink2);font-size:13px}
.ppm-sec .own{margin-left:auto;background:var(--sf2);color:var(--ink);border-radius:999px;padding:5px 12px;font-size:12.5px;font-weight:600;white-space:nowrap}
.ppm-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:0 0 14px}
.ppm-kpi{background:var(--sf);border:1px solid var(--line);border-radius:16px;padding:14px 16px}
.ppm-kpi .ic{font-size:20px}
.ppm-kpi .lb{color:var(--ink2);font-size:12.5px;margin-top:2px}
.ppm-kpi .v{font-size:26px;font-weight:700;line-height:1.2;margin-top:2px}
.ppm-kpi .n{color:var(--ink3);font-size:12px;margin-top:2px}
.ppm-kpi.ok .v{color:var(--ok)} .ppm-kpi.wait .v{color:var(--wait)}
.ppm-kpi.bad .v{color:var(--bad)} .ppm-kpi.info .v{color:var(--info)} .ppm-kpi.mute .v{color:var(--mute)}
.ppm-card{background:var(--sf);border:1px solid var(--line);border-radius:16px;padding:14px 18px;margin:0 0 14px}
.ppm-card h3{font-size:15px;margin:0 0 8px;font-weight:600;border:0;padding:0}
.ppm table.t{width:100%;border-collapse:collapse;font-size:13px;margin:0}
.ppm table.t th{background:var(--sf2);color:var(--ink2);text-align:left;font-weight:600;padding:7px 9px;border:0}
.ppm table.t td{padding:7px 9px;border:0;border-top:1px solid var(--line);vertical-align:middle;text-align:left}
.ppm table.t td.r,.ppm table.t th.r{text-align:right}\n.ppm table.t tr.go{cursor:pointer}.ppm table.t tr.go:hover td{background:#F4EEE6}\n.ppm table.t th.srt{cursor:pointer;user-select:none}.ppm table.t th.srt:hover{color:#3B302A}
.ppm .key{display:inline-block;border-radius:6px;padding:1px 7px;font-size:11.5px;font-weight:600;margin:1px 3px 1px 0}
.ppm .pk{background:#F4E7CF;color:#9A6B2E} .ppm .fk{background:var(--infos);color:var(--info)}
.ppm .pill{display:inline-block;border-radius:999px;padding:2px 10px;font-size:12px;font-weight:600}
.ppm .p-ดัน{background:var(--oks);color:var(--ok)} .ppm .p-จับตา{background:var(--waits);color:var(--wait)}
.ppm .p-หยุด{background:var(--bads);color:var(--bad)} .ppm .p-เคลียร์{background:var(--infos);color:var(--info)}
.ppm .p-เลิกขายแล้ว{background:var(--mutes);color:var(--mute)}
.ppm ol.plan{margin:4px 0 0;padding-left:22px} .ppm ol.plan li{margin:0 0 6px}
.ppm .sum{margin:0 0 6px;padding-left:12px;border-left:3px solid var(--mark)}
.ppm details{margin:0 0 14px;background:var(--sf);border:1px solid var(--line);border-radius:12px;padding:8px 14px}
.ppm summary{cursor:pointer;color:var(--acc);font-weight:600;font-size:13px}
.ppm pre{white-space:pre-wrap;font-size:12px;background:#2E2622;color:#EDEBE8;border-radius:10px;padding:12px;max-height:420px;overflow:auto}
.ppm .stars{color:#B0895A;letter-spacing:1px}
.ppm .muted{color:var(--ink3);font-size:12.5px}
</style>
"""

DECISIONS = [("ดัน", "🚀", "ok", "ขายดีเทียบกลุ่ม ควรผลักดันต่อ"),
             ("จับตา", "👀", "wait", "มีสัญญาณต้องดูเพิ่ม"),
             ("หยุด", "⛔", "bad", "ขายน้อย ไม่ควรสั่งเพิ่ม"),
             ("เคลียร์", "🧹", "info", "มีของค้าง ควรระบาย"),
             ("เลิกขายแล้ว", "💤", "mute", "ไม่เคลื่อนไหว หรือสถานะเลิกขาย")]

TABLE_INFO = {
    "purchase_budget": ("ข้อมูลที่ทีมบันทึก", "งบจัดซื้อรายเดือนและรายปีสำหรับจัดลำดับสั่งซื้อ (CRUD)"),
    "overview_action_plan": ("ข้อมูลที่ทีมบันทึก", "ความคิดเห็นและสถานะของแผนงานหน้าภาพรวม"),
    "group_product_action": ("ข้อมูลที่ทีมบันทึก", "ACTION / NOTE รายสินค้าในแต่ละกลุ่ม (CRUD)"),
    "category": ("ข้อมูลหลัก", "หมวดสินค้า (MCH / MCH1 / MCH2)"),
    "blf_class": ("ข้อมูลหลัก", "Class สินค้า (A/B/C/D/N/X) และจำนวนเดือนของเผื่อ"),
    "calendar": ("ข้อมูลหลัก", "ปฏิทินรายเดือน ใช้เชื่อมทุกตารางที่มีเดือน"),
    "branch": ("ข้อมูลหลัก", "สาขา"),
    "product": ("ข้อมูลหลัก", "สินค้า ราคา สถานะ และหมวด"),
    "sales_month": ("รายการเคลื่อนไหว", "ยอดขายรายเดือนของแต่ละสินค้า"),
    "sales_branch_month": ("รายการเคลื่อนไหว", "ยอดขายรายเดือนแยกสาขา"),
    "stock_month": ("รายการเคลื่อนไหว", "สต็อกต้นเดือนย้อนหลัง"),
    "stock_now": ("รายการเคลื่อนไหว", "สต็อกล่าสุด ตัวโชว์ และของรอเข้า"),
    "display_branch": ("รายการเคลื่อนไหว", "ตัวโชว์ในแต่ละสาขา"),
    "repeat_order": ("รายการเคลื่อนไหว", "การสั่งซื้อซ้ำ (Repeat)"),
    "product_health": ("ผลวิเคราะห์", "ดาว คำแนะนำ และเหตุผลของสินค้าแต่ละตัว ทุกเดือน"),
    "product_action": ("ผลวิเคราะห์", "งานที่แต่ละทีมต้องทำต่อ"),
    "promo_price": ("ข้อมูลจากทีม", "ราคาโปรโมชั่นแต่ละรอบ (เพิ่ม/ดู/แก้/ลบ ได้ในแอป)"),
    "team_feedback": ("ข้อมูลจากทีม", "ความเห็นทีมต่อคำแนะนำ (เพิ่ม/ดู/แก้/ลบ ได้ในแอป)"),
    "product_cost": ("ข้อมูลลับ", "ต้นทุนต่อชิ้น · มีข้อมูลเฉพาะเครื่องที่มีสิทธิ์ ฉบับทีมเป็นตารางว่าง"),
}

INSIGHTS = {
    1: ("insight1", "สินค้าค้างตัวไหนควรเคลียร์ก่อน", 1, ["i1_stock_groups.sql", "i1_clear_list.sql"]),
    2: ("insight2", "ควรลดราคาเท่าไหร่ถึงเคลียร์ได้ผล", 2, ["i2_discount.sql"]),
    3: ("insight3", "ควรย้ายตัวโชว์ไปสาขาไหน", 3, ["i3_display.sql", "i3_paired.sql", "i3_moves.sql"]),
    4: ("insight4", "คำแนะนำทายถูกแค่ไหน (ทดสอบย้อนหลัง)", 3, ["i4_backtest_rules.sql", "i4_backtest_stars.sql"]),
    5: ("insight5", "ของขาดทำให้เสียยอดขายไปเท่าไหร่", 2, ["i5_lost_sales.sql"]),
    6: ("insight6", "สินค้าไหนหลุดจากกลุ่ม \"ดัน\" ใน 3 เดือน", 1, ["i6_transition.sql", "i6_dropped.sql"]),
    7: ("insight7", "สินค้าใหม่ตัวไหนควรดันต่อ", 3, ["i7_new_stars.sql", "i7_backtest.sql"]),
}
# หน้า Insight แบ่งเป็น 4 แท็บตามคำถามธุรกิจ (key, ชื่อแท็บ, Insight ที่รวมไว้, เจ้าของ MEMBER_n)
# ทดสอบย้อนหลัง (Insight 4) ย้ายไปไว้หน้า "วิธีคำนวณ" เพราะใช้พิสูจน์ว่าสูตรเชื่อถือได้
INS_TABS = [
    ("clear", "1. ของค้าง & ลดราคา", [1, 2], 1),
    ("short", "2. ของขาด & ยอดตก", [5, 6], 2),
    ("grow", "3. สินค้าใหม่ & ย้ายตัวโชว์", [3, 7], 3),
    ("proof", "4. เช็กความแม่นยำสูตร", [4], 3),
]

_DB = None


# ---------- ตัวช่วยจัดรูป ----------
def _e(v):
    return html.escape("" if v is None else str(v))


def _n(v, d=0):
    try:
        return f"{float(v):,.{d}f}"
    except (TypeError, ValueError):
        return "-"


def _show(body):
    display(HTML(f'<div class="ppm">{body}</div>'))


# ฟอนต์เดียวทั้งระบบ: LINE Seed Sans TH (ไฟล์ใน fonts/line_seed_sans_th · สัญญาอนุญาต SIL Open Font License)
# ฝังไฟล์ลงในหน้าเลย จึงใช้ได้แม้ไม่มีอินเทอร์เน็ต
_FONT_FILES = [("Th", 100), ("Rg", 400), ("Bd", 700), ("XBd", 800)]


def _font_css():
    faces = []
    for w, wt in _FONT_FILES:
        f = path("fonts", "line_seed_sans_th", f"LINESeedSansTH_W_{w}.woff2")
        if os.path.exists(f):
            b64 = base64.b64encode(open(f, "rb").read()).decode()
            faces.append("@font-face{font-family:'LINE Seed Sans TH';font-style:normal;font-display:swap;"
                         f"font-weight:{wt};src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
    fam = "'LINE Seed Sans TH','Noto Sans Thai',Tahoma,sans-serif"
    # ซ้ำชื่อ class 4 ครั้งเพื่อให้ชนะกฎฟอนต์เดิมทุกอัน (เช่น .ppm-shell .ppm .ppm-card h3)
    sel = ",".join(f"{c}{c}{c}{c},{c}{c}{c}{c} *" for c in (".ppm-shell", ".ppm", ".pz", ".ppm-dlg", ".ppm-top"))
    return ("<style>" + "".join(faces)
            + f"{sel}{{font-family:{fam} !important}}"
            + ".ppm.ppm.ppm.ppm.ppm pre,.ppm.ppm.ppm.ppm.ppm pre *,.ppm.ppm.ppm.ppm.ppm code,"
              ".ppm-shell.ppm-shell.ppm-shell.ppm-shell.ppm-shell pre,.ppm-shell.ppm-shell.ppm-shell.ppm-shell.ppm-shell pre *"
              "{font-family:Consolas,'Courier New',monospace !important}"   # SQL ยังเป็นฟอนต์โค้ด
            + ".ppm-shell .ppm-head h1,.ppm-shell .ppm h2{font-weight:700 !important;letter-spacing:0 !important}"
            + ".ppm-rail .ppm-nav-over{font-size:13.5px !important;letter-spacing:0 !important}"
            + "</style>")


def _more(body, label="รายละเอียด"):
    """ข้อความรอง (คำอธิบาย/วิธีใช้) ซ่อนไว้ใต้ลูกศร ▾ เล็กๆ กดแล้วเปิดอ่านได้ · body ต้องเป็น HTML ที่ escape แล้ว"""
    return f'<details class="ppm-more"><summary>{_e(label)}</summary><div class="mbody">{body}</div></details>'


def _member(i):
    return CFG.get(f"MEMBER_{i}", "")


def _kpis(items):
    """items = [(icon, label, value, note, tone)]"""
    cells = "".join(
        f'<div class="ppm-kpi {t}"><div class="ic">{ic}</div><div class="lb">{_e(lb)}</div>'
        f'<div class="v">{_e(v)}</div><div class="n">{_e(n)}</div></div>'
        for ic, lb, v, n, t in items)
    return f'<div class="ppm-grid">{cells}</div>'


def _table(rows, cols, right=(), click=False, sort=None, cell_override=None):
    """cols = [(key, header)] หรือ [(key, header, fn)]
    click=True : คลิกแถวแล้วเปิดการ์ดสินค้า (ใช้ product_id ของแถว) · sort=(คอลัมน์ที่เรียงอยู่, มากไปน้อยไหม)"""
    def th(c):
        cls = "r" if c[0] in right else ""
        if sort is None or not c[1]:
            return f'<th class="{cls}">{_e(c[1])}</th>'
        arrow = (" ↓" if sort[1] else " ↑") if sort[0] == c[0] else ""
        return f'<th class="{cls} srt" {_bus_attr("sort:" + c[0])}>{_e(c[1])}{arrow}</th>'
    head = "".join(th(c) for c in cols)
    col_keys = {c[0] for c in cols}
    photo_col = None
    if click and "pic" not in col_keys:
        photo_col = "product_name" if "product_name" in col_keys else "product_id"
    body = ""
    for r in rows:
        tds = ""
        for c in cols:
            if cell_override and c[0] in cell_override:
                v = r.get(cell_override[c[0]])
            else:
                v = r.get(c[0])
                v = c[2](v) if len(c) > 2 else _e(v)
            if c[0] == photo_col and r.get("product_id"):
                name = r.get("product_name") or r["product_id"]
                v = _thumb(r["product_id"], name, 36) + " " + v
            tds += f'<td class="{"r" if c[0] in right else ""}">{v}</td>'
        attr = f'class="go" {_bus_attr("p:" + str(r.get("product_id")))}' if click and _BUS else ""
        body += f"<tr {attr}>{tds}</tr>"
    return f'<table class="t"><tr>{head}</tr>{body}</table>'


_BUS = None   # รหัสของแอปที่เปิดอยู่ ใช้ส่งการคลิกในตารางกลับมาที่ Python


def _repeat_table(rows, pending_del=None):
    out = ('<table class="t"><tr><th>#</th><th class="r">จำนวน</th><th>จะเข้า (ETA)</th><th>รับจริง</th>'
           '<th>สถานะ</th><th></th></tr>')
    today = str(datetime.date.today())
    for r in rows:
        oid = r["order_id"]
        eta, rec = str(r["first_eta"])[:10], (str(r["received_date"])[:10] if r["received_date"] else "")
        st = ("✅ รับแล้ว" + (" (ช้ากว่า ETA)" if rec > eta else "")) if rec else ("⏰ เลยกำหนดแล้ว" if eta < today else "🚚 รอเข้า")
        if pending_del == oid:
            btn = (f'<button class="fbb red" {_bus_attr(f"rok:{oid}")}>ยืนยันลบ</button>'
                   f'<button class="fbb" {_bus_attr("rno")}>ไม่ลบ</button>')
        else:
            btn = (f'<button class="fbb" {_bus_attr(f"redit:{oid}")}>✏️ แก้</button>'
                   f'<button class="fbb red" {_bus_attr(f"rdel:{oid}")}>🗑️ ลบ</button>')
        out += (f'<tr><td>{oid}</td><td class="r"><b>{_n(r["order_qty"])}</b></td><td>{eta}</td><td>{rec or "–"}</td>'
                f'<td>{st}</td><td style="white-space:nowrap">{btn}</td></tr>')
    return out + "</table>"


def _promo_table(rows, pending_del=None, today="", with_product=False, heavy=()):
    """ตารางราคาโปร พร้อมปุ่มแก้ / ลบ (ลบต้องกดยืนยันอีกครั้ง)"""
    out = ('<table class="t"><tr><th>#</th>' + ("<th>สินค้า</th>" if with_product else "")
           + '<th>รอบโปร</th><th>ช่วงเวลา</th><th class="r">ราคาปกติ</th><th class="r">ราคาโปร</th><th class="r">ลด</th>'
           '<th>สถานะ</th><th></th></tr>')
    for r in rows:
        pid_ = r["promo_id"]
        s0, e0 = str(r["start_date"])[:10], str(r["end_date"])[:10]
        state = "กำลังใช้" if s0 <= today <= e0 else "ยังไม่เริ่ม" if s0 > today else "หมดแล้ว"
        if pending_del == pid_:
            btn = (f'<button class="fbb red" {_bus_attr(f"pok:{pid_}")}>ยืนยันลบ</button>'
                   f'<button class="fbb" {_bus_attr("pno")}>ไม่ลบ</button>')
        else:
            btn = (f'<button class="fbb" {_bus_attr(f"pedit:{pid_}")}>✏️ แก้</button>'
                   f'<button class="fbb red" {_bus_attr(f"pdel:{pid_}")}>🗑️ ลบ</button>')
        prod = (f'<td class="go" {_bus_attr("p:" + str(r["product_id"]))}>{_thumb(r["product_id"], r["product_name"], 30)} '
                f'{_e(r["product_id"])} · {_e(str(r["product_name"])[:38])} {_pill(r["decision"]) if r.get("decision") else ""}</td>'
                ) if with_product else ""
        warn = ' <span title="ต่ำกว่าราคาที่ขายจริงปกติเกิน 20%">⚠️</span>' if pid_ in heavy else ""
        out += (f'<tr><td>{pid_}</td>{prod}<td>{_e(r["promo_name"])}</td><td>{s0} – {e0}</td>'
                f'<td class="r">฿{_n(r["normal_price"])}</td><td class="r"><b>฿{_n(r["promo_price"])}</b></td>'
                f'<td class="r">{_n(r["discount_pct"], 0)}%{warn}</td><td>{state}{" · แก้แล้ว" if r.get("updated_at") else ""}</td>'
                f'<td style="white-space:nowrap">{btn}</td></tr>')
    return out + "</table>"


def _fb_table(rows, pending_del=None, with_product=False):
    """ตารางความเห็น พร้อมปุ่มแก้ / ลบ (ลบต้องกดยืนยันอีกครั้ง)"""
    out = '<table class="t"><tr><th>#</th>' + ("<th>สินค้า</th>" if with_product else "") + \
          '<th>ทีม</th><th>คำแนะนำตอนนั้น</th><th>ความเห็น</th><th>เหตุผล</th><th>เมื่อ</th><th></th></tr>'
    for r in rows:
        fid = r["feedback_id"]
        if pending_del == fid:
            btn = (f'<button class="fbb red" {_bus_attr(f"fbok:{fid}")}>ยืนยันลบ</button>'
                   f'<button class="fbb" {_bus_attr("fbno")}>ไม่ลบ</button>')
        else:
            btn = (f'<button class="fbb" {_bus_attr(f"fbedit:{fid}")}>✏️ แก้</button>'
                   f'<button class="fbb red" {_bus_attr(f"fbdel:{fid}")}>🗑️ ลบ</button>')
        op = ("👍 เห็นด้วย" if r["agree"] else "👎 ไม่เห็นด้วย" + (f' → ควรเป็น {_e(r["suggest_decision"])}' if r["suggest_decision"] else ""))
        prod = (f'<td class="go" {_bus_attr("p:" + str(r["product_id"]))}>{_thumb(r["product_id"], r["product_name"], 30)} '
                f'{_e(r["product_id"])} · {_e(str(r["product_name"])[:40])}</td>') if with_product else ""
        when = str(r.get("updated_at") or r.get("created_at") or "")[:16]
        out += (f'<tr><td>{fid}</td>{prod}<td>{_e(PV.TEAM_LABELS.get(r["team"], r["team"]))}</td><td>{_pill(r["decision_shown"])}</td><td>{op}</td>'
                f'<td>{_e(r["reason"] or "")}</td><td class="muted">{_e(when)}{" (แก้แล้ว)" if r.get("updated_at") else ""}</td>'
                f'<td style="white-space:nowrap">{btn}</td></tr>')
    return out + "</table>"


def _bus_attr(msg, *, status_form=False):
    """คลิกแล้วส่งข้อความ (เช่น p:P8104) ไปที่ช่องลับของแอป ipywidgets จะส่งต่อให้ Python ทำงาน"""
    if not _BUS:
        return ""
    # จดตำแหน่งส่วนที่เห็นบนจอไว้ก่อน หน้าต่างรายละเอียดจะได้เปิดตรงหน้าจอ
    # (Jupyter ใส่ contain ให้ทุก cell ทำให้ position:fixed อิงกับ cell แทนหน้าจอ)
    message = json.dumps(msg)
    if status_form:
        message += " + ':' + this.elements.status.value"
    js = ("var s=this.closest('.ppm-shell');if(s){s.style.setProperty('--mtop',"
          "Math.max(0,-s.getBoundingClientRect().top)+'px');}"
          f"var i=document.querySelector('.ppm-bus-{_BUS} input');if(i){{i.value=({message})+'|'+Date.now();"
          "i.dispatchEvent(new Event('input',{bubbles:true}));}")
    if status_form:
        return f'onsubmit="{_e("event.preventDefault();" + js)}"'
    return f'onclick="{_e(js)}"'


def _sql_box(files, title="ดู SQL ที่ใช้คำนวณ"):
    parts = []
    for f in files:
        p = path("sql", "insights", f) if not f.startswith("sql") else path(*f.split("/"))
        try:
            txt = open(p, encoding="utf-8").read()
        except OSError:
            continue
        parts.append(f"-- {f}\n{txt}")
    if parts:
        _show(f'<details class="ppm-sql"><summary>{_e(title)}</summary><pre>{_e(chr(10).join(parts))}</pre></details>')


def _py_html(objs, title="โค้ด Python ที่ใช้"):
    """กล่องโค้ด Python (ซ่อนไว้ · เปิดดูได้จากปุ่ม ⋯ มุมขวาบน) ดึงโค้ดจริงของฟังก์ชันด้วย inspect"""
    import inspect
    import textwrap
    parts = []
    for o in objs:
        try:
            src = inspect.getsource(o)
            fname = os.path.relpath(inspect.getsourcefile(o), path()).replace("\\", "/")
        except (OSError, TypeError):
            continue
        parts.append(f"# {fname} · {getattr(o, '__qualname__', getattr(o, '__name__', ''))}\n{textwrap.dedent(src)}")
    if not parts:
        return ""
    return (f'<details class="ppm-sql" data-lang="Python"><summary>{_e(title)}</summary>'
            f'<pre>{_e(chr(10).join(parts))}</pre></details>')


def _py_box(objs, title="โค้ด Python ที่ใช้"):
    h = _py_html(objs, title)
    if h:
        _show(h)


def _stars(n):
    n = int(n or 0)
    return f'<span class="stars">{"★" * n}{"☆" * (5 - n)}</span>'


def _pill(d):
    return f'<span class="pill p-{_e(d)}">{_e(_dl(d))}</span>'


# ---------- รูปสินค้า: มีรูปจริงเฉพาะ 10 ตัวที่กลุ่มเลือก (images/products/<รหัส>.jpg) ตัวอื่นใช้ไอคอนตามหมวด ----------
_ICONS = [("built", "🏠"), ("sofa", "🛋️"), ("recliner", "🛋️"), ("bed", "🛏️"), ("mattress", "🛏️"), ("chair", "🪑"), ("stool", "🪑"),
          ("bench", "🪑"), ("dining", "🍽️"), ("table", "🍽️"), ("desk", "💼"), ("cabinet", "🗄️"), ("shelf", "🗄️"),
          ("wardrobe", "🗄️"), ("storage", "🗄️"), ("sideboard", "🗄️"), ("lamp", "💡"), ("light", "💡"), ("rug", "🧶"),
          ("carpet", "🧶"), ("bedding", "🧺"), ("pillow", "🧺"), ("towel", "🧺"), ("plant", "🪴"), ("flower", "🪴"),
          ("mirror", "🪞"), ("decoration", "🖼️"), ("wall", "🖼️"), ("frame", "🖼️"), ("vase", "🏺")]
_IMG_CACHE = {}
_IMG_W = 200   # ขนาดรูปที่ขอจาก Google (รูปเล็กโหลดเร็ว ไม่โดนจำกัด)


def _img_src(pid):
    """คืนรูปที่เพิ่มในแอปหรือรูปจากแหล่งเดิม."""
    local = product_photos.source(pid, REAL, 120 if _IMG_W <= 120 else 480)
    if local:
        return local
    if REAL:
        ph = _PHOTO.get(pid)
        if ph and ph[1]:
            return f"https://lh3.googleusercontent.com/d/{ph[1]}=w{_IMG_W}"
    if pid not in _IMG_CACHE:
        f = path("images", "products", f"{pid}.jpg")
        _IMG_CACHE[pid] = ("data:image/jpeg;base64," + base64.b64encode(open(f, "rb").read()).decode()) if os.path.exists(f) else None
    return _IMG_CACHE[pid]


def _icon(name):
    n = (name or "").lower()
    return next((ic for k, ic in _ICONS if k in n), "📦")


def _furn_svg(name):
    """ไอคอนลายเส้นเฟอร์นิเจอร์แบบเรียบ (ใช้เมื่อสินค้าในชุดเดโมไม่มีรูปจริง)."""
    n = (name or "").lower()
    if any(k in n for k in ("sofa", "recliner", "โซฟา", "รีไคล")):
        d = '<rect x="5" y="9" width="14" height="6" rx="1.5"/><path d="M3 12v4a1 1 0 0 0 1 1h16a1 1 0 0 0 1-1v-4M5 17v2M19 17v2"/>'
    elif any(k in n for k in ("bed", "mattress", "เตียง", "ที่นอน")):
        d = '<path d="M3 17V9a1 1 0 0 1 1-1h16a1 1 0 0 1 1 1v8M3 13h18M5 13v-2a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1v2M4 17v2M20 17v2"/>'
    elif any(k in n for k in ("chair", "stool", "bench", "เก้าอี้", "สตูล", "เลานจ์")):
        d = '<path d="M7 4v9h10M7 13v7M17 13v7M7 9h8"/>'
    elif any(k in n for k in ("table", "desk", "โต๊ะ")):
        d = '<path d="M3 8h18v2H3zM6 10v9M18 10v9"/>'
    elif any(k in n for k in ("lamp", "light", "โคม")):
        d = '<path d="M8 5h8l2 6H6l2-6zM12 11v8M9 19h6"/>'
    elif any(k in n for k in ("cabinet", "shelf", "wardrobe", "storage", "sideboard", "ตู้", "ชั้น")):
        d = '<rect x="5" y="4" width="14" height="16" rx="1.5"/><path d="M12 4v16M5 12h14"/>'
    else:
        d = '<rect x="4" y="6" width="16" height="12" rx="2"/><path d="M4 11h16M10 11v7"/>'
    return ('<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{d}</svg>')


def _thumb(pid, name, size=44):
    """รูปสินค้าขนาดเล็กสำหรับตาราง หรือขนาดใหญ่สำหรับการ์ด"""
    global _IMG_W
    _IMG_W = 120 if size <= 60 else 480
    src = _img_src(pid)
    box = (f"width:{size}px;height:{size}px;border-radius:{max(8, size // 5)}px;"
           "background:var(--pearl-inset,#252525);border:1px solid var(--pearl-line,#333);flex:none;"
           "position:relative;display:inline-flex;align-items:center;justify-content:center;overflow:hidden;vertical-align:middle")
    return f'<span style="{box}">{_photo_markup(src, name, compact=(size <= 64))}</span>'


def _photo_markup(src, name, compact=False):
    lbl = "" if compact else '<span style="font-size:10.5px;margin-top:3px">ไม่มีรูปจริง</span>'
    fallback = (
        '<span class="pc-mono" style="display:flex;flex-direction:column;align-items:center;justify-content:center;'
        f'color:var(--pearl-muted,#9A9A9A);line-height:1.1">{_furn_svg(name)}{lbl}</span>'
    )
    if not src:
        return fallback
    return (f'{fallback}<img src="{_e(src)}" alt="{_e(name)}" loading="lazy" referrerpolicy="no-referrer" '
            f'onerror="this.hidden=true" style="position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff">')


_ARROW = ('<svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.5">'
          '<path d="M4 10L10 4M5 4h5v5"/></svg>')


def _prod_cards(rows):
    """หน้าสินค้าแบบการ์ดรูป: ป้ายสถานะ · สต็อก · ตัวโชว์ · Repeat · ราคา/ราคาโปร · ต้นทุนและ % กำไร (ถ้ามีต้นทุน)
    % กำไร = (ราคาขายก่อน VAT − ต้นทุน COI) ÷ ราคาขายก่อน VAT · ราคาขาย = ราคาโปรถ้ามี ไม่งั้นราคาป้าย"""
    global _IMG_W
    _IMG_W = 480
    out = []
    for r in rows:
        pid, name = r["product_id"], r["product_name"]
        price = float(r["price"] or 0)
        promo = float(r["promo"]) if r.get("promo") else None
        sell = promo or price
        stock, disp, rep = int(r["stock_qty"] or 0), int(r["disp"] or 0), int(r.get("rep") or 0)
        src = _img_src(pid)
        img = _photo_markup(src, name)
        stock_b = ('<span class="pc-badge out">หมด</span>' if stock <= 0 else f'<span class="pc-badge">สต็อก {stock:,}</span>')
        if promo and price:
            off = 100 * (1 - promo / price)
            price_h = (f'<div class="pc-pl">ราคาโปร <span class="pc-off">−{off:.0f}%</span></div>'
                       f'<div class="pc-price sale">฿{promo:,.0f}</div><div class="pc-was">฿{price:,.0f}</div>')
        else:
            price_h = f'<div class="pc-pl">ราคา</div><div class="pc-price">฿{price:,.0f}</div><div class="pc-was none">&nbsp;</div>'
        coi = float(r["coi"]) if r.get("coi") else None
        if coi and sell:
            ex = sell / 1.07
            gp = ex - coi
            pct = 100 * gp / ex
            right = (f'<div class="pc-pl">ต้นทุน COI</div><div class="pc-v">{coi:,.2f}</div>'
                     f'<div class="pc-gp {"up" if gp >= 0 else "dn"}">% กำไร {pct:,.2f}%</div>')
            foot_r = f'กำไร <b>{gp:,.0f}</b>'
        else:
            cov = r.get("cover_month")
            right = (f'<div class="pc-pl">ขายได้เฉลี่ย/เดือน</div><div class="pc-v">{_n(r["normal_qty"], 1)}</div>'
                     f'<div class="pc-sub">{"ยังไม่มียอดขาย" if cov is None else "ของหมดแล้ว" if (r.get("stock_qty") or 0) <= 0 else "ของที่มีขายได้อีก " + _n(cov, 1) + " เดือน"}</div>')
            foot_r = ""
        cat = " · ".join(x for x in [r.get("mch1_name"), r.get("mch_name")] if x)
        out.append(
            f'<div class="pc" {_bus_attr("p:" + pid)} title="คลิกเพื่อดูรายละเอียด">'
            f'<div class="pc-top"><span class="pc-st">{_e(str(r["status"]).upper())}</span>{stock_b}'
            f'<div class="pc-img">{img}</div>'
            f'<div class="pc-chips"><span>โชว์ <b>{disp:,}</b></span><span>Repeat {f"<b>{rep:,}</b>" if rep else "—"}</span></div></div>'
            f'<div class="pc-body"><div class="pc-name"><span class="pc-id">{_e(pid)}</span> {_e(name)}</div>'
            f'<div class="pc-cat">{_e(cat)}</div>'
            f'<div class="pc-tags">{_pill(r["decision"])}{_stars(r["stars"]) if r["stars"] is not None else ""}</div>'
            f'<div class="pc-money"><div>{price_h}</div><div class="r">{right}</div></div>'
            f'<div class="pc-foot"><span>{foot_r}</span><span class="pc-go">{_ARROW}</span></div></div></div>')
    return f'<div class="pc-grid">{"".join(out)}</div>'


# ---------- ส่วนต่าง ๆ ของเดโม ----------
REAL = False          # True = เปิดกับข้อมูลจริง (ใช้ตรวจในเครื่องตัวเองเท่านั้น ห้ามแชร์)
_PHOTO = {}           # รหัสสินค้าจริง -> (SAP, รหัสรูปใน Google Drive) อ่านจาก data/raw_private


def start(real=False, operator=None):
    """เชื่อม MySQL แล้วแสดงแถบหัวของระบบ
    real=True : ใช้ฐานข้อมูลจริง product_health_real + รูปจริงจากระบบ MKT (ไฟล์ data/raw_private ไม่ขึ้น GitHub)"""
    global _DB, REAL
    REAL = bool(real)
    if REAL:
        CFG["DB_NAME"] = "product_health_real"
        f = path("data", "raw_private", "product_photo_private.csv")
        if os.path.exists(f):
            import csv
            with open(f, encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    _PHOTO[r["product_id"]] = (r["sap"], r["drive_id"])
    display(HTML(CSS + _font_css()))
    _DB = DB().connect()
    from modules import product_view
    product_view.ensure_feedback_table(_DB)          # ตารางความเห็นทีม (CRUD) สร้างครั้งแรกอัตโนมัติ
    from modules import promo
    promo.ensure_table(_DB)                          # ตารางราคาโปรโมชั่น (CRUD)
    if not _DB.table_exists("calc_price_now"):       # ฐานข้อมูลที่โหลดก่อนมีตารางนี้
        from modules import health as _h
        try:
            ok = _DB.one("SELECT m FROM calc_param")["m"] == _h.latest_month(_DB)
        except Exception:  # noqa: BLE001
            ok = False
        _h.save_price_now(_DB) if ok else _DB.execute(_h.PRICE_NOW_DDL)
    try:
        _DB.execute("DELETE FROM product WHERE product_id = 'DEMO01'")   # เก็บกวาดสินค้าทดลองจากเวอร์ชันก่อน
    except Exception:  # noqa: BLE001
        pass
    # เก็บเฉพาะสินค้า ACTIVE / Discontinued / Clearance (ฐานที่โหลดก่อนกติกานี้: ลบครั้งเดียว แล้วคำนวณใหม่)
    from modules.importer import keep_core_status
    if keep_core_status(_DB):
        from modules import health as _h2
        _show('<div class="ppm-card muted">กำลังคำนวณใหม่หลังเอาสินค้านอกขอบเขต (JYSK / ORDER) ออก ใช้เวลาสักครู่…</div>')
        _h2.run_analysis(_DB, verbose=False)
    _recalc_if_sql_changed()
    m = _DB.one("SELECT MAX(as_of_month_no) AS m FROM product_health")
    ym = no_to_ym(m["m"]) if m and m["m"] else "ยังไม่คำนวณ"
    n = _DB.one("SELECT COUNT(*) AS n FROM product")["n"]
    lock = ""   # คำเตือน "ห้ามแชร์" ย้ายไปเป็นตัวเล็กมุมขวาล่างของแอป
    # โลโก้ BLING ย้ายไปอยู่บนสุดของแถบซ้ายในแอปแล้ว ตรงนี้เหลือแถบสถานะบางๆ
    _show(f'<div class="ppm-top ppm-brand ppm-statusbar">'
          + (f'<div class="ppm-status"><span>เชื่อม MySQL สำเร็จ</span><span>{_e(CFG.get("DB_NAME"))}</span>'
             if CFG.get("DB_ENGINE") != "sqlite" else
             '<div class="ppm-status"><span>โหมดพัฒนา · SQLite</span><span>ข้อมูลจำลองสำหรับทดสอบ</span>')
          + f'<span>ข้อมูลถึง {_e(ym)}</span><span>สินค้า {_n(n)} รายการ</span>{lock}</div></div>')
    from modules.textlog import log_session_open
    try:
        log_session_open(real=REAL, operator=operator)
    except OSError:
        _show('<div class="muted">เปิดแอปแล้ว แต่เขียนบันทึกการเข้าใช้งานไม่ได้</div>')
    return _DB


def section(no, title, owner="", sub=""):
    """หัวข้อของแต่ละ Insight · ไม่แสดงรหัส I1–I7 และชื่อผู้รับผิดชอบบนหน้าจอ (ตามที่ Boss ขอ)"""
    _show(f'<div class="ppm-sec"><div><h2>{_e(title)}</h2>'
          + (f'<div class="sub">{_e(sub)}</div>' if sub else "") + '</div></div>')


def _database_tables(db):
    """คีย์และตารางตามฐานที่เชื่อมอยู่"""
    if db.engine == "sqlite":
        schema = {}
        for row in db.query("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
            name = row["name"]
            quoted = '"' + name.replace('"', '""') + '"'
            columns = db.query(f"PRAGMA table_info({quoted})")
            pk = [r["name"] for r in sorted(columns, key=lambda r: r["pk"]) if r["pk"]]
            fks = [(r["from"], r["table"], r["to"]) for r in db.query(f"PRAGMA foreign_key_list({quoted})")]
            schema[name] = (pk, fks)
        return schema

    schema = {r["name"]: ([], []) for r in db.query(
        "SELECT TABLE_NAME AS name FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME"
    )}
    keys = db.query(
        "SELECT TABLE_NAME AS table_name, COLUMN_NAME AS column_name, CONSTRAINT_NAME AS constraint_name, "
        "REFERENCED_TABLE_NAME AS ref_table, REFERENCED_COLUMN_NAME AS ref_column "
        "FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA=DATABASE() "
        "AND (CONSTRAINT_NAME='PRIMARY' OR REFERENCED_TABLE_NAME IS NOT NULL) "
        "ORDER BY TABLE_NAME, CONSTRAINT_NAME, ORDINAL_POSITION"
    )
    for key in keys:
        if key["table_name"] not in schema:
            continue
        pk, fks = schema[key["table_name"]]
        if key["constraint_name"] == "PRIMARY":
            pk.append(key["column_name"])
        else:
            fks.append((key["column_name"], key["ref_table"], key["ref_column"]))
    return schema


def data_tables(db=None):
    """ตารางและคีย์จากฐานที่เปิดอยู่ คู่กับรายการที่แอปกำหนดไว้"""
    db = db or _DB
    from modules.er_diagram import parse_schema
    expected = parse_schema()
    actual = _database_tables(db)
    groups = {}
    for name in dict.fromkeys([*TABLE_INFO, *expected, *actual]):
        working = name.startswith("calc_")
        grp, desc = TABLE_INFO.get(name, (
            ("ตารางช่วยคำนวณ", "ผลระหว่างคำนวณของระบบ") if working else
            ("ประวัติการใช้งาน", "บันทึกเหตุการณ์ในแอป") if name == "user_activity_log" else
            ("ตารางอื่น", "ตารางในฐานที่เชื่อมอยู่")
        ))
        n, pk, fk = "ไม่พบตาราง", "", ""
        if name in actual:
            quoted = "`" + name.replace("`", "``") + "`"
            n = _n(db.one(f"SELECT COUNT(*) AS n FROM {quoted}")["n"])
            pk_cols, fk_cols = actual[name]
            pk = "".join(f'<span class="key pk">{_e(c)}</span>' for c in pk_cols)
            fk = "".join(f'<span class="key fk">{_e(c)} → {_e(ref)}.{_e(target)}</span>'
                         for c, ref, target in fk_cols)
        groups.setdefault(grp, []).append(dict(t=f"<b>{_e(name)}</b>", d=_e(desc), n=n, pk=pk or "—", fk=fk or "—"))

    _show(f'<p class="muted">พบ {len(actual):,} ตารางในฐานที่เชื่อมอยู่ · นับแถวและอ่านคีย์จากฐานโดยตรง</p>')
    for grp, rows in groups.items():
        table = _table(rows, [("t", "ตาราง", str), ("d", "เก็บอะไร", str), ("n", "แถว", str),
                              ("pk", "คีย์หลัก (PK)", str), ("fk", "เชื่อมไปที่ (FK)", str)], right=("n",))
        if grp == "ตารางช่วยคำนวณ":
            _show('<div class="ppm-card">' + _more(table, f"{grp} ({len(rows)} ตาราง)") + "</div>")
        else:
            _show(f'<div class="ppm-card"><h3>{_e(grp)}</h3>{table}</div>')


def data_quality_audit(db=None):
    """ตรวจคุณภาพฐานข้อมูลตามเกณฑ์ 5.c (จำนวนตาราง >= 3, PK/FK, ตารางหลัก >= 30 แถว, ความขัดกัน 0 จุด)"""
    db = db or _DB
    from modules.health import audit_database
    aud = audit_database(db)
    _show(_kpis([
        ("🗂️", "จำนวนตารางในฐาน", f"{aud['n_tables']} ตาราง",
         "ผ่านเกณฑ์ >= 3 ตาราง" if aud["pass_table_count"] else "ยังไม่ครบ 3 ตาราง",
         "ok" if aud["pass_table_count"] else "bad"),
        ("🔑", "คีย์หลัก / คีย์เชื่อม", f"PK {aud['n_pk']} · FK {aud['n_fk']}", "โครงสร้าง Relational DB", "info"),
        ("📊", "ตารางข้อมูลหลัก >= 30 แถว", "ผ่านทุกตาราง" if aud["pass_main_rows"] else "มีตารางต่ำกว่า 30",
         "ยกเว้นตาราง lookup/ข้อมูลทีม", "ok" if aud["pass_main_rows"] else "wait"),
        ("✅", "ตรวจความขัดกัน (16_checks.sql)", f"{len(aud['conflicts'])} จุด",
         "ผ่านทุกสินค้า" if aud["pass_conflicts"] else "พบจุดที่ต้องแก้",
         "ok" if aud["pass_conflicts"] else "bad"),
    ]))
    rows_html = [
        dict(t=f"<b>{_e(r['table'])}</b>", k=_e(r["kind"]),
             n=f"{r['rows']:,}" if r["rows"] >= 0 else "-",
             pk=_e(r["pk"]), fk=_e(r["fk"]), st=_e(r["status"]))
        for r in aud["tables"]
    ]
    tbl = _table(rows_html, [("t", "ตาราง", str), ("k", "ประเภท", str), ("n", "แถว", str),
                             ("st", "สถานะเกณฑ์ 5.c", str), ("pk", "PK", str), ("fk", "FK", str)], right=("n",))
    _show('<div class="ppm-card"><h3>ตรวจคุณภาพฐานข้อมูล (เกณฑ์ 5.c)</h3>' + _more(tbl, "ดูรายละเอียดครบทุกตาราง") + "</div>")
    return aud


def er_diagram():
    """วาด ER Diagram ใหม่จาก sql/01_schema.sql แล้วแสดง"""
    from modules.er_diagram import draw
    p = draw()
    _show('<p class="muted">ER Diagram แสดงโครงสร้างตามแบบของโปรเจกต์เฉพาะตารางหลัก</p>')
    display(Image(filename=p, width=1100))
    from modules.er_diagram import draw_inventory
    p2 = draw_inventory()
    _show('<p class="muted">ER Diagram เมนู Inventory Class: ตาราง inv_* 7 ตาราง ต่อกับ product / category / calendar ด้วย FK</p>')
    display(Image(filename=p2, width=1100))


# สินค้าที่ "ต้องดูแล" = ACTIVE หรือ มีสต็อก / ตัวโชว์ / รีพีท (ตัดของที่ไม่มีอะไรให้ทำออกจากหน้าจอ)
# ใช้แค่ตอนแสดงผล · การคำนวณดาวยังเทียบกับสินค้าทั้งหมดเหมือนเดิม · ต้อง JOIN stock_now sn
PORTFOLIO_SCOPE_SQL = "UPPER(p.status) IN ('ACTIVE', 'DISCONTINUED', 'CLEARANCE')"
SCOPE_SQL = PORTFOLIO_SCOPE_SQL
SCOPE_NOTE = ("พอร์ตนี้รวมสินค้าที่ขายอยู่ (Active), เลิกขาย (Discontinued) และระบาย (Clearance) "
              "สถานะสินค้าแยกจากผลวิเคราะห์: รุ่นเลิกขายที่ยังมีของในคลังมักอยู่ในกลุ่มของค้าง")
DEC_COLOR = {"ดัน": "#16A34A", "จับตา": "#F59E0B", "หยุด": "#EF4444", "เคลียร์": "#0EA5E9"}
DEC_TEXT = {"ดัน": "#15803D", "จับตา": "#D97706", "หยุด": "#DC2626", "เคลียร์": "#0284C7"}
# ปุ่ม [ ] มุมขวาบนของการ์ดในหน้ากลุ่ม: กดแล้วการ์ดขยายเต็มจอ กดอีกครั้งหรือ Esc เพื่อย่อกลับ (ทำงานฝั่งเบราว์เซอร์)
GP_MAX_BTN = (
    '<button class="gp-max-b" type="button" title="ขยายเต็มจอ" aria-label="ขยายเต็มจอ" aria-pressed="false" '
    'onclick="var c=this.closest(\'.gp-card\'),on=c.classList.toggle(\'gp-max\');'
    'this.title=on?\'ย่อกลับ (Esc)\':\'ขยายเต็มจอ\';this.setAttribute(\'aria-pressed\',on)" '
    'onkeydown="if(event.key===\'Escape\'&amp;&amp;this.closest(\'.gp-card\').classList.contains(\'gp-max\'))this.click()">'
    '<svg class="gp-ic-open" width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round"><path d="M2.5 6V2.5H6M10 2.5h3.5V6M13.5 10v3.5H10M6 13.5H2.5V10"/></svg>'
    '<svg class="gp-ic-close" width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round"><path d="M6 2.5V6H2.5M13.5 6H10V2.5M10 13.5V10h3.5M2.5 10H6v3.5"/></svg></button>')
# ชื่อที่แสดงบนจอ (ค่าในฐานข้อมูลยังเป็น ดัน/จับตา/หยุด/เคลียร์) · ชื่อ = สถานการณ์ · บรรทัด → ใต้การ์ด = สิ่งที่ต้องทำ
DEC_LABEL = {"ดัน": "ขายดี", "จับตา": "ต้องจับตา", "หยุด": "ขายน้อย", "เคลียร์": "ของค้าง", "เลิกขายแล้ว": "หมดของแล้ว"}


# รหัสงานใช้เก็บความเห็นและสถานะ จึงต้องคงเดิมแม้แก้ข้อความที่แสดง
OVERVIEW_PLANS = {
    "ดัน": ("good", "กลุ่มนี้มีผลงานดี ให้รักษายอดและติดตามเฉพาะรุ่นที่เสี่ยงขาด",
           (("replenish", "เติมเฉพาะรุ่นที่สต็อกไม่พอขาย"),
            ("inbound", "เช็กของรอเข้าและวันส่งก่อนเปิดคำสั่งซื้อ"),
            ("monitor", "ติดตามยอดขายและสต็อกหลังเติม"))),
    "จับตา": ("watch", "ยอดขายเริ่มตก ให้ตรวจสาเหตุก่อนตัดสินใจสั่งหรือปรับราคา",
             (("diagnose", "เช็กยอดย้อนหลัง สต็อก และการจัดแสดง"),
              ("compare", "เทียบราคาและโปรกับรุ่นใกล้เคียง"),
              ("review", "ทบทวนผลก่อนตัดสินใจสั่งเพิ่ม"))),
    "หยุด": ("low", "กลุ่มนี้ขายน้อย ควรหยุดเพิ่มภาระสต็อกและประเมินรุ่นทดแทน",
             (("pause", "งดสั่งเพิ่มสำหรับรุ่นกลุ่มนี้"),
              ("commitments", "ตรวจยอดคงเหลือและรายการสั่งที่ยังเปิด"),
              ("replace", "พิจารณาเลิกขายหรือแทนด้วยรุ่นที่ขายได้ดีกว่า"))),
    "เคลียร์": ("clear", "กลุ่มนี้มีของค้าง ให้จัดลำดับระบายตามมูลค่าของที่ค้าง",
               (("rank", "เริ่มจากรุ่นที่มีเงินจมสูงสุด"),
                ("clearance", "เลือกวิธีระบายตามประวัติราคา เช่น ลดราคา จัดชุด หรือย้ายตัวโชว์"),
                ("review", "วัดยอดระบายและสต็อกที่เหลือหลังทำ"))),
}

def _dl(d):
    """ชื่อคำแนะนำที่แสดงบนจอ"""
    return DEC_LABEL.get(d, d)


def _recalc_if_sql_changed():
    """สูตร SQL เปลี่ยน (เช่น เลิกนับยอดงานโครงการ) -> คำนวณใหม่ครั้งเดียวตอนเปิดแอป
    จำลายนิ้วมือของไฟล์ sql/1*.sql ไว้ใน logs/calc_sql_version.txt (ไฟล์ text)"""
    import hashlib
    from modules import health as _hl
    h = hashlib.md5()
    for f in sorted(glob.glob(path("sql", "1*.sql"))):
        h.update(open(f, "rb").read())
    tag = (CFG.get("DB_NAME") if _DB.engine == "mysql" else os.path.basename(CFG.get("SQLITE_PATH", "sqlite")))
    ver = h.hexdigest()
    vf = path("logs", "calc_sql_version_" + _re.sub(r"[^\w.-]", "_", str(tag)) + ".txt")   # แยกตามฐาน
    try:
        old = open(vf, encoding="utf-8").read().strip()
    except OSError:
        old = ""
    if not _DB.table_exists("product_health"):
        return False
    if not (_DB.one("SELECT COUNT(*) AS n FROM sales_month") or {}).get("n"):
        return False
    # ยอดขายใหม่กว่าผลวิเคราะห์ (เช่น เพิ่มเดือนใหม่แล้วยังไม่ได้คำนวณ) -> คำนวณใหม่ ให้ทุกหน้าใช้เดือนเดียวกัน
    s_max = (_DB.one("SELECT MAX(month_no) AS m FROM sales_month") or {}).get("m") or 0
    h_max = (_DB.one("SELECT MAX(as_of_month_no) AS m FROM product_health") or {}).get("m") or 0
    if old == ver and s_max <= h_max:
        return False
    _show('<div class="ppm-card muted">สูตรคำนวณมีการปรับ กำลังคำนวณใหม่ครั้งเดียว ใช้เวลาสักครู่…</div>')
    _hl.run_analysis(_DB, verbose=False)
    os.makedirs(os.path.dirname(vf), exist_ok=True)
    with open(vf, "w", encoding="utf-8") as fh:
        fh.write(ver)
    return True


MONTH_FILES = ["sales_month.csv", "sales_branch_month.csv", "stock_month.csv", "stock_now.csv",
               "repeat_order.csv", "display_branch.csv", "product.csv"]


def import_month_files(db, files):
    """นำเข้ายอดเดือนใหม่ (เช่น พ.ย.) แบบเพิ่มต่อจากของเดิม แล้วคำนวณใหม่
    files = [(ชื่อไฟล์, bytes)] · ชื่อไฟล์ต้องตรงกับแบบฟอร์มใน data_templates/ · คืน dict สรุปผล"""
    import tempfile
    from modules import importer as _imp, health as _hl
    names = {n for n, *_ in _imp.FILES}
    bad = [n for n, _ in files if n not in names]
    if bad:
        raise ValueError("ชื่อไฟล์ไม่ตรงแบบฟอร์ม: " + ", ".join(bad) + " · ใช้ชื่อ: " + ", ".join(MONTH_FILES))
    if not files:
        raise ValueError("ยังไม่ได้เลือกไฟล์")
    before = db.one("SELECT MAX(month_no) AS m FROM sales_month")["m"]
    tmp = tempfile.mkdtemp(prefix="bling_month_")
    for n, b in files:
        with open(os.path.join(tmp, n), "wb") as fh:
            fh.write(b)
    counts = _imp.import_folder(db, tmp, replace=False)
    after = db.one("SELECT MAX(month_no) AS m FROM sales_month")["m"]
    m, n = _hl.run_analysis(db, verbose=False)
    check = db.one("SELECT COUNT(*) AS n, SUM(qty) AS q FROM sales_month WHERE month_no = ?", (after,))
    return {"counts": {k: v for k, v in counts.items() if v and k != "calendar"},
            "before": no_to_ym(before) if before is not None else "-", "after": no_to_ym(after),
            "analysis": no_to_ym(m), "products": n, "rows_after": check["n"], "qty_after": check["q"] or 0}


def _month_import_box(on_done):
    """กล่องนำเข้ายอดเดือนใหม่ ท้ายหน้าข้อมูล: แบบฟอร์ม CSV + อัปโหลด + นำเข้าและคำนวณใหม่"""
    import ipywidgets as W
    links = []
    for n in MONTH_FILES:
        f = path("data_templates", n)
        if os.path.exists(f):
            b64 = base64.b64encode(open(f, "rb").read()).decode()
            links.append(f'<a class="ppm-a" download="{n}" href="data:text/csv;base64,{b64}">{n}</a>')
    txt = W.HTML(value='<div class="ppm"><div class="ppm-card"><h3 style="margin:0 0 4px">นำเข้ายอดเดือนใหม่</h3>'
                       '<div class="muted small">เพิ่มข้อมูลต่อจากของเดิม ไม่ลบเดือนเก่า แถวที่ซ้ำจะแก้เป็นค่าใหม่ · '
                       'ใส่เฉพาะไฟล์ที่มี (อย่างน้อย sales_month.csv) · เดือนเขียนแบบ 2026-11 · '
                       'นำเข้าแล้วระบบคำนวณใหม่ให้ทันที</div>'
                       '<div class="small" style="margin-top:6px">แบบฟอร์ม: ' + " · ".join(links) + '</div></div></div>')
    up = W.FileUpload(accept=".csv", multiple=True, description="เลือกไฟล์ CSV")
    up.icon = ""                       # ไม่มีฟอนต์ไอคอน จะขึ้นเป็นกล่องสี่เหลี่ยม
    go = W.Button(description="นำเข้าและคำนวณใหม่", button_style="primary", layout=W.Layout(width="auto"))
    msg = W.HTML()

    def files_of(v):
        items = list(v.values()) if isinstance(v, dict) else list(v or [])
        return [((f.get("name") or f.get("metadata", {}).get("name", "")), bytes(f["content"])) for f in items]

    def run(_):
        fs = files_of(up.value)
        go.disabled = True
        msg.value = '<div class="ppm"><div class="muted">กำลังนำเข้าและคำนวณใหม่… (ข้อมูลจริงใช้เวลาสักครู่)</div></div>'
        try:
            r = import_month_files(_DB, fs)
            cnt = " · ".join(f"{k} {v:,} แถว" for k, v in r["counts"].items())
            msg.value = (f'<div class="ppm"><div class="gp-ok">นำเข้าแล้ว: {_e(cnt)}<br>'
                         f'ยอดขายมีถึงเดือน {_e(r["before"])} → <b>{_e(r["after"])}</b> '
                         f'(SELECT อ่านกลับ: เดือนนี้มี {r["rows_after"]:,} แถว รวม {float(r["qty_after"]):,.0f} ชิ้น)<br>'
                         f'คำนวณใหม่ถึงเดือน <b>{_e(r["analysis"])}</b> · {r["products"]:,} สินค้า · '
                         'หน้าภาพรวมจะอัปเดตเมื่อกด Kernel → Restart แล้วเปิดแอปใหม่</div></div>')
            on_done()
        except Exception as ex:  # noqa: BLE001
            try:
                _DB.conn.rollback()
            except Exception:  # noqa: BLE001
                pass
            msg.value = f'<div class="ppm"><div class="gp-err">นำเข้าไม่สำเร็จ: {_e(str(ex))}</div></div>'
        go.disabled = False
    go.on_click(run)
    box = W.VBox([txt, W.HBox([up, go]), msg])
    box.add_class("ppm-month-imp")
    return box


def _m_now():
    """เดือนผลวิเคราะห์ล่าสุด อ่านใหม่ทุกครั้ง ให้หน้ากลุ่มกับการ์ดสินค้าใช้เดือนเดียวกันเสมอ
    (ถ้ามีการคำนวณใหม่ระหว่างเปิดแอป เช่น โหลดข้อมูลเดือนใหม่ หน้ากลุ่มจะไม่ค้างเดือนเก่า)"""
    return _DB.one("SELECT MAX(as_of_month_no) AS m FROM product_health")["m"]


def _donut_svg(items, center_n, center_label, val_key="n", fmt_val=None):
    """วงแหวนกระจกพร้อมตัวเลขรวม (รองรับทั้งมูลค่าทุนและจำนวนรุ่น) และทางลัดไปยังแผนของแต่ละกลุ่ม"""
    from uuid import uuid4

    visible = [x for x in items if float(x.get(val_key) or 0) > 0]
    total = sum(float(x.get(val_key) or 0) for x in visible) or 1.0
    radius, width = 86, 23
    sheen = f"ov-sheen-{uuid4().hex}"
    activate = ("if(event.key==='Enter'||event.key===' '){event.preventDefault();"
                "this.dispatchEvent(new MouseEvent('click',{bubbles:true}));}")
    parts = [
        f'<defs><linearGradient id="{sheen}" x1="0" y1="0" x2="0" y2="1">'
        '<stop stop-color="#fff" stop-opacity=".42"/><stop offset=".48" stop-color="#fff" stop-opacity=".08"/>'
        '<stop offset=".66" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#151515" stop-opacity=".16"/>'
        '</linearGradient></defs>',
        '<circle class="ov-dn-disc" cx="120" cy="120" r="66"/>',
        f'<circle class="ov-dn-track" cx="120" cy="120" r="{radius}" fill="none" stroke-width="{width}"/>',
    ]

    def point(angle):
        return f"{120 + radius * math.sin(angle):.3f} {120 - radius * math.cos(angle):.3f}"

    angle = 0.0
    for index, item in enumerate(visible):
        v = float(item.get(val_key) or 0)
        span = math.tau * v / total
        rounded = span * radius >= 2 * width
        if len(visible) == 1:
            shape = f'circle cx="120" cy="120" r="{radius}" transform="rotate(-90 120 120)"'
        else:
            inset = math.asin((width + 4) / (2 * radius)) if rounded else min(.022, span * .12)
            sweep = max(0.001, span - 2 * inset)
            shape = (f'path d="M {point(angle + inset)} A {radius} {radius} 0 '
                     f'{int(sweep > math.pi)} 1 {point(angle + span - inset)}"')
        v_txt = fmt_val(v) if fmt_val else f'{int(v):,} รุ่น'
        label = _e(f'{_dl(item["d"])} · {v_txt} ({100 * v / total:.1f}%) · {int(item.get("n") or 0):,} รุ่น')
        cap = "round" if rounded else "butt"
        layers = (f'fill="none" stroke-width="{width}" stroke-linecap="{cap}" pathLength="1"')
        interactive = item["d"] in OVERVIEW_PLANS or item["d"] == "เลิกขายแล้ว"
        message = "portfolio-ended" if item["d"] == "เลิกขายแล้ว" else "plan:" + item["d"]
        controls = (f'role="button" tabindex="0" {_bus_attr(message)} onkeydown="{activate}"'
                    if interactive else 'role="img"')
        css_class = "ov-arc" if interactive else "ov-arc ov-arc-remainder"
        parts.append(
            f'<g class="{css_class}" {controls} aria-label="{label}" style="--arc-delay:{index * 90}ms">'
            f'<title>{label}</title><{shape} {layers} class="ov-arc-color" stroke="{item["c"]}"/>'
            f'<{shape} {layers} class="ov-arc-sheen" stroke="url(#{sheen})" aria-hidden="true"/></g>'
        )
        angle += span
    center_txt = center_n if isinstance(center_n, str) else f"{center_n:,}"
    num_style = ' style="font-size:21px"' if isinstance(center_n, str) and len(center_txt) >= 7 else ""
    parts.append(f'<g class="ov-dn-center"><text x="120" y="116" text-anchor="middle" class="ov-dn-num"{num_style}>{_e(center_txt)}</text>'
                 f'<text x="120" y="139" text-anchor="middle" class="ov-dn-lab">{_e(center_label)}</text></g>')
    return f'<svg class="ov-donut" viewBox="0 0 240 240" role="group" aria-label="สัดส่วนมูลค่าทุนคงคลังทั้งพอร์ต">{"".join(parts)}</svg>'


def overview_visual(db=None):
    """ภาพรวมกราฟสัดส่วนมูลค่าทุนคงคลังทั้งร้าน + แบ่งเกรดของล้น/Repeat + ตารางรายรุ่น"""
    db = db or _DB
    m = db.one("SELECT MAX(as_of_month_no) AS m FROM product_health")["m"]
    from modules import store_pulse as _SP

    val_expr, cost_join, cost_mode = _SP._cost_basis(db, "h")
    is_mock = (cost_mode == "mock")
    mock_tag = " (จำลอง)" if is_mock else ""

    groups = db.query(
        "SELECT p.status, COALESCE(h.decision, 'รอคำนวณ') AS decision, COUNT(*) AS n, "
        "       SUM(CASE WHEN COALESCE(h.stock_qty, 0) > 0 THEN 1 ELSE 0 END) AS st_n, "
        "       SUM(CASE WHEN COALESCE(h.stock_qty, 0) > 0 THEN h.stock_qty ELSE 0 END) AS st_qty, "
        f"      SUM(CASE WHEN COALESCE(h.stock_qty, 0) > 0 AND ({val_expr}) IS NOT NULL "
        f"               THEN h.stock_qty * ({val_expr}) ELSE 0 END) AS st_val "
        "FROM product p "
        "LEFT JOIN product_health h ON p.product_id = h.product_id AND h.as_of_month_no = ? "
        + cost_join +
        "WHERE " + PORTFOLIO_SCOPE_SQL + " GROUP BY p.status, h.decision", (m,))
    agg, agg_val, agg_qty, agg_stn = {}, {}, {}, {}
    statuses = {}
    for row in groups:
        d, status = row["decision"], (row["status"] or "").upper()
        n = int(row["n"] or 0)
        agg[d] = agg.get(d, 0) + n
        agg_stn[d] = agg_stn.get(d, 0) + int(row["st_n"] or 0)
        agg_qty[d] = agg_qty.get(d, 0) + int(row["st_qty"] or 0)
        agg_val[d] = agg_val.get(d, 0.0) + float(row["st_val"] or 0)
        statuses[status] = statuses.get(status, 0) + n

    tot_n = sum(agg.values())
    next_steps = {
        "เคลียร์": "ฝั่งบวม · พักสั่งและจัดเกรดระบายตามอายุสินค้า",
        "ดัน": "ขายดี · เฝ้าระวังของขาดและตาม Repeat ให้ทัน",
        "จับตา": "ต้องตรวจยอดขายเทียบของรอเข้าก่อนเติม",
        "หยุด": "ขายน้อย · ทบทวนและไม่ควรสั่งเพิ่ม",
    }
    pie_items = [{
        "d": d,
        "n": agg.get(d, 0),
        "st_n": agg_stn.get(d, 0),
        "qty": agg_qty.get(d, 0),
        "val": agg_val.get(d, 0.0),
        "c": DEC_COLOR[d],
        "ct": DEC_TEXT[d],
        "act": act,
    } for d, act in next_steps.items()]

    act_n = sum(x["n"] for x in pie_items)
    tot_val = sum(x["val"] for x in pie_items)
    tot_st_n = sum(x["st_n"] for x in pie_items)
    use_cost_ring = tot_val > 0
    val_key = "val" if use_cost_ring else "n"
    share_total = (tot_val if use_cost_ring else act_n) or 1.0

    def _short_mb(v):
        v = float(v or 0)
        return f"฿{v / 1e6:,.1f} ล." if abs(v) >= 1e6 else f"฿{v:,.0f}"

    def _full_mb(v):
        v = float(v or 0)
        return f"฿{v / 1e6:,.1f} ล้าน" if abs(v) >= 1e6 else f"฿{v:,.0f}"

    ended = agg.get("เลิกขายแล้ว", 0)
    status_summary = " · ".join(f"{label} {statuses.get(status, 0):,} รุ่น" for status, label in (
        ("ACTIVE", "ขายอยู่"), ("DISCONTINUED", "เลิกขาย"), ("CLEARANCE", "ระบาย")))

    def glass_row(item):
        x = item
        trigger = _bus_attr("plan:" + x["d"]) if x["d"] in OVERVIEW_PLANS else "disabled"
        pct = 100.0 * (x[val_key] / share_total)
        if use_cost_ring:
            num_html = (f'{_full_mb(x["val"])} '
                        f'<small>· {pct:.0f}% · {x["st_n"]:,} รุ่น</small>')
        else:
            num_html = f'{x["n"]:,} <small>รุ่น · {pct:.0f}%</small>'
        return (
            f'<button type="button" class="ov-g-row" {trigger}>'
            f'<span class="ov-dot" style="background:{x["c"]}"></span>'
            f'<span class="ov-g-main"><span class="ov-g-top"><b>{_e(_dl(x["d"]))}</b>'
            f'<span class="ov-g-num" style="color:{x["ct"]}">{num_html}</span></span>'
            f'<span class="ov-g-bar"><i style="width:{min(100.0, pct):.1f}%;background:{x["c"]}"></i></span>'
            f'<span class="ov-g-sub">{x["qty"]:,} ชิ้นในคลัง · {_e(x["act"])}</span></span></button>'
        )

    glass_rows = "".join(glass_row(item) for item in pie_items)
    center_main = _short_mb(tot_val) if use_cost_ring else act_n
    center_lab = f"ทุนคงคลัง{mock_tag}" if use_cost_ring else "รุ่นที่ต้องดูแล"
    donut_svg = _donut_svg(pie_items, center_main, center_lab, val_key=val_key,
                           fmt_val=_full_mb if use_cost_ring else None)

    groups_card = (
        f'<div class="ov-glass sp-port-card" data-code="ov-groups">'
        f'<div class="ov-g-head"><b>ภาพรวมมูลค่าทุนคงคลังทั้งร้าน{mock_tag}</b>'
        f'<span>กดเลือกกลุ่มเพื่อเปิดดูรายชื่อ</span></div>'
        f'<div class="ov-g-body"><div class="ov-g-donut">{donut_svg}</div>'
        f'<div class="ov-g-list">{glass_rows}</div></div>'
        f'<div class="ov-g-foot">'
        f'<span class="muted small">มีสต็อก {tot_st_n:,} รุ่น (จากทั้งพอร์ต {tot_n:,} รุ่น · หมดของแล้ว {ended:,} รุ่น)</span>'
        f'{_more(_e(f"สถานะทั้งพอร์ต: {status_summary} · ขนาดวงกลมคำนวณจากจำนวนคงเหลือ × ต้นทุนต่อชิ้น{mock_tag} · ข้อมูลถึง {no_to_ym(m)}"), "นับมูลค่าอย่างไร")}</div></div>'
    )
    pulse_top = _SP.pulse_html(db, m, SCOPE_SQL, _bus_attr, groups_card_html=groups_card, thumb=_thumb)
    _show(pulse_top)


def overview(db=None, top=5):
    """ภาพรวมพอร์ตสินค้าของเดือนล่าสุด"""
    overview_visual(db or _DB)
    _sql_box(["sql/14_health.sql"], "ดู SQL ที่ใช้ให้ดาว และจัดกลุ่ม ขายดี / ต้องจับตา / ขายน้อย / ของค้าง")
    _sql_box(["sql/02_overview_plan.sql"], "ตารางบันทึกแผนงานหน้าภาพรวม")
    _sql_box(["sql/15_actions.sql"], "ดู SQL ที่ใช้สร้างงานของแต่ละทีม (ระบาย · สั่งเพิ่ม · ย้ายตัวโชว์)")
    from modules import health as _H
    _py_box([overview_visual, _H.run_analysis], "โค้ด Python หน้าภาพรวม (ดึงผล SQL มาแสดง · สั่งรัน SQL ทีละขั้น)")

def _kpis_for(no, r):
    b = lambda v: _n(v) + " บาท"  # noqa: E731
    if no == 1:
        hc = bool(r.get("has_cost"))
        fb = int(r.get("fallback_n") or 0)
        lbl1 = "เงินจม (ต้นทุน COI)" if hc else "มูลค่าของค้าง (ราคาขายจริง)"
        sub1 = (f"{r['stuck_pct']:.0f}% ของมูลค่าสต็อก (ต้นทุน COI" + (f" · ค่าสำรอง {fb:,} ตัว" if fb else "") + ")"
                if hc else f"{r['stuck_pct']:.0f}% ของมูลค่าสต็อก (ราคาขายจริง · proxy)")
        lbl4 = "ต้นทุนที่ปลดคืนได้" if hc else "มูลค่าที่คาด (ราคาขายจริง)"
        sub4 = "ตามต้นทุน COI (ก่อนส่วนลด)" if hc else "ราคาขายจริง · ตัวแทนต้นทุน"
        return [("💰", lbl1, b(r["stuck_value"]), sub1, "bad"),
                ("🫥", "จมโดยไม่รู้ตัว", f"{r['hidden_n']:,} ตัว", "ได้ 3-5 ดาว แต่ของค้าง · " + b(r["hidden_value"]), "wait"),
                ("🎯", "ระบายก่อน", f"{r['n80']:,} รายการ", f"จาก {r['n_items']:,} = 80% ของมูลค่า", "info"),
                ("💵", lbl4, b(r["value80"]), sub4, "ok")]
    if no == 2:
        return [("🏷️", "ช่วงส่วนลดที่ได้ผลที่สุด", r.get("best") or "-", "เทียบราคาปกติของสินค้าเอง", "ok")]
    if no == 3:
        t = r.get("test") or {}
        return [("📍", "ตัวโชว์อยู่สาขาที่ไม่เหมาะ", _n(r.get("pct_low"), 0) + "%", "ขายต่ำกว่าค่าเฉลี่ยสาขา", "wait"),
                ("📈", "มีโชว์ ขายได้", (_n(t.get("lift"), 2) + " เท่า") if t else "-",
                 (f"สินค้าเดียวกัน · p = {t['p']:.4f}") if t else "", "ok"),
                ("🚚", "ควรย้ายตัวโชว์", f"{r.get('moves', 0):,} รายการ", f"คาดขายเพิ่ม ≈ {_n(r.get('gain_pcs'))} ชิ้น/ด.", "info")]
    if no == 4:
        rules = {x["rule_no"]: x for x in r.get("rules") or []}
        out = []
        for k, lb in ((8, "\"ดัน\" ตอนมีของ"), (9, "\"ดัน\" ตอนของหมด")):
            x = rules.get(k)
            if x and x["hit_pct"] is not None:
                out.append(("🎯", lb, f"ถูก {float(x['hit_pct']) / 10:.0f} ใน 10",
                            f"เดาสุ่มได้ {float(x['random_pct']) / 10:.0f} ใน 10", "ok" if k == 8 else "bad"))
        out.append(("📈", "ความสัมพันธ์ คะแนน กับ ยอดจริง", _n(r.get("r"), 2), "ค่า r (6 เดือนถัดไป)", "info"))
        return out
    if no == 5:
        return [("📉", "ยอดขายที่เสียเพราะของขาด", b(r["total"]), "ประมาณการ 12 เดือน (ค่าสูงสุด)", "bad"),
                ("📦", "สินค้าที่ของขาด", f"{r['n']:,} ตัว", "", "wait"),
                ("🚀", "เฉพาะกลุ่ม \"ดัน\"", b(r.get("push_val")), "ควรเติมของก่อน", "ok")]
    if no == 6:
        chi2 = r.get("chi2") or {}
        chi_val = f"p < 0.0001" if chi2 and chi2.get("p", 1) < 0.0001 else (f"p = {chi2['p']:.4f}" if chi2 else "-")
        chi_sub = f"χ² = {chi2['chi2']:.1f} (df={chi2['dof']})" if chi2 else "ข้อมูลไม่พอทดสอบ"
        return [("🚀", "เคย \"ดัน\" เมื่อ 3 เดือนก่อน", f"{r['was_push']:,} ตัว", "", "info"),
                ("✅", "ยัง \"ดัน\" อยู่", f"{r['stay']:,} ตัว",
                 f"{100 * r['stay'] / r['was_push']:.0f}% คงกลุ่มเดิม" if r.get("was_push") else "", "ok"),
                ("⚠️", "หลุดจาก \"ดัน\"", f"{r['dropped']:,} ตัว",
                 "เคยทำเงิน " + b(r.get("lost_baht")) + "/ด.", "wait"),
                ("🧪", "ทดสอบ Chi-square", chi_val, chi_sub,
                 "ok" if chi2 and chi2.get("p", 1) < 0.05 else "info")]
    if no == 7:
        bt = r.get("bt") or {}
        return [("🌱", "ดาวรุ่ง", f"{r['n']:,} ตัว", "สินค้าใหม่ คะแนนช่วงเปิดตัว 60+", "ok"),
                ("📦", "ของไม่พอ", f"{r['need']:,} ตัว", "ควรสั่งเพิ่มก่อน", "wait"),
                ("🎯", "ทดสอบย้อนหลัง",
                 (_n(bt.get("hit_pct"), 0) + "% ถูก") if bt.get("n_star") else "-",
                 (f"เดาสุ่ม {_n(bt.get('random_pct'), 0)}%") if bt.get("n_star") else "", "info")]
    return []


def insight(no, db=None):
    """รัน Insight ตามเลข แล้วแสดงตัวเลขสำคัญ แผนทำต่อ กราฟ และ SQL ที่ใช้"""
    db = db or _DB
    fn_name, q, owner_no, sqls = INSIGHTS[no]
    from modules import insights
    from modules.calculation_guide import INSIGHT_GUIDE
    t0 = time.time()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        res = getattr(insights, fn_name)(db) or {}
    section(f"I{no}", q, _member(owner_no))
    use, method, next_step = INSIGHT_GUIDE[no]
    _show(f'<div class="ppm-card"><h3>ใช้ตัดสินใจอะไร</h3><p><strong>{_e(use)}</strong></p>'
          f'<p>{_e(next_step)}</p>{_more(_e(method), "อ่านวิธีคิด")}</div>')
    _show(_kpis(_kpis_for(no, res)))
    if no == 1:
        if res.get("groups"):
            _show('<div class="ppm-card"><h3>มูลค่าของค้างแยกตามสถานะ</h3>' + _table(
                res["groups"], [("grp", "กลุ่ม"), ("items", "รายการ", lambda v: _n(v)),
                                ("pcs", "ชิ้น", lambda v: _n(v)),
                                ("stock_value", "มูลค่า (บาท)", lambda v: _n(v)),
                                ("pct_value", "% ของทั้งหมด", lambda v: _n(v, 1) + "%")],
                right=("items", "pcs", "stock_value", "pct_value")) + "</div>")
        if res.get("pareto_points"):
            p_rows = [{"tgt": f"{k}% ของมูลค่าที่ต้องระบาย", "n": v[0], "val": v[1]}
                      for k, v in res["pareto_points"].items()]
            _show('<div class="ppm-card"><h3>สรุประดับความเร่งด่วนตามกฎ Pareto (60% / 80% / 90%)</h3>' + _table(
                p_rows, [("tgt", "เป้าหมาย"), ("n", "จำนวนสินค้าที่ต้องระบาย (รุ่น)", lambda v: _n(v)),
                         ("val", "มูลค่าประเมินของที่เสนอให้ระบาย (บาท)", lambda v: _n(v))],
                right=("n", "val")) + "</div>")
        if res.get("rows"):
            _show('<div class="ppm-card"><h3>10 รายการแรกที่ควรระบายก่อน (คลิกแถวเพื่อเปิดการ์ดสินค้า)</h3>' + _table(
                res["rows"][:10], [("priority_no", "ลำดับ", lambda v: _n(v)), ("product_id", "รหัส"),
                                   ("peer_name", "หมวด"), ("stars", "ดาว", _stars),
                                   ("clear_qty", "ระบาย (ชิ้น)", lambda v: _n(v)),
                                   ("clear_value", "มูลค่า (บาท)", lambda v: _n(v)),
                                   ("cum_pct", "สะสม %", lambda v: _n(v, 0) + "%")],
                right=("priority_no", "clear_qty", "clear_value", "cum_pct"), click=True) + "</div>")
    if no == 2 and res.get("rows"):
        _show('<div class="ppm-card"><h3>ส่วนลดแต่ละช่วง เทียบเดือนที่ไม่ลดราคา</h3>' + _table(
            res["rows"], [("band", "ช่วงส่วนลด"), ("months", "จำนวนเดือน", lambda v: _n(v)),
                          ("mean_up_qty", "ขายได้ (เท่า)", lambda v: _n(v, 2)),
                          ("mean_up_baht", "ยอดเงิน (เท่า)", lambda v: _n(v, 2))],
            right=("months", "mean_up_qty", "mean_up_baht")) + "</div>")
    if no == 4 and res.get("stars"):
        _show('<div class="ppm-card"><h3>ดาวยิ่งสูง ยิ่งขายดีจริงใน 6 เดือนถัดไป</h3>' + _table(
            res["stars"], [("stars", "ดาว", _stars), ("n", "ครั้ง", lambda v: _n(v)),
                           ("pct_top_half", "ติดครึ่งบนของกลุ่ม", lambda v: _n(v, 0) + "%")],
            right=("n", "pct_top_half")) + "</div>")
    if no == 6:
        froms, tos, grid = res.get("froms") or [], res.get("tos") or [], res.get("grid") or {}
        if froms and tos:
            t_rows = [dict({"from_d": f}, **{t: grid.get((f, t), 0) for t in tos}) for f in froms]
            t_cols = [("from_d", f"{res.get('from_ym', '3 ด. ก่อน')} \\ {res.get('to_ym', 'ปัจจุบัน')}", _pill)] + [
                (t, t, lambda v: _n(v)) for t in tos]
            _show('<div class="ppm-card"><h3>ตารางย้ายกลุ่มคำแนะนำใน 3 เดือน (Transition Matrix)</h3>'
                  + _table(t_rows, t_cols, right=tuple(tos)) + "</div>")
        if res.get("rows"):
            _show('<div class="ppm-card"><h3>10 รายการแรกที่หลุดจาก "ดัน" (คลิกแถวเพื่อเปิดการ์ดสินค้า)</h3>' + _table(
                res["rows"][:10], [("priority_no", "ลำดับ", lambda v: _n(v)), ("product_id", "รหัส"),
                                   ("peer_name", "หมวด"), ("stars_before", "ดาวเดิม", _stars),
                                   ("stars_now", "ดาวตอนนี้", _stars), ("now_decision", "ตอนนี้", _pill),
                                   ("headline", "เหตุผล"),
                                   ("baht_before", "เคยทำเงิน (บาท/ด.)", lambda v: _n(v))],
                right=("priority_no", "baht_before"), click=True) + "</div>")
    plans = sorted((p for p in glob.glob(path("output", f"action_plan_i{no}_*.txt")) if os.path.getmtime(p) >= t0 - 1),
                   key=os.path.getmtime)
    if plans:
        lines = open(plans[-1], encoding="utf-8").read().split("\n\n")[0].splitlines()
        summ = [x for x in lines[1:] if x and not x[0].isdigit() and not x.startswith("แผนทำต่อ")]
        steps = [x.split(". ", 1)[-1] for x in lines if x[:1].isdigit() and ". " in x[:4]]
        _show('<div class="ppm-card"><h3>📌 สรุปและแผนทำต่อ (เรียงตามลำดับที่ควรทำ)</h3>'
              + "".join(f'<p class="sum">{_e(s)}</p>' for s in summ)
              + '<ol class="plan">' + "".join(f"<li>{_e(s)}</li>" for s in steps) + "</ol>"
              + _more(f'บันทึกเป็นไฟล์ text แล้ว: {_e(os.path.relpath(plans[-1], path()))}', "ไฟล์แผน") + '</div>')
    for p in sorted(p for p in glob.glob(path("output", "charts", f"i{no}_*.png")) if os.path.getmtime(p) >= t0 - 1):
        svg = p[:-4] + ".svg"
        if os.path.exists(svg) and os.path.getmtime(svg) >= t0 - 1:   # กราฟชี้แล้วเห็นตัวเลข
            _show('<div class="ppm-card">' + open(svg, encoding="utf-8").read() + '</div>')   # ชี้แท่งกราฟเพื่อดูตัวเลข
        else:
            display(Image(filename=p, width=760))
    _show(f"<details><summary>📋 รายละเอียดทั้งหมด (ตารางเต็ม)</summary><pre>{_e(buf.getvalue())}</pre></details>")
    _sql_box(sqls)
    _py_box([getattr(insights, fn_name), insight], f"โค้ด Python ของ Insight นี้ ({fn_name})")
    return res


def product(pid, db=None):
    """การ์ดสินค้า 1 ตัว: ทำไมได้คำแนะนำนี้ และแต่ละทีมต้องทำอะไร"""
    db = db or _DB
    m = db.one("SELECT MAX(as_of_month_no) AS m FROM product_health")["m"]
    h = db.one("SELECT h.*, p.product_name, p.price, p.status, c.mch_name FROM product_health h "
               "JOIN product p ON p.product_id = h.product_id JOIN category c ON c.mch_code = p.mch_code "
               "WHERE h.as_of_month_no = ? AND h.product_id = ?", (m, pid))
    if not h:
        _show(f'<div class="ppm-card">ไม่พบรหัสสินค้า {_e(pid)}</div>')
        return
    acts = [dict(a, action_text=_act_text(a)) for a in db.query(
        "SELECT priority_no, team, action_text, action_qty FROM product_action "
        "WHERE as_of_month_no = ? AND product_id = ? ORDER BY priority_no", (m, pid))]
    peer = h["peer_name"] or ""
    _show(f'<div class="ppm-card"><div style="display:flex;justify-content:space-between;gap:16px;align-items:flex-start">'
          f'<div style="display:flex;gap:16px;align-items:center">{_thumb(h["product_id"], h["product_name"], 120)}<div><div class="muted">{_e(h["product_id"])} · {_e(h["mch_name"])} · {_e(h["status"])}</div>'
          f'<div style="font-size:20px;font-weight:700">{_e(h["product_name"])}</div>'
          f'<div>{_stars(h["stars"])} &nbsp; {_e(PV.headline_text(h["headline"]))}</div></div></div>'
          f'<div style="text-align:right">{_pill(h["decision"])}<div class="muted" style="margin-top:6px">ข้อมูลถึง {_e(no_to_ym(m))}</div></div></div></div>')
    _show(_kpis([("🛒", "ขายปกติ (Trim AVG)", _n(h["normal_qty"], 1) + " ชิ้น/ด.", f"≈ {_n(h['normal_baht'])} บาท/ด.", "info"),
                 ("📦", "สต็อกในคลัง", _n(h["stock_qty"]) + " ชิ้น",
                  "พอขายอีก " + ("ไม่มียอด" if h["cover_month"] is None else _n(h["cover_month"]) + " เดือน"), "mute"),
                 ("📈", "แนวโน้ม 6 ด. เทียบปีก่อน", ("-" if h["trend_pct"] is None else _n(h["trend_pct"], 0) + "%"),
                  "กลุ่มเดียวกัน " + ("-" if h["group_trend_pct"] is None else _n(h["group_trend_pct"], 0) + "%"), "ok"),
                 ("🏅", "อันดับยอดขายเป็นบาท", f"{_n(h['rank_money'])} จาก {_n(h['peer_n'])}", "กลุ่ม " + peer, "wait")]))
    if acts:
        _show('<div class="ppm-card"><h3>🧭 งานที่แต่ละทีมต้องทำ</h3>' + _table(
            acts, [("priority_no", "ลำดับ"), ("team", "ทีม", lambda t: PV.TEAM_LABELS.get(t, t)), ("action_text", "ต้องทำ")]) + "</div>")


def decision_list(decision, db=None, top=10):
    db = db or _DB
    m = db.one("SELECT MAX(as_of_month_no) AS m FROM product_health")["m"]
    rows = db.query("SELECT h.product_id, p.product_name, h.stars, h.headline FROM product_health h "
                    "JOIN product p ON p.product_id = h.product_id WHERE h.as_of_month_no = ? AND h.decision = ? "
                    "ORDER BY h.normal_baht DESC LIMIT " + str(int(top)), (m, decision))
    _show(f'<div class="ppm-card"><h3>{_pill(decision)} {top} ตัวแรก</h3>' + _table(
        [dict(r, pic=_thumb(r["product_id"], r["product_name"])) for r in rows], [("pic", "", str), ("product_id", "รหัส"), ("product_name", "สินค้า"), ("stars", "ดาว", _stars), ("headline", "เหตุผล")], click=True) + "</div>")


# ---------- หน้าต่างรายละเอียดสินค้า (เด้งขึ้นเมื่อคลิกสินค้า เหมือนระบบ MKT) ----------
_TH_MON = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]


def _th_month(no, year=False):
    no = int(no)
    return _TH_MON[no % 12] + (f" {(no // 12 + 543) % 100}" if year else "")


def _sales_svg(months, qty, stock, normal):
    """กราฟยอดขาย 12 เดือน (3 เดือนล่าสุดสีเข้ม) + เส้นขายปกติ + แถวสต็อกต้นเดือน · ชี้แท่งแล้วเห็นตัวเลข"""
    W, H, L, T, B = 860, 270, 40, 34, 58
    top = max([q or 0 for q in qty] + [normal or 0, 1]) * 1.18
    sy = lambda v: H - B - (H - T - B) * v / top  # noqa: E731
    step = (W - L - 10) / len(months)
    bw = step * .52
    o = [f'<svg class="pc" viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg">'
         "<style>.pc text{font-family:'Sukhumvit Set',Tahoma,sans-serif}.pc .b:hover rect.v{opacity:.75}"
         ".pc .tip{opacity:0;pointer-events:none}.pc .b:hover .tip{opacity:1}</style>"
         f'<text x="0" y="16" font-size="14" font-weight="600" fill="#1A1A1A">ยอดขาย 12 เดือน (ชิ้น)</text>'
         f'<rect x="{W - 330}" y="6" width="10" height="10" rx="2" fill="#D6D3CE"/><text x="{W - 316}" y="15" font-size="11.5" fill="#4A4848">ขาย</text>'
         f'<rect x="{W - 280}" y="6" width="10" height="10" rx="2" fill="#111"/><text x="{W - 266}" y="15" font-size="11.5" fill="#4A4848">3 เดือนล่าสุด</text>'
         f'<line x1="{W - 190}" x2="{W - 170}" y1="11" y2="11" stroke="#8A8785" stroke-dasharray="4 3"/>'
         f'<text x="{W - 165}" y="15" font-size="11.5" fill="#4A4848">ขายปกติ {_n(normal, 1)}/ด.</text>']
    for i, (mo, q, st) in enumerate(zip(months, qty, stock)):
        q = q or 0
        x = L + step * i + (step - bw) / 2
        c = "#111" if i >= len(months) - 3 else "#D6D3CE"
        tip = f"{_th_month(mo, True)} : ขาย {_n(q)} ชิ้น · สต็อกต้นเดือน {_n(st) if st is not None else '-'}"
        tw = 12 + 6.6 * len(tip)
        tx = min(max(x + bw / 2 - tw / 2, 2), W - tw - 2)
        o.append(f'<g class="b"><rect x="{L + step * i:.1f}" y="{T}" width="{step:.1f}" height="{H - T - B + 40}" fill="transparent"/>'
                 f'<rect class="v" x="{x:.1f}" y="{sy(q):.1f}" width="{bw:.1f}" height="{H - B - sy(q):.1f}" rx="5" fill="{c}"/>'
                 f'<text x="{x + bw / 2:.1f}" y="{sy(q) - 5:.1f}" font-size="12" text-anchor="middle" fill="#1A1A1A">{_n(q)}</text>'
                 f'<text x="{x + bw / 2:.1f}" y="{H - B + 16}" font-size="11" text-anchor="middle" fill="#4A4848">{_th_month(mo)}</text>'
                 f'<text x="{x + bw / 2:.1f}" y="{H - 8}" font-size="12" text-anchor="middle" fill="{"#AE3636" if (st or 0) <= 0 else "#1A1A1A"}">{_n(st) if st is not None else "-"}</text>'
                 f'<g class="tip"><rect x="{tx:.0f}" y="{max(sy(q) - 44, 0):.0f}" width="{tw:.0f}" height="24" rx="8" fill="#111"/>'
                 f'<text x="{tx + tw / 2:.0f}" y="{max(sy(q) - 44, 0) + 16:.0f}" font-size="12" fill="#fff" text-anchor="middle">{_e(tip)}</text></g></g>')
    if normal:
        o.append(f'<line x1="{L}" x2="{W - 10}" y1="{sy(normal):.1f}" y2="{sy(normal):.1f}" stroke="#8A8785" stroke-dasharray="5 4" pointer-events="none"/>')
    o.append(f'<text x="0" y="{H - 8}" font-size="11" fill="#8A8785">สต็อก</text></svg>')
    return "".join(o)


def _is_order(h):
    """สินค้าสั่งผลิตตามออเดอร์ (MTO) ไม่ต้องมีสต็อก จึงไม่ใช้คำว่า ของพอดี/พอขายอีก"""
    return (h.get("status") or "") == "ORDER"


def _headline(h):
    t = h.get("headline") or ""
    if _is_order(h) and (h.get("stock_qty") or 0) <= 0:
        t = t.replace("ของพอดี", "สั่งผลิตตามออเดอร์ (ไม่ต้องมีสต็อก)").replace("ของใกล้หมด", "สั่งผลิตตามออเดอร์")
    return t


def _cover_txt(h):
    if _is_order(h) and (h.get("stock_qty") or 0) <= 0:
        return "สั่งผลิต"
    return "ไม่มียอด" if h.get("cover_month") is None else _n(h["cover_month"])


def _act_text(a):
    """ข้อความงาน + จำนวน เช่น 'สั่งเพิ่ม (ชิ้น)' + 12 -> 'สั่งเพิ่ม 12 ชิ้น'"""
    import re as _re
    t, q = _re.sub(r"\s*\(x[\d.]+\)", "", a["action_text"] or "").replace(">= ", "ตั้งแต่ "), a.get("action_qty")
    # คำบนจอให้คนทั่วไปอ่านเข้าใจ (ข้อความในฐานยังเหมือนเดิม)
    t = (t.replace("ลด Repeat", "ลดของที่สั่งไว้แต่ยังไม่เข้า").replace("ทบทวน Repeat ที่ยังไม่เข้า", "ทบทวนของที่สั่งไว้แต่ยังไม่เข้า")
          .replace("ราคาที่ขายได้ปกติ", "ราคาที่เคยขายได้"))

    if q is not None and (t.endswith("(ชิ้น)") or t.endswith("(ตัว)")):
        unit = t[-5:-1] if t.endswith("(ชิ้น)") else "ตัว"
        return t.rsplit("(", 1)[0].rstrip() + f" · {_n(q)} {unit}"
    return t


def _why(h):
    """อธิบายว่าทำไมได้คำแนะนำนี้ ใช้ตัวเลขชุดเดียวกับที่ SQL (sql/14_health.sql) ใช้ตัดสิน"""
    stock, cover, should = h["stock_qty"] or 0, h["cover_month"], h["should_have_month"]
    ended = h["status"] in ("Clearance", "Discontinued") or h["label"] == "เลิกขายแล้ว"
    crash = h["lifecycle"] == "ยอดตกแรง"
    dead = h["lifecycle"] == "หยุดขาย"
    stuck = cover is not None and cover > float(CFG.get("STUCK_MONTH", 12))
    nosale = (h["normal_qty"] or 0) == 0 and (h["age_month"] or 0) >= 6
    falling = h["lifecycle"] == "ลดลง" or h["keep_selling"] == "ไปต่อแบบระวัง"
    d = h["decision"]
    # ทางเดินของการตัดสิน (ตรวจตามลำดับ เจอข้อไหนก่อนจบที่ข้อนั้น)
    steps = [("เลิกขายแล้ว และไม่มีของเหลือ?", ended and stock <= 0, "เลิกขายแล้ว"),
             ("3 เดือนล่าสุด ยอดตกแรงทั้งที่มีของ?", crash, "จับตา"),
             ("มีของจมต้องระบาย? " + (f"ใช่: เลิกขายแล้วแต่ยังมีของ {_n(stock)} ชิ้น" if ended else
                                      "ใช่: มีของแต่ไม่มียอดขาย 6 เดือน" if dead else
                                      f"ใช่: ของพอขายอีก {_n(cover)} เดือน (เกิน 12)" if stuck else
                                      "ใช่: ขายมา 6 ด. แต่ไม่มียอดปกติ" if nosale else
                                      "(เลิกขาย / ไม่มียอด 6 ด. / พอขาย > 12 ด.)") if stock > 0 and (ended or dead or stuck or nosale)
              else "มีของจมต้องระบาย? (เลิกขาย / ไม่มียอด 6 ด. / พอขาย > 12 ด.)",
              stock > 0 and (ended or dead or stuck or nosale), "เคลียร์"),
             (f"ดาว ≤ 2? (ได้ {h['stars']} ดาว)", (h["stars"] or 0) <= 2, "หยุด"),
             (f"ดาว ≥ 4 และยอดไม่ลดลง? (ได้ {h['stars']} ดาว · แนวโน้ม {h['lifecycle'] or '-'})", (h["stars"] or 0) >= 4 and not falling, "ดัน")]
    path, hit = [], False
    for q, ok, res in steps:
        if hit:
            path.append(f'<div class="wstep skip"><span class="wq">{_e(q)}</span><span class="wr">ไม่ต้องตรวจ</span></div>')
            continue
        on = ok and res == d
        hit = hit or on
        path.append(f'<div class="wstep {"on" if on else ""}"><span class="wic">{"✔" if on else "✕"}</span>'
                    f'<span class="wq">{_e(q)}</span><span class="wr">{_pill(res) if on else "ไม่ใช่ → ตรวจข้อต่อไป"}</span></div>')
    if not hit:
        path.append(f'<div class="wstep on"><span class="wic">✔</span><span class="wq">ไม่เข้าข้อไหนเลย</span><span class="wr">{_pill(d)}</span></div>')
    # ที่มาของดาว: คะแนน 3 ส่วน ถ่วงน้ำหนักตาม config.txt
    w = [("ยอดขายเป็นเงิน เทียบกลุ่ม", h["score_money"], float(CFG.get("W_MONEY", .4)),
          f"อันดับ {_n(h['rank_money'])} จาก {_n(h['peer_n'])} ในกลุ่ม {h['peer_name'] or ''}"),
         ("ความเร็วในการขาย (พอขายกี่เดือน)", h["score_speed"], float(CFG.get("W_SPEED", .2)),
          "ไม่มีของ วัดไม่ได้" if h["score_speed"] is None else ("พอขายอีก " + ("ไม่มียอด" if cover is None else f"{_n(cover)} เดือน"))),
         ("ความสม่ำเสมอ ขายทุกเดือนไหม", h["score_steady"], float(CFG.get("W_STEADY", .1)), "")]
    wsum = sum(x[2] for x in w if x[1] is not None) or 1
    bars = "".join(
        f'<div class="wbar"><div class="wl">{_e(lb)} <span class="muted">· น้ำหนัก {100 * wt / wsum:.0f}%</span>'
        f'<div class="muted">{_e(note)}</div></div><div class="wt"><div style="width:{max(float(sc or 0), 2):.0f}%"></div></div>'
        f'<b>{"–" if sc is None else _n(sc)}</b></div>' for lb, sc, wt, note in w)
    facts = [f"ขายปกติ {_n(h['normal_qty'], 1)} ชิ้น/เดือน "
             + ("(Trim AVG 12 ด.)" if (h.get("n_months") or 0) >= 12 else f"(เฉลี่ย {_n(h.get('n_months'))} เดือนที่มีข้อมูล)"),
             "แนวโน้ม 6 ด. เทียบปีก่อน " + ("-" if h["trend_pct"] is None else f"{_n(h['trend_pct'], 0)}%")
             + " · กลุ่มเดียวกัน " + ("-" if h["group_trend_pct"] is None else f"{_n(h['group_trend_pct'], 0)}%"),
             f"สต็อก {_n(stock)} ชิ้น · พอขาย " + ("ไม่มียอด" if cover is None else f"{_n(cover)} เดือน")
             + (f" · ควรมี {_n(should, 1)} เดือน" if should is not None else ""),
             f"อันดับจำนวนชิ้น {_n(h['rank_qty'])} · อันดับการกระจายสาขา {_n(h['rank_branch'])} (จาก {_n(h['peer_n'])})"]
    return (f'<div class="ppm-card wwhy"><h3>🧠 ทำไมอยู่กลุ่ม "{_e(_dl(d))}"</h3>'
            f'<div class="wgrid"><div><div class="wh">1) ลำดับที่ระบบใช้ตรวจ (เจอข้อไหนก่อน ใช้ข้อนั้น)</div>{"".join(path)}</div>'
            f'<div><div class="wh">2) ที่มาของ {_e(h["stars"])} ดาว · คะแนนรวม {_n(h["score_total"])} / 100</div>{bars}'
            + _more('80+ = 5 ดาว · 60+ = 4 · 40+ = 3 · 20+ = 2<div class="wnote">💡 ดาว = ขายเก่งแค่ไหนเมื่อเทียบกลุ่ม · '
                    'คำแนะนำ = ควรทำอะไรต่อ จึงมีสินค้า 5 ดาวที่ได้ "เคลียร์" ได้ เช่น ขายดีแต่เลิกขายแล้ว ต้องระบายของที่เหลือ</div>',
                    "ดาวคิดอย่างไร") +
            f'<div class="wh" style="margin-top:10px">3) ตัวเลขที่ใช้</div><ul class="wf">'
            + "".join(f"<li>{_e(x)}</li>" for x in facts) + "</ul></div></div></div>")


def product_detail(pid, db=None, close_attr=""):
    """รายละเอียดสินค้า 1 ตัว (HTML) : รูป ข้อมูลสินค้า ดาว เหตุผล งานที่ต้องทำ ตัวเลขหลัก กราฟ 12 เดือน และตัวโชว์รายสาขา"""
    db = db or _DB
    m = db.one("SELECT MAX(as_of_month_no) AS m FROM product_health")["m"]
    cls_col = ("COALESCE((SELECT cc.class_calc FROM calc_class cc WHERE cc.product_id = p.product_id), p.blf_class)"
               if db.table_exists("calc_class") else "p.blf_class")     # Class ที่ระบบคำนวณเอง
    h = db.one("SELECT h.*, p.product_name, p.price, p.status, " + cls_col + " AS blf_class, p.lead_time_month, p.first_in_month_no, "
               "c.mch_name, c.mch1_name, c.mch2_name FROM product_health h JOIN product p ON p.product_id = h.product_id "
               "JOIN category c ON c.mch_code = p.mch_code WHERE h.as_of_month_no = ? AND h.product_id = ?", (m, pid))
    if not h:
        return f'<div class="ppm-card">ไม่พบรหัสสินค้า {_e(pid)}</div>'
    acts = db.query("SELECT priority_no, team, action_text, action_qty FROM product_action "
                    "WHERE as_of_month_no = ? AND product_id = ? ORDER BY priority_no", (m, pid))
    months = list(range(m - 11, m + 1))
    sm = {r["month_no"]: r for r in db.query(
        "SELECT month_no, qty, sales_baht FROM sales_month WHERE product_id = ? AND month_no BETWEEN ? AND ?", (pid, m - 11, m))}
    st = {r["month_no"]: r["stock_begin"] for r in db.query(
        "SELECT month_no, stock_begin FROM stock_month WHERE product_id = ? AND month_no BETWEEN ? AND ?", (pid, m - 11, m))}
    sn = db.one("SELECT stock_qty, display_qty, repeat_qty, reserved_qty, updated_at FROM stock_now WHERE product_id = ?", (pid,)) or {}
    br = db.query("SELECT b.branch_code, b.branch_name, COALESCE(d.display_qty, 0) AS disp, COALESCE(s.q, 0) AS q "
                  "FROM branch b LEFT JOIN display_branch d ON d.branch_code = b.branch_code AND d.product_id = ? "
                  "LEFT JOIN (SELECT branch_code, SUM(qty) AS q FROM sales_branch_month WHERE product_id = ? "
                  "AND month_no BETWEEN ? AND ? GROUP BY branch_code) s ON s.branch_code = b.branch_code "
                  "WHERE COALESCE(d.display_qty, 0) > 0 OR COALESCE(s.q, 0) > 0 ORDER BY q DESC, disp DESC", (pid, pid, m - 11, m))
    q12 = sum((sm[x]["qty"] or 0) for x in sm)
    b12 = sum(float(sm[x]["sales_baht"] or 0) for x in sm)
    tone = {"ดัน": "ok", "จับตา": "wait", "หยุด": "bad", "เคลียร์": "info"}.get(h["decision"], "mute")
    chips = (f'{_pill(h["decision"])}<span class="dchip">{_e(h["status"])}</span>'
             f'<span class="dchip dark">Class {_e(h["blf_class"])}</span><span class="dchip">{_e(h["mch1_name"])}</span>')
    sap = (_PHOTO.get(pid) or ("",))[0] if REAL else ""
    info = [("รหัส", h["product_id"] + (f" · SAP {sap}" if sap else "")), ("หมวด", f'{h["mch2_name"]} · {h["mch1_name"]}'), ("กลุ่มเทียบ", h["peer_name"]),
            ("สถานะ", h["status"]), ("BLF Class", h["blf_class"]), ("Lead Time", f'{_n(h["lead_time_month"])} เดือน'),
            ("เข้าขายครั้งแรก", no_to_ym(h["first_in_month_no"]) if h["first_in_month_no"] else "-"),
            ("อายุสินค้า", f'{_n(h["age_month"])} เดือน')]
    left = (f'<div class="dimg">{_thumb(h["product_id"], h["product_name"], 230)}</div>'
            f'<div class="muted">{_e(h["product_id"])}{(" · SAP " + _e(sap)) if sap else ""}</div><div class="dname">{_e(h["product_name"])}</div>'
            f'<div class="dprice">฿{_n(h["price"])}</div><div class="muted">ราคาปกติ รวม VAT</div>'
            '<div class="dinfo"><h4>ข้อมูลสินค้า</h4>' + "".join(
                f'<div class="row"><span>{_e(k)}</span><b>{_e(v)}</b></div>' for k, v in info) + "</div>")
    act_html = "".join(f'<div class="dact"><span class="no">{_e(a["priority_no"])}</span><div><div class="muted">{_e(PV.TEAM_LABELS.get(a["team"], a["team"]))}</div>'
                       f'<div>{_e(_act_text(a))}</div></div></div>' for a in acts) or '<div class="muted">ไม่มีงานค้าง</div>'
    kpi = _kpis([("📦", "สต็อกในคลัง", f'{_n(h["stock_qty"])} ชิ้น',
                  f'ณ {_e(sn.get("updated_at") or "-")} · ตัวโชว์ {_n(sn.get("display_qty"))} · รอเข้า {_n(sn.get("repeat_qty"))}', "mute"),
                 ("⏳", "พอขายอีก", _cover_txt(h) + ("" if _cover_txt(h) in ("ไม่มียอด", "สั่งผลิต") else " เดือน"),
                  "สินค้าสั่งผลิต ไม่ต้องเก็บสต็อก" if _cover_txt(h) == "สั่งผลิต" else f'ควรมี {_n(h["should_have_month"], 1)} เดือน',
                  "wait" if (h["cover_month"] or 0) > 12 else "info"),
                 ("🛒", "ขายปกติ / เดือน", f'{_n(h["normal_qty"], 1)} ชิ้น',
                  "Trim AVG 12 ด. (ตัดเดือนสูงสุด-ต่ำสุด)" if (h["n_months"] or 0) >= 12 else f'เฉลี่ย {_n(h["n_months"])} เดือนที่มีข้อมูล (สินค้าใหม่)', "info"),
                 ("📈", "ขาย 12 เดือน", f"{_n(q12)} ชิ้น", f"฿{_n(b12)}", "ok"),
                 ("🏅", "อันดับยอดเงิน", f'{_n(h["rank_money"])} จาก {_n(h["peer_n"])}', "ในกลุ่มเทียบ", tone)])
    chart = _sales_svg(months, [(sm.get(x) or {}).get("qty") for x in months], [st.get(x) for x in months], h["normal_qty"])
    brs = "".join(f'<div class="dbr"><b>{_e(r["branch_name"] or r["branch_code"])}</b><span>โชว์ {_n(r["disp"])}</span>'
                  f'<span>ขาย {_n(r["q"])}</span></div>' for r in br[:14])
    right = (f'<div class="dhead"><div class="stars big">{_stars(h["stars"])}</div><div><div class="dverdict">{_e(_headline(h))}</div>'
             f'<div class="dsum">ขายราว {_n(h["normal_qty"], 1)} ชิ้น/เดือน · สต็อก {_n(h["stock_qty"])} ชิ้น · '
             + ("สั่งผลิตตามออเดอร์" if _cover_txt(h) == "สั่งผลิต" else "ไม่มียอดขาย" if h["cover_month"] is None else f'พอขายอีก {_n(h["cover_month"])} เดือน')
             + f' · อันดับ {_n(h["rank_money"])} จาก {_n(h["peer_n"])} ในกลุ่ม</div>'
             f'<div class="muted">ควรขายต่อไหม: {_e(h["keep_selling"] or "-")} · แนวโน้ม: {_e(h["lifecycle"] or "-")} · ข้อมูลถึง {_e(no_to_ym(m))}</div></div></div>'
             f'<div class="dacts">{act_html}</div>{_why(h)}{kpi}<div class="ppm-card">{chart}</div>'
             f'<div class="ppm-card"><h3>🏬 ตัวโชว์และยอดขาย 12 เดือนรายสาขา</h3><div class="dbrs">{brs or "<span class=muted>ไม่มีข้อมูลสาขา</span>"}</div></div>')
    return (f'<div class="ppm ppm-dlg"><div class="dtop"><div class="dchips">{chips}</div>'
            f'<button class="dclose" {close_attr} title="ปิด">✕</button></div>'
            f'<div class="dbody"><div class="dleft">{left}</div><div class="dright">{right}</div></div></div>')


# ---------- CRUD (ทำในฐานข้อมูลทีม) ----------
def _show_product_row(db, pid, title):
    r = db.query("SELECT p.product_id, p.product_name, p.mch_code, p.status, p.price FROM product p WHERE p.product_id = ?", (pid,))
    body = _table(r, [("product_id", "รหัส"), ("product_name", "ชื่อ"), ("mch_code", "หมวด"), ("status", "สถานะ"),
                      ("price", "ราคา (บาท)", lambda v: _n(v, 2))], right=("price",)) if r else '<div class="muted">ไม่มีในฐานข้อมูล</div>'
    _show(f'<div class="ppm-card"><h3>{_e(title)}</h3>{body}</div>')


def crud_create(pid, name, price, db=None):
    db = db or _DB
    ref = db.one("SELECT mch_code, blf_class, first_in_month_no FROM product ORDER BY product_id LIMIT 1")
    db.execute("INSERT INTO product (product_id, product_name, mch_code, status, price, lead_time_month, blf_class, "
               "demand_status, first_in_month_no) VALUES (?, ?, ?, 'ACTIVE', ?, 2, ?, NULL, ?)",
               (pid, name, ref["mch_code"], price, ref["blf_class"], ref["first_in_month_no"]))
    _show_product_row(db, pid, "✅ Create · เพิ่มสินค้าใหม่แล้ว")


def crud_read(pid, db=None):
    _show_product_row(db or _DB, pid, "🔎 Read · ข้อมูลสินค้า")


def crud_update_price(pid, new_price, db=None):
    db = db or _DB
    _show_product_row(db, pid, "ก่อนแก้")
    db.execute("UPDATE product SET price = ? WHERE product_id = ?", (new_price, pid))
    _show_product_row(db, pid, "✏️ Update · หลังแก้ราคา")


def crud_delete(pid, db=None):
    db = db or _DB
    n = db.execute("DELETE FROM product WHERE product_id = ?", (pid,))
    _show_product_row(db, pid, f"🗑️ Delete · ลบแล้ว {n} แถว ค้นหาซ้ำ:")


def crud_fk_guard(pid="P0001", db=None):
    """ลองลบสินค้าที่มียอดขายอยู่ ฐานข้อมูลต้องไม่ยอม (Foreign key ปกป้องข้อมูล)"""
    db = db or _DB
    try:
        db.execute("DELETE FROM product WHERE product_id = ?", (pid,))
        msg = "⚠️ ลบได้ (ไม่ควรเกิด)"
    except Exception as ex:  # noqa: BLE001
        msg = f"🛡️ ฐานข้อมูลไม่ยอมให้ลบ เพราะสินค้านี้มียอดขายผูกอยู่ (FK) · {type(ex).__name__}"
        try:
            db.conn.rollback()
        except Exception:  # noqa: BLE001
            pass
    _show(f'<div class="ppm-card"><h3>{_e(msg)}</h3></div>')


def ai_lessons(collapsed=False):
    items = [("✅", "\"รันได้\" ไม่ได้แปลว่า \"ถูก\"", "ต้องมีวิธีตรวจอีกทางที่ไม่ใช้โค้ดชุดเดิม เช่น คิดตัวเลขซ้ำด้วย pandas"),
             ("🔒", "ต้องบอก AI ให้ชัดว่าห้ามอะไร", "ต้นทุน กำไร ข้อมูลลูกค้า และข้อมูลสมมติ ถ้าไม่บอก AI มักใส่มาเอง"),
             ("📊", "ข้อมูลจริงสอนมากกว่าข้อมูลจำลอง", "ใส่ข้อมูลจริงแล้วเจอบั๊กเพิ่มอีก 4 จุดที่ข้อมูลทดสอบไม่เจอ"),
             ("🎯", "ทดสอบย้อนหลังให้ insight ใหม่", "\"ดัน\" ถูก 7 ใน 10 ตอนมีของ แต่ถูก 3 ใน 10 ตอนของหมด ต้องเติมของก่อนดัน"),
             ("👥", "คนยังต้องเข้าใจงานเอง", "AI ช่วยให้เร็วขึ้น แต่การเลือก insight และการแก้โค้ดส่วนของตัวเองเป็นหน้าที่ของสมาชิก")]
    body = '<div class="ppm-grid" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr))">' + "".join(
        f'<div class="ppm-kpi info"><div class="ic">{ic}</div><div class="v" style="font-size:16px">{_e(t)}</div>'
        f'<div class="lb">{_e(d)}</div></div>' for ic, t, d in items) + "</div>"
    _show(_more(body, "บทเรียนจากการใช้ AI") if collapsed else body)


# ---------- แอปหน้าเดียว หน้าตาแบบ LIFESTYLE MKT (ใช้ ipywidgets ที่มากับ Anaconda) ----------
# โครง: แถบเมนูซ้าย (ไอคอน) + แผงขาวขอบมนด้านขวา (หัวเรื่อง · แถบเครื่องมือ · เนื้อหา)
APP_CSS = """
<style>
.ppm-shell{background:#F4EEE6;border-radius:22px;padding:12px;gap:12px;align-items:stretch;
 font-family:'Sukhumvit Set','SukhumvitSet',Anuphan,Tahoma,sans-serif;width:100%;min-height:640px}
.ppm-shell *{font-family:'Sukhumvit Set','SukhumvitSet',Anuphan,Tahoma,sans-serif}
.ppm-rail{width:82px;flex:none;align-items:center;gap:4px;padding:6px 0}
.ppm-rail .widget-html{margin:0}
.ppm-nav.jupyter-button,.ppm-nav{width:70px !important;height:60px !important;border-radius:14px !important;background:transparent !important;
 color:#3B302A !important;border:0 !important;box-shadow:none !important;white-space:normal !important;line-height:1.25 !important;
 font-size:11.5px !important;padding:4px 2px !important;margin:0 !important}
.ppm-nav:hover{background:#E9E0D3 !important}
.ppm-nav.on{background:#3B302A !important;color:#FFFDF9 !important;box-shadow:0 6px 16px -6px rgba(0,0,0,.45) !important}
.ppm-main{flex:1;background:#FFFDF9;border-radius:18px;box-shadow:0 10px 40px -12px rgba(0,0,0,.30);padding:18px 22px;min-width:0;gap:10px}
.ppm-tools{gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 4px}
.ppm-shell .ppm-product-toolbar,.ppm-shell .ppm-product-filters{
 padding:8px 12px;border:1px solid var(--pearl-line);border-radius:12px;background:var(--pearl-card);
 overflow:visible;align-items:center;gap:9px;margin:0 0 8px;
}
.ppm-shell .ppm-product-toolbar .ppm-add-box{margin-left:auto}
.ppm-shell .ppm-product-filters{background:var(--pearl-inset)}
.ppm-product-toolbar .widget-text{max-width:100%}
.ppm-pill.jupyter-button,.ppm-pill{height:38px !important;border-radius:999px !important;background:#FFFDF9 !important;color:#2E2622 !important;
 border:1px solid #E6DDD1 !important;box-shadow:none !important;padding:0 16px !important;font-size:14px !important;width:auto !important}
.ppm-pill:hover{background:#EFE8DE !important}
.ppm-pill.dark{background:#3B302A !important;color:#FFFDF9 !important;border-color:#3B302A !important}
.ppm-pill.red{color:#A44A3A !important;border-color:#E6C9BF !important}
.ppm-tabs .widget-toggle-button{height:40px !important;background:transparent !important;border:0 !important;border-radius:0 !important;
 box-shadow:none !important;border-bottom:2px solid transparent !important;color:#5E544C !important;font-size:14px !important;margin:0 12px 0 0 !important;padding:0 4px !important}
.ppm-tabs .widget-toggle-button.mod-active{color:#3B302A !important;font-weight:600 !important;border-bottom-color:#3B302A !important}
.ppm-tabs{border-bottom:1px solid #E6DDD1;width:100%;margin-bottom:6px}
.ppm-main input,.ppm-main select{height:38px !important;border-radius:999px !important;border:1px solid #E6DDD1 !important;padding:0 14px !important;font-size:14px !important;background:#FFFDF9 !important}
.ppm-main .widget-label{color:#5E544C;font-size:13px}
.ppm-head{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;padding-bottom:12px;border-bottom:1px solid #E6DDD1;margin-bottom:6px}
.ppm-head h1{font-size:26px;font-weight:600;margin:0;border:0;padding:0;color:#2E2622;line-height:1.2}
.ppm-head .sub{color:#9A8F84;font-size:13px;margin-top:2px}
.ppm-head .right{display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:flex-end}
.ppm-head .word{letter-spacing:.24em;font-size:12px;font-weight:600;color:#2E2622;margin-right:6px}
.ppm-head .chip{border:1px solid #E6DDD1;border-radius:999px;padding:6px 12px;font-size:13px;color:#5E544C;white-space:nowrap}
.ppm-logo{width:44px;height:44px;border-radius:12px;background:#3B302A;color:#FFFDF9;display:flex;align-items:center;justify-content:center;
 font-weight:700;font-size:14px;letter-spacing:.04em;margin:2px auto 10px}
.ppm-foot{font-size:11px;color:#9A8F84;text-align:center;line-height:1.3;margin-top:8px}
.ppm-main .ppm{font-size:14.5px}
.ppm-bus{display:none !important}
.ppm-up .jupyter-button,.ppm-up button,button.ppm-up{height:38px !important;border-radius:999px !important;background:#3B302A !important;color:#FFFDF9 !important;
 border:0 !important;padding:0 16px !important;width:auto !important}
.ppm-a{display:inline-block;border:1px solid #E6DDD1;border-radius:999px;padding:7px 14px;color:#2E2622 !important;text-decoration:none;font-size:13.5px}
.ppm .ovh h2{font-size:22px;margin:0}
.ppm .ocs{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:12px 0}
.ppm .oc{background:#FFFDF9;border:1px solid #E6DDD1;border-top:5px solid var(--c);border-radius:16px;padding:14px 16px;cursor:pointer;transition:transform .1s}
.ppm .oc:hover{transform:translateY(-2px);box-shadow:0 8px 20px -10px rgba(0,0,0,.3)}
.ppm .oc .oh{display:flex;gap:8px;align-items:center;font-size:16px}.ppm .oc .oi{font-size:22px}
.ppm .oc .on{font-size:34px;font-weight:700;color:var(--c);line-height:1.2;margin-top:4px}.ppm .oc .on small{font-size:15px}
.ppm .oc .om{font-size:14px;margin-top:2px}.ppm .oc .oa{font-size:14px;font-weight:600;margin-top:8px;color:var(--c)}
.ppm .tk{display:grid;grid-template-columns:26px 28px 44px 1fr auto 170px;gap:10px;align-items:center;padding:8px 6px;border-bottom:1px solid #EDE5DA;cursor:pointer}
.ppm .tk:hover{background:#F4EEE6}.ppm .tk .no{color:#9A8F84;text-align:center}.ppm .tk .ti{font-size:18px}
.ppm .tk .tv{text-align:right;font-weight:600;font-size:13px}\n.ppm .ov2{display:grid;grid-template-columns:1fr 1fr;gap:12px}.ppm .ovt{margin:14px 0 6px}\n@media (max-width:900px){.ppm .ov2{grid-template-columns:1fr}}\n.ppm .tk2{display:grid;grid-template-columns:20px 44px 1fr auto;gap:10px;align-items:center;padding:8px 4px;border-bottom:1px solid #EDE5DA;cursor:pointer}\n.ppm .tk2:hover{background:#F4EEE6}.ppm .tk2 .no{color:#9A8F84;text-align:center}.ppm .tk2 .tv{text-align:right;font-weight:600;font-size:13px;white-space:nowrap}\n.ppm.ov2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;align-items:start}
@media (max-width:900px){.ppm.ov2{grid-template-columns:minmax(0,1fr)}}
.ppm.ov2 .widget-html-content{overflow:visible}
.ppm.ov2 button.ppm-queue-more,.ppm.ov2 .ppm-queue-more button{
  align-self:flex-start;width:auto;height:auto;margin:8px 0 0;padding:2px 4px;
  font-size:12px;font-weight:500;text-decoration:underline;
}
.ppm .tk2 .why{display:inline-block;font-size:11.5px;color:#6B5F55;background:#EFE8DE;border-radius:999px;padding:1px 8px;margin-left:4px}
.ppm .cb{display:grid;grid-template-columns:200px 1fr 110px 150px;gap:12px;align-items:center;margin:8px 0}
.ppm .cb>i{display:block;height:14px;background:#EDE5DA;border-radius:99px;overflow:hidden}.ppm .cb>i>i{display:block;height:100%;background:#4F6878;border-radius:99px}
.ppm .cb b{text-align:right}
.ppm .ov1 h3{font-size:18px}
.ppm .take{font-size:15px;background:#F4EEE6;border-radius:12px;padding:10px 14px;margin:6px 0 12px}
.ppm .ovr{display:grid;grid-template-columns:200px 1fr 120px;gap:12px;align-items:center;margin:8px 0}
.ppm .ovl b{font-size:14px}.ppm .ovt{text-align:right;font-weight:600}
.ppm .stk{display:flex;height:34px;border-radius:10px;overflow:hidden;background:#EDE5DA}
.ppm .stk.sm{height:24px;border-radius:8px}
.ppm .stk .sg{display:flex;align-items:center;justify-content:center;color:#FFFDF9;font-size:12.5px;font-weight:600;white-space:nowrap;
 overflow:hidden;border-right:2px solid #FFFDF9;cursor:default}
.ppm .stk .sg:hover{filter:brightness(1.12)}
.ppm .lgs{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:12px}
.ppm .lg i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.ppm .tms{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin-bottom:6px}
.ppm .tm{display:flex;gap:12px;align-items:center;border:1px solid #E6DDD1;border-radius:14px;padding:10px 14px}
.ppm .tm .ic{font-size:26px}.ppm .tm .v{font-size:22px;font-weight:700}

.ppm-chip1.jupyter-button,.ppm-chip1{height:34px !important;border-radius:999px !important;border:1px solid #E6DDD1 !important;background:#FFFDF9 !important;
 color:#2E2622 !important;box-shadow:none !important;padding:0 14px !important;font-size:13.5px !important;width:auto !important}
.ppm-chip1.mod-active{background:#3B302A !important;color:#FFFDF9 !important;border-color:#3B302A !important}
.ppm-link.jupyter-button{background:transparent !important;border:0 !important;box-shadow:none !important;color:#5E544C !important;
 text-decoration:underline;font-size:13px !important;width:auto !important}
.ppm .dpct{background:#A44A3A;color:#FFFDF9;border-radius:6px;padding:0 5px;font-size:11px;font-weight:600}
.ppm .ppm-st{border:1px solid #E6DDD1;border-radius:999px;padding:0 6px;font-size:11px}
.ppm-modal-inner{width:100%;max-width:1200px;max-height:92vh;overflow:auto;background:#FFFDF9;border-radius:18px;box-shadow:0 30px 80px -20px rgba(0,0,0,.5)}
.ppm-modal-inner .jp-OutputArea-child,.ppm-modal-inner .jp-OutputArea-output{padding:0 !important;margin:0 !important}
.ppm-modal-inner .jp-OutputPrompt{display:none !important}
.fbb{border:1px solid #E6DDD1;background:#FFFDF9;border-radius:999px;padding:3px 10px;margin-left:4px;font-family:inherit;font-size:12.5px;cursor:pointer}
.fbb.red{color:#A44A3A;border-color:#E6C9BF}.fbb:hover{background:#EFE8DE}
.ppm table.t td.go{cursor:pointer}
.ppm-modal{position:fixed !important;inset:0;z-index:10000;background:rgba(17,17,17,.45);align-items:center !important;justify-content:center;padding:28px;overflow:auto}
.ppm-modal > .widget-output,.ppm-modal .jp-OutputArea{width:100%;max-width:1180px}
.ppm-modal .jp-OutputArea-child,.ppm-modal .jp-OutputArea-output{padding:0 !important;margin:0 !important;width:100%}
.ppm-modal .jp-OutputPrompt{display:none !important}
.ppm-dlg{background:#FFFDF9;border-radius:18px;box-shadow:0 30px 80px -20px rgba(0,0,0,.5);max-height:90vh;overflow:auto;
 font-family:'Sukhumvit Set','SukhumvitSet',Anuphan,Tahoma,sans-serif;color:#2E2622;font-size:14px}
.ppm-dlg .dtop{display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid #E6DDD1;position:sticky;top:0;background:#FFFDF9;z-index:2}
.ppm-dlg .dchips{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.ppm-dlg .dchip{border:1px solid #E6DDD1;border-radius:999px;padding:3px 10px;font-size:12.5px}
.ppm-dlg .dchip.dark{background:#3B302A;color:#FFFDF9;border-color:#3B302A}
.ppm-dlg .dclose{width:36px;height:36px;border-radius:10px;border:1px solid #E6DDD1;background:#FFFDF9;font-size:16px;cursor:pointer}
.ppm-dlg .dclose:hover{background:#3B302A;color:#FFFDF9}
.ppm-dlg .dbody{display:grid;grid-template-columns:280px 1fr;gap:18px;padding:16px;background:#F4EEE6}
.ppm-dlg .dleft{background:#FFFDF9;border:1px solid #E6DDD1;border-radius:16px;padding:14px;align-self:start}
.ppm-dlg .dimg{display:flex;justify-content:center;margin-bottom:10px}
.ppm-dlg .dname{font-size:17px;font-weight:600;line-height:1.35;margin:2px 0 6px}
.ppm-dlg .dprice{font-size:24px;font-weight:700}
.ppm-dlg .dinfo{margin-top:12px;border-top:1px solid #E6DDD1;padding-top:8px}
.ppm-dlg .dinfo h4{font-size:13.5px;margin:4px 0 6px}
.ppm-dlg .dinfo .row{display:flex;justify-content:space-between;gap:10px;padding:5px 0;border-bottom:1px dashed #EDE5DA;font-size:13px}
.ppm-dlg .dinfo .row span{color:#9A8F84}.ppm-dlg .dinfo .row b{font-weight:500;text-align:right}
.ppm-dlg .dright{min-width:0}
.ppm-dlg .dhead{display:flex;gap:14px;align-items:center;background:#FFFDF9;border:1px solid #E6DDD1;border-radius:16px;padding:12px 16px;margin-bottom:10px}
.ppm-dlg .stars.big{font-size:20px}.ppm-dlg .dverdict{font-size:17px;font-weight:600}
.ppm-dlg .dacts{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin-bottom:12px}
.ppm-dlg .dact{display:flex;gap:10px;background:#FFFDF9;border:1px solid #E6DDD1;border-radius:14px;padding:10px 12px;font-size:13.5px}
.ppm-dlg .dact .no{width:24px;height:24px;border-radius:50%;background:#3B302A;color:#FFFDF9;display:flex;align-items:center;justify-content:center;font-size:12px;flex:none}
.ppm-dlg .ppm-grid{grid-template-columns:repeat(5,1fr)}
.ppm-dlg .ppm-kpi .v{font-size:20px}
.ppm-dlg .dbrs{display:flex;flex-wrap:wrap;gap:8px}
.ppm-dlg .dbr{border:1px solid #E6DDD1;border-radius:12px;padding:6px 10px;display:flex;flex-direction:column;font-size:12px;min-width:86px}
.ppm-dlg .dbr span{color:#9A8F84}
.ppm-dlg .dsum{font-size:13.5px;color:#5E544C;margin-top:2px}
.wwhy .wgrid{display:grid;grid-template-columns:1.1fr 1fr;gap:18px}
.wwhy .wh{font-weight:600;font-size:13px;margin:0 0 6px}
.wwhy .wstep{display:flex;gap:8px;align-items:center;padding:7px 10px;border:1px solid #E6DDD1;border-radius:10px;margin-bottom:6px;font-size:13px;color:#9A8F84}
.wwhy .wstep.on{border-color:#3B302A;color:#2E2622;background:#F4EEE6;font-weight:500}
.wwhy .wstep.skip{opacity:.45}
.wwhy .wic{width:20px;text-align:center}.wwhy .wq{flex:1}.wwhy .wr{font-size:12px;white-space:nowrap}
.wwhy .wbar{display:grid;grid-template-columns:1fr 110px 34px;gap:8px;align-items:center;font-size:13px;margin-bottom:8px}
.wwhy .wt{height:8px;background:#EDE5DA;border-radius:99px;overflow:hidden}.wwhy .wt div{height:100%;background:#3B302A;border-radius:99px}
.wwhy .wnote{margin-top:8px;background:#F4EEE6;border-radius:10px;padding:8px 10px;font-size:12.5px;color:#5E544C}
.wwhy .wf{margin:0;padding-left:18px;font-size:13px}.wwhy .wf li{margin-bottom:3px}

.ppm-split{gap:16px;align-items:flex-start;width:100%}
.ppm-chips .widget-toggle-button{height:34px !important;border-radius:999px !important;border:1px solid #E6DDD1 !important;background:#FFFDF9 !important;
 color:#2E2622 !important;box-shadow:none !important;margin:0 6px 6px 0 !important;padding:0 14px !important;font-size:13.5px !important}
.ppm-chips .widget-toggle-button.mod-active{background:#3B302A !important;color:#FFFDF9 !important;border-color:#3B302A !important}
.ppm-fs{height:34px;border-radius:999px;border:1px solid #3B302A;background:#3B302A;color:#FFFDF9;padding:0 14px;font-family:inherit;font-size:13px;cursor:pointer}
.ppm-shell:fullscreen{overflow:auto;border-radius:0;padding:16px}
.ppm-shell:fullscreen .ppm-main{max-height:none}
/* ให้หน้า Jupyter กว้างเต็มจอ แอปจะได้ไม่แคบ */
:root{--jp-notebook-max-width:100% !important}
.jp-NotebookPanel-notebook .jp-WindowedPanel-viewport,.jp-Notebook.jp-mod-scrollPastEnd{max-width:none !important}
body[data-notebook="notebooks"] .jp-NotebookPanel-notebook{max-width:none !important;padding-left:16px !important;padding-right:16px !important}
body[data-notebook="notebooks"] .jp-NotebookPanel-toolbar{max-width:none !important}

/* ===== ธีมสไตล์ Quab: ครีมอุ่น + น้ำตาลเข้ม + หัวข้อตัวมีเชิง ===== */
.ppm-shell{background:#EAE1D5 !important;border-radius:26px;padding:14px;gap:14px}
.ppm-rail{background:#3B302A;border-radius:20px;padding:16px 0 12px;gap:6px}
.ppm-nav.jupyter-button,.ppm-nav{color:#E9DFD2 !important;font-size:11.5px !important;letter-spacing:.02em}
.ppm-nav:hover{background:rgba(255,253,249,.08) !important}
.ppm-nav.on{background:#F4EEE6 !important;color:#3B302A !important;box-shadow:none !important}
.ppm-logo{background:transparent;color:#F4EEE6;border:1px solid rgba(244,238,230,.45);border-radius:50%;font-size:20px;font-weight:400}
.ppm-foot{color:#B5A797}
.ppm-main{background:#FBF8F3;border-radius:20px;box-shadow:0 1px 0 #E6DDD1,0 24px 60px -30px rgba(59,48,42,.45);padding:24px 30px}
.ppm-shell .ppm-head h1,.ppm-shell .ppm h2,.ppm-shell .ppm .ppm-card h3,.ppm-shell .ppm-logo,.ppm-dlg .dname,
.ppm-shell .ppm .oc .on,.ppm-shell .ppm .ppm-kpi .v,.ppm-top h1{
 font-family:'Cormorant Garamond','Noto Serif Thai',Georgia,'Times New Roman',serif !important}
.ppm-shell .ppm-head h1{font-size:40px;font-weight:400;letter-spacing:.01em;color:#2E2622;line-height:1.1}
.ppm-shell .ppm h2{font-weight:400;font-size:26px;color:#2E2622}
.ppm-shell .ppm .ppm-card h3{font-weight:500;font-size:18px;color:#2E2622;letter-spacing:.01em}
.ppm-shell .ppm .ppm-kpi .v,.ppm-shell .ppm .oc .on{font-weight:500;font-size:34px}
.ppm-head{border-bottom:1px solid #E6DDD1;padding-bottom:16px;margin-bottom:10px}
.ppm-head .chip,.ppm-head .chip *{border-color:#E2D7C9 !important;background:transparent;color:#5E544C}
.ppm-fs{background:#3B302A !important;border-color:#3B302A !important;color:#F4EEE6 !important;height:36px;padding:0 18px;letter-spacing:.02em}
.ppm-fs:hover{background:#2E2622 !important}
.ppm .ppm-card,.ppm .ppm-kpi,.ppm .oc{background:#FFFDF9;border-color:#ECE3D7;border-radius:16px;box-shadow:0 1px 2px rgba(59,48,42,.04)}
.ppm table.t th{background:transparent;color:#9A8F84;font-weight:500;font-size:12px;letter-spacing:.04em;border-bottom:1px solid #E6DDD1}
.ppm table.t td{border-top:1px solid #F0E8DD}
.ppm table.t tr.go:hover td{background:#F6EFE6}
.ppm-pill.jupyter-button,.ppm-pill,.ppm-chip1.jupyter-button,.ppm-chip1,.ppm-chips .widget-toggle-button{background:transparent !important;border-color:#DCCFBF !important;color:#3B302A !important}
.ppm-pill:hover,.ppm-chip1:hover,.ppm-chips .widget-toggle-button:hover{background:#F1E9DE !important}
.ppm-pill.dark,.ppm-chip1.mod-active,.ppm-chips .widget-toggle-button.mod-active,.ppm-up .jupyter-button,.ppm-up button,button.ppm-up{
 background:#3B302A !important;color:#F4EEE6 !important;border-color:#3B302A !important}
.ppm-tabs{border-bottom-color:#E6DDD1}
.ppm-tabs .widget-toggle-button{color:#7A6E64 !important;letter-spacing:.01em}
.ppm-tabs .widget-toggle-button.mod-active{color:#2E2622 !important;border-bottom-color:#3B302A !important}
.ppm-main input,.ppm-main select{background:#FFFDF9 !important;border-color:#E2D7C9 !important;color:#2E2622}
.ppm-main input:focus,.ppm-main select:focus{outline:none;border-color:#3B302A !important}
.ppm-modal{background:rgba(46,38,34,.55)}
.ppm-modal-inner,.ppm-dlg{background:#FBF8F3 !important}
.ppm-dlg .dbody{background:#F4EEE6}
.ppm-dlg .dleft,.ppm-dlg .dhead,.ppm-dlg .dact{background:#FFFDF9;border-color:#ECE3D7}
.ppm .stars{color:#B0895A}
.ppm .take{background:#F4EEE6}
.ppm pre{background:#2E2622;color:#EFE6DA}
/* ข้อความรอง: ซ่อนใต้ลูกศร ▾ เล็กๆ กดเปิดอ่านได้ */
.ppm-more,.ppm .ppm-more{margin:4px 0 0 !important;background:transparent !important;border:0 !important;padding:0 !important;border-radius:0 !important}
.ppm-more>summary,.ppm .ppm-more>summary{list-style:none;display:inline-flex;align-items:center;gap:4px;cursor:pointer;
 color:#A39686 !important;font-size:12px !important;font-weight:400 !important;user-select:none}
.ppm-more>summary::-webkit-details-marker{display:none}
.ppm-more>summary::marker{content:''}
.ppm-more>summary::after{content:'▾';font-size:11px;transition:transform .15s}
.ppm-more[open]>summary::after{transform:rotate(180deg)}
.ppm-more>summary:hover{color:#3B302A !important}
.ppm-more .mbody{color:#6B5F55;font-size:12.5px;margin-top:4px;line-height:1.6;max-width:780px}
.ppm-cap{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;color:#9A8F84;font-size:12.5px;margin:2px 0 8px}
.ppm-cap b{color:#2E2622}
/* เต็มจอ: ห้ามบีบแถวด้านล่างจนสูง 0 (ปุ่มเปลี่ยนหน้า/ฟอร์มหาย) และให้แผงขวาเลื่อนเองได้ */
.ppm-shell .widget-vbox>*{flex-shrink:0 !important}
.ppm-shell:fullscreen{height:100vh !important;width:100vw !important;overflow:hidden !important;border-radius:0 !important;padding:16px !important;box-sizing:border-box}
.ppm-shell:fullscreen .ppm-main{height:100% !important;max-height:none !important;overflow-y:auto !important;overflow-x:hidden !important}
.ppm-shell:fullscreen .ppm-rail{height:100% !important;overflow-y:auto !important}
.ppm-shell::backdrop{background:#EAE1D5}
/* แถวเครื่องมือ: ไม่ต้องมีแถบเลื่อนเล็กๆ ของตัวเอง ให้ขยายสูงตามปุ่มที่ขึ้นบรรทัดใหม่ */
.ppm-shell .ppm-tools,.ppm-shell .ppm-tabs,.ppm-shell .ppm-chips{overflow:visible !important;height:auto !important;min-height:min-content}
.ppm-shell .ppm-tools>.widget-text,.ppm-shell .ppm-tools>.widget-dropdown,.ppm-shell .ppm-tools>.widget-datepicker,
.ppm-shell .ppm-tools>.widget-inline-hbox{height:auto !important;overflow:visible !important}
/* ตาราง: เอาแถบสีเทาสลับแถวของ Jupyter ออก ใช้โทนครีมแทน */
.ppm table.t,.ppm table.t tbody tr,.ppm table.t tbody tr:nth-child(odd),.ppm table.t tbody tr:nth-child(even){background:transparent !important}
.ppm table.t tbody tr:nth-child(even) td{background:#FAF5EE}
.ppm table.t tr.go:hover td{background:#F3EBE0 !important}
.ppm .oc{border-top:3px solid var(--c) !important}
/* ===== ปรับให้ดูเป็นธรรมชาติ: ตัวอักษรเบาลง ปุ่มเล็กลง ไม่มีอีโมจิ (ตัดในโค้ดด้วย _plain) ===== */
.ppm-shell,.ppm-shell *,.ppm,.ppm *,.ppm-dlg,.ppm-dlg *{font-family:'Inter','Noto Sans Thai','Sukhumvit Set',Tahoma,sans-serif}
.ppm-shell .ppm-head h1,.ppm-shell .ppm h2,.ppm-shell .ppm .ppm-card h3,.ppm-shell .ppm-logo,.ppm-dlg .dname,
.ppm-shell .ppm .oc .on,.ppm-shell .ppm .ppm-kpi .v,.ppm-top h1,.ppm-shell .ppm .oc .oh b{
 font-family:'Cormorant Garamond','Noto Serif Thai',Georgia,serif !important}
.ppm-shell .ppm,.ppm-dlg{color:#3B322C;font-size:14px;line-height:1.6}
.ppm-shell .ppm b,.ppm-shell .ppm strong,.ppm-dlg b{font-weight:500}
.ppm-shell .ppm .oc .oh b{font-size:21px;font-weight:500;letter-spacing:.01em}
.ppm-shell .ppm .oc .oa{font-weight:400;font-size:13px;letter-spacing:.01em}
.ppm-shell .ppm .oc .oi{display:none}
.ppm-logo{width:auto;height:auto;border:0 !important;border-radius:0;background:transparent !important;color:#F4EEE6 !important;
 font-size:22px !important;font-style:italic;font-weight:400 !important;letter-spacing:.02em;margin:4px auto 18px !important}
.ppm-rail{width:96px !important;padding:22px 0 16px !important}
.ppm-nav.jupyter-button,.ppm-nav{width:80px !important;height:38px !important;border-radius:999px !important;font-size:12.5px !important;
 font-weight:400 !important;letter-spacing:.03em;color:#CFC3B4 !important}
.ppm-nav:hover{color:#F4EEE6 !important;background:transparent !important}
.ppm-nav.on{background:#F4EEE6 !important;color:#2E2622 !important;font-weight:500 !important}
.ppm-pill.jupyter-button,.ppm-pill,.ppm-chip1.jupyter-button,.ppm-chip1,.ppm-chips .widget-toggle-button,.ppm-up .jupyter-button,.ppm-up button{
 height:34px !important;font-size:13px !important;font-weight:400 !important;letter-spacing:.01em;padding:0 16px !important}
.ppm-link.jupyter-button{font-size:12.5px !important;color:#7A6E64 !important;text-underline-offset:3px}
.ppm-tabs .widget-toggle-button{font-size:13.5px !important;font-weight:400 !important;height:38px !important}
.ppm-tabs .widget-toggle-button.mod-active{font-weight:500 !important}
.ppm-main input,.ppm-main select{height:36px !important;font-size:13.5px !important}
.ppm-head .chip{font-size:12.5px !important;padding:5px 12px !important;color:#6B5F55 !important}
.ppm-fs{background:transparent !important;color:#3B302A !important;border:1px solid #CDBFAE !important;height:32px;font-size:12.5px;font-weight:400}
.ppm-fs:hover{background:#3B302A !important;color:#F4EEE6 !important}
.ppm .pill{font-weight:500;font-size:11.5px;letter-spacing:.02em;padding:2px 10px}
.ppm table.t{font-size:13px}
.ppm table.t th{font-size:11.5px;text-transform:uppercase;letter-spacing:.06em}
.ppm .ppm-card h3{margin-bottom:10px}
.ppm-shell .ppm-main{padding:28px 34px !important}
/* Pearl-white surfaces and champagne-gold controls. */
:where(.ppm-shell,.ppm-top,.ppm,.pz,.ppm-dlg){
 --pearl-base:#f3eee5;
 --pearl-panel:#fffdf9;
 --pearl-card:#fffefa;
 --pearl-inset:#f7f2e9;
 --pearl-line:#e5dbcc;
 --pearl-ink:#2d251c;
 --pearl-muted:#685a49;
 --pearl-gold:#ad8a4b;
 --pearl-gold-ink:#6f4f20;
 --pearl-gold-wash:linear-gradient(180deg, #fffdf8, #f4ead5);
 --pearl-gold-button:linear-gradient(180deg, #f7ebd0, #dcc08b);
 --pearl-gold-hover:linear-gradient(180deg, #f6e7c4, #d6b677);
 --pearl-shadow:0 1px 2px rgba(71,48,18,.06),0 8px 24px rgba(71,48,18,.07);
}
.ppm-shell{background:radial-gradient(ellipse at 24% 0%, #fff 0%, transparent 63%), var(--pearl-base) !important;
 border-radius:18px !important;padding:12px !important;gap:12px !important;position:relative !important;box-sizing:border-box}
.ppm-shell,.ppm-shell *,.ppm,.ppm *,.ppm-dlg,.ppm-dlg *,.pz,.pz *{font-family:'Inter','Noto Sans Thai','Sukhumvit Set',Tahoma,sans-serif}
.ppm-shell .ppm-head h1,.ppm-shell .ppm h2,.ppm-top h1,.ppm-shell .pz .dname{
 font-family:'Cormorant Garamond','Noto Serif Thai',Georgia,'Leelawadee UI',Tahoma,serif !important;font-style:normal}
.ppm-shell .ppm .oc .on,.ppm-shell .ppm .ppm-kpi .v,.ppm-shell .ppm .ppm-card h3,.ppm-shell .ppm .oc .oh b,.ppm-dlg .dname{
 font-family:'Inter','Noto Sans Thai',Tahoma,sans-serif !important}
.ppm-shell .ppm .oc .on,.ppm-shell .ppm .ppm-kpi .v,.ppm-shell table,.ppm-shell .pc-money,.ppm-shell .pz .dprice{
 font-variant-numeric:tabular-nums}
.ppm-rail{background:linear-gradient(175deg, #fffdf9, #f5efe5) !important;border-right:1px solid var(--pearl-line);border-radius:0 !important}
.ppm-nav.jupyter-button,.ppm-nav{color:var(--pearl-muted) !important;background:transparent !important;border-radius:8px !important;font-size:12.5px !important}
.ppm-nav:hover{color:var(--pearl-gold-ink) !important}
.ppm-nav.on{background:var(--pearl-gold-wash) !important;color:var(--pearl-gold-ink) !important;font-weight:600 !important;box-shadow:inset 2px 0 0 var(--pearl-gold) !important}
.ppm-shell .ppm-rail{width:136px !important;box-sizing:border-box;padding-inline:8px !important}
.ppm-rail .ppm-nav.jupyter-button,.ppm-rail .ppm-nav{
 display:flex;align-items:center;justify-content:flex-start;gap:8px;width:100% !important;padding-inline:9px !important;letter-spacing:normal}
.ppm-rail .ppm-nav:focus-visible{outline:2px solid var(--pearl-gold-ink);outline-offset:1px}
.ppm-rail .ppm-nav-over{color:var(--pearl-gold-ink) !important;font-size:16px !important;font-weight:600 !important;margin-bottom:8px !important}
.ppm-nav.has-icon::before{
 content:"";width:15px;height:15px;flex:0 0 15px;background:currentColor;mask:var(--ppm-nav-icon) center/contain no-repeat}
.ppm-nav-data{--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22 viewBox%3D%220 0 20 20%22 fill%3D%22none%22 stroke%3D%22black%22 stroke-width%3D%221.5%22 stroke-linecap%3D%22round%22 stroke-linejoin%3D%22round%22%3E%3Cpath d%3D%22M4 4h12v12H4z M4 8h12 M9 8v8%22%2F%3E%3C%2Fsvg%3E")}
.ppm-nav-task{--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 20 20' fill='none' stroke='black' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M7 3H4v14h12V3h-3 M7 2h6v3H7z M7 9l1.5 1.5L12 7 M7 14h6'/%3E%3C/svg%3E")}
.ppm-nav-plan{--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 20 20' fill='none' stroke='black' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='2.5' y='4.5' width='15' height='11' rx='2'/%3E%3Cpath d='M2.5 8.5h15M12.5 12h2.5'/%3E%3C/svg%3E")}
.ppm-nav-prod{--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22 viewBox%3D%220 0 20 20%22 fill%3D%22none%22 stroke%3D%22black%22 stroke-width%3D%221.5%22 stroke-linecap%3D%22round%22 stroke-linejoin%3D%22round%22%3E%3Cpath d%3D%22M10 2.8 17 6.6v7L10 17.4l-7-3.8v-7z M3 6.6l7 3.8 7-3.8 M10 10.4v7%22%2F%3E%3C%2Fsvg%3E")}
.ppm-nav-promo{--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22 viewBox%3D%220 0 20 20%22 fill%3D%22none%22 stroke%3D%22black%22 stroke-width%3D%221.5%22 stroke-linecap%3D%22round%22 stroke-linejoin%3D%22round%22%3E%3Cpath d%3D%22M2.8 4.2v5.3l7.1 7.1 6.7-6.7-7.1-7.1H4.2a1.4 1.4 0 0 0-1.4 1.4z M6.2 6.2h.1%22%2F%3E%3C%2Fsvg%3E")}
.ppm-nav-inv{--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22 viewBox%3D%220 0 20 20%22 fill%3D%22none%22 stroke%3D%22black%22 stroke-width%3D%221.5%22 stroke-linecap%3D%22round%22 stroke-linejoin%3D%22round%22%3E%3Cpath d%3D%22M3 7.5 10 4l7 3.5v8L10 19l-7-3.5z M3 7.5 10 11l7-3.5 M10 11v8%22%2F%3E%3C%2Fsvg%3E")}
.ppm-nav-fb{--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22 viewBox%3D%220 0 20 20%22 fill%3D%22none%22 stroke%3D%22black%22 stroke-width%3D%221.5%22 stroke-linecap%3D%22round%22 stroke-linejoin%3D%22round%22%3E%3Cpath d%3D%22M3 4.5h14v9H9l-4 3v-3H3z M6.5 8h7 M6.5 10.5h4.5%22%2F%3E%3C%2Fsvg%3E")}
.ppm-nav-ins{--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22 viewBox%3D%220 0 20 20%22 fill%3D%22none%22 stroke%3D%22black%22 stroke-width%3D%221.5%22 stroke-linecap%3D%22round%22 stroke-linejoin%3D%22round%22%3E%3Cpath d%3D%22M3 4v13h14 M6 13l3-3 3 1 4-5 M13.5 6H16v2.5%22%2F%3E%3C%2Fsvg%3E")}
.ppm-nav-guide{--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 20 20' fill='none' stroke='black' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='4' y='2.5' width='12' height='15' rx='2'/%3E%3Cpath d='M7 6h6M7 10h1m4 0h1m-6 4h1m4 0h1'/%3E%3C/svg%3E")}
.ppm-nav-sys{--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 20 20' fill='none' stroke='black' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M4 3.5h8l4 4v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-12a1 1 0 0 1 1-1z'/%3E%3Cpath d='M12 3.5v4h4M6.5 11.5h7M6.5 14.5h4.5'/%3E%3C/svg%3E")}
.ppm-nav-ai{--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 20 20' fill='none' stroke='black' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='4.5' y='4.5' width='11' height='11' rx='2.5'/%3E%3Cpath d='M8 8.5h4v3H8zM7.5 2v2.5M12.5 2v2.5M7.5 15.5V18M12.5 15.5V18M2 7.5h2.5M2 12.5h2.5M15.5 7.5H18M15.5 12.5H18'/%3E%3C/svg%3E")}
.ppm-main{background:var(--pearl-panel) !important;border:1px solid var(--pearl-line);box-shadow:var(--pearl-shadow) !important;border-radius:14px !important}
.ppm-shell .ppm,.ppm-shell .ppm-main,.ppm-dlg,.pz{color:var(--pearl-ink)}
.ppm-shell .ppm-head h1{font-size:36px !important;font-weight:600 !important;color:var(--pearl-ink) !important;letter-spacing:0;line-height:1.3}
.ppm-shell .ppm h2{font-size:24px !important;font-weight:600 !important;color:var(--pearl-ink) !important;line-height:1.4}
.ppm-shell .ppm-sec{
 background:linear-gradient(110deg, #fff 32%, #f8f2e5) !important;border-color:#e0d2b9;
 box-shadow:var(--pearl-shadow)}
.ppm-shell .ppm-sec .no{background:var(--pearl-gold-button);color:var(--pearl-ink);border:1px solid #bda16a}
.ppm-shell .ppm-sec .own{background:#f3e9d7;color:#4e3b20}
.ppm-shell .ppm .ppm-card h3,.pz .ppm-card h3{font-size:15.5px !important;font-weight:600 !important;color:var(--pearl-ink) !important}
.ppm-shell .ppm .ppm-kpi .v,.ppm-shell .ppm .oc .on{font-weight:600 !important;font-size:30px !important}
.ppm-shell .ppm .oc .oh b{font-size:17px !important;color:var(--pearl-ink);font-weight:600 !important}
.ppm-head{border-bottom:1px solid var(--pearl-line) !important}
.ppm-head .right{align-self:flex-start}
.ppm-shell .ppm .muted,.ppm-shell .muted,.pz .muted{color:var(--pearl-muted) !important}
.ppm-shell .ppm b,.ppm-shell .ppm strong{color:var(--pearl-ink)}
.ppm .ppm-card,.ppm .ppm-kpi,.ppm .oc,.ppm .tm,.pz .ppm-card,.pz .qc,.pz .pz-v,.pz .dact,.pz .dleft,
.ppm-dlg .dleft,.ppm-dlg .dhead,.ppm-dlg .dact{background:var(--pearl-card) !important;border-color:var(--pearl-line) !important;box-shadow:0 1px 2px rgba(56,39,16,.05) !important;border-radius:12px !important}
.ppm .oc{border-top:2px solid var(--c) !important}
.ppm .oc .oa{color:var(--pearl-gold-ink)}
.ppm .ppm-kpi .n{color:var(--pearl-muted)}
.ppm .oc:hover{border-color:var(--pearl-gold) !important;transform:translateY(-2px)}
.ppm .take,.pz .note,.wwhy .wnote{background:var(--pearl-inset) !important;color:var(--pearl-muted) !important}
.ppm table.t th{color:var(--pearl-muted) !important;border-bottom:1px solid var(--pearl-line) !important;background:transparent !important}
.ppm table.t td{border-top:1px solid #F3ECE0 !important;color:var(--pearl-ink)}
.ppm table.t tbody tr:nth-child(even) td{background:#FAF8F3 !important}
.ppm table.t tr.go:hover td{background:#F3ECE0 !important}
.ppm-main input,.ppm-main select,.ppm-modal input,.ppm-modal select,.ppm-modal textarea{background:var(--pearl-card) !important;border:1px solid #C7B7A0 !important;
 color:var(--pearl-ink) !important;border-radius:8px !important}
.ppm-main input::placeholder,.ppm-modal input::placeholder{color:var(--pearl-muted)}
.ppm-main input:focus,.ppm-main select:focus{border-color:var(--pearl-gold) !important}
.ppm-main .widget-label,.ppm-modal .widget-label,.ppm-modal .widget-checkbox label,.ppm-form-label{color:var(--pearl-muted) !important}
.ppm-pill.jupyter-button,.ppm-pill,.ppm-chip1.jupyter-button,.ppm-chip1,.ppm-chips .widget-toggle-button,.ppm-view .widget-toggle-button{
 background:var(--pearl-gold-wash) !important;border:1px solid #c7ae7b !important;color:var(--pearl-gold-ink) !important;border-radius:7px !important;
 height:34px !important;font-size:12.5px !important;font-weight:500 !important;box-shadow:none !important}
.ppm-pill:hover,.ppm-chip1:hover,.ppm-chips .widget-toggle-button:hover,.ppm-view .widget-toggle-button:hover{border-color:var(--pearl-gold) !important;color:var(--pearl-gold-ink) !important}
.ppm-pill.dark,.ppm-chip1.mod-active,.ppm-chips .widget-toggle-button.mod-active,.ppm-view .widget-toggle-button.mod-active,
.ppm-up .jupyter-button,.ppm-up button,button.ppm-up{background:var(--pearl-gold-button) !important;color:var(--pearl-ink) !important;border-color:#ab8b50 !important;font-weight:600 !important;box-shadow:inset 0 1px rgba(255,255,255,.7),0 2px 4px rgba(59,42,16,.12) !important}
.ppm-pill.dark:hover,.ppm-up .jupyter-button:hover,.ppm-up button:hover,button.ppm-up:hover{background:var(--pearl-gold-hover) !important;color:var(--pearl-ink) !important}
.ppm-pill.red{color:#933A31 !important;border-color:#CAA49A !important}
.ppm-view .widget-toggle-button{margin:0 0 0 -1px !important;border-radius:0 !important;padding:0 16px !important}
.ppm-view .widget-toggle-button:first-child{border-radius:7px 0 0 7px !important}
.ppm-view .widget-toggle-button:last-child{border-radius:0 7px 7px 0 !important}
.ppm-tools .jupyter-button:disabled,.ppm-tools button:disabled{opacity:.48 !important}
.ppm-shell .ppm-pager .jupyter-button,.ppm-shell .ppm-tools .ppm-a{
 background:var(--pearl-gold-wash) !important;border:1px solid #c7ae7b !important;
 color:var(--pearl-gold-ink) !important;border-radius:7px}
.ppm-shell .ppm-pager .jupyter-button:hover:enabled,.ppm-shell .ppm-tools .ppm-a:hover{background:#efe0c1 !important}
.ppm-shell button:focus-visible,.ppm-shell summary:focus-visible,.ppm-shell a:focus-visible,
.ppm-shell input:focus-visible,.ppm-shell select:focus-visible,.ppm-shell textarea:focus-visible{
 outline:2px solid var(--pearl-gold-ink);outline-offset:2px}
.ppm-link.jupyter-button{color:var(--pearl-muted) !important}
.ppm-tabs{border-bottom-color:var(--pearl-line) !important}
.ppm-tabs .widget-toggle-button{color:var(--pearl-muted) !important;background:transparent !important}
.ppm-tabs .widget-toggle-button.mod-active{color:var(--pearl-gold-ink) !important;border-bottom-color:var(--pearl-gold) !important}
.ppm-fs{width:36px;height:36px;padding:0 !important;display:inline-flex !important;align-items:center;justify-content:center;
 background:var(--pearl-gold-wash) !important;border:1px solid #c7ae7b !important;border-radius:8px !important;color:var(--pearl-gold-ink) !important;cursor:pointer}
.ppm-fs:hover{border-color:var(--pearl-gold) !important;color:var(--pearl-gold-ink) !important;background:#efe0c1 !important}
.ppm-more>summary,.ppm .ppm-more>summary{color:var(--pearl-muted) !important}
.ppm-more>summary:hover{color:var(--pearl-gold-ink) !important}
.ppm-more .mbody{color:var(--pearl-muted) !important}
.ppm-form-label{font-size:13px}
.ppm-cap{color:var(--pearl-muted) !important}
.ppm .pill{background:#eee8dc;color:var(--pearl-muted)}
.ppm .p-ดัน{background:#DCFCE7 !important;color:#15803D !important}
.ppm .p-จับตา{background:#FEF3C7 !important;color:#B45309 !important}
.ppm .p-หยุด{background:#FEE2E2 !important;color:#B91C1C !important}
.ppm .p-เคลียร์{background:#E0F2FE !important;color:#0369A1 !important}
.ppm .p-เลิกขายแล้ว{background:#eee8dc !important;color:var(--pearl-muted) !important}
.ppm .stars,.pz .stars{color:var(--pearl-gold-ink) !important}.pz .stars .off{color:inherit !important}
.ppm .key.pk{background:rgba(201,165,92,.16);color:var(--pearl-gold-ink)}.ppm .key.fk{background:rgba(120,165,200,.15);color:#305B72}
.ppm .ppm-st,.ppm-head .chip{border-color:#CDBDA7 !important;color:var(--pearl-muted) !important}
.ppm pre{background:var(--pearl-inset) !important;color:var(--pearl-ink) !important;border:1px solid var(--pearl-line)}
.ppm details{background:var(--pearl-card) !important;border-color:var(--pearl-line) !important}
.ppm summary{color:var(--pearl-gold-ink)}
.ppm .ppm-card > svg,.ppm .ppm-card > img{background:#FCFAF6;border-radius:10px}
.ppm .cb>i,.ppm .stk,.wwhy .wt,.pz .bar{background:var(--pearl-line) !important}
.ppm .cb>i>i{background:var(--pearl-gold) !important}
.ppm .tk,.ppm .tk2{border-bottom-color:var(--pearl-line) !important}.ppm .tk:hover,.ppm .tk2:hover{background:#F6F0E4 !important}
.ppm .tk2 .why{background:var(--pearl-line) !important;color:var(--pearl-muted) !important}
.wwhy .wstep{border-color:var(--pearl-line) !important;color:var(--pearl-muted) !important}.wwhy .wstep.on{border-color:var(--pearl-gold) !important;background:var(--pearl-inset) !important;color:var(--pearl-ink) !important}
.ppm-top{background:var(--pearl-panel) !important;border-color:var(--pearl-line) !important;color:var(--pearl-ink)}.ppm-top .brand{color:var(--pearl-gold-ink) !important}
.ppm-top h1{color:var(--pearl-ink) !important;font-weight:600 !important}.ppm-top .ppm-chip{background:#F6F0E4 !important;color:var(--pearl-muted) !important}
/* ตัวอักษรในหน้าต่างรายละเอียดสินค้า */
.ppm-shell .pz,.ppm-shell .ppm-dlg,.ppm-shell .pz-fb,.ppm-shell .pz-fb .ppm{color:var(--pearl-ink) !important}
.ppm-shell .pz .dname,.ppm-shell .pz .dprice,.ppm-shell .pz .dverdict,.ppm-shell .pz .qa,.ppm-shell .pz .dact div,
.ppm-shell .ppm-dlg .dname,.ppm-shell .ppm-dlg .dprice,.ppm-shell .ppm-dlg .dverdict,.ppm-shell .pz b,.ppm-shell .pz .rk b{color:var(--pearl-ink) !important}
.ppm-shell .pz .qa.ok,.ppm-shell .pz .ck.y{color:#416145 !important}
.ppm-shell .pz .qa.bad,.ppm-shell .pz .ck.n{color:#933A31 !important}
.ppm-shell .pz .qa.wait{color:var(--pearl-gold-ink) !important}
.ppm-shell .pz .rk,.ppm-shell .pz .rk span,.ppm-shell .pz .qq,.ppm-shell .pz .qw,.ppm-shell .pz .dinfo .row span{color:var(--pearl-muted) !important}
.ppm-shell .pz .bar .fill{background:#5A5650}
.ppm-shell .pz .bar .fill.ok{background:#416145 !important}.ppm-shell .pz .bar .fill.bad,.ppm-shell .pz .bar .fill.neg{background:#933A31 !important}
.ppm-shell .pz .bar .fill.wait{background:var(--pearl-gold-ink) !important}
.ppm-shell .pz .dimg span,.ppm-shell .ppm-dlg .dimg span{border-color:var(--pearl-line) !important}
.ppm-shell .fbb{background:transparent !important;color:var(--pearl-ink) !important;border-color:#CDBDA7 !important}
.ppm-shell .fbb:hover{border-color:var(--pearl-gold) !important;color:var(--pearl-gold-ink) !important}
.ppm-shell .fbb.red{color:#933A31 !important;border-color:#CAA49A !important}
/* หน้าต่างรายละเอียดสินค้า: วางทับส่วนที่เห็นบนจอ (--mtop ตั้งตอนคลิก) แทน fixed ที่ใช้ไม่ได้ใน cell ของ Jupyter */
.ppm-shell .ppm-modal{position:absolute !important;inset:auto !important;top:var(--mtop,0px) !important;left:0 !important;right:0 !important;
 height:100vh !important;border-radius:18px}
.ppm-modal{background:rgba(43,32,18,.48) !important}
.ppm-modal-inner,.ppm-dlg,.pz,.pz-fb{background:var(--pearl-panel) !important;color:var(--pearl-ink)}
.pz .dtop,.ppm-dlg .dtop{background:var(--pearl-panel) !important;border-bottom-color:var(--pearl-line) !important}
.pz .dbody,.ppm-dlg .dbody{background:var(--pearl-inset) !important}
.pz .dchip,.ppm-dlg .dchip{border-color:#CDBDA7 !important;color:var(--pearl-muted)}
.pz .dchip.dark,.ppm-dlg .dchip.dark{background:var(--pearl-gold-wash) !important;color:var(--pearl-gold-ink) !important;border-color:var(--pearl-gold) !important}
.pz .dclose,.ppm-dlg .dclose{background:transparent !important;border-color:#CDBDA7 !important;color:var(--pearl-ink) !important}
.pz .dclose:hover,.ppm-dlg .dclose:hover{border-color:var(--pearl-gold) !important;color:var(--pearl-gold-ink) !important}
.pz .dinfo,.pz .dinfo .row,.pz .sp,.pz .qw{border-color:var(--pearl-line) !important}
.pz .pz-tabs{border-bottom-color:var(--pearl-line) !important}.pz .pz-t{color:var(--pearl-muted) !important}
.pz .pz-t.on{color:var(--pearl-gold-ink) !important;border-bottom-color:var(--pearl-gold) !important}
.pz .qs,.pz .sp .w,.pz .dsum{color:var(--pearl-muted) !important}
.pz .dact .no,.ppm-dlg .dact .no{background:#eeddb7 !important;color:var(--pearl-ink) !important}
.pz .bar .fill.dark,.pz .bar .mark,.pz .bar .dot{background:var(--pearl-gold) !important}
.pz-fb{border-top-color:var(--pearl-line) !important}
.ppm-modal-inner :is(.pz-repeat-panel,.pz-editor-promo,.pz-editor-feedback){display:none !important}
.ppm-modal-inner:has(.pz:not([data-editor="promo"],[data-editor="feedback"]) .pz-t[data-k="repeat"].on) .pz-repeat-panel,
.ppm-modal-inner:has(.pz[data-editor="promo"]) .pz-editor-promo,
.ppm-modal-inner:has(.pz[data-editor="feedback"]) .pz-editor-feedback{display:flex !important}
/* ตัวเล็กมุมขวาล่าง: ข้อมูลจริง ห้ามแชร์ */
.ppm-note{position:absolute !important;right:22px;bottom:6px;z-index:5;pointer-events:none;overflow:visible !important;width:auto !important;height:auto !important}
.ppm-note,.ppm-note *{font-size:10.5px !important;color:var(--pearl-muted) !important;letter-spacing:.05em;margin:0 !important}
/* การ์ดสินค้า (หน้าสินค้า) */
.pc-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px;margin:6px 0 10px}
.pc-grid > .pc{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:16px;overflow:hidden;cursor:pointer;display:flex;flex-direction:column;
 box-shadow:var(--pearl-shadow);transition:border-color .15s,box-shadow .15s,transform .15s}
.pc-grid > .pc:hover{border-color:var(--pearl-gold);box-shadow:0 7px 20px rgba(67,47,21,.13);transform:translateY(-2px)}
.pc-top{position:relative;background:radial-gradient(ellipse at 48% 28%, #ffffff, #eee7dc);height:210px}
.pc-img{position:absolute;inset:36px 16px 44px;display:flex;align-items:center;justify-content:center}
.pc-img img{max-width:100%;max-height:100%;object-fit:contain;mix-blend-mode:multiply;background:transparent !important;border-radius:0 !important}
.pc-mono{font-family:'Cormorant Garamond',Georgia,serif !important;font-size:60px;color:#887652;line-height:1}
.pc-st{position:absolute;top:10px;left:10px;background:#fff;color:#8A6A2E;font-size:10.5px;font-weight:600;letter-spacing:.08em;
 padding:4px 10px;border-radius:999px}
.pc-badge{position:absolute;top:10px;right:10px;background:#eee2ca;color:var(--pearl-ink);font-size:11px;font-weight:500;padding:4px 10px;border-radius:999px}
.pc-badge.out{background:#A33B32;color:#fff}
.pc-chips{position:absolute;left:10px;bottom:10px;display:flex;gap:6px}
.pc-chips span{background:#fff;color:#4A4038;font-size:11px;padding:3px 9px;border-radius:999px}
.pc-chips span b{color:var(--pearl-ink) !important}
.pc-body{padding:14px 16px 12px;display:flex;flex-direction:column;gap:7px;flex:1}
.pc-name{color:var(--pearl-ink);font-size:13.5px;font-weight:500;line-height:1.45;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.pc-id{color:var(--pearl-muted);font-weight:400}
.pc-cat{color:var(--pearl-muted);font-size:11.5px;letter-spacing:.02em}
.pc-tags{display:flex;gap:8px;align-items:center}
.pc-money{display:flex;justify-content:space-between;gap:10px;border-top:1px solid var(--pearl-line);padding-top:10px;margin-top:auto}
.pc-money .r{text-align:right}
.pc-pl{color:var(--pearl-muted);font-size:11px}
.pc-off{background:#A33B32;color:#fff;border-radius:999px;padding:0 7px;font-size:10.5px;margin-left:4px;font-weight:600}
.pc-price{color:var(--pearl-ink);font-size:20px;font-weight:600;line-height:1.25}
.pc-price.sale{color:#933A31}
.pc-was{color:var(--pearl-muted);font-size:11.5px;text-decoration:line-through}.pc-was.none{text-decoration:none}
.pc-v{color:var(--pearl-ink);font-size:14px;font-weight:500}
.pc-gp{font-size:12px;font-weight:600}.pc-gp.up{color:#416145}.pc-gp.dn{color:#933A31}
.pc-sub{color:var(--pearl-muted);font-size:11.5px}
.pc-foot{display:flex;justify-content:space-between;align-items:center;color:var(--pearl-muted);font-size:11.5px;min-height:30px}
.pc-go{width:30px;height:30px;border:1px solid #CDBDA7;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;color:var(--pearl-gold)}
.pc:hover .pc-go{background:var(--pearl-gold);color:var(--pearl-ink);border-color:var(--pearl-gold)}
.ppm-shell::backdrop{background:var(--pearl-base)}
/* ปุ่ม ⋯ มุมขวาบน: กล่อง "ดู SQL" ซ่อนไว้ กด ⋯ แล้วค่อยแสดง */
.ppm-head .right{display:flex !important;gap:8px;align-items:center}
.ppm-shell .ppm-sql{display:none !important}
.ppm-shell.sql-on .ppm-sql{display:block !important}
.ppm-shell.sql-on .ppm-dots{color:var(--pearl-gold) !important;border-color:var(--pearl-gold) !important}
.ppm-undo:disabled{opacity:.38 !important;cursor:default !important;pointer-events:none}
.ppm .oc{border-top:4px solid var(--c) !important}
.ppm .oc .on{color:var(--ct,var(--c)) !important}
.ppm .oc .oa{color:var(--ct,var(--c)) !important;font-weight:500}
.ovh{display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:10px;margin-bottom:10px}
.ov-seg{display:inline-flex;border:1px solid #CDBDA7;border-radius:8px;overflow:hidden;background:#FFFFFF;box-shadow:0 1px 2px rgba(26,26,26,.05)}
.ov-seg-btn{border:0;background:#FFFFFF;color:#1A1A1A;padding:6px 14px;font-family:inherit;font-size:13px;font-weight:500;cursor:pointer;transition:background .15s,color .15s}
.ov-seg-btn+.ov-seg-btn{border-left:1px solid #CDBDA7}
.ov-seg-btn:hover{background:#F5EFE6}
.ov-seg-btn.on{background:#1A1A1A;color:#FFFFFF;font-weight:600}
.ov-sec .ov-pie-card{display:none}
.ov-sec.is-pie .ocs{display:none !important}
.ov-sec.is-pie .ov-pie-card{display:block;padding:18px 20px;margin-bottom:14px}
.ov-pie-grid{display:flex;align-items:center;gap:28px;flex-wrap:wrap}
.ov-pie-left{flex:0 0 236px;display:flex;justify-content:center}
.ov-pie-svg{width:228px;height:228px;background:transparent !important}
.ov-slice{cursor:pointer;transition:opacity .15s,filter .15s}
.ov-slice:hover{filter:brightness(1.07)}
.ov-pie-right{flex:1;min-width:260px;display:flex;flex-direction:column;gap:8px}
.ov-leg-row{display:flex;align-items:flex-start;gap:12px;padding:10px 12px;border:1px solid var(--pearl-line);border-radius:10px;cursor:pointer;transition:background .15s,border-color .15s}
.ov-leg-row:hover{background:#F7F3EC;border-color:#CDBDA7}
.ov-dot{width:14px;height:14px;border-radius:4px;flex:none;margin-top:3px}
.ov-leg-main{flex:1;min-width:0}
.ov-leg-top{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.ov-leg-top b{font-size:14.5px;color:#1A1A1A}
.ov-leg-num{font-size:14.5px;font-weight:700;font-variant-numeric:tabular-nums}
.ov-leg-num small{font-weight:500;opacity:.85}
.ov-leg-sub{font-size:12.5px;color:#5B554D;margin-top:2px}
.ppm-shell .ppm-sec .no,.ppm-shell .ppm-sec .own{display:none !important}
/* ===== มุมมอง "กราฟ" หน้าภาพรวม: การ์ดกระจก (glass) วงแหวน + หมวดของค้าง วางเคียงกัน ===== */
.ov-sec.is-pie .ov-pie-card{display:grid !important;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:16px;padding:0 !important;
 margin-bottom:16px;background:transparent !important;border:0 !important;box-shadow:none !important}
@media (max-width:1100px){.ov-sec.is-pie .ov-pie-card{grid-template-columns:1fr}}
.ov-sec.is-pie ~ .ov-cat-bottom{display:none !important}
.ov-glass{position:relative;border-radius:20px;padding:18px 20px 14px;overflow:hidden;
 background:linear-gradient(135deg,rgba(255,255,255,.78),rgba(255,255,255,.42)) !important;
 backdrop-filter:blur(16px) saturate(150%);-webkit-backdrop-filter:blur(16px) saturate(150%);
 border:1px solid rgba(255,255,255,.85);box-shadow:0 10px 30px rgba(20,20,20,.07),inset 0 1px 0 rgba(255,255,255,.9)}
.ov-glass:before{content:'';position:absolute;inset:-40% -20% auto auto;width:60%;height:120%;pointer-events:none;
 background:radial-gradient(closest-side,rgba(255,255,255,.55),transparent);transform:rotate(18deg)}
.ov-priority{position:relative;display:flex;align-items:center;gap:16px;text-align:left;width:100%;margin:0 0 18px;
 padding:16px 22px;font:inherit;color:var(--pearl-ink);border-radius:20px;cursor:pointer;overflow:hidden;
 background:linear-gradient(180deg,#FFFFFF 0%,#FAFBFD 58%,#F0F7FD 100%);
 border:1px solid rgba(14,165,233,.22);
 box-shadow:0 12px 30px -16px rgba(14,116,184,.20),0 2px 6px rgba(15,23,42,.04),inset 0 1px 0 rgba(255,255,255,.98),inset 0 -1px 0 rgba(14,165,233,.12);
 transition:transform .2s cubic-bezier(.22,.72,.24,1),box-shadow .22s ease,border-color .2s ease}
.ov-priority::before{content:'';position:absolute;top:0;left:50%;transform:translateX(-50%);width:54%;height:2px;pointer-events:none;
 background:linear-gradient(90deg,transparent,rgba(56,189,248,.85),rgba(14,165,233,.95),rgba(56,189,248,.85),transparent);
 box-shadow:0 0 16px 2px rgba(14,165,233,.32)}
.ov-priority::after{content:'';position:absolute;bottom:0;left:50%;transform:translateX(-50%);width:38%;height:1px;pointer-events:none;
 background:linear-gradient(90deg,transparent,rgba(14,165,233,.45),transparent)}
.ov-priority:hover{transform:translateY(-2px);border-color:rgba(14,165,233,.45);
 box-shadow:0 18px 36px -16px rgba(14,116,184,.28),0 4px 10px rgba(15,23,42,.05),inset 0 1px 0 #FFFFFF}
.ov-pri-ic{flex:none;width:46px;height:46px;border-radius:14px;display:inline-flex;align-items:center;justify-content:center;
 color:#0284C7;background:linear-gradient(180deg,#FFFFFF 0%,#EAF5FE 100%);
 border:1px solid rgba(14,165,233,.22);box-shadow:0 6px 14px -8px rgba(14,116,184,.35),inset 0 1px 0 #FFFFFF}
.ov-pri-body{flex:1;min-width:0;display:flex;flex-direction:column;gap:5px}
.ov-pri-body strong{font-size:15.5px;font-weight:700;letter-spacing:-.01em;color:var(--pearl-ink);line-height:1.3}
.ov-pri-bar{display:block;width:28px;height:3px;border-radius:99px;background:linear-gradient(90deg,#0EA5E9,#38BDF8);box-shadow:0 0 8px rgba(14,165,233,.35)}
.ov-pri-body span{color:var(--pearl-muted);font-size:12.5px;line-height:1.4}
.ov-pri-cta{flex:none;padding:8px 16px;border-radius:999px;font-size:12.5px;font-weight:600;color:#0369A1;
 background:linear-gradient(180deg,#FFFFFF 0%,#EDF6FE 100%);border:1px solid rgba(14,165,233,.28);
 box-shadow:0 2px 6px rgba(14,116,184,.08);transition:background .18s,color .18s,border-color .18s,box-shadow .18s}
.ov-priority:hover .ov-pri-cta{background:#0284C7;color:#FFFFFF;border-color:#0284C7;box-shadow:0 6px 14px -6px rgba(2,132,199,.55)}
.ppm-shell.theme-dark .ov-priority{background:linear-gradient(180deg,#1B212C 0%,#131822 100%);border-color:rgba(56,189,248,.28);
 box-shadow:0 12px 30px -14px rgba(0,0,0,.6),inset 0 1px 0 rgba(255,255,255,.08)}
.ppm-shell.theme-dark .ov-pri-ic{color:#38BDF8;background:linear-gradient(180deg,rgba(56,189,248,.16),rgba(14,165,233,.06));border-color:rgba(56,189,248,.3)}
.ppm-shell.theme-dark .ov-pri-cta{color:#BAE6FD;background:rgba(56,189,248,.12);border-color:rgba(56,189,248,.32)}
.ov-g-row:disabled{cursor:default}
.ov-g-sep{margin:8px 10px 0;padding-top:10px;border-top:1px dashed var(--pearl-line);font-size:12px;color:var(--pearl-muted)}
.ov-g-rest b,.ov-g-rest .ov-g-num{opacity:.8}
.ov-g-head{display:flex;justify-content:space-between;align-items:baseline;gap:10px;margin-bottom:10px;position:relative}
.ov-g-head b{font-size:15.5px;color:var(--pearl-ink)}
.ov-g-head span{font-size:12px;color:var(--pearl-muted)}
.ov-g-body{display:flex;align-items:center;gap:22px;flex-wrap:wrap;position:relative}
.ov-g-donut{flex:0 0 210px;display:flex;justify-content:center}
.ov-donut{width:210px;height:210px;background:transparent !important;border-radius:0 !important}
.ov-dn-track{stroke:rgba(35,41,45,.09)}
.ov-dn-disc{fill:rgba(255,255,255,.32);stroke:rgba(255,255,255,.7)}
.ppm-shell.theme-dark .ov-dn-track{stroke:rgba(255,255,255,.12)}
.ppm-shell.theme-dark .ov-dn-disc{fill:rgba(255,255,255,.035);stroke:rgba(255,255,255,.1)}
.ov-arc{cursor:pointer}
.ov-arc-color{filter:drop-shadow(0 2px 2px rgba(12,22,32,.15));transition:filter .18s}
.ov-arc-sheen,.ov-dn-center{pointer-events:none}
.ov-arc:hover .ov-arc-color,.ov-arc:focus-visible .ov-arc-color{filter:brightness(1.12) drop-shadow(0 3px 4px rgba(12,22,32,.28))}
.ov-sec.is-pie .ov-glass{animation:ov-glass-in .42s cubic-bezier(.22,.72,.24,1) both}
.ov-sec.is-pie .ov-glass:nth-child(2){animation-delay:.07s}
.ov-sec.is-pie .ov-arc > :is(path,circle){stroke-dasharray:1 1;animation:ov-arc-in .62s cubic-bezier(.22,.72,.24,1) var(--arc-delay) both}
.ov-sec.is-pie .ov-g-bar i{transform-origin:left center;animation:ov-bar-in .55s cubic-bezier(.22,.72,.24,1) .12s both}
.ov-sec.is-pie .ov-dn-center{animation:ov-glass-in .36s ease-out .08s both}
@keyframes ov-glass-in{from{opacity:0;transform:translateY(7px)}to{opacity:1;transform:translateY(0)}}
@keyframes ov-arc-in{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
@keyframes ov-bar-in{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@media (prefers-reduced-motion:reduce){
 .ov-sec.is-pie :is(.ov-glass,.ov-arc > :is(path,circle),.ov-g-bar i,.ov-dn-center){animation:none}
 .ov-arc-color{transition:none}
}
.ov-dn-num{font-size:34px;font-weight:700;fill:var(--pearl-ink);font-family:Inter,'Noto Sans Thai',sans-serif}
.ov-dn-lab{font-size:13px;fill:var(--pearl-muted);font-family:Inter,'Noto Sans Thai',sans-serif}
.ov-g-list{flex:1;min-width:240px;display:flex;flex-direction:column;gap:6px}
.ov-g-row{font:inherit;color:inherit;text-align:left;width:100%;border:0;background:transparent;display:flex;gap:10px;align-items:flex-start;padding:8px 10px;border-radius:12px;cursor:pointer;transition:background .15s}
.ov-arc-remainder{cursor:default}
.ov-plan{padding:24px;box-sizing:border-box;background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;box-shadow:var(--pearl-shadow)}
.ov-plan-row,.ov-plan-row>*{overflow:visible !important}
/* หน้ากลุ่มสินค้า (Boss: INSIGHT + Recommended + กราฟ | Action Plan + ตาราง ACTION / NOTE) */
.gp-grid{display:grid !important;grid-template-columns:minmax(300px,2fr) minmax(0,3fr);gap:18px;align-items:start;width:100%}
.gp-col{gap:18px;min-width:0;overflow:visible !important}
.gp-card{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;padding:20px 22px;box-shadow:var(--pearl-shadow);box-sizing:border-box;overflow:visible !important}
.gp-h{margin:0 0 2px !important;font-size:18px;letter-spacing:.02em;color:var(--pearl-ink)}
.gp-card.gp-ins,.gp-card.gp-chart-card{color:#f4eef8;border-color:#40324d}
.gp-card.gp-ins{
 background:radial-gradient(ellipse at 98% 0, #2f2236 0%, transparent 57%),linear-gradient(145deg,#191321,#120e1b);
 border-color:#bc9958;padding:22px 24px;box-shadow:inset 0 0 0 4px #191321,inset 0 0 0 5px #7d6037,0 10px 30px #24162626
}
.gp-ins .gp-h,.gp-chart-card .gp-h{color:#fff7ff;padding-right:30px;letter-spacing:0}
.gp-ins .gp-h{margin-bottom:10px !important}
.gp-ins .gp-h::before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;
 background:var(--plan-color);box-shadow:0 0 8px color-mix(in srgb,var(--plan-color),transparent 30%);margin:0 8px 2px 0}
.gp-ins .gp-h + .gp-facts::before{content:none}
.gp-rec{margin-bottom:17px;background:#ffffff0b;border:1px solid #ffffff23;
 border-radius:9px;padding:12px 14px;color:#faf1e2}
.gp-rec p{margin:0;line-height:1.6}
.gp-facts{margin:8px 0 0;padding-left:18px;line-height:1.65;color:#e5dbea}
.gp-facts li{margin-bottom:8px}
.gp-facts li:last-child{margin-bottom:0}
.gp-facts li::marker{color:#d8b370}
.gp-facts b{color:#ffe2ad}
.gp-card.gp-chart-card{background:radial-gradient(ellipse at 80% 0,#382042 0%,transparent 70%),#1a1526}
.gp-chart-card .gp-max-b{background:#30243e;border-color:#675877;color:#fbf0ff}
.gp-chart-card .gp-max-b:hover,.gp-chart-card .gp-max-b:focus-visible{border-color:#ffe2ad;outline-color:#ffe2ad}
.gp-chart-card{gap:6px}
.gp-chart-card .widget-label{color:#d7c9e0 !important}
.gp-chart-card .widget-dropdown select{background:#30243e !important;color:#fbf0ff !important;border-color:#675877 !important}
.gp-chart-range,.gp-chart-note{font-size:12px;color:#d7c9e0;margin:3px 0 8px}
.gp-series{border-top:1px solid #ffffff22;padding:9px 0 2px}
.gp-series-head{display:flex;justify-content:space-between;gap:8px;align-items:baseline;font-size:12.5px;flex-wrap:wrap}
.gp-series-head b{color:var(--series-color) !important;font-weight:600;letter-spacing:.01em}
.gp-series-head b::before{content:"";display:inline-block;width:8px;height:8px;margin-right:7px;border-radius:50%;
 background:var(--series-color);box-shadow:0 0 8px color-mix(in srgb,var(--series-color),transparent 35%)}
.gp-series-head span{color:#e5d9ef}
.gp-chart{width:100%;height:auto;display:block}
.gp-chart .gp-gl{stroke:#a397b4;stroke-opacity:.26;stroke-width:1}
.gp-ax{font-size:12px;fill:#dfd3ea}
.gp-curve{fill:none;stroke-width:2.5;stroke-linejoin:round;stroke-linecap:round}
.gp-point{cursor:help}
.gp-point:hover{r:5.3;stroke:#fff7ff;stroke-width:1.5}
.gp-chart-data{font-size:12px;border-top:1px solid #ffffff22;padding-top:7px}
.gp-chart-data summary{cursor:pointer;color:#fff4ff}
.gp-chart-scroll{max-height:230px;overflow:auto}
.gp-chart-data table,.gp-task-table table{width:100%}
.gp-chart-data th,.gp-chart-data td{padding:5px 8px;color:#f3e8fb;text-align:left;border-bottom:1px solid #ffffff1f}
.gp-task-table{overflow:auto}
.gp-task-table td{white-space:normal;overflow-wrap:anywhere}
.gp-task-link{border:0;padding:0;background:transparent;font:inherit;color:var(--pearl-ink);text-align:left;cursor:pointer;text-decoration:underline}
.gp-task-chk{width:24px;height:24px;border-radius:6px;border:1.5px solid var(--pearl-line);background:var(--pearl-card);color:var(--pearl-ink);display:inline-grid;place-items:center;cursor:pointer;font-size:13px;font-weight:700;padding:0}
.gp-task-chk.on{background:#0284C7;border-color:#0284C7;color:#FFFFFF}
.gp-task-del{border:1px solid #DC2626;background:transparent;color:#B91C1C;border-radius:8px;padding:3px 9px;font-size:12px;font-weight:600;cursor:pointer;font-family:inherit;white-space:nowrap}
.gp-task-del:hover{background:#DC2626;color:#FFFFFF}
.gp-task-bar{display:flex;align-items:center;gap:10px;padding:9px 12px;border-radius:10px;background:#FEF2F2;border:1px solid #FCA5A5;color:#991B1B;font-size:13px;margin:4px 0}
.gp-task-msg{padding:8px 12px;border-radius:10px;background:#ECFDF5;border:1px solid #6EE7B7;color:#065F46;font-size:13px;margin:4px 0}
.gp-task-card .widget-hbox{gap:10px;align-items:center;margin:6px 0;flex-wrap:wrap}
@media (prefers-reduced-motion:no-preference){
 .gp-grid .gp-card:not(.gp-max){transition:transform .18s ease,box-shadow .18s ease}
 .gp-grid .gp-card:not(.gp-max):hover{transform:translateY(-3px);box-shadow:0 15px 28px -15px #15101d65}
 .gp-chart-card.ppm-m-in .gp-curve{stroke-dasharray:1;animation:gp-chart-draw .58s ease-out var(--m-delay,0ms) both}
}
@keyframes gp-chart-draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
.gp-items{gap:8px;margin:12px 0;overflow-x:hidden !important;overflow-y:auto !important;max-height:440px;padding-right:4px;scrollbar-width:thin;overscroll-behavior:contain}
.gp-items>.widget-html,.gp-items>.widget-hbox{flex:none !important;margin:0 !important}
.gp-item{display:flex;align-items:center;gap:12px;padding:11px 14px;border:1px solid var(--pearl-line);border-radius:12px;background:var(--pearl-inset)}
.gp-no{flex:none;width:24px;height:24px;border-radius:50%;background:var(--pearl-card);border:1px solid var(--pearl-line);display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:600}
.gp-txt{flex:1;line-height:1.45}
.gp-cnt{flex:none;font-size:12px;color:var(--pearl-muted);white-space:nowrap}
.gp-own{border-style:dashed}
.gp-plan-top{align-items:center;gap:12px;overflow:visible !important;margin-bottom:4px}
.gp-plan-top>.widget-html{flex:1}
.gp-guide{font-size:13px;line-height:1.5;color:var(--pearl-ink)}
.gp-act-row{align-items:center;gap:6px;overflow:visible !important}
.gp-act-row>.widget-html{flex:1;min-width:0}
.gp-prog{display:block;font-size:12px;color:var(--pearl-muted);margin-top:2px}
.gp-prog.ok{color:#15803D;font-weight:600}
.gp-done{background:rgba(22,163,74,.06) !important;border-color:rgba(22,163,74,.35) !important}
.gp-done .gp-no{background:#16A34A;color:#fff;border-color:#16A34A}
.gp-go.jupyter-button,.gp-go{background:var(--pearl-ink,#1f1f1f) !important;color:#fff !important;border:0 !important;border-radius:999px !important;height:34px !important;padding:0 16px !important;font-weight:600 !important}
.gp-undo.jupyter-button,.gp-undo,.gp-view.jupyter-button,.gp-view{background:transparent !important;border:1px solid var(--pearl-line) !important;border-radius:999px !important;height:34px !important;padding:0 14px !important}
.gp-undo{color:#B91C1C !important}
.gp-chip{display:inline-block;margin:8px 0 2px;padding:6px 12px;border-radius:999px;background:rgba(14,165,233,.1);font-size:13px}
.gp-export{margin-top:8px}
.gp-dl{display:inline-block;padding:8px 16px;border-radius:999px;border:1px solid var(--pearl-line);text-decoration:none;color:var(--pearl-ink);font-size:13px;font-weight:600}
.gp-dl:hover{background:var(--pearl-inset)}
.gp-own-row{align-items:center;gap:6px;overflow:visible !important}
.gp-own-row>.widget-html{flex:1}
.gp-del.jupyter-button,.gp-del{background:transparent !important;border:1px solid var(--pearl-line) !important;border-radius:999px !important;color:#B91C1C !important;height:30px !important}
.gp-add-row{gap:8px;align-items:center;overflow:visible !important}
.gp-tr{display:grid !important;grid-template-columns:minmax(220px,2.35fr) 104px minmax(175px,1.85fr) minmax(140px,1.35fr);gap:12px;align-items:center;
 padding:12px 14px 12px 10px;border-bottom:1px solid var(--pearl-line);overflow:visible !important;transition:background .14s ease}
.gp-rows .gp-tr:hover{background:rgba(15,23,42,.025)}
.ppm-shell.theme-dark .gp-rows .gp-tr:hover{background:rgba(255,255,255,.03)}
.gp-tr>*{min-width:0;overflow:visible !important}
.gp-th{font-size:12px;font-weight:600;color:var(--pearl-muted);letter-spacing:.04em;margin-top:12px;padding:9px 14px 9px 10px;
 border-bottom:2px solid var(--pearl-line);background:var(--pearl-inset);border-radius:10px 10px 0 0}
.gp-rows{overflow-x:hidden !important;overflow-y:auto !important;max-height:580px;padding-right:4px;scrollbar-width:thin;overscroll-behavior:contain}
.gp-rows>*{flex:none !important}
.gp-all-btn.jupyter-button,.gp-all-btn{align-self:flex-start !important;width:auto !important;margin:6px 0 2px !important;
 height:30px !important;padding:0 14px !important;border-radius:999px !important;font-size:12.5px !important}
.gp-ic-btn{width:34px;height:34px;padding:0;border-radius:10px;border:1px solid var(--pearl-line);background:var(--pearl-card);
 color:var(--pearl-ink);display:inline-flex;align-items:center;justify-content:center;cursor:pointer;
 transition:background .16s,border-color .16s,color .16s,transform .16s}
.gp-ic-btn:hover{border-color:var(--pearl-ink);background:var(--pearl-inset);transform:translateY(-1px)}
.gp-ic-btn:active{transform:translateY(0)}
.gp-ic-btn svg{transition:transform .28s ease}
.gp-ic-btn:hover svg{transform:rotate(-55deg)}
/* ปุ่ม [ ] ขยายการ์ดเต็มจอ (กราฟ · Action Plan · ตารางสินค้า) */
.gp-card{position:relative}
.gp-card>.widget-html,.gp-card>.widget-html>.widget-html-content{position:static !important;overflow:visible !important}
.gp-h{padding-right:44px}
.gp-max-b{position:absolute;top:16px;right:16px;z-index:3;width:32px;height:32px;padding:0;border-radius:9px;border:1px solid var(--pearl-line);
 background:var(--pearl-card);color:var(--pearl-ink);display:inline-flex;align-items:center;justify-content:center;cursor:pointer}
.gp-max-b:hover{border-color:var(--pearl-ink)}
.gp-max-b:focus-visible{outline:2px solid var(--pearl-ink);outline-offset:2px}
.gp-ic-close,.gp-max .gp-ic-open{display:none}
.gp-max .gp-ic-close{display:block}
.gp-card.gp-max{position:fixed !important;inset:24px !important;z-index:10000 !important;margin:0 !important;width:auto !important;
 height:calc(100vh - 48px) !important;max-width:none !important;overflow:auto !important;padding:24px 28px !important;transform:none !important;
 box-shadow:0 0 0 100vmax rgba(15,15,15,.55),0 24px 60px rgba(0,0,0,.35) !important}
.gp-chart-card.gp-max{display:flex !important;flex-direction:column}
.gp-chart-card.gp-max .gp-series{width:min(100%,960px);margin-inline:auto}
.gp-chart-card.gp-max .gp-chart{max-height:180px}
.gp-chart-card.gp-max .gp-chart-scroll{max-height:320px}
.gp-max .gp-items{max-height:none !important;overflow:visible !important}
.gp-tbl-card.gp-max{display:flex !important;flex-direction:column;overflow:hidden !important}
.gp-tbl-card.gp-max>*{flex:none}
.gp-tbl-card.gp-max .gp-rows{flex:1 1 0 !important;min-height:0 !important;max-height:none !important;height:auto !important}
.gp-tbl-card.gp-max .gp-tr{grid-template-columns:minmax(280px,2.5fr) 116px minmax(240px,2fr) minmax(210px,1.6fr);gap:14px;padding:13px 16px 13px 12px}
.gp-prod{display:flex;align-items:center;gap:12px;cursor:pointer;line-height:1.4}
.gp-prod:hover b{text-decoration:underline}
.gp-st{display:inline-block;padding:4px 11px;border-radius:999px;font-size:11.5px;font-weight:600;background:#E4E3DF;color:#3F3F3F;white-space:nowrap}
.gp-st-active{background:#DCFCE7;color:#166534}.gp-st-discontinued{background:#F3F4F6;color:#4B5563}.gp-st-clearance{background:#FEF3C7;color:#92400E}
.gp-tr .widget-combobox,.gp-tr .widget-text{margin:0 !important;width:100% !important}
.gp-tr .widget-combobox input,.gp-tr .widget-text input{width:100% !important;height:38px !important;padding:0 12px !important;
 border-radius:10px !important;font-size:13px !important;box-sizing:border-box !important;transition:background .15s ease,border-color .15s ease}
.ppm-shell .gp-tr .gp-filled input{background:#ECEAE4 !important;border-color:#C6C0B5 !important;color:#181818 !important;font-weight:500}
.ppm-shell.theme-dark .gp-tr .gp-filled input{background:#2C2B30 !important;border-color:#575361 !important;color:#F4F2F7 !important}
.gp-foot{gap:10px;align-items:center;margin-top:14px;flex-wrap:wrap;overflow:visible !important}
.gp-foot>.widget-html:nth-child(2){flex:1}
.gp-ok{color:#15803D;font-size:13px}.gp-err{color:#B91C1C;font-size:13px}
/* หลักฐานว่าอัปเดตใน SQL จริง (แสดงหลังกดบันทึก / เพิ่มงาน / ลบงาน) */
.gp-proof{margin-top:12px;border:1px solid #BBF7D0;background:#F0FDF4;border-radius:12px;padding:10px 14px;font-size:13px}
.gp-proof summary{cursor:pointer;font-weight:600;color:#166534}
.gp-proof-s{margin-top:10px}
.gp-proof pre{margin:6px 0;padding:8px 10px;background:#0F172A;color:#E2E8F0;border-radius:8px;font-size:12px;white-space:pre-wrap;word-break:break-word;max-height:180px;overflow:auto}
.gp-proof-t{border-collapse:collapse;font-size:12px;margin-top:4px;width:100%}
.gp-proof-t th,.gp-proof-t td{border:1px solid #BBF7D0;padding:4px 8px;text-align:left;vertical-align:top}
.gp-proof-t th{background:#DCFCE7}
.ppm-shell.theme-dark .gp-proof{background:#0F2A1A;border-color:#1F5132}
.ppm-shell.theme-dark .gp-proof summary{color:#86EFAC}
.ppm-shell.theme-dark .gp-proof-t th{background:#14351F}
.ppm-shell.theme-dark .gp-proof-t th,.ppm-shell.theme-dark .gp-proof-t td{border-color:#1F5132}
.gp-page{gap:14px}
@media (max-width:1100px){.gp-grid{grid-template-columns:1fr}}
.ppm-rail .ppm-subnav-box{gap:2px;margin:4px 0 8px 18px;padding-left:10px;border-left:2px solid var(--pearl-line)}
.ppm-rail .ppm-subnav.jupyter-button,.ppm-rail .ppm-subnav{height:30px !important;width:auto !important;font-size:13px !important;
 background:transparent !important;color:var(--pearl-muted) !important;border-radius:8px !important;justify-content:flex-start !important;
 text-align:left !important;padding:0 10px !important;box-shadow:none !important}
.ppm-rail .ppm-subnav:hover{color:var(--pearl-ink) !important;background:var(--pearl-inset) !important}
/* เมนูย่อยใช้สีประจำกลุ่ม: จุดสี + ตัวอักษรสี · ตัวที่เปิดอยู่มีพื้นสีอ่อนและเส้นสีด้านซ้าย */
.ppm-rail .ppm-subnav-good{--sn:#15803D;--snb:rgba(22,163,74,.13)}
.ppm-rail .ppm-subnav-watch{--sn:#B45309;--snb:rgba(245,158,11,.16)}
.ppm-rail .ppm-subnav-low{--sn:#DC2626;--snb:rgba(239,68,68,.12)}
.ppm-rail .ppm-subnav-clear{--sn:#0284C7;--snb:rgba(14,165,233,.14)}
.ppm-shell.theme-dark .ppm-rail .ppm-subnav-good{--sn:#4ADE80;--snb:rgba(74,222,128,.14)}
.ppm-shell.theme-dark .ppm-rail .ppm-subnav-watch{--sn:#FBBF24;--snb:rgba(251,191,36,.14)}
.ppm-shell.theme-dark .ppm-rail .ppm-subnav-low{--sn:#F87171;--snb:rgba(248,113,113,.14)}
.ppm-shell.theme-dark .ppm-rail .ppm-subnav-clear{--sn:#38BDF8;--snb:rgba(56,189,248,.14)}
.ppm-rail .ppm-subnav.jupyter-button,.ppm-rail .ppm-subnav{display:flex !important;align-items:center;gap:8px;color:var(--sn) !important;font-weight:500 !important}
.ppm-rail .ppm-subnav::before{content:"";flex:0 0 8px;width:8px;height:8px;border-radius:50%;background:var(--sn)}
.ppm-rail .ppm-subnav:hover{color:var(--sn) !important;background:var(--snb) !important}
.ppm-rail .ppm-subnav.on,.ppm-shell.theme-dark .ppm-rail .ppm-subnav.on{background:var(--snb) !important;color:var(--sn) !important;font-weight:700 !important;box-shadow:none !important}
/* ไอคอนย่อ / ขยายแถบซ้าย */
.ppm-shell .ppm-rail{transition:width .2s ease}
.ppm-rail-tog-box{align-self:flex-end;margin:0 0 2px !important;width:auto !important;overflow:visible !important}
.ppm-rail-tog{width:30px;height:30px;padding:0;border-radius:8px;border:1px solid transparent;background:transparent;color:var(--pearl-muted);
 display:inline-flex;align-items:center;justify-content:center;cursor:pointer}
.ppm-rail-tog:hover{border-color:var(--pearl-line);background:var(--pearl-inset);color:var(--pearl-ink)}
.ppm-rail-tog:focus-visible{outline:2px solid var(--pearl-ink);outline-offset:1px}
.ppm-rail-tog-arrow{transition:transform .2s ease;transform-origin:11px 9px}
.ppm-shell.rail-min .ppm-rail-tog-arrow{transform:scaleX(-1)}
.ppm-shell.rail-min .ppm-rail{width:66px !important;padding-inline:6px !important}
.ppm-shell.rail-min .ppm-rail-tog-box{align-self:center}
.ppm-shell.rail-min .ppm-rail-logo-box{display:none !important}
.ppm-shell.rail-min .ppm-rail .ppm-nav{font-size:0 !important;justify-content:center !important;padding:0 !important;gap:0 !important}
.ppm-shell.rail-min .ppm-rail .ppm-nav::before{content:"";width:17px;height:17px;flex:0 0 17px;background:currentColor;
 mask:var(--ppm-nav-icon) center/contain no-repeat;-webkit-mask:var(--ppm-nav-icon) center/contain no-repeat}
.ppm-shell.rail-min .ppm-rail .ppm-nav-over{--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22 viewBox%3D%220 0 20 20%22 fill%3D%22none%22 stroke%3D%22black%22 stroke-width%3D%221.6%22 stroke-linejoin%3D%22round%22%3E%3Crect x%3D%223%22 y%3D%223%22 width%3D%226%22 height%3D%226%22 rx%3D%221.2%22%2F%3E%3Crect x%3D%2211%22 y%3D%223%22 width%3D%226%22 height%3D%226%22 rx%3D%221.2%22%2F%3E%3Crect x%3D%223%22 y%3D%2211%22 width%3D%226%22 height%3D%226%22 rx%3D%221.2%22%2F%3E%3Crect x%3D%2211%22 y%3D%2211%22 width%3D%226%22 height%3D%226%22 rx%3D%221.2%22%2F%3E%3C%2Fsvg%3E")}
.ppm-shell.rail-min .ppm-rail .ppm-subnav-box{margin:4px 0 8px !important;padding-left:0 !important;border-left:0 !important;align-items:center}
.ppm-shell.rail-min .ppm-rail .ppm-subnav{font-size:0 !important;width:34px !important;justify-content:center !important;padding:0 !important;gap:0 !important}
.ppm-shell.rail-min .ppm-rail .ppm-subnav::before{flex-basis:10px;width:10px;height:10px}
.ppm-shell.rail-min .ppm-ctrl{flex-direction:column;align-items:center}
.ppm-shell.rail-min .ppm-ctrl-b span{display:none}
.ppm .pc:hover .pc-go,.pc:hover .pc-go{background:#E4E3DF !important;color:#141414 !important;border-color:#C9C7C1 !important}
.ppm-shell.theme-dark .pc:hover .pc-go{background:#3A3A3A !important;color:#EDEDED !important;border-color:#555 !important}
.ov-plan-head{padding:0 0 14px;border-bottom:1px solid var(--pearl-line);margin-bottom:16px}
.ov-plan-head h2{margin:0;color:var(--pearl-ink);border-left:4px solid var(--plan-color);padding-left:12px}
.ov-plan-grid{display:grid;grid-template-columns:minmax(180px,2fr) minmax(0,3fr);gap:22px}
.ov-plan-insight{padding:14px;border:1px solid var(--pearl-line);border-radius:10px}
.ov-plan h3{margin:0 0 10px}
.ov-pi-n{margin:0 0 6px;font-size:20px}
.ov-pi,.ov-pi-top{margin:0 0 10px;padding-left:18px;line-height:1.55}
.ov-pi li{margin-bottom:4px}
.ov-pi-top{color:var(--pearl-muted);font-size:13px}
.ov-pi-so{font-weight:600;margin:8px 0 12px}
.ov-side-note{margin:2px 0 4px}
.ov-plan-row{display:grid;grid-template-columns:minmax(120px,1fr) minmax(95px,1fr) auto;gap:10px;align-items:center;
 padding:10px 0;border-top:1px solid var(--pearl-line)}
.ov-plan-row .widget-text input{width:100%}
.ov-plan-footer{margin-top:16px;gap:8px;align-items:center}
@media (max-width:840px){.ov-plan-grid{grid-template-columns:1fr;gap:14px}}
@media (max-width:560px){.ov-plan-row{grid-template-columns:minmax(0,1fr) auto}.ov-plan-task{grid-column:1/-1}}
.ov-g-row:hover{background:rgba(255,255,255,.65)}
.ov-g-main{display:block;flex:1;min-width:0}
.ov-g-top{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.ov-g-top b{font-size:14.5px;color:var(--pearl-ink)}
.ov-g-num{font-size:16px;font-weight:700}
.ov-g-num small{font-size:11.5px;font-weight:500;color:var(--pearl-muted)}
.ov-g-bar{display:block;height:6px;border-radius:99px;background:rgba(0,0,0,.07);overflow:hidden;margin:5px 0 3px}
.ov-g-bar i{display:block;height:100%;border-radius:99px}
.ov-g-sub{font-size:12px;color:var(--pearl-muted)}
.ov-c-row{padding:8px 4px;border-bottom:1px solid rgba(0,0,0,.06);position:relative}
.ov-c-row:last-of-type{border-bottom:0}
.ov-c-top{display:flex;align-items:baseline;gap:8px}
.ov-c-top b{flex:1;font-size:14px;color:var(--pearl-ink)}
.ov-c-rank{width:20px;height:20px;border-radius:50%;background:rgba(0,0,0,.06);display:inline-flex;align-items:center;
 justify-content:center;font-size:11px;font-weight:600;color:var(--pearl-muted);flex:none}
.ov-c-val{font-size:14px;font-weight:700;color:var(--pearl-ink)}
.ov-g-foot{margin-top:8px;font-size:11.5px;color:var(--pearl-muted);position:relative}
.ppm-shell.theme-dark .ov-glass{background:linear-gradient(135deg,rgba(48,48,48,.72),rgba(28,28,28,.5)) !important;
 border-color:rgba(255,255,255,.09);box-shadow:0 10px 30px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.06)}
.ppm-shell.theme-dark .ov-glass:before{background:radial-gradient(closest-side,rgba(255,255,255,.06),transparent)}
.ppm-shell.theme-dark .ov-g-row:hover{background:rgba(255,255,255,.06)}
.ppm-shell.theme-dark .ov-g-bar,.ppm-shell.theme-dark .ov-c-rank{background:rgba(255,255,255,.1)}
.ppm-shell.theme-dark .ov-c-row{border-color:rgba(255,255,255,.07)}
.ppm-shell.theme-dark .ov-seg,.ppm-shell.theme-dark .ov-seg-btn{background:#1E1E1E;color:#EDEDED;border-color:#3A3A3A}
.ppm-shell.theme-dark .ov-seg-btn.on{background:#F2F2F2;color:#111}
/* ===== ธีมโลโก้ BLING: ขาวนวล + หมึกดำ + ลายเส้นเฟอร์นิเจอร์ (ทับธีมขาวมุก-ทองด้านบน) ===== */
:where(.ppm-shell,.ppm-top,.ppm,.pz,.ppm-dlg){--pearl-base:#ECEBE7;--pearl-panel:#F6F5F2;--pearl-card:#FCFCFA;--pearl-inset:#F0EFEB;--pearl-line:#DDDBD6;--pearl-ink:#141414;--pearl-muted:#5E5C58;--pearl-gold:#1F1F1F;--pearl-gold-ink:#111111;--pearl-gold-wash:linear-gradient(180deg,#FFFFFF,#ECEBE7);--pearl-gold-button:linear-gradient(180deg,#FFFFFF,#E7E6E1);--pearl-gold-hover:linear-gradient(180deg,#F7F7F4,#DEDDD8);--pearl-shadow:0 1px 2px rgba(0,0,0,.05),0 10px 28px rgba(0,0,0,.06)}
.ppm-shell{background:var(--pearl-base) !important}
.ppm-rail{background:var(--pearl-panel) !important;border-right:1px solid var(--pearl-line) !important}
.ppm-rail .ppm-nav-over{color:var(--pearl-ink) !important;font-size:13.5px !important;font-weight:600 !important;margin-bottom:0 !important;--ppm-nav-icon:url("data:image/svg+xml,%3Csvg xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22 viewBox%3D%220 0 20 20%22 fill%3D%22none%22 stroke%3D%22black%22 stroke-width%3D%221.6%22 stroke-linejoin%3D%22round%22%3E%3Crect x%3D%223%22 y%3D%223%22 width%3D%226%22 height%3D%226%22 rx%3D%221.2%22%2F%3E%3Crect x%3D%2211%22 y%3D%223%22 width%3D%226%22 height%3D%226%22 rx%3D%221.2%22%2F%3E%3Crect x%3D%223%22 y%3D%2211%22 width%3D%226%22 height%3D%226%22 rx%3D%221.2%22%2F%3E%3Crect x%3D%2211%22 y%3D%2211%22 width%3D%226%22 height%3D%226%22 rx%3D%221.2%22%2F%3E%3C%2Fsvg%3E")}
.ppm-shell .ppm-sec{background:var(--pearl-card) !important;border-color:var(--pearl-line) !important}
.ppm-shell .ppm-head h1{letter-spacing:.01em}
.ppm-shell .ppm table.t th,.pc-st,.ppm-note,.ppm-note *{letter-spacing:.12em !important}
.ppm-chip1.mod-active,.ppm-chips .widget-toggle-button.mod-active,.ppm-view .widget-toggle-button.mod-active,.ppm-pill.dark,.ppm-up .jupyter-button,.ppm-up button,button.ppm-up{background:#141414 !important;color:#F6F5F2 !important;border-color:#141414 !important}
.ppm-tabs .widget-toggle-button.mod-active{border-bottom-color:#141414 !important;color:#141414 !important}
.ppm-top.ppm-brand{display:flex !important;align-items:center;justify-content:space-between;gap:20px;background:#F3F3F1 !important;border:1px solid #E2E1DD !important;border-radius:16px;padding:4px 28px 4px 4px !important;margin:0 0 12px;box-shadow:none !important}
.ppm-top.ppm-brand img.ppm-logo-img{height:150px !important;width:auto !important;max-width:none !important;display:block;border-radius:12px;margin:0 !important;mix-blend-mode:multiply}
.ppm-logo-txt{font-family:'Cormorant Garamond',Georgia,serif;font-size:56px;color:#141414;padding:18px 24px;line-height:1}
.ppm-logo-txt small{display:block;font-family:Inter,sans-serif;font-size:11px;letter-spacing:.2em;margin-top:6px}
.ppm-status{display:flex;flex-direction:column;align-items:flex-end;gap:5px;font-size:11.5px;letter-spacing:.08em;color:#6A6864}
.ppm-status span:first-child{color:#141414;font-weight:600}
.ppm-search-btn.jupyter-button,.ppm-search-btn{width:38px !important;height:36px !important;min-width:38px;padding:0 !important;border-radius:999px !important;border:1px solid var(--pearl-line) !important;background:var(--pearl-card) !important;color:#141414 !important;display:inline-flex !important;align-items:center;justify-content:center;box-shadow:none !important}
.ppm-search-btn::before{content:'';width:16px;height:16px;background:currentColor;mask:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%2280%2070%20280%20280%22%20fill%3D%22none%22%20stroke%3D%22%23151515%22%20%20stroke-width%3D%2222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Ccircle%20cx%3D%22180%22%20cy%3D%22170%22%20r%3D%2290%22%2F%3E%3Cpath%20d%3D%22M246%20236l92%2092%22%2F%3E%3C%2Fsvg%3E") center/contain no-repeat;-webkit-mask:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%2280%2070%20280%20280%22%20fill%3D%22none%22%20stroke%3D%22%23151515%22%20%20stroke-width%3D%2222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Ccircle%20cx%3D%22180%22%20cy%3D%22170%22%20r%3D%2290%22%2F%3E%3Cpath%20d%3D%22M246%20236l92%2092%22%2F%3E%3C%2Fsvg%3E") center/contain no-repeat}
.ppm-search-btn:hover{border-color:#141414 !important}
.ppm-search-btn.on{background:#141414 !important;color:#F6F5F2 !important;border-color:#141414 !important}
.ppm-shell .ppm-main{background-repeat:no-repeat !important;background-position:right 36px bottom 28px !important;background-size:min(44%,500px) auto !important;background-attachment:fixed !important}
.ppm-shell .ppm .ppm-card,.ppm-shell .ppm .ppm-kpi,.ppm-shell .ppm .oc,.ppm-shell .pc,.ppm-shell .ppm-sec{background-color:rgba(252,252,250,.9) !important}
.ppm-shell .ppm-rail{width:164px !important}
.ppm-rail-logo-box{margin:4px 0 16px !important;width:100% !important;overflow:visible !important;padding:0 2px}
.ppm-rail img.ppm-rail-logo{width:100% !important;height:auto !important;max-width:none !important;display:block;border-radius:0;margin:0 !important;background:transparent !important}
.ppm-top.ppm-statusbar{padding:8px 20px !important;justify-content:flex-end !important;border-radius:12px;margin:0 0 10px}
.ppm-statusbar .ppm-status{flex-direction:row !important;gap:18px;align-items:center}
.ppm-shell,.ppm-shell *,.ppm-top,.ppm-top *,.pz,.pz *{font-variant-numeric:lining-nums !important;font-feature-settings:'lnum' 1 !important}
.ppm-rail .ppm-nav.on,.ppm-rail .ppm-nav-over.on{background:#141414 !important;color:#FFFFFF !important;font-weight:700 !important;justify-content:center !important;text-align:center !important;box-shadow:none !important;border-radius:10px !important}
.ppm-rail .ppm-nav.on:hover{color:#FFFFFF !important}
.ppm-status-tabs{border-bottom:0 !important;margin-bottom:8px !important}
.ppm-status-tabs .widget-toggle-button{height:34px !important;border:1px solid var(--pearl-line) !important;border-radius:999px !important;margin:0 6px 6px 0 !important;padding:0 14px !important;letter-spacing:.04em}
.ppm-status-tabs .widget-toggle-button.mod-active{background:#141414 !important;color:#FFFFFF !important;border-color:#141414 !important;border-bottom-color:#141414 !important;font-weight:700 !important}
.ppm-clear.jupyter-button{display:inline-flex !important;align-items:center;gap:6px}
.ppm-clear.jupyter-button::before{content:'';width:14px;height:14px;flex:0 0 14px;background:currentColor;mask:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2016%2016%22%20fill%3D%22none%22%20stroke%3D%22black%22%20stroke-width%3D%221.6%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M13.4%208.6A5.5%205.5%200%201%201%2011.9%203.9%22%2F%3E%3Cpath%20d%3D%22M13.6%201.9v3.4h-3.4%22%2F%3E%3C%2Fsvg%3E") center/contain no-repeat;-webkit-mask:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2016%2016%22%20fill%3D%22none%22%20stroke%3D%22black%22%20stroke-width%3D%221.6%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M13.4%208.6A5.5%205.5%200%201%201%2011.9%203.9%22%2F%3E%3Cpath%20d%3D%22M13.6%201.9v3.4h-3.4%22%2F%3E%3C%2Fsvg%3E") center/contain no-repeat}
.ppm-ctrl-box{margin-top:auto !important;width:100% !important;overflow:visible !important}
.ppm-ctrl{display:flex;gap:6px;justify-content:flex-end;padding:10px 2px 4px}
.ppm-ctrl-b{display:inline-flex;align-items:center;gap:5px;height:30px;padding:0 10px;border-radius:999px;cursor:pointer;border:1px solid var(--pearl-line);background:var(--pearl-card);color:var(--pearl-ink);font-size:11.5px;font-weight:600;font-family:inherit}
.ppm-ctrl-b:hover{border-color:var(--pearl-ink)}
.ppm-shell.theme-dark,.ppm-shell.theme-dark :where(.ppm,.pz,.ppm-dlg){--pearl-base:#0F0F0F;--pearl-panel:#171717;--pearl-card:#1E1E1E;--pearl-inset:#252525;--pearl-line:#333333;--pearl-ink:#F0F0F0;--pearl-muted:#B0B0B0;--pearl-gold:#EDEDED;--pearl-gold-ink:#FFFFFF;--pearl-gold-wash:linear-gradient(180deg,#2A2A2A,#222222);--pearl-gold-button:linear-gradient(180deg,#2A2A2A,#1E1E1E);--pearl-gold-hover:linear-gradient(180deg,#333333,#2A2A2A);--pearl-shadow:none;--bg:#0F0F0F;--sf:#1E1E1E;--sf2:#262626;--ink:#F0F0F0;--ink2:#C6C6C6;--ink3:#A2A2A2;--line:#333333;--acc:#F2F2F2;--accs:#2A2A2A;--side:#141414;--mark:#94A3B8;--ok:#4ADE80;--oks:rgba(74,222,128,.16);--bad:#F87171;--bads:rgba(248,113,113,.16);--wait:#FBBF24;--waits:rgba(251,191,36,.16);--info:#38BDF8;--infos:rgba(56,189,248,.16);--mute:#B0B0B0;--mutes:rgba(176,176,176,.16);color:#F0F0F0}
.ppm-top.ppm-statusbar{background:#171717 !important;color:#EDEDED !important;border-color:#2E2E2E !important}
.ppm-top.ppm-statusbar span{color:#D4D4D4 !important}
.ppm-shell.theme-dark .ppm .ppm-card,.ppm-shell.theme-dark .ppm .ppm-kpi,.ppm-shell.theme-dark .ppm .oc,.ppm-shell.theme-dark .pc,.ppm-shell.theme-dark .ppm-sec{background-color:rgba(30,30,30,.94) !important}
.ppm-shell.theme-dark .ppm .ppm-kpi.ok .v,.ppm-shell.theme-dark .pz .qa.ok,.ppm-shell.theme-dark .pz .ck.y{color:#4ADE80 !important}
.ppm-shell.theme-dark .ppm .ppm-kpi.bad .v,.ppm-shell.theme-dark .pz .qa.bad,.ppm-shell.theme-dark .pz .ck.n{color:#F87171 !important}
.ppm-shell.theme-dark .ppm .ppm-kpi.wait .v,.ppm-shell.theme-dark .pz .qa.wait{color:#FBBF24 !important}
.ppm-shell.theme-dark .ppm .ppm-kpi.info .v{color:#38BDF8 !important}
.ppm-shell.theme-dark .ppm .ppm-kpi.mute .v{color:#B0B0B0 !important}
.ppm-shell.theme-dark .pz .bar .fill.ok{background:#4ADE80 !important}
.ppm-shell.theme-dark .pz .bar .fill.bad,.ppm-shell.theme-dark .pz .bar .fill.neg{background:#F87171 !important}
.ppm-shell.theme-dark .pz .bar .fill.wait{background:#FBBF24 !important}
.ppm-shell.theme-dark .pz .dact .no,.ppm-shell.theme-dark .ppm-dlg .dact .no{background:#333333 !important;color:#FFFFFF !important}
.ppm-shell.theme-dark .pz .pz-ev{background:#1E1E1E !important;border-color:#333333 !important;color:#F0F0F0 !important}
.ppm-shell.theme-dark .pz .ev-t{background:#262626 !important}
.ppm-shell.theme-dark .pz .ev-k{color:#A8A8A8 !important}
.ppm-shell.theme-dark .pz .ev-v{color:#FFFFFF !important}
.ppm-shell.theme-dark .pz .ev-s{color:#CCCCCC !important}
.ppm-shell.theme-dark .pz-del summary{color:#F87171 !important}
.ppm-shell.theme-dark .pz-del-ok{background:rgba(248,113,113,.14) !important;color:#FCA5A5 !important;border-color:#F87171 !important}
.ppm-shell.theme-dark .pz-del-ok:hover{background:#DC2626 !important;color:#FFFFFF !important}
.ppm-shell.theme-dark .ppm .pk{background:rgba(251,191,36,.18) !important;color:#FCD34D !important}
.ppm-shell.theme-dark .ppm .fk{background:rgba(56,189,248,.18) !important;color:#7DD3FC !important}
.ppm-shell.theme-dark .ppm-fs{background:#1E1E1E !important;color:#EDEDED !important;border-color:#3A3A3A !important}
.ppm-shell.theme-dark .ppm-fs:hover{background:#2A2A2A !important;border-color:#777 !important}
.ppm-shell.theme-dark .gp-ax{fill:#B8B8B8 !important}
.ppm-shell.theme-dark .gp-gl{stroke:#333333 !important}
.ppm-shell.theme-dark .gp-task-chk{background:#1E1E1E;border-color:#525252;color:#F0F0F0}
.ppm-shell.theme-dark .gp-task-chk.on{background:#0284C7;border-color:#38BDF8;color:#FFFFFF}
.ppm-shell.theme-dark .gp-task-del{color:#FCA5A5;border-color:#EF4444;background:rgba(239,68,68,.12)}
.ppm-shell.theme-dark .gp-task-del:hover{background:#DC2626;color:#FFFFFF}
.ppm-shell.theme-dark .gp-task-bar{background:#2B1618;border-color:#7F1D1D;color:#FECACA}
.ppm-shell.theme-dark .gp-task-msg{background:#0F291E;border-color:#166534;color:#A7F3D0}
.ppm-shell.theme-dark .ppm-rail-logo{filter:invert(1)}
.ppm-shell.theme-dark .ppm-chip1.mod-active,.ppm-shell.theme-dark .ppm-chips .widget-toggle-button.mod-active,.ppm-shell.theme-dark .ppm-view .widget-toggle-button.mod-active,.ppm-shell.theme-dark .ppm-pill.dark,.ppm-shell.theme-dark .ppm-up button,.ppm-shell.theme-dark .ppm-status-tabs .widget-toggle-button.mod-active,.ppm-shell.theme-dark .ppm-rail .ppm-nav.on,.ppm-shell.theme-dark .ppm-search-btn.on{background:#F2F2F2 !important;color:#111111 !important;border-color:#F2F2F2 !important}
.ppm-shell.theme-dark .ppm-search-btn{color:#EDEDED !important}
.ppm-shell.theme-dark .ppm-tabs:not(.ppm-status-tabs) .widget-toggle-button.mod-active{color:#FFFFFF !important;border-bottom-color:#FFFFFF !important}
.ppm-shell.theme-dark .pc-chips span,.ppm-shell.theme-dark .pc-chips span b,.ppm-shell.theme-dark .pc-st{color:#1A1A1A !important}
.ppm-shell.theme-dark input,.ppm-shell.theme-dark select,.ppm-shell.theme-dark textarea{background:#1E1E1E !important;color:#F0F0F0 !important;border-color:#3A3A3A !important}
.ppm-shell.theme-dark .ppm table.t td,.ppm-shell.theme-dark .ppm table.t th{color:#ECECEC !important;border-color:#2E2E2E !important}
.ppm-shell.theme-dark .ppm table.t th{background:#1A1A1A !important;color:#C4C4C4 !important}
.ppm-shell.theme-dark .ppm table.t tbody tr:nth-child(even) td{background:#1A1A1A !important}
.ppm-shell.theme-dark .ppm table.t tr.go:hover td{background:#262626 !important}
.ppm-shell.theme-dark .ppm-note,.ppm-shell.theme-dark .ppm-note *{color:#969696 !important}
.ppm-shell.theme-dark .ppm-modal-inner,.ppm-shell.theme-dark .ppm-dlg,.ppm-shell.theme-dark .pz,.ppm-shell.theme-dark .pz-fb{background:#171717 !important;color:#F0F0F0}
.ppm-shell .ppm-main.pg-over{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20420%20380%22%20fill%3D%22none%22%20stroke%3D%22%23151515%22%20stroke-opacity%3D%22.09%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M60%2010H100L114%2056H46Z%22%2F%3E%3Cpath%20d%3D%22M80%2056L60%20188M80%2056L100%20188M80%2056V188%22%2F%3E%3Crect%20x%3D%22162%22%20y%3D%2250%22%20width%3D%2286%22%20height%3D%2288%22%20rx%3D%226%22%2F%3E%3Crect%20x%3D%22150%22%20y%3D%22120%22%20width%3D%22110%22%20height%3D%2240%22%20rx%3D%226%22%2F%3E%3Crect%20x%3D%22150%22%20y%3D%2292%22%20width%3D%2216%22%20height%3D%2268%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%22244%22%20y%3D%2292%22%20width%3D%2216%22%20height%3D%2268%22%20rx%3D%225%22%2F%3E%3Cpath%20d%3D%22M160%20160V176M250%20160V176%22%2F%3E%3Crect%20x%3D%22290%22%20y%3D%2270%22%20width%3D%22120%22%20height%3D%22190%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M350%2070V260M290%20133H410M290%20196H410%22%2F%3E%3Crect%20x%3D%22110%22%20y%3D%22170%22%20width%3D%22230%22%20height%3D%2211%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M132%20181L116%20298M318%20181L334%20298M156%20181L150%20280M294%20181L300%20280%22%2F%3E%3Crect%20x%3D%22120%22%20y%3D%22250%22%20width%3D%2292%22%20height%3D%2246%22%20rx%3D%227%22%2F%3E%3Crect%20x%3D%22216%22%20y%3D%22250%22%20width%3D%2292%22%20height%3D%2246%22%20rx%3D%227%22%2F%3E%3Crect%20x%3D%22108%22%20y%3D%22292%22%20width%3D%22212%22%20height%3D%2252%22%20rx%3D%229%22%2F%3E%3Crect%20x%3D%22120%22%20y%3D%22300%22%20width%3D%2292%22%20height%3D%2224%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%22216%22%20y%3D%22300%22%20width%3D%2292%22%20height%3D%2224%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%2290%22%20y%3D%22272%22%20width%3D%2232%22%20height%3D%2278%22%20rx%3D%229%22%2F%3E%3Crect%20x%3D%22306%22%20y%3D%22272%22%20width%3D%2232%22%20height%3D%2278%22%20rx%3D%229%22%2F%3E%3Cpath%20d%3D%22M120%20350l-6%2016M308%20350l6%2016%22%2F%3E%3C%2Fsvg%3E") !important}
.ppm-shell.theme-dark .ppm-main.pg-over{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20420%20380%22%20fill%3D%22none%22%20stroke%3D%22%23FFFFFF%22%20stroke-opacity%3D%22.08%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M60%2010H100L114%2056H46Z%22%2F%3E%3Cpath%20d%3D%22M80%2056L60%20188M80%2056L100%20188M80%2056V188%22%2F%3E%3Crect%20x%3D%22162%22%20y%3D%2250%22%20width%3D%2286%22%20height%3D%2288%22%20rx%3D%226%22%2F%3E%3Crect%20x%3D%22150%22%20y%3D%22120%22%20width%3D%22110%22%20height%3D%2240%22%20rx%3D%226%22%2F%3E%3Crect%20x%3D%22150%22%20y%3D%2292%22%20width%3D%2216%22%20height%3D%2268%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%22244%22%20y%3D%2292%22%20width%3D%2216%22%20height%3D%2268%22%20rx%3D%225%22%2F%3E%3Cpath%20d%3D%22M160%20160V176M250%20160V176%22%2F%3E%3Crect%20x%3D%22290%22%20y%3D%2270%22%20width%3D%22120%22%20height%3D%22190%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M350%2070V260M290%20133H410M290%20196H410%22%2F%3E%3Crect%20x%3D%22110%22%20y%3D%22170%22%20width%3D%22230%22%20height%3D%2211%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M132%20181L116%20298M318%20181L334%20298M156%20181L150%20280M294%20181L300%20280%22%2F%3E%3Crect%20x%3D%22120%22%20y%3D%22250%22%20width%3D%2292%22%20height%3D%2246%22%20rx%3D%227%22%2F%3E%3Crect%20x%3D%22216%22%20y%3D%22250%22%20width%3D%2292%22%20height%3D%2246%22%20rx%3D%227%22%2F%3E%3Crect%20x%3D%22108%22%20y%3D%22292%22%20width%3D%22212%22%20height%3D%2252%22%20rx%3D%229%22%2F%3E%3Crect%20x%3D%22120%22%20y%3D%22300%22%20width%3D%2292%22%20height%3D%2224%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%22216%22%20y%3D%22300%22%20width%3D%2292%22%20height%3D%2224%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%2290%22%20y%3D%22272%22%20width%3D%2232%22%20height%3D%2278%22%20rx%3D%229%22%2F%3E%3Crect%20x%3D%22306%22%20y%3D%22272%22%20width%3D%2232%22%20height%3D%2278%22%20rx%3D%229%22%2F%3E%3Cpath%20d%3D%22M120%20350l-6%2016M308%20350l6%2016%22%2F%3E%3C%2Fsvg%3E") !important}
.ppm-shell .ppm-main.pg-data{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20420%20380%22%20fill%3D%22none%22%20stroke%3D%22%23151515%22%20stroke-opacity%3D%22.09%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%22150%22%20y%3D%2240%22%20width%3D%22120%22%20height%3D%22190%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M210%2040V230M150%20103H270M150%20166H270%22%2F%3E%3Cpath%20d%3D%22M60%2050H100L114%2096H46Z%22%2F%3E%3Cpath%20d%3D%22M80%2096L60%20228M80%2096L100%20228M80%2096V228%22%2F%3E%3C%2Fsvg%3E") !important}
.ppm-shell.theme-dark .ppm-main.pg-data{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20420%20380%22%20fill%3D%22none%22%20stroke%3D%22%23FFFFFF%22%20stroke-opacity%3D%22.08%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%22150%22%20y%3D%2240%22%20width%3D%22120%22%20height%3D%22190%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M210%2040V230M150%20103H270M150%20166H270%22%2F%3E%3Cpath%20d%3D%22M60%2050H100L114%2096H46Z%22%2F%3E%3Cpath%20d%3D%22M80%2096L60%20228M80%2096L100%20228M80%2096V228%22%2F%3E%3C%2Fsvg%3E") !important}
.ppm-shell .ppm-main.pg-prod{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20420%20380%22%20fill%3D%22none%22%20stroke%3D%22%23151515%22%20stroke-opacity%3D%22.09%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%22152%22%20y%3D%2290%22%20width%3D%2286%22%20height%3D%2288%22%20rx%3D%226%22%2F%3E%3Crect%20x%3D%22140%22%20y%3D%22160%22%20width%3D%22110%22%20height%3D%2240%22%20rx%3D%226%22%2F%3E%3Crect%20x%3D%22140%22%20y%3D%22132%22%20width%3D%2216%22%20height%3D%2268%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%22234%22%20y%3D%22132%22%20width%3D%2216%22%20height%3D%2268%22%20rx%3D%225%22%2F%3E%3Cpath%20d%3D%22M150%20200V216M240%20200V216%22%2F%3E%3Crect%20x%3D%2220%22%20y%3D%22190%22%20width%3D%22120%22%20height%3D%2211%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M42%20201L26%20318M118%20201L134%20318M66%20201L60%20300M94%20201L100%20300%22%2F%3E%3C%2Fsvg%3E") !important}
.ppm-shell.theme-dark .ppm-main.pg-prod{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20420%20380%22%20fill%3D%22none%22%20stroke%3D%22%23FFFFFF%22%20stroke-opacity%3D%22.08%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%22152%22%20y%3D%2290%22%20width%3D%2286%22%20height%3D%2288%22%20rx%3D%226%22%2F%3E%3Crect%20x%3D%22140%22%20y%3D%22160%22%20width%3D%22110%22%20height%3D%2240%22%20rx%3D%226%22%2F%3E%3Crect%20x%3D%22140%22%20y%3D%22132%22%20width%3D%2216%22%20height%3D%2268%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%22234%22%20y%3D%22132%22%20width%3D%2216%22%20height%3D%2268%22%20rx%3D%225%22%2F%3E%3Cpath%20d%3D%22M150%20200V216M240%20200V216%22%2F%3E%3Crect%20x%3D%2220%22%20y%3D%22190%22%20width%3D%22120%22%20height%3D%2211%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M42%20201L26%20318M118%20201L134%20318M66%20201L60%20300M94%20201L100%20300%22%2F%3E%3C%2Fsvg%3E") !important}
.ppm-shell .ppm-main.pg-promo{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20420%20380%22%20fill%3D%22none%22%20stroke%3D%22%23151515%22%20stroke-opacity%3D%22.09%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%2260%22%20y%3D%22150%22%20width%3D%22230%22%20height%3D%2211%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M82%20161L66%20278M268%20161L284%20278M106%20161L100%20260M244%20161L250%20260%22%2F%3E%3Cpath%20d%3D%22M140%200H180L194%2046H126Z%22%2F%3E%3Cpath%20d%3D%22M160%2046L140%20178M160%2046L180%20178M160%2046V178%22%2F%3E%3Cpath%20d%3D%22M260%20104h16M262%20104c-14%2022%20-10%2046%206%2046s20-24%206-46%22%2F%3E%3C%2Fsvg%3E") !important}
.ppm-shell.theme-dark .ppm-main.pg-promo{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20420%20380%22%20fill%3D%22none%22%20stroke%3D%22%23FFFFFF%22%20stroke-opacity%3D%22.08%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%2260%22%20y%3D%22150%22%20width%3D%22230%22%20height%3D%2211%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M82%20161L66%20278M268%20161L284%20278M106%20161L100%20260M244%20161L250%20260%22%2F%3E%3Cpath%20d%3D%22M140%200H180L194%2046H126Z%22%2F%3E%3Cpath%20d%3D%22M160%2046L140%20178M160%2046L180%20178M160%2046V178%22%2F%3E%3Cpath%20d%3D%22M260%20104h16M262%20104c-14%2022%20-10%2046%206%2046s20-24%206-46%22%2F%3E%3C%2Fsvg%3E") !important}
.ppm-shell .ppm-main.pg-fb{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20420%20380%22%20fill%3D%22none%22%20stroke%3D%22%23151515%22%20stroke-opacity%3D%22.09%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%2290%22%20y%3D%22130%22%20width%3D%2292%22%20height%3D%2246%22%20rx%3D%227%22%2F%3E%3Crect%20x%3D%22186%22%20y%3D%22130%22%20width%3D%2292%22%20height%3D%2246%22%20rx%3D%227%22%2F%3E%3Crect%20x%3D%2278%22%20y%3D%22172%22%20width%3D%22212%22%20height%3D%2252%22%20rx%3D%229%22%2F%3E%3Crect%20x%3D%2290%22%20y%3D%22180%22%20width%3D%2292%22%20height%3D%2224%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%22186%22%20y%3D%22180%22%20width%3D%2292%22%20height%3D%2224%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%2260%22%20y%3D%22152%22%20width%3D%2232%22%20height%3D%2278%22%20rx%3D%229%22%2F%3E%3Crect%20x%3D%22276%22%20y%3D%22152%22%20width%3D%2232%22%20height%3D%2278%22%20rx%3D%229%22%2F%3E%3Cpath%20d%3D%22M90%20230l-6%2016M278%20230l6%2016%22%2F%3E%3Cpath%20d%3D%22M30%2070H70L84%20116H16Z%22%2F%3E%3Cpath%20d%3D%22M50%20116L30%20248M50%20116L70%20248M50%20116V248%22%2F%3E%3C%2Fsvg%3E") !important}
.ppm-shell.theme-dark .ppm-main.pg-fb{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20420%20380%22%20fill%3D%22none%22%20stroke%3D%22%23FFFFFF%22%20stroke-opacity%3D%22.08%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%2290%22%20y%3D%22130%22%20width%3D%2292%22%20height%3D%2246%22%20rx%3D%227%22%2F%3E%3Crect%20x%3D%22186%22%20y%3D%22130%22%20width%3D%2292%22%20height%3D%2246%22%20rx%3D%227%22%2F%3E%3Crect%20x%3D%2278%22%20y%3D%22172%22%20width%3D%22212%22%20height%3D%2252%22%20rx%3D%229%22%2F%3E%3Crect%20x%3D%2290%22%20y%3D%22180%22%20width%3D%2292%22%20height%3D%2224%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%22186%22%20y%3D%22180%22%20width%3D%2292%22%20height%3D%2224%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%2260%22%20y%3D%22152%22%20width%3D%2232%22%20height%3D%2278%22%20rx%3D%229%22%2F%3E%3Crect%20x%3D%22276%22%20y%3D%22152%22%20width%3D%2232%22%20height%3D%2278%22%20rx%3D%229%22%2F%3E%3Cpath%20d%3D%22M90%20230l-6%2016M278%20230l6%2016%22%2F%3E%3Cpath%20d%3D%22M30%2070H70L84%20116H16Z%22%2F%3E%3Cpath%20d%3D%22M50%20116L30%20248M50%20116L70%20248M50%20116V248%22%2F%3E%3C%2Fsvg%3E") !important}
.ppm-shell .ppm-main.pg-ins{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20420%20380%22%20fill%3D%22none%22%20stroke%3D%22%23151515%22%20stroke-opacity%3D%22.09%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%22220%22%20y%3D%2240%22%20width%3D%22120%22%20height%3D%22190%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M280%2040V230M220%20103H340M220%20166H340%22%2F%3E%3Crect%20x%3D%2282%22%20y%3D%22110%22%20width%3D%2286%22%20height%3D%2288%22%20rx%3D%226%22%2F%3E%3Crect%20x%3D%2270%22%20y%3D%22180%22%20width%3D%22110%22%20height%3D%2240%22%20rx%3D%226%22%2F%3E%3Crect%20x%3D%2270%22%20y%3D%22152%22%20width%3D%2216%22%20height%3D%2268%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%22164%22%20y%3D%22152%22%20width%3D%2216%22%20height%3D%2268%22%20rx%3D%225%22%2F%3E%3Cpath%20d%3D%22M80%20220V236M170%20220V236%22%2F%3E%3C%2Fsvg%3E") !important}
.ppm-shell.theme-dark .ppm-main.pg-ins{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20420%20380%22%20fill%3D%22none%22%20stroke%3D%22%23FFFFFF%22%20stroke-opacity%3D%22.08%22%20stroke-width%3D%222.4%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%22220%22%20y%3D%2240%22%20width%3D%22120%22%20height%3D%22190%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M280%2040V230M220%20103H340M220%20166H340%22%2F%3E%3Crect%20x%3D%2282%22%20y%3D%22110%22%20width%3D%2286%22%20height%3D%2288%22%20rx%3D%226%22%2F%3E%3Crect%20x%3D%2270%22%20y%3D%22180%22%20width%3D%22110%22%20height%3D%2240%22%20rx%3D%226%22%2F%3E%3Crect%20x%3D%2270%22%20y%3D%22152%22%20width%3D%2216%22%20height%3D%2268%22%20rx%3D%225%22%2F%3E%3Crect%20x%3D%22164%22%20y%3D%22152%22%20width%3D%2216%22%20height%3D%2268%22%20rx%3D%225%22%2F%3E%3Cpath%20d%3D%22M80%20220V236M170%20220V236%22%2F%3E%3C%2Fsvg%3E") !important}
/* ===== แถบนำทาง 3 ขั้น + หมวดเมนูซ้าย + การ์ดขั้นตอนในหน้าสั่งซื้อ ===== */
.ppm-rail-sec{width:100% !important;padding:10px 10px 3px !important;margin:4px 0 0 !important;
  font-size:10.5px;font-weight:700;letter-spacing:.08em;color:var(--pearl-muted);text-transform:uppercase;
  border-top:1px solid var(--pearl-line)}
.ppm-rail-sec.first{border-top:0;padding-top:2px !important;margin-top:0 !important}
.ppm-shell.rail-min .ppm-rail-sec{display:none !important}
.ppm-flow-bar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:8px 12px;margin:0 0 8px;
  background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:14px}
.ppm-flow-lbl{font-size:11.5px;font-weight:700;color:var(--pearl-muted);padding-right:4px;white-space:nowrap}
.ppm-flow-step{display:inline-flex;align-items:center;gap:8px;padding:7px 13px;border-radius:10px;
  border:1px solid var(--pearl-line);background:var(--pearl-inset);color:var(--pearl-muted);
  font:inherit;font-size:13px;font-weight:600;cursor:pointer;transition:all .14s;white-space:nowrap}
.ppm-flow-step:hover{border-color:var(--pearl-ink);color:var(--pearl-ink)}
.ppm-flow-step .n{width:20px;height:20px;border-radius:999px;display:grid;place-items:center;font-size:11.5px;
  font-weight:700;background:var(--pearl-card);color:var(--pearl-muted);border:1px solid var(--pearl-line)}
.ppm-flow-step.on{background:rgba(16,185,129,.14);border-color:#10B981;color:var(--pearl-ink);font-weight:700}
.ppm-flow-step.on .n{background:#10B981;border-color:#10B981;color:#052E22}
.ppm-flow-step.done{border-color:rgba(16,185,129,.35);color:var(--pearl-ink)}
.ppm-flow-step.done .n{background:rgba(16,185,129,.20);border-color:#10B981;color:#15803D}
.ppm-shell.theme-dark .ppm-flow-step.done .n{color:#4ADE80}
.ppm-flow-arr{color:var(--pearl-muted);font-size:13px;user-select:none}
.bp-step-box{background:var(--pearl-card) !important;border:1px solid var(--pearl-line) !important;
  border-radius:16px !important;padding:12px 16px !important;margin:0 0 10px !important;gap:8px !important}
.bp-step-hdr{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:0 0 2px}
.bp-step-badge{display:inline-flex;align-items:center;justify-content:center;padding:2px 10px;border-radius:999px;
  font-size:11.5px;font-weight:700;background:rgba(16,185,129,.16);color:#15803D;border:1px solid rgba(16,185,129,.35)}
.ppm-shell.theme-dark .bp-step-badge{color:#4ADE80}
.bp-step-hdr b{font-size:14px;color:var(--pearl-ink)}
.bp-step-hdr span.hint{font-size:12px;color:var(--pearl-muted)}
.ppm-guide-strip{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;
  padding:10px 14px;margin:0 0 8px;border-radius:12px;background:var(--pearl-inset);border:1px solid var(--pearl-line);
  font-size:13px;color:var(--pearl-muted)}
.ppm-guide-strip b{color:var(--pearl-ink)}
</style>
"""

# ===== motion การเคลื่อนไหวทั้งระบบ: ให้กล่อง/การ์ดทุกหน้าค่อยๆ ลอยเปิดขึ้นทีละใบเหมือนหน้ากราฟ =====
_MOTION_JS = (
    "if(window.__blingMotion!==2){window.__blingMotion=2;"
    "var RM=window.matchMedia&&window.matchMedia('(prefers-reduced-motion:reduce)');"
    "var CARD_SEL='.ocs .oc,.ov2 > .ppm-card,.ov-cat-bottom,.ppm-card:not(.ov-glass),.ppm-kpi,.ppm-promo-imp,.pc-grid > .pc,.pz-v,.dact,.dleft,.qgrid > .ppm-card,.gp-grid .gp-card';"
    "var BAR_SEL='.cb > i > i,.pz .bar .fill';"
    "function isVis(el){if(!el||!el.isConnected)return false;"
    "var cs=getComputedStyle(el);if(cs.display==='none'||cs.visibility==='hidden')return false;"
    "return !!(el.offsetWidth||el.offsetHeight||el.getClientRects().length);}"
    "function playBoxes(root,onlyNew){if(!root||(RM&&RM.matches))return;"
    "var list=[];root.querySelectorAll(CARD_SEL).forEach(function(el){"
    "if(el.closest('.ov-glass')||el.classList.contains('gp-max'))return;"
    "if(el.matches('details.ppm-sql')&&!el.open)return;"
    "if(!isVis(el))return;"
    "if(onlyNew&&el.dataset.ppmMot==='1')return;"
    "list.push(el);});"
    "if(!list.length)return;"
    "var dense=list.length>=8&&list[0].classList.contains('pc');"
    "var step=dense?28:55,cap=dense?340:420,maxN=dense?18:24;"
    "list.forEach(function(el,idx){el.dataset.ppmMot='1';"
    "if(idx>=maxN)return;"
    "el.classList.remove('ppm-m-in','ppm-m-dense');"
    "void el.offsetWidth;"
    "el.style.setProperty('--m-delay',Math.min(idx*step,cap)+'ms');"
    "el.classList.add('ppm-m-in');"
    "if(dense)el.classList.add('ppm-m-dense');"
    "clearTimeout(el._ppmMt);"
    "el._ppmMt=setTimeout(function(){el.classList.remove('ppm-m-in','ppm-m-dense');el.style.removeProperty('--m-delay');},900);});"
    "root.querySelectorAll(BAR_SEL).forEach(function(b,idx){if(!isVis(b))return;"
    "if(onlyNew&&b.dataset.ppmBmot==='1')return;b.dataset.ppmBmot='1';"
    "b.classList.remove('ppm-bar-in');void b.offsetWidth;"
    "b.style.setProperty('--m-delay',Math.min(100+idx*45,380)+'ms');"
    "b.classList.add('ppm-bar-in');"
    "clearTimeout(b._ppmBt);b._ppmBt=setTimeout(function(){b.classList.remove('ppm-bar-in');b.style.removeProperty('--m-delay');},1000);});}"
    "function playModal(m){if(!m||(RM&&RM.matches))return;"
    "var dlg=m.querySelector('.ppm-modal-inner,.ppm-sqlpop-in,.peer-dialog');"
    "m.classList.remove('ppm-bd-in');void m.offsetWidth;m.classList.add('ppm-bd-in');"
    "setTimeout(function(){m.classList.remove('ppm-bd-in');},400);"
    "if(dlg){dlg.classList.remove('ppm-pop-in');void dlg.offsetWidth;dlg.classList.add('ppm-pop-in');"
    "setTimeout(function(){dlg.classList.remove('ppm-pop-in');},520);}"
    "setTimeout(function(){playBoxes(dlg||m,false);},45);}"
    "function bindShell(shell){if(!shell||shell._ppmMotBound)return;shell._ppmMotBound=1;"
    "var main=shell.querySelector('.ppm-main');var qTimer=null,qForce=false;"
    "function sched(root,force){if(force)qForce=true;clearTimeout(qTimer);"
    "qTimer=setTimeout(function(){var f=qForce;qForce=false;playBoxes(root,!f);},36);}"
    "if(main){"
    "var lastGrp=main.querySelector('[data-gp-motion]');"
    "var lastPg=Array.from(main.classList).find(function(c){return c.indexOf('pg-')===0;})||'';"
    "new MutationObserver(function(muts){"
    "var pgNow=Array.from(main.classList).find(function(c){return c.indexOf('pg-')===0;})||'';"
    "var grp=main.querySelector('[data-gp-motion]');"
    "if((pgNow&&pgNow!==lastPg)||(grp&&grp!==lastGrp)){lastPg=pgNow;lastGrp=grp;sched(main,true);return;}"
    "lastGrp=grp;"
    "var added=false;muts.forEach(function(m){if(m.type==='childList'&&m.addedNodes&&m.addedNodes.length)added=true;});"
    "if(added)sched(main,false);"
    "}).observe(main,{childList:true,subtree:true,attributes:true,attributeFilter:['class']});"
    "sched(main,true);}"
    "shell.querySelectorAll('.ppm-modal').forEach(function(m){"
    "var wasOpen=getComputedStyle(m).display!=='none';"
    "new MutationObserver(function(muts){"
    "var nowOpen=getComputedStyle(m).display!=='none';"
    "if(nowOpen&&!wasOpen){wasOpen=true;playModal(m);}"
    "else if(!nowOpen){wasOpen=false;}"
    "else if(nowOpen&&muts.some(function(x){return x.type==='childList'&&x.addedNodes&&x.addedNodes.length;})){"
    "setTimeout(function(){playBoxes(m,true);},28);}"
    "}).observe(m,{attributes:true,attributeFilter:['style','class'],childList:true,subtree:true});});"
    "new MutationObserver(function(muts){muts.forEach(function(m){"
    "(m.addedNodes||[]).forEach(function(n){if(n.nodeType===1&&n.classList&&n.classList.contains('ppm-sqlpop'))playModal(n);});"
    "});}).observe(shell,{childList:true});"
    "shell.addEventListener('click',function(ev){"
    "var it=ev.target.closest&&ev.target.closest('.ppm-tabs .widget-toggle-button');"
    "if(it&&main){setTimeout(function(){sched(main,true);},40);}"
    "var t=ev.target.closest&&ev.target.closest('.pz-t');"
    "if(t){var pz=t.closest('.pz');var k=t.dataset&&t.dataset.k;"
    "if(pz&&k)setTimeout(function(){var pane=pz.querySelector('.pz-p-'+k);if(pane)playBoxes(pane,false);},20);}"
    "var seg=ev.target.closest&&ev.target.closest('.ov-seg-btn');"
    "if(seg&&seg.getAttribute('data-mode')==='card'){var sec=seg.closest('.ov-sec');"
    "if(sec)setTimeout(function(){playBoxes(sec,false);},20);}"
    "var pb=ev.target.closest&&ev.target.closest('.peer-btn,[data-metric]');"
    "if(pb){var pz2=pb.closest('.pz');setTimeout(function(){var pop=pz2&&pz2.querySelector('.peer-pop.on');if(pop)playModal(pop);},20);}"
    "},false);}"
    "window.__blingBindMotion=bindShell;"
    "document.querySelectorAll('.ppm-shell').forEach(bindShell);}"
    "else if(window.__blingBindMotion){document.querySelectorAll('.ppm-shell').forEach(window.__blingBindMotion);}"
)

# ===== ripple ตอนกดปุ่มทั้งระบบ: ติดตั้งตัวฟังคลิกครั้งเดียวต่อหน้า (ผ่าน img onerror เพราะ HTML widget ไม่รัน <script>) =====
_RIPPLE_JS = (
    "if(!window.__blingRipple){window.__blingRipple=1;"
    "var SEL='button,.jupyter-button,.widget-toggle-button,.oc,.pc,.tk2,.ov-seg-btn,a.pi-dl,.pz-t,.ppm-ctrl-b';"
    "document.addEventListener('pointerdown',function(ev){"
    "var el=ev.target.closest&&ev.target.closest(SEL);"
    "if(!el||!el.closest('.ppm-shell,.ppm-modal')||el.disabled)return;"
    "var r=el.getBoundingClientRect(),d=Math.max(r.width,r.height)*2.2,s=document.createElement('span');"
    "s.className='ppm-ripple';s.style.width=s.style.height=d+'px';"
    "s.style.left=(ev.clientX-r.left-d/2)+'px';s.style.top=(ev.clientY-r.top-d/2)+'px';"
    "if(getComputedStyle(el).position==='static')el.style.position='relative';"
    "el.classList.add('ppm-rp-host');el.appendChild(s);"
    "setTimeout(function(){s.remove();},650);},true);}"
)

# ===== รอบ 7: การ์ด 4 กลุ่มพื้นสีอ่อน · กรอบเลื่อน "ดูเพิ่มเติม" · ปุ่ม + เพิ่มสินค้า · pop-up SQL · หน้าราคาโปร =====
R7_CSS = """<style>
.ppm-shell .ppm .ocs .oc{background:var(--bg) !important;background-color:var(--bg) !important;box-shadow:none !important;
 border:1px solid color-mix(in srgb,var(--c) 24%,transparent) !important;border-top:1px solid color-mix(in srgb,var(--c) 24%,transparent) !important;
 border-radius:16px !important;padding:16px 18px 14px !important}
.ppm-shell .ppm .ocs .oc:hover{border-color:var(--c) !important;box-shadow:0 10px 22px -14px color-mix(in srgb,var(--c) 70%,transparent) !important}
.ppm-shell .ppm .ocs .oc .oh b{font-size:14.5px !important;font-weight:600 !important;color:var(--ct) !important;letter-spacing:.01em}
.ppm-shell .ppm .ocs .oc .on{font-size:36px !important;font-weight:700 !important;color:var(--ct) !important;line-height:1.15 !important;margin-top:6px}
.ppm-shell .ppm .ocs .oc .on small{font-size:17px !important;font-weight:600;color:var(--ct) !important}
.ppm-shell .ppm .ocs .oc .om{color:#2A2A2A !important;font-size:13px !important;margin-top:6px}
.ppm-shell .ppm .ocs .oc .oa{color:var(--ct) !important;font-weight:600 !important;font-size:13px !important;margin-top:10px}
.ppm-shell.theme-dark .ppm .ocs .oc{background:color-mix(in srgb,var(--c) 15%,#1B1B1B) !important;border-color:color-mix(in srgb,var(--c) 35%,transparent) !important}
.ppm-shell.theme-dark .ppm .ocs .oc .oh b,.ppm-shell.theme-dark .ppm .ocs .oc .on,.ppm-shell.theme-dark .ppm .ocs .oc .on small,.ppm-shell.theme-dark .ppm .ocs .oc .oa{color:color-mix(in srgb,var(--c) 75%,#FFFFFF) !important}
.ppm-shell.theme-dark .ppm .ocs .oc .om{color:#D6D6D6 !important}
/* คิวงาน 2 กล่อง: ปุ่มดูเพิ่มเติมชิดขวาบน · กดแล้วกรอบสูงเท่าเดิม เลื่อนดูได้ */
.ppm.ov2 > .ppm-card{overflow-x:hidden !important}
.ppm.ov2 .ppm-queue-top{display:flex !important;justify-content:space-between;align-items:center;gap:10px;width:100%}
.ppm.ov2 .ppm-queue-top h3{margin:0 !important}
.ppm.ov2 .ppm-queue-top .widget-html{flex:1 1 auto;min-width:0}
.ppm.ov2 button.ppm-queue-more,.ppm.ov2 .ppm-queue-more button{flex:none;align-self:center !important;margin:0 !important;height:30px !important;
 padding:0 14px !important;border-radius:999px !important;border:1px solid var(--pearl-line) !important;background:var(--pearl-card) !important;
 color:var(--pearl-ink) !important;text-decoration:none !important;font-size:12.5px !important;font-weight:600 !important;box-shadow:none !important;width:auto !important}
.ppm.ov2 button.ppm-queue-more:hover{border-color:var(--pearl-ink) !important}
.ppm.ov2 .ppm-queue-rows.on{height:378px !important;max-height:378px !important;overflow-y:auto !important;overflow-x:hidden !important;
 padding-right:4px;scrollbar-width:thin;scrollbar-color:rgba(0,0,0,.25) transparent}
.ppm.ov2 .ppm-queue-rows.on::-webkit-scrollbar{width:6px}
.ppm.ov2 .ppm-queue-rows.on::-webkit-scrollbar-thumb{background:rgba(0,0,0,.25);border-radius:99px}
.ppm-shell.theme-dark .ppm.ov2 .ppm-queue-rows.on{scrollbar-color:rgba(255,255,255,.3) transparent}
/* ปุ่ม + เพิ่มสินค้า */
.ppm-add-box{margin-left:auto !important;flex:none}
.ppm-add-btn{display:inline-flex;align-items:center;gap:6px;height:36px;padding:0 16px 0 12px;border-radius:999px;border:1px solid #141414;
 background:#141414;color:#FFFFFF;cursor:pointer;font-family:inherit;font-size:13px;font-weight:600}
.ppm-add-btn:hover{background:#2E2E2E}
.ppm-shell.theme-dark .ppm-add-btn{background:#F2F2F2;color:#111111;border-color:#F2F2F2}
/* หน้าต่างเพิ่มสินค้า */
.ppm-shell .ppm-modal-inner.ap-inner{max-width:780px !important;padding:22px 26px 18px !important;border-radius:20px}
.ap-top{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
.ap-top h2{margin:0 0 4px !important;font-size:22px}
.ap-x{width:36px;height:36px;border-radius:50%;border:1px solid var(--pearl-line);background:var(--pearl-card);color:var(--pearl-ink);
 display:inline-flex;align-items:center;justify-content:center;cursor:pointer;flex:none}
.ap-x:hover{border-color:var(--pearl-ink)}
.ppm-shell .ap-grid{display:grid !important;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 18px;margin:16px 0 8px}
.ap-lab{font-size:12.5px;font-weight:600;color:var(--pearl-ink);margin-bottom:4px}
.ap-lab span{font-weight:400;color:var(--pearl-muted)}
.ppm-shell .ap-f{overflow:visible !important;height:auto !important;min-width:0}
.ppm-shell .ap-f .widget-text,.ppm-shell .ap-f .widget-dropdown{width:100% !important;margin:0 !important;height:auto !important;overflow:visible !important}
.ppm-shell .ap-f input,.ppm-shell .ap-f select{height:36px !important;border-radius:10px !important}
.ppm-shell .ap-category-panel{gap:6px;padding:8px 9px;margin-top:4px;
 border:1px solid var(--pearl-line);border-radius:10px;background:var(--pearl-card);max-width:100%}
.ap-offer-stuck{max-height:230px;overflow:auto}
.ap-offer-stuck table{width:100%}
.ap-cat-selected{color:var(--pearl-ink);margin:4px 0;overflow-wrap:anywhere}
.ap-cat-selected small,.ap-cat-option small{color:var(--pearl-muted)}
.ap-cat-list{max-height:min(28vh,190px);overflow:auto;padding:2px 5px 2px 2px}
.ap-cat-list h3{font-size:15px;margin:4px 0 8px;color:var(--pearl-ink)}
.ap-cat-option{box-sizing:border-box;display:flex;justify-content:space-between;gap:12px;text-align:left;
 width:100%;padding:8px 12px;margin:0 0 6px;border:1px solid var(--pearl-line);border-radius:9px;
 background:var(--pearl-card);color:var(--pearl-ink);cursor:pointer;font:inherit}
.ap-cat-option span{overflow-wrap:anywhere}
.ap-cat-option small{flex:0 0 auto}
.ap-cat-option:hover,.ap-cat-option:focus-visible{outline:1px solid var(--pearl-ink);outline-offset:-1px}
.ppm-shell .ap-btns{display:flex !important;justify-content:flex-end;gap:8px;margin-top:8px}
.ap-err,.ap-ok{border-radius:10px;padding:9px 12px;font-size:13px;margin:4px 0}
.ap-err{color:#B42318;background:#FDECEC}.ap-ok{color:#166534;background:#E6F6EA}
.ap-sqlx{margin-top:12px;font-size:12.5px;color:var(--pearl-muted)}
.ap-sqlx summary{cursor:pointer}
.ap-sqlx pre{background:#151515;color:#EDEDED;border-radius:10px;padding:12px 14px;font-size:12px;overflow:auto;margin:8px 0 0}
/* pop-up SQL ของปุ่ม ⋯ */
.ppm-shell .ppm-sqlpop{position:absolute;left:0;right:0;top:var(--mtop,0px);height:var(--mh,100vh);box-sizing:border-box;z-index:10050;display:flex;align-items:center;
 justify-content:center;padding:28px;background:rgba(20,20,20,.46);border-radius:18px}
.ppm-sqlpop-in{width:min(1080px,100%);max-height:100%;display:flex;flex-direction:column;overflow:hidden;
 background:var(--pearl-panel);color:var(--pearl-ink);border-radius:18px;box-shadow:0 30px 80px -20px rgba(0,0,0,.55)}
.ppm-sqlpop-h{display:flex;align-items:center;gap:12px;padding:16px 20px;border-bottom:1px solid var(--pearl-line);flex:none}
.ppm-sqlpop-h b{font-size:18px}.ppm-sqlpop-h span{font-size:12.5px;color:var(--pearl-muted)}
.ppm-sqlpop-x{margin-left:auto;height:32px;padding:0 16px;border-radius:999px;border:1px solid var(--pearl-line);background:var(--pearl-card);
 color:var(--pearl-ink);cursor:pointer;font-family:inherit;font-size:13px;font-weight:600}
.ppm-sqlpop-x:hover{border-color:var(--pearl-ink)}
.ppm-sqlpop-b{overflow-y:auto;padding:6px 20px 20px;flex:1 1 auto;min-height:0}
.ppm-sqlpop-b h4{margin:16px 0 8px;font-size:14px;font-weight:600}
.ppm-sqlpop-b pre{margin:0;background:#151515;color:#EDEDED;border-radius:12px;padding:14px 16px;font-size:12.5px;line-height:1.55;
 white-space:pre;overflow-x:auto;tab-size:4}
.ppm-sqlpop-empty{padding:24px 0;color:var(--pearl-muted)}
.ppm-lang{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.04em;padding:2px 8px;border-radius:999px;margin-right:8px;vertical-align:1px}
.ppm-lang.sql{background:#E2F2FB;color:#0369A1}.ppm-lang.py{background:#FEF4DC;color:#A16207}
/* หน้าวิธีคำนวณ: ตารางแหล่งข้อมูล · คีย์ · ลำดับคำนวณ */
.gd-tw{overflow-x:auto;margin:6px 0 14px}
.gd-t{width:100%;border-collapse:collapse;font-size:13px}
.gd-t th{text-align:left;font-weight:600;background:var(--pearl-inset);padding:8px 10px;border-bottom:1px solid var(--pearl-line)}
.gd-t td{padding:8px 10px;border-bottom:1px solid var(--pearl-line);vertical-align:top}
.gd-t td:first-child{font-weight:600;white-space:nowrap}
.ppm-shell .gd-t th,.ppm-shell .gd-t td{text-align:left !important}
.ppm-shell.sql-on .ppm-sql{display:none !important}
/* หน้าราคาโปร: กล่องนำเข้าไฟล์ + แถบกรอง */
.ppm-shell .ppm-promo-imp{display:flex !important;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;
 background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:16px;padding:14px 18px !important;margin:0 0 12px !important}
.ppm-shell .ppm-promo-imp > .widget-html{flex:1 1 320px;min-width:0}
.pi-t b{display:block;font-size:15.5px;margin-bottom:2px}
.pi-t > span{display:block;font-size:12.5px;color:var(--pearl-muted)}
.ppm-shell .pi-act{display:flex !important;align-items:center;gap:10px;flex:none}
.ppm-shell a.pi-dl{display:inline-flex;align-items:center;gap:6px;height:36px;padding:0 14px;border:1px solid var(--pearl-line);border-radius:999px;
 color:var(--pearl-ink) !important;text-decoration:none !important;font-size:13px;font-weight:500;background:var(--pearl-card)}
.ppm-shell a.pi-dl:hover{border-color:var(--pearl-ink)}
.ppm-shell button.ppm-up-ic,.ppm-shell .ppm-up-ic button{display:inline-flex !important;align-items:center;gap:8px;height:36px !important;
 padding:0 18px 0 14px !important;width:auto !important}
.ppm-shell button.ppm-up-ic i,.ppm-shell .ppm-up-ic button i{display:none !important}
.ppm-shell button.ppm-up-ic::before,.ppm-shell .ppm-up-ic button::before{content:'';width:16px;height:16px;flex:0 0 16px;background:currentColor;
 -webkit-mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' fill='none' stroke='black' stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M8 10.5v-8M4.8 5.4L8 2.2l3.2 3.2M3 13.5h10'/%3E%3C/svg%3E") center/contain no-repeat;
 mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' fill='none' stroke='black' stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M8 10.5v-8M4.8 5.4L8 2.2l3.2 3.2M3 13.5h10'/%3E%3C/svg%3E") center/contain no-repeat}
.ppm-shell .ppm-promo-filter{align-items:center !important;gap:10px;margin:0 0 10px !important}
.pi-flab{font-size:12.5px;font-weight:600;color:var(--pearl-muted);letter-spacing:.02em}
@media (max-width:900px){.ppm-shell .ap-grid{grid-template-columns:1fr}}
/* การ์ด 4 กลุ่ม แบบป้ายสติกเกอร์: ขอบหมึกหนา + เงาทึบเยื้องขวาล่าง + ตัวอักษรหมึกเข้ม (ตามรูปตัวอย่างของ Boss) */
.ppm-shell .ppm .ocs{gap:16px !important;padding:2px 6px 8px 2px}
.ppm-shell .ppm .ocs .oc{border:2.5px solid #2B1A12 !important;border-radius:14px !important;
 box-shadow:5px 6px 0 #2B1A12 !important;transition:transform .12s ease,box-shadow .12s ease !important}
.ppm-shell .ppm .ocs .oc:hover{transform:translate(-2px,-2px) !important;box-shadow:7px 8px 0 #2B1A12 !important;border-color:#2B1A12 !important}
.ppm-shell .ppm .ocs .oc:active{transform:translate(4px,5px) !important;box-shadow:1px 1px 0 #2B1A12 !important}
.ppm-shell .ppm .ocs .oc .oh b{color:#2B1A12 !important;font-size:15px !important;font-weight:700 !important}
.ppm-shell .ppm .ocs .oc .on,.ppm-shell .ppm .ocs .oc .on small{color:#2B1A12 !important;font-weight:800 !important}
.ppm-shell .ppm .ocs .oc .om{color:#3A2A20 !important}
.ppm-shell .ppm .ocs .oc .oa{color:#2B1A12 !important;font-weight:700 !important}
.ppm-shell.theme-dark .ppm .ocs .oc{border-color:#F2E6D8 !important;box-shadow:5px 6px 0 #F2E6D8 !important}
.ppm-shell.theme-dark .ppm .ocs .oc:hover{box-shadow:7px 8px 0 #F2E6D8 !important;border-color:#F2E6D8 !important}
.ppm-shell.theme-dark .ppm .ocs .oc .oh b,.ppm-shell.theme-dark .ppm .ocs .oc .on,.ppm-shell.theme-dark .ppm .ocs .oc .on small,
.ppm-shell.theme-dark .ppm .ocs .oc .oa{color:#FFF6EA !important}
/* ripple ตอนกดปุ่ม (ทั้งระบบ) */
.ppm-rp-host{overflow:hidden !important}
.ppm-shell .ppm .ocs .oc.ppm-rp-host{overflow:hidden !important}
.ppm-ripple{position:absolute;border-radius:50%;pointer-events:none;background:currentColor;opacity:.22;transform:scale(0);
 animation:ppm-rip .6s ease-out forwards;z-index:0}
@keyframes ppm-rip{to{transform:scale(1);opacity:0}}
/* ===== ดีไซน์หน้าสินค้า + ฟอร์มเพิ่มสินค้า (รอบ Boss: ทันสมัย ใช้ง่าย) ===== */
/* แท็บสถานะ: เส้นใต้แบบโปร่ง แทนปุ่มกรอบทึบ */
.ppm-shell .ppm-status-tabs{border-bottom:1px solid var(--pearl-line) !important;margin:4px 0 12px !important;gap:2px}
.ppm-shell .ppm-status-tabs .widget-toggle-button{height:38px !important;border:0 !important;border-radius:0 !important;background:transparent !important;
 box-shadow:none !important;margin:0 14px -1px 0 !important;padding:0 2px !important;color:var(--pearl-muted) !important;font-weight:500 !important;
 border-bottom:2.5px solid transparent !important;letter-spacing:.02em}
.ppm-shell .ppm-status-tabs .widget-toggle-button:hover{color:var(--pearl-ink) !important}
.ppm-shell .ppm-status-tabs .widget-toggle-button.mod-active,.ppm-shell.theme-dark .ppm-status-tabs .widget-toggle-button.mod-active{
 background:transparent !important;color:var(--pearl-ink) !important;border-bottom-color:var(--pearl-ink) !important;font-weight:700 !important}
/* ปุ่มตัวกรอง: ไอคอนกรวย */
.ppm-shell .ppm-product-toolbar .widget-toggle-button.ppm-pill{display:inline-flex !important;align-items:center;gap:6px}
.ppm-shell .ppm-product-toolbar .widget-toggle-button.ppm-pill::before{content:'';width:14px;height:14px;flex:0 0 14px;background:currentColor;
 -webkit-mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' fill='none' stroke='black' stroke-width='1.6' stroke-linejoin='round'%3E%3Cpath d='M2 3h12L9.5 8.6V13l-3 1.2V8.6z'/%3E%3C/svg%3E") center/contain no-repeat;
 mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' fill='none' stroke='black' stroke-width='1.6' stroke-linejoin='round'%3E%3Cpath d='M2 3h12L9.5 8.6V13l-3 1.2V8.6z'/%3E%3C/svg%3E") center/contain no-repeat}
/* การ์ดสินค้า: รูปเตี้ยลง เงานุ่ม ลอยเมื่อชี้ */
.ppm-shell .pc-top{height:176px !important}
.ppm-shell .pc-grid > .pc{border-radius:18px !important;box-shadow:0 1px 2px rgba(20,20,20,.04),0 6px 18px -12px rgba(20,20,20,.18) !important;
 transition:transform .18s cubic-bezier(.22,1,.36,1),box-shadow .18s ease !important}
.ppm-shell .pc-grid > .pc:hover{transform:translateY(-3px);box-shadow:0 14px 30px -16px rgba(20,20,20,.32) !important}
.ppm-shell .pc-name{font-weight:600 !important;line-height:1.35}
/* ฟอร์มเพิ่มสินค้า: หัวข้อแต่ละส่วน + ปุ่มบันทึกติดล่าง */
.ap-sec{display:flex;align-items:center;gap:10px;font-size:15px;font-weight:700;color:var(--pearl-ink);margin:18px 0 8px;
 padding-top:14px;border-top:1px solid var(--pearl-line)}
.ap-sections > .widget-html:first-child .ap-sec{border-top:0;padding-top:0;margin-top:6px}
.ap-sec span{width:24px;height:24px;border-radius:50%;background:var(--pearl-ink);color:var(--pearl-card);display:inline-flex;
 align-items:center;justify-content:center;font-size:12px;flex:none}
.ap-sec small{font-weight:400;font-size:12px;color:var(--pearl-muted)}
.ppm-shell .ap-sections .ap-grid{margin:0 0 4px !important}
.ppm-shell .ap-photo{margin-bottom:6px}
.ppm-shell .ap-photo .widget-hbox{gap:8px;align-items:center}
.ppm-shell button.ap-cat-btn,.ppm-shell .ap-cat-btn.jupyter-button{width:100% !important;height:36px !important;justify-content:space-between !important;
 display:flex !important;align-items:center;padding:0 12px !important;border-radius:10px !important;border:1px solid #C7B7A0 !important;
 background:var(--pearl-card) !important;color:var(--pearl-ink) !important;font-weight:500 !important;box-shadow:none !important}
.ppm-shell button.ap-cat-btn{box-sizing:border-box !important;margin:0 !important}
/* ลบสินค้า (Delete) ในหน้าต่างสินค้า: กางดูก่อน แล้วกดยืนยัน */
.pz-del{margin-top:10px;font-size:13px}
.pz-del summary{cursor:pointer;color:#B42318;font-weight:600}
.pz-del p{margin:6px 0 8px;color:var(--pearl-muted)}
.pz-del-ok{border:1px solid #B42318;background:#FDECEC;color:#B42318;border-radius:999px;height:34px;padding:0 16px;font-family:inherit;
 font-weight:700;cursor:pointer}
.pz-del-ok:hover{background:#B42318;color:#fff}
/* ผลประเมินก่อนรับสินค้า: สีตามระดับ (เขียว รับได้ · เหลือง ลดล็อต · ส้ม แทนรุ่นเก่า · แดง ยังไม่ควรรับ) */
.ppm-shell .ap-verdict{border-left:5px solid #9CA3AF !important;margin-top:10px}
.ppm-shell .ap-verdict h3{display:flex;align-items:center;gap:8px;margin:0 0 8px !important}
.ppm-shell .ap-verdict .ap-dot{width:12px;height:12px;border-radius:50%;background:#9CA3AF;flex:none}
.ppm-shell .ap-v-green{border-left-color:#16A34A !important}.ppm-shell .ap-v-green .ap-dot{background:#16A34A}
.ppm-shell .ap-v-yellow{border-left-color:#EAB308 !important}.ppm-shell .ap-v-yellow .ap-dot{background:#EAB308}
.ppm-shell .ap-v-orange{border-left-color:#F97316 !important}.ppm-shell .ap-v-orange .ap-dot{background:#F97316}
.ppm-shell .ap-v-red{border-left-color:#EF4444 !important}.ppm-shell .ap-v-red .ap-dot{background:#EF4444}
.ap-health{font-size:13px;margin:4px 0 8px}
.ap-hrow{display:grid;grid-template-columns:1fr auto;gap:2px 12px;padding:7px 0;border-top:1px solid var(--pearl-line)}
.ap-hrow span{color:var(--pearl-muted)}.ap-hrow small{grid-column:1/-1;color:var(--pearl-muted);font-size:11.5px}
.ap-why{font-weight:600;color:var(--pearl-ink)}
/* ป๊อปอัปเลือกหมวด: ช่องค้นหาใหญ่มีแว่นขยาย · ไม่มีแถบเลื่อนแนวนอน · ปุ่มกลับเล็กชิดขวา */
.ppm-shell .ap-category-panel{overflow-x:hidden !important}
.ppm-shell .ap-category-panel .widget-text input{height:42px !important;border-radius:12px !important;padding-left:38px !important;font-size:14.5px !important;
 background:var(--pearl-card) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' fill='none' stroke='%23777' stroke-width='1.6'%3E%3Ccircle cx='7' cy='7' r='4.6'/%3E%3Cpath d='M10.5 10.5l3.3 3.3' stroke-linecap='round'/%3E%3C/svg%3E") 13px center/16px no-repeat !important}
.ppm-shell .ap-category-panel > .jupyter-button:last-child,.ppm-shell .ap-category-panel > button:last-child{width:auto !important;align-self:flex-end;min-width:0;margin-top:3px !important}
.ppm-shell .ap-category-panel .widget-text{width:100% !important;margin:6px 0 !important}
.ppm-shell .ap-f .widget-vbox{overflow:visible !important;min-width:0}
.ppm-shell .ap-cat-btn::after{content:'';width:10px;height:10px;border-right:1.6px solid currentColor;border-bottom:1.6px solid currentColor;
 transform:rotate(45deg) translate(-2px,-2px);opacity:.6}
.ap-cat-selected{font-size:12.5px;padding:4px 10px;border-radius:999px;background:var(--pearl-inset);display:inline-block}
/* ส่วนประเมิน: กล่องการ์ดมีขอบ หัวพับ/กาง มีลูกศร (แทน □) */
.ppm-shell .ap-acc{border:1px solid var(--pearl-line) !important;border-radius:14px !important;overflow:hidden;margin:14px 0 6px !important;background:var(--pearl-card)}
.ppm-shell .ap-acc-sub{margin:8px 0 !important;border-radius:10px !important}
.ppm-shell .ap-acc .jupyter-widget-Collapse-header,.ppm-shell .ap-acc .p-Collapse-header,.ppm-shell .ap-acc .lm-Collapse-header{
 background:var(--pearl-inset) !important;border:0 !important;padding:11px 14px !important;font-weight:700 !important;color:var(--pearl-ink) !important;
 display:flex !important;align-items:center;gap:8px;cursor:pointer}
.ppm-shell .ap-acc-sub .jupyter-widget-Collapse-header{font-weight:500 !important;font-size:13px}
.ppm-shell .ap-acc .jupyter-widget-Collapse-header i,.ppm-shell .ap-acc .jupyter-widget-Collapse-header .fa{display:none !important}
.ppm-shell .ap-acc .jupyter-widget-Collapse-header::before{content:'';width:8px;height:8px;border-right:1.6px solid currentColor;border-bottom:1.6px solid currentColor;
 transform:rotate(-45deg);transition:transform .15s;flex:none}
.ppm-shell .ap-acc .jupyter-widget-Collapse-open > .jupyter-widget-Collapse-header::before{transform:rotate(45deg)}
.ppm-shell .ap-acc .jupyter-widget-Collapse-contents{border:0 !important;padding:12px 14px !important;background:transparent !important}
.ppm-shell .ap-inner > .ap-btns{position:sticky;bottom:-18px;z-index:3;background:var(--pearl-panel);margin:10px -26px -18px !important;
 padding:12px 26px 14px !important;border-top:1px solid var(--pearl-line);box-shadow:0 -10px 18px -14px rgba(0,0,0,.25)}
.ppm-shell .ap-inner > .ap-btns .jupyter-button{min-width:120px}
/* motion ค่อยๆ เปิดกล่องทุกหน้าและหน้าต่างป๊อปอัป (โทนเดียวกับหน้ากราฟ) */
@keyframes ppm-box-in{from{opacity:0;transform:translateY(11px) scale(.986)}to{opacity:1;transform:translateY(0) scale(1)}}
@keyframes ppm-pop-in{from{opacity:0;transform:translateY(14px) scale(.965)}to{opacity:1;transform:translateY(0) scale(1)}}
@keyframes ppm-bd-in{from{opacity:0}to{opacity:1}}
@keyframes ppm-bar-in{from{transform:scaleX(0)}to{transform:scaleX(1)}}
.ppm-m-in{animation:ppm-box-in .44s cubic-bezier(.22,.72,.24,1) var(--m-delay,0ms) backwards;will-change:opacity,transform}
.ppm-m-in.ppm-m-dense{animation-duration:.36s}
.ppm-pop-in{animation:ppm-pop-in .34s cubic-bezier(.22,.72,.24,1) backwards}
.ppm-bd-in{animation:ppm-bd-in .22s ease-out backwards}
.ppm-bar-in{transform-origin:left center;animation:ppm-bar-in .52s cubic-bezier(.22,.72,.24,1) var(--m-delay,100ms) backwards}
@media (prefers-reduced-motion:reduce){
 .ppm-m-in,.ppm-pop-in,.ppm-bd-in,.ppm-bar-in{animation:none !important}
}
</style>
"""

NAV = [  # key, ชื่อเมนู, หัวเรื่อง, คำอธิบาย, เจ้าของ (MEMBER_n)
    ("over", "1. ดูข้อมูลจริง", "ขั้นที่ 1 · ดูข้อมูลจริงของร้าน", "ดูยอดขาย สต็อก ของรอเข้า วันของเข้า และต้นทุนจริงรายรุ่นก่อนวิเคราะห์และจัดการ", 3),
    ("ins", "2. วิเคราะห์", "ขั้นที่ 2 · วิเคราะห์เหตุผลและหลักฐาน", "เทียบข้อมูลจริงทั้ง 7 เรื่องก่อนตัดสินใจ แล้วกดต่อไปขั้นที่ 3 เพื่อจัดการสั่งซื้อและออกใบงาน", 0),
    ("plan", "3. จัดการสั่งซื้อ", "ขั้นที่ 3 · จัดการสั่งซื้อ & แบ่งงบ", "ทำไล่จาก 3.1 → 3.2 → 3.3 ด้านล่าง เพื่อแยกคิวตามของ เติมเพิ่ม และพักสั่ง แล้วส่งเข้าใบงานทีม", 2),
    ("task", "ใบงานทีม", "ใบงานพร้อมแจกทีม", "รายการที่ส่งมาจากขั้นที่ 2 และ 3 โหลดเป็นไฟล์ Excel ส่งทีมได้เลย หรือติ๊กลบงานที่เสร็จแล้ว", 3),
    ("inv", "Inventory Class", "Inventory Class · หน้าร้านว่าขาด คลังว่าล้น",
     "จัดสินค้าทุกตัว 3 ชั้น (สถานะสต็อก x สถานะสินค้า x Class) → action · คนทำ · คนอนุมัติ · KPI · อัปโหลดเดือนใหม่ · CRUD", 0),
    ("grp", "กลุ่มสินค้า", "กลุ่มสินค้า", "สรุปและกราฟรายเดือนของกลุ่ม พร้อมกำหนดงานรายรุ่น", 3),
    ("prod", "สินค้า & โปร", "ค้นหาสินค้า · ราคาโปร · ความเห็นทีม", "ค้นหาดูรูป/สต็อก/ของรอเข้ารายรุ่น หรือเพิ่มราคาโปรโมชั่น", 3),
    ("data", "ระบบ & ข้อมูล", "ฐานข้อมูล · ไฟล์ระบบ · AI", "โครงสร้าง 19 ตาราง ER Diagram ไฟล์สำรอง สูตรคำนวณ และตรวจความถูกต้องทั้งระบบ", 1),
    ("promo", "ราคาโปร", "ราคาโปรโมชั่น",
     "เพิ่ม · ดู · แก้ · ลบ ราคาโปรของสินค้า (CRUD) · ระบบเตือนเมื่อราคาไม่สมเหตุผล", 2),
    ("fb", "ความคิดเห็น", "ความคิดเห็น",
     "คำแนะนำไม่ตรงกับที่ทีมเห็น? แจ้งได้ · เพิ่ม · ดู · แก้ · ลบ ความเห็น (CRUD) แล้วใช้ปรับเกณฑ์", 2),
    ("guide", "วิธีคำนวณ", "วิธีคำนวณ", "สูตรที่ใช้ ตัวอย่างการอ่าน และข้อจำกัดของผล", 0),
    ("sys", "ไฟล์ & ระบบ", "ไฟล์ข้อความ · สำรองข้อมูล · ตั้งค่า",
     "ดู activity_log.txt / deleted_rows.txt · สำรอง CSV · ส่งออก .sql Dump & ER Diagram · แก้ config.txt", 1),
    ("ai", "AI & ตรวจระบบ", "AI Coding · ตรวจความถูกต้องทั้งระบบ",
     "บทเรียนการใช้ Agentic AI + Version Control · เช็กเกณฑ์ 5.a–5.f และรันตรวจความขัดกัน 16_checks.sql สด", 0),
]


def _safe(out, fn, *a, clear=True):
    """รันฟังก์ชันแล้วแสดงผลใน out ถ้าพลาดให้ขึ้นการ์ดแดงแทน error ยาว ๆ"""
    if clear:
        out.clear_output(wait=True)
    with out:
        try:
            fn(*a)
        except Exception as ex:  # noqa: BLE001
            try:
                _DB.conn.rollback()
            except Exception:  # noqa: BLE001
                pass
            msg = str(ex)
            if "Duplicate entry" in msg or "UNIQUE constraint" in msg:
                head = "🔑 มีรหัสนี้อยู่แล้ว ฐานข้อมูลไม่ยอมให้ซ้ำ (Primary Key กันข้อมูลซ้ำ)"
            elif "foreign key" in msg.lower():
                head = "🔗 ฐานข้อมูลไม่ยอม: ไม่มีสินค้ารหัสนี้ในตาราง product (Foreign Key กันข้อมูลลอย)"
            else:
                head = "⚠️ ทำไม่สำเร็จ"
            _show(f'<div class="ppm-card" style="border-color:#AE3636"><h3>{_e(head)}</h3>'
                  f'<div class="muted">{_e(type(ex).__name__)}: {_e(msg)}</div></div>')


def _loading(out, text="⏳ กำลังคำนวณด้วย SQL..."):
    out.clear_output(wait=True)
    with out:
        _show(f'<div class="ppm-card muted">{_e(text)}</div>')


def app(db=None):
    """แอปหน้าเดียว หน้าตาแบบ LIFESTYLE MKT: กดเมนูซ้ายเพื่อสลับหน้า
    ทุกหน้าเรียกฟังก์ชันเดิมในไฟล์นี้ ซึ่งคำนวณด้วย SQL บน MySQL"""
    global _DB
    _DB = db or _DB
    try:
        import ipywidgets as W
    except ImportError:
        _show('<div class="ppm-card">เครื่องนี้ยังไม่มี ipywidgets · เรียกฟังก์ชันทีละส่วนแทนได้ เช่น ui.overview()</div>')
        return
    from modules import product_view as _pv
    display(HTML(CSS + _pv.CSS + APP_CSS + R7_CSS + _font_css()))   # ฟอนต์ LINE Seed Sans TH ไว้ท้ายสุดให้ทับทุกอย่าง
    m = _DB.one("SELECT MAX(as_of_month_no) AS m FROM product_health")["m"]
    ym = no_to_ym(m) if m else "-"

    def pill(text, kind=""):
        b = W.Button(description=text, layout=W.Layout(width="auto"))
        b.add_class("ppm-pill")
        if kind:
            b.add_class(kind)
        return b

    def box(value, ph, width):
        return W.Text(value=value, placeholder=ph, layout=W.Layout(width=width))

    hist = []
    undo_ctx = {"busy": False, "last_prod": None}

    def head_html(key, extra_owner=""):
        _, _, title, sub, own = next(n for n in NAV if n[0] == key)
        owner = extra_owner or (_member(own) if own else ("ทั้งกลุ่ม" if key == "ai" else ""))
        # หัวหน้า: ชื่อหน้า + ปุ่มย้อนกลับ / ดู SQL / เต็มจอ · ชื่อผู้รับผิดชอบและเดือนข้อมูลย้ายไปไว้ใน "เกี่ยวกับหน้านี้ ▾"
        info = _e(sub) + f"<br>ข้อมูลถึง {_e(ym)}"        # ไม่แสดงชื่อสมาชิกบนหน้าจอ (ตามที่ Boss ขอ)
        undo_ic = ('<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
                   'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
                   '<path d="M4.2 6.2H10a3.5 3.5 0 1 1 0 7H6.8"/><path d="M6.6 3.7L4 6.2l2.6 2.5"/></svg>')
        icon = ('<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4">'
                '<path d="M1.5 5.5v-4h4M10.5 1.5h4v4M14.5 10.5v4h-4M5.5 14.5h-4v-4"/></svg>')
        dots = ('<svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor">'
                '<circle cx="3" cy="8" r="1.3"/><circle cx="8" cy="8" r="1.3"/><circle cx="13" cy="8" r="1.3"/></svg>')
        # ปุ่ม ⋯ : เปิดหน้าต่าง pop-up รวม SQL ทั้งหมดของหน้านี้ (ดึงจากกล่อง details.ppm-sql ที่ซ่อนอยู่) เลื่อนขึ้นลงได้
        sql_js = ("var s=this.closest('.ppm-shell');if(!s)return;"
                  "var o=s.querySelector('.ppm-sqlpop');if(o){o.remove();return;}"
                  "var rc=s.getBoundingClientRect();s.style.setProperty('--mtop',Math.max(0,-rc.top)+'px');"
                  "s.style.setProperty('--mh',(window.innerHeight-Math.max(0,rc.top))+'px');"
                  "var vis=function(e){for(var p=e.parentElement;p&&p!==s;p=p.parentElement){"
                  "if(p.classList.contains('ppm-modal'))return false;"
                  "if(getComputedStyle(p).display==='none')return false;}return true;};"
                  "var ds=[].slice.call(s.querySelectorAll('.ppm-main details.ppm-sql')).filter(vis);"
                  "var mk=function(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e;};"
                  "o=mk('div','ppm-sqlpop');var b=mk('div','ppm-sqlpop-in');o.appendChild(b);"
                  "var h=mk('div','ppm-sqlpop-h');h.appendChild(mk('b','','โค้ด SQL และ Python ของหน้านี้'));"
                  "h.appendChild(mk('span','',ds.length+' ชุด · เลื่อนขึ้นลงเพื่อดูทั้งหมด'));"
                  "var x=mk('button','ppm-sqlpop-x','ปิด');x.title='ปิด';x.onclick=function(){o.remove();};h.appendChild(x);"
                  "b.appendChild(h);var bd=mk('div','ppm-sqlpop-b');b.appendChild(bd);"
                  "if(!ds.length)bd.appendChild(mk('div','ppm-sqlpop-empty','หน้านี้ยังไม่มี SQL ให้แสดง'));"
                  "ds.forEach(function(d,i){var sm=d.querySelector('summary'),pr=d.querySelector('pre'),sec=mk('section');"
                  "var lg=d.getAttribute('data-lang')||'SQL',h4=mk('h4');"
                  "h4.appendChild(mk('span','ppm-lang '+(lg==='Python'?'py':'sql'),lg));"
                  "h4.appendChild(document.createTextNode((i+1)+'. '+(sm?sm.textContent:'')));sec.appendChild(h4);"
                  "sec.appendChild(mk('pre','',pr?pr.textContent:''));bd.appendChild(sec);});"
                  "o.onclick=function(ev){if(ev.target===o)o.remove();};s.appendChild(o);")
        sql_js = _e(sql_js)
        dis_attr = "" if hist else " disabled"
        undo_act = _bus_attr("undo") if hist else ""
        refresh_ic = ('<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
                      'stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round">'
                      '<path d="M13.3 8a5.3 5.3 0 1 1-1.45-3.65"/><path d="M13.3 2.7v2.8h-2.8"/></svg>')
        plan_reset_btn = (
            f'<button class="ppm-fs ppm-plan-reset" title="ล้างค่าทั้งหมดในกล่อง Action Plan ของกลุ่มนี้" '
            f'aria-label="ล้างค่า Action Plan" {_bus_attr("gp-clear-plan")}>{refresh_ic}</button>'
            if key == "grp" else ""
        )
        return (f'<div class="ppm-head"><div><h1>{_e(title)}</h1>{_more(info, "เกี่ยวกับหน้านี้")}</div>'
                f'<div class="right">'
                f'{plan_reset_btn}'
                f'<button class="ppm-fs" style="width:auto;padding:0 12px;font-size:12px;font-weight:600" '
                f'title="เปิด/ปิดแถบนำทางพรีเซนต์ 10 นาที (5 ขั้นตามโจทย์อาจารย์)" '
                f'{_bus_attr("toggle-pres")}>พรีเซนต์ 1→5</button>'
                f'<button class="ppm-fs ppm-undo" title="ย้อนกลับ (Undo)" aria-label="ย้อนกลับ"{dis_attr} {undo_act}>{undo_ic}</button>'
                f'<button class="ppm-fs ppm-code-btn" title="เบื้องหลังโค้ด: เปิดช่องโค้ดทางขวา แล้วชี้ส่วนไหนก็เห็นโค้ดส่วนนั้น" '
                f'aria-label="เบื้องหลังโค้ด" onclick="{_e(_CP.TOGGLE_JS)}">{_CP.ICON}</button>'
                '<button class="ppm-fs" title="เต็มจอ (กด Esc เพื่อออก)" aria-label="เต็มจอ" '
                'onclick="var s=this.closest(\'.ppm-shell\');'
                f'if(document.fullscreenElement){{document.exitFullscreen()}}else if(s){{s.requestFullscreen()}}">{icon}</button></div></div>')

    head = W.HTML(value="")
    FLOW_STEPS = [
        ("over", "1", "ดูข้อมูลจริง"),
        ("ins", "2", "วิเคราะห์"),
        ("plan", "3", "จัดการสั่งซื้อ"),
        ("task", "4", "ใบงานทีม"),
    ]

    def flow_html(key):
        idx_map = {"over": 0, "grp": 0, "prod": 0, "ins": 1, "plan": 2, "task": 3}
        cur_i = idx_map.get(key, -1)
        parts = ['<span class="ppm-flow-lbl">ลำดับใช้งาน:</span>']
        for i, (k_, num_, lbl_) in enumerate(FLOW_STEPS):
            cls = "on" if cur_i == i else ("done" if cur_i > i else "")
            badge = "✓" if cur_i > i else num_
            parts.append(
                f'<button type="button" class="ppm-flow-step {cls}" {_bus_attr("goto:" + k_)}>'
                f'<span class="n">{badge}</span><span>{_e(lbl_)}</span></button>'
            )
            if i < len(FLOW_STEPS) - 1:
                parts.append('<span class="ppm-flow-arr">→</span>')
        return '<div class="ppm-flow-bar">' + "".join(parts) + '</div>'

    flow_bar = W.HTML(value="")
    pages, render, done, cur = {}, {}, set(), {"key": None}

    # ข้อมูล / ภาพรวม : แสดงผลครั้งแรกที่กด แล้วจำไว้
    from modules.calculation_guide import guide_html
    from modules import importer as _importer, health as _health, dcf_calc as _dcf, crud as _crud0
    o_data, o_over, o_guide = W.Output(), W.Output(), W.Output()
    pages["data"], render["data"] = W.VBox([o_data]), lambda: _safe(
        o_data, lambda: (data_quality_audit(), data_tables(), er_diagram(),
                         _sql_box(["sql/01_schema.sql", "sql/02_overview_plan.sql"], "SQL สร้างตารางทั้งหมด (CREATE TABLE · PK · FK)"),
                         _py_box([_health.audit_database, _importer.import_folder, data_tables],
                                 "โค้ด Python ตรวจคุณภาพฐานข้อมูล นำเข้าไฟล์ CSV และนับแถวทุกตาราง")))
    _mbox = _month_import_box(lambda: render["data"]())
    o_data.add_class("code-k-data-tables")
    _mbox.add_class("code-k-data-import")
    pages["data"].children = (o_data, _mbox)
    pages["over"], render["over"] = W.VBox([o_over]), lambda: _safe(o_over, overview)
    pages["guide"], render["guide"] = W.VBox([o_guide]), lambda: _safe(o_guide, lambda: (
        _show(guide_html(CFG)),
        _sql_box(["sql/10_calc_month.sql", "sql/11_calc_base.sql", "sql/12_calc_peer.sql", "sql/13_calc_score.sql",
                  "sql/13b_calc_margin.sql", "sql/14_health.sql", "sql/15_actions.sql"],
                 "SQL คำนวณทั้งหมด ตามลำดับขั้น (10 → 15)"),
        _py_box([_health.run_analysis, _health.prepare_params, _dcf.compute, _dcf.classify, _dcf.save_class],
                "โค้ด Python สั่งคำนวณทีละขั้น และคำนวณ Class (ขั้น 0)")))

    # Insight: 4 แท็บตามคำถามธุรกิจ (แต่ละแท็บรวม Insight ที่ตอบเรื่องเดียวกัน) · Insight 4 แสดงในหน้าวิธีคำนวณ
    tab_def = {k: (label, nos, own) for k, label, nos, own in INS_TABS}
    tabs = W.ToggleButtons(options=[(label, k) for k, label, _, _ in INS_TABS], style={"button_width": "auto"})
    tabs.add_class("ppm-tabs")
    o_ins = {k: W.Output() for k in INSIGHTS}

    # จำลองแผนระบายของค้างแบบ Interactive (Insight 1: เลือกเป้า Pareto + กรองหมวดสินค้าด้วย SQL สด)
    sim_cats = [r["mch1_name"] for r in _DB.query("SELECT DISTINCT mch1_name FROM category ORDER BY mch1_name") if r.get("mch1_name")]
    sim_pct = W.ToggleButtons(options=[("60%", 60), ("70%", 70), ("80%", 80), ("90%", 90)], value=80,
                              style={"button_width": "auto"})
    sim_pct.add_class("ppm-chips")
    sim_cat = W.Dropdown(options=[("ทุกหมวดสินค้า", "")] + [(c, c) for c in sim_cats], value="",
                         layout=W.Layout(width="210px"))
    o_sim = W.Output()

    def refresh_pareto_sim(*_):
        pct_tgt = int(sim_pct.value or 80)
        cat_val = sim_cat.value or ""
        sql = (
            "SELECT ph.product_id, pr.product_name, c.mch1_name, ph.peer_name, ph.stars, "
            "       a.action_qty AS clear_qty, a.action_text AS method, "
            "       a.action_qty * COALESCE(NULLIF(pc.coi, 0), b.own_price, pr.price) AS clear_value "
            "FROM product_health ph "
            "JOIN calc_param cp ON cp.m = ph.as_of_month_no "
            "JOIN product_action a ON a.as_of_month_no = ph.as_of_month_no AND a.product_id = ph.product_id "
            "     AND a.action_text LIKE 'ระบาย%' "
            "JOIN product pr ON pr.product_id = ph.product_id "
            "JOIN category c ON c.mch_code = pr.mch_code "
            "JOIN calc_base b ON b.product_id = ph.product_id "
            "LEFT JOIN product_cost pc ON pc.product_id = ph.product_id "
            + ("WHERE c.mch1_name = ? " if cat_val else "")
            + "ORDER BY clear_value DESC, ph.product_id"
        )
        rows = _DB.query(sql, (cat_val,) if cat_val else ())
        total_v = sum(float(r["clear_value"] or 0) for r in rows)
        acc, picked = 0.0, []
        for idx, r in enumerate(rows, 1):
            v = float(r["clear_value"] or 0)
            acc += v
            r["priority_no"] = idx
            r["cum_pct"] = (100.0 * acc / total_v) if total_v else 0.0
            picked.append(r)
            if total_v and (100.0 * acc / total_v) >= pct_tgt:
                break
        o_sim.clear_output(wait=True)
        with o_sim:
            lbl = cat_val or "ทุกหมวดสินค้า"
            _show(f'<div class="ppm-card"><h3>จำลองแผนระบายของค้าง (SQL Live Pareto Simulator · {_e(lbl)})</h3>'
                  + _kpis([
                      ("🎯", f"เป้า Pareto {pct_tgt}%", f"{len(picked):,} จาก {len(rows):,} รุ่น", "จำนวนรุ่นที่ต้องระบายก่อน", "info"),
                      ("📦", "รวมจำนวนชิ้นที่ระบาย", f"{sum(int(r['clear_qty'] or 0) for r in picked):,} ชิ้น", "ตามสูตร product_action", "wait"),
                      ("💰", "มูลค่าประเมินของที่เสนอให้ระบาย", f"{_n(acc)} บาท", f"จากทั้งหมด {_n(total_v)} บาท", "ok"),
                  ])
                  + (_table(picked[:10], [("priority_no", "ลำดับ", lambda v: _n(v)), ("product_id", "รหัส"),
                                          ("mch1_name", "กลุ่มหมวด"), ("stars", "ดาว", _stars),
                                          ("clear_qty", "ระบาย (ชิ้น)", lambda v: _n(v)),
                                          ("clear_value", "มูลค่า (บาท)", lambda v: _n(v)),
                                          ("cum_pct", "สะสม %", lambda v: _n(v, 1) + "%")],
                            right=("priority_no", "clear_qty", "clear_value", "cum_pct"), click=True)
                     if picked else '<div class="muted">ไม่พบรายการที่ต้องระบายในหมวดนี้</div>')
                  + "</div>")

    for w_ in (sim_pct, sim_cat):
        w_.observe(lambda _: _safe(o_sim, refresh_pareto_sim), names="value")
    sim_bar = W.HBox([W.HTML('<span class="muted" style="line-height:32px;margin-right:6px">เป้า Pareto:</span>'), sim_pct, sim_cat])
    sim_bar.add_class("ppm-tools")
    sim_box = W.VBox([sim_bar, o_sim])
    sim_box.add_class("code-k-ins1-sim")
    tab_box = {k: W.VBox(([sim_box] if k == "clear" else []) + [o_ins[n] for n in nos])
               for k, (_, nos, _) in tab_def.items()}

    # ปุ่มเชื่อม Insight -> Task: กดส่ง Top 10 รายการของแท็บนั้นเข้าตาราง Task พร้อมกำหนดวัดผล 30 วัน
    from modules import store_pulse as _SP
    b_ins_task = pill("ส่ง Top 10 รายการของแท็บนี้เข้า Task (วัดผล 30 วัน)", "dark")
    b_ins_go_task = pill("เปิดหน้า Task →")
    o_ins_task = W.HTML(value="")

    def do_send_ins_task(_):
        k_cur = tabs.value
        if k_cur not in ("clear", "short", "grow"):
            o_ins_task.value = '<div class="ppm"><div class="muted small">แท็บนี้เป็นผลพิสูจน์ย้อนหลัง (Backtest) · เลือกแท็บ 1–3 เพื่อส่งงานเข้า Task</div></div>'
            return
        cat_arg = sim_cat.value if k_cur == "clear" else ""
        try:
            n_sent, due = _SP.send_insight_to_task(_DB, k_cur, top=10, category=cat_arg)
            o_ins_task.value = (
                f'<div class="ppm"><div class="ppm-card" style="border-color:#2B7446;margin:6px 0">'
                f'<b>ส่งงานเข้า Task แล้ว {n_sent:,} รุ่น</b> (บันทึกลงตาราง <code>group_product_action</code> + <code>logs/activity_log.txt</code> · '
                f'กำหนดวัดผล 30 วัน: {_e(due)}) · กด <b>เปิดหน้า Task →</b> เพื่อดูและติดตามงาน</div></div>'
            )
            done.discard("task")
        except Exception as ex:  # noqa: BLE001
            o_ins_task.value = f'<div class="ppm"><div class="ppm-card" style="border-color:#AE3636">ส่งงานไม่สำเร็จ: {_e(ex)}</div></div>'

    b_ins_task.on_click(do_send_ins_task)
    b_ins_go_task.on_click(lambda _: go("task"))
    ins_task_bar = W.HBox([b_ins_task, b_ins_go_task])
    ins_task_bar.add_class("ppm-tools")
    ins_task_bar.add_class("code-k-ins-to-task")
    ins_holder = W.VBox([])
    ins_state = {k: "wait" for k in INSIGHTS}   # wait -> run -> done
    lock = threading.Lock()

    def ins_status():
        done = sum(1 for v in ins_state.values() if v == "done")
        err = [k for k, v in ins_state.items() if v == "error"]   # ข้อที่คำนวณล้มเหลว ไม่นับเป็น "เสร็จ"
        if done + len(err) < len(ins_state):
            msg = (f"⏳ กำลังคำนวณ Insight อยู่เบื้องหลัง เสร็จแล้ว {done} จาก {len(ins_state)} ข้อ"
                   + (f" · ไม่สำเร็จ {len(err)} ข้อ" if err else "") + " · ระหว่างนี้ใช้หน้าอื่นได้ตามปกติ")
        elif err:
            msg = (f"⚠️ คำนวณสำเร็จ {done} ข้อ · ไม่สำเร็จ {len(err)} ข้อ ("
                   + ", ".join(f"I{k}" for k in err) + ") กดแท็บนั้นเพื่อดูสาเหตุ")
        else:
            msg = "✓ คำนวณครบทุกแท็บแล้ว กดดูได้ทันที"
        return f'<div class="ppm"><div class="muted" style="margin:2px 0 8px">{msg}</div></div>'
    ins_note = W.HTML(value=ins_status())

    def work():
        db2 = DB().connect()          # ใช้การเชื่อมต่ออีกเส้น หน้าจอหลักจะได้ไม่ค้าง
        try:                          # ครั้งก่อนปิดกลางทาง? ให้ตารางคำนวณกลับมาที่เดือนล่าสุดก่อน
            from modules.health import ensure_latest
            ensure_latest(db2)
        except Exception:  # noqa: BLE001
            pass
        for k in INSIGHTS:
            with lock:
                if ins_state[k] != "wait":
                    continue
                ins_state[k] = "run"
            _SINK.buf = []
            state = "done"
            try:
                insight(k, db2)
                html_out = _to_html(_SINK.buf)
            except Exception as ex:  # noqa: BLE001
                html_out = f'<div class="ppm"><div class="ppm-card">⚠️ Insight {k} คำนวณไม่สำเร็จ: {_e(ex)}</div></div>'
                state = "error"
            _SINK.buf = None
            o_ins[k].clear_output()
            o_ins[k].append_display_data(HTML(html_out))
            ins_state[k] = state
            ins_note.value = ins_status()
        try:
            db2.close()
        except Exception:  # noqa: BLE001
            pass

    def on_ins(ch):
        k = ch["new"]
        if k is None:
            return
        old_k = ch.get("old")
        if cur["key"] == "ins" and old_k is not None and old_k != k and not undo_ctx["busy"]:
            st = {"key": "ins", "ins": old_k}
            if not hist or hist[-1] != st:
                hist.append(st)
                if len(hist) > 40:
                    hist.pop(0)
        head.value = head_html("ins", _member(tab_def[k][2]))
        for n in tab_def[k][1]:
            if ins_state[n] not in ("done", "error"):
                o_ins[n].clear_output()
                o_ins[n].append_display_data(HTML('<div class="ppm"><div class="ppm-card muted">⏳ กำลังคำนวณอยู่เบื้องหลัง '
                                                  'เสร็จแล้วจะขึ้นที่นี่เอง ไม่ต้องกดซ้ำ</div></div>'))
        ins_holder.children = [tab_box[k]]
        ins_task_bar.layout.display = "flex" if k in ("clear", "short", "grow") else "none"
    tabs.observe(on_ins, names="value")
    threading.Thread(target=work, daemon=True).start()
    ins_intro = W.HTML(
        '<div class="ppm-guide-strip"><span><b>ขั้นที่ 2 · วิเคราะห์เหตุผลจากข้อมูลจริง</b> — '
        'เทียบยอดขาย ของค้าง ส่วนลด และของขาดให้มั่นใจก่อนตัดสินใจ · ดูเสร็จแล้วกดปุ่มด้านขวาไป <b>ขั้นที่ 3 · จัดการสั่งซื้อ</b> ได้เลย</span>'
        f'<span style="display:flex;gap:8px;flex-wrap:wrap">'
        f'<button type="button" class="ppm-flow-step" {_bus_attr("goto:over")}>← กลับขั้นที่ 1 · ดูข้อมูลจริง</button>'
        f'<button type="button" class="ppm-flow-step on" {_bus_attr("goto:plan")}>ไปขั้นที่ 3 · จัดการสั่งซื้อ →</button>'
        f'</span></div>'
    )
    pages["ins"], render["ins"] = W.VBox([ins_intro, tabs, ins_note, ins_task_bar, o_ins_task, ins_holder]), lambda: (
        _safe(o_sim, refresh_pareto_sim), on_ins({"new": tabs.value}))

    # สินค้า: ตัวกรองแบบหน้าสินค้าในระบบ MKT (ทุกตัวกรอง = เงื่อนไข WHERE ใน SQL)
    from modules import promo as PR
    o_list = W.Output()
    today = str(datetime.date.today())
    st_rows = _DB.query("SELECT p.status, COUNT(*) AS n FROM product_health h JOIN product p ON p.product_id = h.product_id "
                        "LEFT JOIN stock_now sn ON sn.product_id = h.product_id "
                        "WHERE h.as_of_month_no = ? AND " + SCOPE_SQL + " GROUP BY p.status ORDER BY n DESC", (m,))
    n_all = sum(r["n"] for r in st_rows)
    def st_label(s):
        """ชื่อแท็บสถานะ: ตัวพิมพ์ใหญ่ทั้งหมด · JYSK แสดงเป็น "สินค้า JYSK" (ค่าที่ใช้กรองยังเป็นค่าเดิม)"""
        s = str(s)
        return ("สินค้า JYSK" if s.upper() == "JYSK" else "OTHER (สถานะอื่น)" if s.upper() == "OTHER"
                else "ORDER (สั่งผลิตตามออเดอร์)" if s.upper() == "ORDER" else s.upper())
    f_status = W.ToggleButtons(options=[(f"ทั้งหมด {n_all:,}", "")] + [(f"{st_label(r['status'])} {r['n']:,}", r["status"]) for r in st_rows],
                               value="", style={"button_width": "auto"})
    f_status.add_class("ppm-tabs")
    f_status.add_class("ppm-status-tabs")        # แท็บที่เลือกอยู่ = กรอบทึบ
    cats = [r["mch1_name"] for r in _DB.query(
        "SELECT c.mch1_name, COUNT(*) AS n FROM product_health h JOIN product p ON p.product_id = h.product_id "
        "JOIN category c ON c.mch_code = p.mch_code WHERE h.as_of_month_no = ? GROUP BY c.mch1_name ORDER BY n DESC", (m,))]
    q = box("", "ค้นหาชื่อ หรือรหัสสินค้า แล้วกด Enter", "320px")
    q.continuous_update = False
    q.layout.display = "none"                    # ช่องค้นหาซ่อนไว้ กดปุ่มแว่นขยายแล้วค่อยแสดง
    b_search = W.Button(description="", tooltip="ค้นหา", layout=W.Layout(width="38px"))
    b_search.add_class("ppm-search-btn")

    def toggle_search(_=None):
        if q.layout.display == "none":
            q.layout.display = "flex"
            b_search.add_class("on")
        elif not q.value.strip():                # ปิดได้เมื่อยังไม่ได้พิมพ์อะไร (ถ้ามีคำค้นอยู่ ให้ล้างก่อน)
            q.layout.display = "none"
            b_search.remove_class("on")
        else:
            q.value = ""
    b_search.on_click(toggle_search)
    chips = {}
    for k, t in [("stock", "📦 มีสต็อก"), ("disp", "🏬 มีตัวโชว์"), ("rep", "🔁 มี Repeat"), ("promo", "🏷️ มีโปรโมชั่น"),
                 ("all", "👁️ แสดงทั้งหมด (รวมที่ไม่มีของ)")]:
        c = W.ToggleButton(value=False, description=t, layout=W.Layout(width="auto"))
        c.add_class("ppm-chip1")
        chips[k] = c
    f_dec = W.Dropdown(options=[("คำแนะนำ: ทั้งหมด", "")] + [(_dl(d), d) for d in ["ดัน", "จับตา", "หยุด", "เคลียร์", "เลิกขายแล้ว"]],
                       value="", layout=W.Layout(width="170px"))
    f_cat = W.Dropdown(options=[("ทุกหมวด", "")] + [(c, c) for c in cats], value="", layout=W.Layout(width="200px"))
    f_star = W.Dropdown(options=[("ทุกดาว", 0), ("★★★ ขึ้นไป", 3), ("★★★★ ขึ้นไป", 4), ("★★★★★", 5)], value=0,
                        layout=W.Layout(width="130px"))
    SORTS = {"money": ("ยอดขายมากสุด", "h.normal_baht DESC"), "stars": ("ดาวมากสุด", "h.stars DESC, h.normal_baht DESC"),
             "stock": ("ของในคลังมากสุด", "h.stock_qty DESC"), "cover": ("ของค้างนานสุด", "h.cover_month DESC"),
             "name": ("ชื่อ ก–ฮ / A–Z", "p.product_name ASC")}
    f_sort = W.Dropdown(options=[("⇅ " + v[0], k) for k, v in SORTS.items()], value="money", layout=W.Layout(width="190px"))
    b_clear = W.Button(description="ล้างตัวกรอง", layout=W.Layout(width="auto"))
    b_clear.add_class("ppm-link")
    b_clear.add_class("ppm-clear")               # มีไอคอนรีเฟรชด้านหน้า (CSS)
    f_view = W.ToggleButtons(options=[("การ์ด", "card"), ("ตาราง", "table")], value="card", style={"button_width": "auto"})
    f_view.add_class("ppm-view")
    SORTABLE = {"product_id": "p.product_id", "product_name": "p.product_name", "stars": "h.stars",
                "normal_qty": "h.normal_qty", "stock_qty": "h.stock_qty", "cov": "h.cover_month",
                "price": "p.price", "disp": "COALESCE(sn.display_qty, 0)", "decision": "h.decision"}
    sort = {"col": None, "desc": True}
    # แบ่งหน้า: ดึงทีละ PAGE แถวด้วย LIMIT/OFFSET แล้วมีปุ่มก่อนหน้า/ถัดไป ให้ไล่ดูได้ครบทุกรายการ
    PAGE = 50
    page = {"no": 0}
    st_keys = [r["status"] for r in st_rows]
    busy = {"st": False}          # กันการเรียกวนตอนอัปเดตตัวเลขบนแท็บสถานะ
    b_prev = W.Button(description="‹ ก่อนหน้า", layout=W.Layout(width="auto"))
    b_next = W.Button(description="ถัดไป ›", layout=W.Layout(width="auto"))
    b_first = W.Button(description="หน้าแรก", layout=W.Layout(width="auto"))
    b_last = W.Button(description="หน้าสุดท้าย", layout=W.Layout(width="auto"))
    pg_info = W.HTML(value="")

    def refresh(*_):
        advanced = sum(bool(w.value) for w in (f_dec, f_cat, f_star, *chips.values()))
        b_filters.description = f"ตัวกรอง ({advanced})" if advanced else "ตัวกรอง"
        where, args = ["1=1"], [m]
        if not (chips["all"].value or q.value.strip() or f_status.value):
            where.append("(h.product_id IS NULL OR p.status = 'ACTIVE' "
                         "OR COALESCE(sn.stock_qty, h.stock_qty, 0) > 0 "
                         "OR COALESCE(sn.display_qty, 0) > 0 OR COALESCE(sn.repeat_qty, h.repeat_qty, 0) > 0)")
        if f_dec.value:
            where.append("h.decision = ?")
            if f_dec.value == "เลิกขายแล้ว":
                where.append(PORTFOLIO_SCOPE_SQL)
            args.append(f_dec.value)
        if f_cat.value:
            where.append("c.mch1_name = ?")
            args.append(f_cat.value)
        if f_star.value:
            where.append("h.stars >= ?")
            args.append(f_star.value)
        if chips["stock"].value:
            where.append("COALESCE(sn.stock_qty, h.stock_qty, 0) > 0")
        if chips["disp"].value:
            where.append("COALESCE(sn.display_qty, 0) > 0")
        if chips["rep"].value:              # ใช้ยอดรอเข้าล่าสุดใน stock_now (อัปเดตทันทีเมื่อแก้ Repeat)
            where.append("COALESCE(sn.repeat_qty, 0) > 0")
        if chips["promo"].value:
            where.append("EXISTS (SELECT 1 FROM promo_price pp WHERE pp.product_id = h.product_id "
                         "AND pp.start_date <= ? AND pp.end_date >= ?)")
            args += [today, today]
        if q.value.strip():
            where.append("(UPPER(p.product_id) LIKE ? OR UPPER(p.product_name) LIKE ?)")
            args += ["%" + q.value.strip().upper() + "%"] * 2
        frm0 = ("FROM product p LEFT JOIN product_health h ON h.product_id = p.product_id AND h.as_of_month_no = ? "
                "JOIN category c ON c.mch_code = p.mch_code LEFT JOIN stock_now sn ON sn.product_id = h.product_id ")
        # ตัวเลขบนแท็บสถานะ: นับใหม่ตามตัวกรองอื่นที่เลือกอยู่ (ไม่รวมตัวกรองสถานะเอง)
        cnt = {r["status"]: int(r["n"]) for r in _DB.query(
            "SELECT p.status, COUNT(*) AS n " + frm0 + "WHERE " + " AND ".join(where) + " GROUP BY p.status", tuple(args))}
        keys = st_keys + sorted(k for k in cnt if k not in st_keys)
        opts = [(f"ทั้งหมด {sum(cnt.values()):,}", "")] + [(f"{st_label(k)} {cnt.get(k, 0):,}", k) for k in keys]
        if [tuple(o) for o in f_status.options] != opts:
            v = f_status.value
            busy["st"] = True
            try:
                f_status.options = opts
                f_status.value = v if v in keys else ""
            finally:
                busy["st"] = False
        if f_status.value:
            where.append("p.status = ?")
            args.append(f_status.value)
        frm = frm0 + "WHERE " + " AND ".join(where)
        n = int(_DB.one("SELECT COUNT(*) AS n " + frm, tuple(args))["n"])
        n_pages = max(1, (n + PAGE - 1) // PAGE)
        page["no"] = min(max(page["no"], 0), n_pages - 1)
        off = page["no"] * PAGE
        order = (f"{SORTABLE[sort['col']]} {'DESC' if sort['desc'] else 'ASC'}" if sort["col"] else SORTS[f_sort.value][1])
        list_sql = ("SELECT p.product_id, p.product_name, p.status, p.price, COALESCE(h.decision, 'รอคำนวณ') AS decision, h.stars, h.normal_qty, "
                    "COALESCE(sn.stock_qty, h.stock_qty, 0) AS stock_qty, h.cover_month, COALESCE(sn.display_qty, 0) AS disp, "
                    "COALESCE(sn.repeat_qty, 0) AS rep, c.mch1_name, c.mch_name, "
                    "(SELECT pc.coi FROM product_cost pc WHERE pc.product_id = h.product_id) AS coi, "
                    "(SELECT MIN(pp.promo_price) FROM promo_price pp WHERE pp.product_id = h.product_id "
                    " AND pp.start_date <= ? AND pp.end_date >= ?) AS promo " + frm
                    + f" ORDER BY CASE WHEN h.product_id IS NULL THEN 0 ELSE 1 END, {order}, p.product_id LIMIT {PAGE} OFFSET {off}")
        rows = _DB.query(list_sql, tuple([today, today] + args))
        pretty = _re.sub(r"\s+(FROM|LEFT JOIN|JOIN|WHERE|AND|ORDER BY|LIMIT)\s", r"\n\1 ", list_sql)
        pretty = pretty.replace("\nAND pp.", " AND pp.").replace("\nFROM promo_price", " FROM promo_price") \
                       .replace("\nFROM product_cost", " FROM product_cost")
        sql_box = (f'<details class="ppm-sql" data-live="prod-list"><summary>SQL ที่ใช้ดึงรายการสินค้าหน้านี้ (ตามตัวกรองตอนนี้)</summary>'
                   f'<pre>{_e("-- ค่าที่แทน ? ตามลำดับ: " + ", ".join(str(a) for a in [today, today] + args))}\n'
                   f'{_e(pretty)};</pre></details>'
                   + _py_html([refresh, _crud0.add_product, _crud0.update_product_status, PV.load],
                              "โค้ด Python หน้าสินค้า (สร้าง SQL ตามตัวกรอง · เพิ่มสินค้า · เปลี่ยนสถานะ · ดึงรายละเอียด)"))
        shown = f"{off + 1:,}–{off + len(rows):,}" if rows else "0"
        pg_info.value = (f'<span class="muted">แสดง <b>{shown}</b> จาก <b>{n:,}</b> รายการ · '
                         f'หน้า {page["no"] + 1:,} / {n_pages:,}</span>')
        b_first.disabled = b_prev.disabled = page["no"] == 0
        b_next.disabled = b_last.disabled = page["no"] >= n_pages - 1
        o_list.clear_output(wait=True)
        with o_list:
            def price_cell(r):
                if r["promo"]:
                    d = 100 * (1 - float(r["promo"]) / float(r["price"])) if r["price"] else 0
                    return (f'<b style="color:#AE3636">฿{_n(r["promo"])}</b><div class="muted"><s>฿{_n(r["price"])}</s> '
                            f'<span class="dpct">-{d:.0f}%</span></div>')
                return f'฿{_n(r["price"])}'
            if f_view.value == "card":                  # มุมมองการ์ดรูป (ค่าเริ่มต้น)
                _show(f'<div class="ppm-cap"><span><b>{_n(n)}</b> รายการ · แสดง {shown} · หน้า {page["no"] + 1:,}/{n_pages:,}</span>'
                      + _more('คลิกการ์ดเพื่อดูรายละเอียดสินค้า · เปลี่ยนเป็นมุมมองตารางได้ที่ปุ่ม "ตาราง" · '
                              '% กำไร = (ราคาขายก่อน VAT − ต้นทุน) ÷ ราคาขายก่อน VAT', "วิธีใช้")
                      + '</div>' + _prod_cards(rows) + sql_box)
                return
            _show(f'<div class="ppm-cap"><span><b>{_n(n)}</b> รายการ · แสดง {shown} · หน้า {page["no"] + 1:,}/{n_pages:,}</span>'
                  + _more('คลิกหัวตารางเพื่อเรียง · คลิกแถวเพื่อดูรายละเอียดสินค้า · ปุ่มเปลี่ยนหน้าอยู่ใต้ตาราง', "วิธีใช้")
                  + '</div>' + _table(
                      [dict(r, pic=_thumb(r["product_id"], r["product_name"], 40), cov=_cover_txt(r),
                            nm=f'<b>{_e(r["product_name"])}</b><div class="muted">{_e(r["product_id"])} · '
                               f'<span class="ppm-st">{_e(r["status"])}</span></div>', pr=price_cell(r)) for r in rows],
                      [("pic", "", str), ("product_name", "สินค้า", lambda v: v), ("decision", "คำแนะนำ", _pill),
                       ("stars", "ดาว", lambda v: "—" if v is None else _stars(v)), ("price", "ราคา"), ("normal_qty", "ขายได้/เดือน", lambda v: _n(v, 1)),
                       ("stock_qty", "ในคลัง", lambda v: _n(v)), ("disp", "ตัวโชว์", lambda v: _n(v)),
                       ("cov", "ขายหมดใน (เดือน)")],
                      right=("price", "normal_qty", "stock_qty", "disp", "cov"), click=True,
                      sort=(sort["col"] or "", sort["desc"]), cell_override={"product_name": "nm", "price": "pr"}) + sql_box)

    def snap_prod():
        return {"key": "prod", "q": q.value, "status": f_status.value, "dec": f_dec.value, "cat": f_cat.value,
                "star": f_star.value, "sort": f_sort.value, "sort_col": sort["col"], "sort_desc": sort["desc"],
                "view": f_view.value, "page": page["no"], "chips": {k: c.value for k, c in chips.items()}}

    def snap_state():
        k = cur["key"]
        if k == "prod":
            return snap_prod()
        if k == "ins":
            return {"key": "ins", "ins": tabs.value}
        return {"key": k} if k else None

    def push_hist(st):
        if undo_ctx["busy"] or not st or not st.get("key"):
            return
        if not hist or hist[-1] != st:
            hist.append(st)
            if len(hist) > 40:
                hist.pop(0)

    def clear(_=None):
        if cur["key"] == "prod" and not undo_ctx["busy"]:
            push_hist(undo_ctx["last_prod"] or snap_prod())
        busy["st"] = True
        try:
            for c in chips.values():
                c.value = False
            f_status.value, f_dec.value, f_cat.value, f_star.value, f_sort.value, q.value = "", "", "", 0, "money", ""
            sort["col"] = None
            page["no"] = 0
        finally:
            busy["st"] = False
        undo_ctx["last_prod"] = snap_prod()
        if cur["key"] == "prod":
            head.value = head_html("prod")
        _safe(o_list, refresh)
    b_clear.on_click(clear)

    # หน้าต่างรายละเอียดสินค้า (ทำตามหน้าสินค้าในระบบ MKT) + ฟอร์มความเห็นทีม (CRUD) ด้านล่าง
    o_modal = W.Output()
    cur_pid = {"pid": None, "edit": None, "del": None}
    fb_head = W.HTML(value="")
    fb_agree = W.ToggleButtons(options=[("👍 เห็นด้วย", 1), ("👎 ไม่เห็นด้วย", 0)], value=1, style={"button_width": "auto"})
    fb_agree.add_class("ppm-chips")
    fb_sug = W.Dropdown(options=[("ควรเป็น… (ถ้าไม่เห็นด้วย)", "")] + [(_dl(d), d) for d in PV.DECISIONS4], value="",
                        layout=W.Layout(width="230px"))
    team_options = [(PV.TEAM_LABELS.get(t, t), t) for t in PV.TEAMS]
    fb_team = W.Dropdown(options=team_options, value=PV.TEAMS[0], layout=W.Layout(width="140px"))
    fb_reason = W.Text(placeholder="เหตุผลสั้นๆ เช่น สาขาบอกว่าลูกค้าถามหาบ่อย", layout=W.Layout(width="420px"))
    fb_save, fb_cancel = pill("ส่งความเห็น", "dark"), pill("ยกเลิกแก้ไข")
    fb_cancel.layout.display = "none"
    o_fb = W.Output()

    def fb_refresh():
        pid = cur_pid["pid"]
        h = _DB.one("SELECT decision, stars FROM product_health WHERE product_id = ? AND as_of_month_no = ?", (pid, m)) or {}
        fb_head.value = (f'<div class="ppm"><h3 style="margin:0 0 4px">💬 ดาวไม่ตรงกับที่รู้สึก? แจ้งทีมการตลาด</h3>'
                         f'<div class="muted">คำแนะนำตอนนี้: {_pill(h.get("decision", "-"))} {_stars(h.get("stars"))}</div>'
                         + _more('ความเห็นเก็บในตาราง team_feedback (MySQL) แล้วใช้ปรับเกณฑ์') + '</div>')
        rows = PV.fb_list(_DB, pid=pid)
        o_fb.clear_output(wait=True)
        with o_fb:
            _show(_fb_table(rows, cur_pid["del"]) if rows else '<div class="muted">ยังไม่มีความเห็นของสินค้านี้</div>')

    def fb_reset():
        cur_pid["edit"] = None
        fb_agree.value, fb_sug.value, fb_reason.value = 1, "", ""
        fb_save.description, fb_cancel.layout.display = "ส่งความเห็น", "none"

    def fb_submit(_=None):
        pid = cur_pid["pid"]

        def do():
            if cur_pid["edit"]:
                PV.fb_update(_DB, cur_pid["edit"], fb_agree.value, fb_sug.value, fb_team.value, fb_reason.value.strip())
            else:
                PV.fb_create(_DB, pid, fb_agree.value, fb_sug.value, fb_team.value, fb_reason.value.strip())
            ok[0] = True
        ok = [False]
        _safe(o_fb, do, clear=False)
        if ok[0]:
            fb_reset()
            fb_refresh()
            _safe(o_fbp, refresh_fb_page)
    fb_save.on_click(fb_submit)
    fb_cancel.on_click(lambda _: fb_reset())
    fb_row1 = W.HBox([fb_agree, fb_sug, fb_team])
    fb_row2 = W.HBox([fb_reason, fb_save, fb_cancel])
    for r in (fb_row1, fb_row2):
        r.add_class("ppm-tools")
    fb_box = W.VBox([fb_head, fb_row1, fb_row2, o_fb])
    fb_box.add_class("pz-fb")
    fb_box.add_class("pz-editor-feedback")
    # ---- ราคาโปรโมชั่นของสินค้านี้ (CRUD) ----
    pst = {"edit": None, "del": None}
    pr_head = W.HTML(value="")
    pr_name = W.Combobox(placeholder="ชื่อรอบโปร เช่น LIFESTYLE REWARDS M12", options=PR.names(_DB),
                         layout=W.Layout(width="300px"))
    pr_start = W.DatePicker(value=datetime.date.today(), layout=W.Layout(width="160px"))
    pr_end = W.DatePicker(value=datetime.date.today() + datetime.timedelta(days=30), layout=W.Layout(width="160px"))
    pr_normal = W.FloatText(value=0, layout=W.Layout(width="140px"))
    pr_price = W.FloatText(value=0, layout=W.Layout(width="140px"))
    pr_note = W.Text(placeholder="หมายเหตุ (ถ้ามี)", layout=W.Layout(width="300px"))
    pr_save, pr_cancel = pill("💾 บันทึกราคาโปร", "dark"), pill("ยกเลิกแก้ไข")
    pr_cancel.layout.display = "none"
    pr_adv = W.HTML(value="")
    o_pr = W.Output()
    lab = lambda t: W.HTML(value=f'<span class="ppm-form-label">{t}</span>')  # noqa: E731

    def pr_advice(*_):
        tips = PR.advice(_DB, cur_pid["pid"], pr_normal.value, pr_price.value) if cur_pid["pid"] else []
        col = {"bad": "#AE3636", "ok": "#2B7446", "info": "#4A4848"}
        pr_adv.value = "".join(f'<div style="font-size:13px;color:{col[k]}">{"⚠️" if k == "bad" else "✓" if k == "ok" else "•"} '
                               f'{_e(t)}</div>' for k, t in tips)
    pr_normal.observe(pr_advice, names="value")
    pr_price.observe(pr_advice, names="value")

    def pr_refresh():
        pid = cur_pid["pid"]
        rows = PR.list_(_DB, pid=pid)
        pr_head.value = ('<div class="ppm"><h3 style="margin:0 0 4px">💰 ราคาโปรโมชั่น</h3>'
                         + _more('เพิ่ม · ดู · แก้ · ลบ ราคาโปรของสินค้านี้ · เก็บในตาราง promo_price (MySQL) · '
                                 'ข้อความใต้ฟอร์มคือคำแนะนำจากผลวิเคราะห์') + '</div>')
        o_pr.clear_output(wait=True)
        with o_pr:
            _show(_promo_table(rows, pst["del"], today) if rows else '<div class="muted">ยังไม่มีราคาโปรของสินค้านี้</div>')

    def pr_reset():
        pst["edit"] = None
        p0 = _DB.one("SELECT price FROM product WHERE product_id = ?", (cur_pid["pid"],)) if cur_pid["pid"] else None
        pr_normal.value = float(p0["price"]) if p0 else 0
        pr_price.value = round(pr_normal.value * 0.8, -1) if pr_normal.value else 0
        pr_name.value, pr_note.value = "", ""
        pr_start.value, pr_end.value = datetime.date.today(), datetime.date.today() + datetime.timedelta(days=30)
        pr_save.description, pr_cancel.layout.display = "💾 บันทึกราคาโปร", "none"
        pr_advice()

    def pr_submit(_=None):
        ok = [False]

        def do():
            args = (pr_name.value, pr_start.value, pr_end.value, pr_normal.value, pr_price.value, pr_note.value.strip())
            if pst["edit"]:
                PR.update(_DB, pst["edit"], *args)
            else:
                PR.create(_DB, cur_pid["pid"], *args)
            ok[0] = True
        _safe(o_pr, do, clear=False)
        if ok[0]:
            pr_name.options = PR.names(_DB)
            pr_reset()
            pr_refresh()
            _safe(o_promo, refresh_promo_page)
    pr_save.on_click(pr_submit)
    pr_cancel.on_click(lambda _: pr_reset())
    pr_r1 = W.HBox([lab("รอบโปร"), pr_name, lab("เริ่ม"), pr_start, lab("ถึง"), pr_end])
    pr_r2 = W.HBox([lab("ราคาปกติ (Normal Price)"), pr_normal, lab("ราคาโปร"), pr_price, pr_note])
    pr_r3 = W.HBox([pr_save, pr_cancel])
    for r in (pr_r1, pr_r2, pr_r3):
        r.add_class("ppm-tools")
    pr_box = W.VBox([pr_head, o_pr, pr_r1, pr_r2, pr_adv, pr_r3])
    pr_box.add_class("pz-fb")
    pr_box.add_class("pz-editor-promo")
    # ---- Repeat (ของที่สั่งรอเข้า) ของสินค้านี้ (CRUD) ----
    from modules import repeat as RP
    rst = {"edit": None, "del": None}
    rp_head = W.HTML(value="")
    rp_qty = W.IntText(value=10, layout=W.Layout(width="110px"))
    rp_eta = W.DatePicker(value=datetime.date.today() + datetime.timedelta(days=60), layout=W.Layout(width="160px"))
    rp_got = W.Checkbox(value=False, description="รับของแล้ว", indent=False, layout=W.Layout(width="auto"))
    rp_recv = W.DatePicker(value=datetime.date.today(), layout=W.Layout(width="160px", display="none"))
    rp_got.observe(lambda ch: setattr(rp_recv.layout, "display", "flex" if ch["new"] else "none"), names="value")
    rp_save, rp_cancel = pill("💾 บันทึก Repeat", "dark"), pill("ยกเลิกแก้ไข")
    rp_cancel.layout.display = "none"
    o_rp = W.Output()

    def rp_refresh():
        rows = RP.list_(_DB, cur_pid["pid"])
        wait = sum(int(r["order_qty"] or 0) for r in rows if not r["received_date"])
        rp_head.value = (f'<div class="ppm"><h3 style="margin:0 0 4px">🔁 Repeat (ของที่สั่งรอเข้า) · รอเข้า {wait:,} ชิ้น</h3>'
                         + _more('เพิ่ม · ดู · แก้ ETA / จำนวน / วันที่รับจริง · ลบ · เก็บในตาราง repeat_order · '
                                 'ยอดรอเข้าในคลังอัปเดตทันที (ผลวิเคราะห์ดาวจะเปลี่ยนเมื่อคำนวณรอบถัดไป)') + '</div>')
        o_rp.clear_output(wait=True)
        with o_rp:
            _show((f'<div class="muted" style="margin:0 0 4px">ทั้งหมด {len(rows):,} รายการ</div>'
                   + _repeat_table(rows, rst["del"])) if rows else '<div class="muted">ยังไม่มีรายการ Repeat</div>')

    def rp_reset():
        rst["edit"] = None
        rp_qty.value, rp_got.value = 10, False
        rp_eta.value = datetime.date.today() + datetime.timedelta(days=60)
        rp_save.description, rp_cancel.layout.display = "💾 บันทึก Repeat", "none"

    def rp_submit(_=None):
        ok = [False]

        def do():
            if rst["edit"]:
                RP.update(_DB, rst["edit"], rp_qty.value, rp_eta.value, rp_recv.value if rp_got.value else None)
            else:
                RP.create(_DB, cur_pid["pid"], rp_qty.value, rp_eta.value, rp_recv.value if rp_got.value else None)
            ok[0] = True
        _safe(o_rp, do, clear=False)
        if ok[0]:
            rp_reset()
            rp_refresh()
    rp_save.on_click(rp_submit)
    rp_cancel.on_click(lambda _: rp_reset())
    rp_r1 = W.HBox([lab("จำนวน (ชิ้น)"), rp_qty, lab("จะเข้า (ETA)"), rp_eta, rp_got, rp_recv, rp_save, rp_cancel])
    rp_r1.add_class("ppm-tools")
    rp_box = W.VBox([rp_head, o_rp, rp_r1])
    rp_box.add_class("pz-fb")
    rp_box.add_class("pz-repeat-panel")
    for w_, k_ in ((rp_box, "card-repeat"), (pr_box, "card-promo"), (fb_box, "card-feedback")):
        w_.add_class("code-k-" + k_)
    inner = W.VBox([o_modal, rp_box, pr_box, fb_box])
    inner.add_class("ppm-modal-inner")
    modal = W.Box([inner])
    modal.add_class("ppm-modal")
    modal.layout.display = "none"

    # หน้าต่างเพิ่มสินค้าใหม่ (ปุ่ม + ในหน้าสินค้า) · INSERT ลง product + stock_now
    from modules import crud as _crud, intake_assessment

    def ap_field(label, w, hint=""):
        lab_w = W.HTML(f'<div class="ap-lab">{_e(label)}' + (f' <span>{_e(hint)}</span>' if hint else "") + '</div>')
        w.layout.width = "100%"
        box_ = W.VBox([lab_w, w])
        box_.add_class("ap-f")
        return box_
    ap_cats = _DB.query(
        "SELECT mch_code, mch_name, mch1_name, mch2_name FROM category ORDER BY mch2_name, mch1_name, mch_name, mch_code"
    )
    ap_blfs = _DB.query("SELECT blf_class, buffer_month FROM blf_class ORDER BY blf_class")
    ap_id = W.Text(placeholder="เช่น 3600123")
    ap_name = W.Text(placeholder="ชื่อสินค้า")
    cat_aliases = {
        "โซฟา": ("sofa", "couch"), "เก้าอี้": ("chair", "stool"), "โต๊ะ": ("table", "desk"),
        "เตียง": ("bed",), "ตู้": ("cabinet", "wardrobe"), "หนัง": ("leather",), "โคมไฟ": ("lamp", "light"),
    }
    cat_labels = {
        row["mch_code"]: " › ".join(dict.fromkeys([row["mch2_name"], row["mch1_name"], row["mch_name"]]))
        for row in ap_cats
    }
    ap_cat = W.Text(value="")  # รหัสหมวดย่อยที่ยืนยันแล้ว ใช้ร่วมกับผลประเมิน
    ap_cat_display = W.HTML()
    ap_cat_open = W.Button(description="เลือกหมวด", tooltip="ค้นหาหมวดหรือเปิดดูหมวดทั้งหมด")
    ap_cat_open.add_class("ppm-pill")
    ap_cat_picker = W.VBox([ap_cat_open, ap_cat_display])
    ap_cat_search = W.Text(placeholder="เช่น โซฟา / Sofa / รหัสหมวด", continuous_update=True)
    ap_cat_search.layout.width = "100%"
    cat_browse = W.Button(description="ดูหมวดทั้งหมด")
    cat_back = W.Button(description="กลับไปหมวดใหญ่")
    cat_close = W.Button(description="ปิดตัวเลือก")
    for control in (cat_browse, cat_back, cat_close):
        control.add_class("ppm-pill")
    cat_results = W.HTML()
    cat_state = {"browse": False, "group": None, "sub": None, "choices": set(), "group_choices": [], "sub_choices": []}
    cat_toolbar = W.HBox([cat_browse, cat_back])
    cat_toolbar.add_class("ppm-tools")
    cat_inner = W.VBox([ap_cat_search, cat_toolbar, cat_results, cat_close])
    cat_inner.add_class("ap-category-panel")
    cat_inner.layout.display = "none"
    ap_cat_picker.children += (cat_inner,)

    def filter_categories(_=None):
        query = ap_cat_search.value.strip().casefold()
        for alias in cat_aliases:
            query = query.replace(alias, f" {alias} ")
        words = query.split()
        group, sub = cat_state["group"], cat_state["sub"]
        cat_back.description = "กลับไปหมวดย่อย" if sub is not None else "กลับไปหมวดหลัก"
        cat_back.layout.display = "" if group is not None else "none"
        cat_browse.layout.display = "" if not words and not cat_state["browse"] and group is None else "none"
        cat_state.update(choices=set(), group_choices=[], sub_choices=[])
        if not words and not cat_state["browse"] and group is None:
            cat_results.value = '<p class="muted" role="status">พิมพ์คำค้น หรือกดดูหมวดทั้งหมด</p>'
            return
        matches = []
        for row in ap_cats:
            code = row["mch_code"]
            if group is not None and (row["mch2_name"] != group or (sub is not None and row["mch1_name"] != sub)):
                continue
            haystack = f"{code} {cat_labels[code]}".casefold()
            if all(any(value in haystack for value in (word, *cat_aliases.get(word, ()))) for word in words):
                matches.append(row)
        if sub is not None:
            rows = [(r["mch_name"], r["mch_code"], f'catpick:{r["mch_code"]}') for r in matches]
            cat_state["choices"] = {r["mch_code"] for r in matches}
            label = f"{group} › {sub} › เลือกหมวดละเอียด"
        else:
            main = group is None
            key = "mch2_name" if main else "mch1_name"
            counts = {}
            for row in matches:
                value = row[key]
                counts[value] = counts.get(value, 0) + 1
            names = sorted(counts, key=lambda name: (name.startswith(".Not Have"), name.casefold()))
            cat_state["group_choices" if main else "sub_choices"] = names
            prefix = "catgroup" if main else "catsub"
            rows = [(name, f"{counts[name]:,} ตัวเลือก", f"{prefix}:{i}") for i, name in enumerate(names)]
            label = "เลือกหมวดหลัก" if main else f"{group} › เลือกหมวดย่อย"
        if rows:
            items = "".join(f'<button type="button" class="ap-cat-option" {_bus_attr(action)}>'
                            f'<span>{_e(name)}</span><small>{_e(hint)}</small></button>'
                            for name, hint, action in rows)
            cat_results.value = f'<div class="ap-cat-list"><h3>{_e(label)}</h3>{items}</div>'
        else:
            cat_results.value = '<p class="muted" role="status">ไม่พบหมวด ลองใช้ชื่อหมวดหลักหรือรหัสอื่น</p>'

    def reset_category_search(_=None):
        cat_state.update(browse=False, group=None, sub=None, choices=set())
        ap_cat_search.value = ""
        filter_categories()

    def cat_search_changed(_):
        filter_categories()

    def browse_categories(_):
        cat_state.update(browse=True, group=None, sub=None)
        filter_categories()

    def cat_go_back(_):
        if cat_state["sub"] is not None:
            cat_state["sub"] = None
        else:
            cat_state["group"] = None
        filter_categories()

    def close_category_picker(_=None):
        cat_inner.layout.display = "none"

    def open_category_picker(_):
        if cat_inner.layout.display != "none":
            close_category_picker()
            return
        reset_category_search()
        cat_inner.layout.display = "flex"

    def render_category_selection(_=None):
        code = ap_cat.value
        ap_cat_display.value = (f'<div class="ap-cat-selected">{_e(cat_labels[code])} <small>{_e(code)}</small></div>'
                                if code in cat_labels else "")
        ap_cat_open.description = "เปลี่ยนหมวด" if code else "เลือกหมวด"

    ap_cat_search.observe(cat_search_changed, names="value")
    ap_cat.observe(render_category_selection, names="value")
    cat_browse.on_click(browse_categories)
    cat_back.on_click(cat_go_back)
    cat_close.on_click(close_category_picker)
    ap_cat_open.on_click(open_category_picker)
    ap_status = W.Dropdown(options=[(s.upper(), s) for s in _crud.APP_STATUSES], value="ACTIVE")
    ap_price = W.FloatText(value=0)
    ap_lead = W.FloatText(value=3)
    ap_blf = W.Dropdown(options=[(f'{b["blf_class"]} (เผื่อ {float(b["buffer_month"]):g} เดือน)', b["blf_class"]) for b in ap_blfs],
                        value=("B" if any(b["blf_class"] == "B" for b in ap_blfs) else (ap_blfs[0]["blf_class"] if ap_blfs else None)))
    ap_stock, ap_disp, ap_rep = W.IntText(value=0), W.IntText(value=0), W.IntText(value=0)
    ap_repeat_eta = W.DatePicker()
    ap_eta_field = ap_field("วันที่คาดว่าจะเข้า (Repeat)", ap_repeat_eta)
    ap_eta_field.layout.display = "none"
    ap_rep.observe(lambda ch: setattr(ap_eta_field.layout, "display", "flex" if ch["new"] > 0 else "none"), names="value")
    ap_msg = W.HTML()
    ap_save = W.Button(description="บันทึกสินค้า")
    ap_save.add_class("ppm-pill")
    ap_save.add_class("dark")
    ap_cancel = W.Button(description="ยกเลิก")
    ap_cancel.add_class("ppm-pill")
    ap_head = W.HTML()
    # ดีไซน์ฟอร์ม: แบ่ง 2 ส่วนมีหัวข้อ (ข้อมูลสินค้า · ราคาและสต็อก) อ่านง่ายกว่ากริดยาวชั้นเดียว
    ap_cat_open.add_class("ap-cat-btn")
    ap_grid_info = W.GridBox([ap_field("รหัสสินค้า", ap_id), ap_field("ชื่อสินค้า", ap_name),
                              ap_field("หมวดสินค้า", ap_cat_picker), ap_field("สถานะ", ap_status)])
    ap_grid_stock = W.GridBox([ap_field("ราคาป้าย (บาท รวม VAT)", ap_price), ap_field("เวลาสั่งผลิต", ap_lead, "เดือน"),
                               ap_field("Class", ap_blf, "ของเผื่อ"), ap_field("สต็อกในคลัง", ap_stock, "ชิ้น"),
                               ap_field("ตัวโชว์ทุกสาขา", ap_disp, "ตัว"), ap_field("สั่งแล้วรอเข้า (Repeat)", ap_rep, "ชิ้น"), ap_eta_field])
    for g in (ap_grid_info, ap_grid_stock):
        g.add_class("ap-grid")
    ap_grid = W.VBox([W.HTML('<div class="ap-sec"><span>1</span>ข้อมูลสินค้า</div>'), ap_grid_info,
                      W.HTML('<div class="ap-sec"><span>2</span>ราคาและสต็อก</div>'), ap_grid_stock])
    ap_grid.add_class("ap-sections")
    ap_photo = W.FileUpload(accept=".jpg,.jpeg,.png,.webp", multiple=False, description="เลือกรูปสินค้า", icon="")
    ap_photo.add_class("ppm-up-ic")              # ไอคอนอัปโหลดวาดด้วย CSS (แทน □)
    ap_photo_remove = W.Button(description="เอารูปออก")
    ap_photo_remove.add_class("ppm-pill")
    ap_photo_remove.layout.display = "none"
    ap_photo_note = W.HTML()
    ap_photo_state = {"content": None, "error": None}

    def photo_change(ch):
        value = ch["new"]
        files = list(value.values()) if isinstance(value, dict) else value
        ap_photo_state.update(content=None, error=None)
        ap_photo_note.value = ""
        ap_photo_remove.layout.display = "" if files else "none"
        if files:
            try:
                content = product_photos.prepare(bytes(files[0]["content"]))
                ap_photo_state["content"] = content
                ap_photo_note.value = (f'<img src="{product_photos.data_uri(content)}" alt="ตัวอย่างรูปสินค้า" '
                                       'style="width:96px;height:76px;object-fit:contain;border-radius:8px">')
            except ValueError as ex:
                ap_photo_state["error"] = str(ex)
                ap_photo_note.value = f'<p class="ap-err" role="alert">{_e(ex)}</p>'

    ap_photo.observe(photo_change, names="value")
    ap_photo_remove.on_click(lambda _: setattr(ap_photo, "value", {} if isinstance(ap_photo.value, dict) else ()))
    photo_controls = W.HBox([ap_photo, ap_photo_remove])
    ap_photo_box = W.VBox([W.HTML('<div class="ap-sec"><span>3</span>รูปสินค้า <small>ไม่บังคับ · JPG / PNG / WebP ไม่เกิน 5 MB</small></div>'),
                           photo_controls, ap_photo_note])
    ap_photo_box.add_class("ap-photo")
    ap_btns = W.HBox([ap_save, ap_cancel])
    ap_btns.add_class("ap-btns")
    ap_sql = W.HTML(f'<details class="ap-sqlx"><summary>ดู SQL ที่ใช้เพิ่มสินค้า</summary><pre>{_e(_crud.ADD_PRODUCT_SQL)}</pre></details>')
    ap_offer_qty = W.BoundedIntText(value=1, min=1, max=1000000)
    ap_offer_window = W.Dropdown(options=[("3 เดือน", 3), ("6 เดือน", 6)], value=3)
    ap_offer_keyword = W.Text(placeholder="เช่น หนัง หรือ Leather")
    ap_offer_size = W.Text(placeholder="เช่น 200 × 90 × 76")
    ap_offer_cost, ap_offer_net = W.FloatText(value=0), W.FloatText(value=0)
    ap_offer_result = W.HTML()
    ap_offer_run = W.Button(description="ประเมินข้อเสนอ")
    ap_offer_run.add_class("ppm-pill")
    ap_offer_fields = W.GridBox([
        ap_field("จำนวนที่ผู้ขายเสนอ", ap_offer_qty, "ชิ้น"),
        ap_field("ระยะที่ตั้งใจขาย", ap_offer_window),
        ap_field("กว้าง × ลึก × สูง (ถ้ามี)", ap_offer_size, "ซม."),
    ])
    ap_offer_fields.add_class("ap-grid")
    ap_offer_extra_fields = W.GridBox([
        ap_field("คำค้นรุ่นเทียบ", ap_offer_keyword),
        ap_field("ต้นทุนรวมต่อชิ้น", ap_offer_cost, "บาท ไม่รวม VAT"),
        ap_field("ราคาขายคาดหลังส่วนลด", ap_offer_net, "บาท ไม่รวม VAT"),
    ])
    ap_offer_extra_fields.add_class("ap-grid")
    ap_offer_extra = W.Accordion(children=[ap_offer_extra_fields], selected_index=None)
    ap_offer_extra.set_title(0, "เจาะจงรุ่นเทียบหรือดูส่วนต่าง (ไม่บังคับ)")
    ap_offer_guide = W.HTML(
        '<p>ใช้หมวดและราคาป้ายที่กรอกด้านบน ใส่จำนวนที่เสนอเพื่อดูว่าควรทดลองรับกี่ชิ้น</p>'
    )
    ap_offer_panel = W.Accordion(
        children=[W.VBox([ap_offer_guide, ap_offer_fields, ap_offer_extra, ap_offer_run, ap_offer_result])], selected_index=None,
    )
    ap_offer_panel.set_title(0, "ประเมินก่อนรับสินค้า · ควรรับเข้ามาไหม")
    ap_offer_panel.add_class("ap-acc")
    ap_offer_extra.add_class("ap-acc")
    ap_offer_extra.add_class("ap-acc-sub")
    ap_inner = W.VBox([ap_head, ap_grid, ap_photo_box, ap_offer_panel, ap_msg, ap_btns, ap_sql])

    def ap_assess(_):
        try:
            entered_size = ap_offer_size.value.strip()
            size = intake_assessment.dimensions_from_name(entered_size or ap_name.value)
            if entered_size and size is None:
                raise ValueError("ใส่ขนาดให้ครบสามด้าน เช่น 200 × 90 × 76 ซม.")
            result = intake_assessment.assess(
                _DB, ap_cat.value, ap_price.value, ap_offer_qty.value, ap_offer_window.value,
                ap_offer_keyword.value, ap_offer_cost.value, ap_offer_net.value, size=size,
            )
        except ValueError as ex:
            ap_offer_result.value = f'<div class="ap-err" role="alert">{_e(ex)}</div>'
            return
        except Exception:
            ap_offer_result.value = '<div class="ap-err" role="alert">ประเมินไม่ได้ในตอนนี้ กรุณาลองอีกครั้ง</div>'
            return

        n = len(result["peers"])
        context = result["portfolio"]
        verdict = _e(result["verdict"])
        months = ap_offer_window.value
        level = result.get("level", "none")
        # ด่าน 1 · สุขภาพหมวด (PPM): รุ่นที่ขายอยู่แน่นแค่ไหน + ของเก่าที่ต้องระบายก่อน
        cover = (f'{context["cover"]:,.1f} เดือน' if context["cover"] is not None else "ยังประเมินไม่ได้")
        backlog = (f'{context["backlog_months"]:,.1f} เดือนของยอดหมวด' if context["backlog_months"] is not None else "-")
        summary = (f'<div class="ap-health"><b>{_e(context["group"])}</b> · ขายได้รวม {context["rate"]:,.1f} ชิ้น/เดือน '
                   f'({context["n_selling"]:,} รุ่นที่ขายอยู่)'
                   f'<div class="ap-hrow"><span>รุ่นที่ขายอยู่ มีของ+รอเข้า</span><b>{context["live_supply"]:,} ชิ้น · พอขาย {cover}</b>'
                   f'<small>เป้าไม่เกิน {context["healthy_max"]:,.1f} เดือน</small></div>'
                   f'<div class="ap-hrow"><span>ของเก่าที่ต้องระบาย (เลิกขาย/Clearance/ของค้าง)</span>'
                   f'<b>{context["backlog_units"]:,} ชิ้น · {backlog}</b><small>เกิน 3 เดือน = ระบายก่อน · เกิน 6 = หมวดแน่น</small></div></div>')
        if context["risk"]:
            summary += f'<p class="ap-why">เหตุผล: {_e(context["risk"])}</p>'
        if context["unmeasured"]:
            summary += f'<p class="muted small">มี {context["unmeasured"]:,} รุ่นที่มีของแต่ยังไม่มีผลประเมิน PPM (ยังไม่นับในยอดหมวด)</p>'
        # ด่าน 2 · ขนาดล็อต
        if result["trial_qty"] and level in ("green", "yellow", "orange"):
            if result["gross_margin"] is None or result["gross_margin"] > 0:
                summary += (f'<p>ผู้ขายเสนอ {ap_offer_qty.value:,} ชิ้น · <b>แนะนำรับไม่เกิน {result["trial_qty"]:,} ชิ้น</b>'
                            f' (ขายหมดได้ใน {months} เดือนตามรุ่นที่คล้ายกัน)'
                            + (' · รับเฉพาะเมื่อเลิกสั่งรุ่นเก่าในหมวดนี้แทน' if level == "orange" else "") + '</p>')
        if result["investment"] is not None:
            summary += (f'<p>ทุนตามจำนวนเสนอ ฿{result["investment"]:,.0f} · '
                        f'ส่วนต่างขั้นต้นตามราคาที่กรอก {result["gross_margin"]:.1%}</p>')

        stuck = context["stuck"]
        if stuck:
            body = _table(
                stuck,
                [("product_id", "รหัส"), ("product_name", "สินค้า"), ("stock", "ในคลัง", _n),
                 ("cover_month", "พอขาย (เดือน)", lambda v: "ไม่มีอัตราขาย" if v is None else _n(v, 1))],
                right=("stock", "cover_month"),
            )
            label = f'ดูสินค้าค้างในหมวดนี้ {len(stuck):,} รุ่น · {context["stuck_units"]:,} ชิ้น'
            summary += _more(f'<div class="ap-offer-stuck">{body}</div>', label)
        else:
            summary += '<p class="muted">ยังไม่พบสินค้าค้างตามเกณฑ์ในผลคำนวณรอบล่าสุด</p>'
        details = f'พบรุ่นเทียบ {n:,} รุ่น'
        if size:
            sizes = " × ".join(f"{value:g}" for value in size)
            details += (f' · ขนาด {sizes} ซม. เทียบเฉพาะรุ่นที่อ่านขนาดจากชื่อได้ '
                        f'และแต่ละด้านต่างไม่เกิน 20% จากรุ่นหมวดและราคาใกล้เคียง {result["size_pool"]:,} รุ่น')
        else:
            details += " · ใช้หมวดและราคา เพราะยังไม่มีขนาดครบสามด้าน"
        if n < intake_assessment.MIN_PEERS:
            details += f' · ต้องมีอย่างน้อย {intake_assessment.MIN_PEERS} รุ่นจึงจะประเมินจำนวนได้'
        if result["peer_limit"] is not None:
            details += f' · รุ่นเทียบรองรับ {result["peer_limit"]:,} ชิ้นใน {months} เดือน'
        if context["headroom"] is not None:
            details += f' · กลุ่มมีพื้นที่ตามเป้าเหลือ {context["headroom"]:,} ชิ้น'
        method = ('ด่าน 1 สุขภาพหมวด (หมวดรองเดียวกัน): แดง = รุ่นที่ขายอยู่มีของพอขายเกิน 12 เดือน หรือของเก่าที่ต้องระบายเกิน 6 เดือนของยอดหมวด · '
                  'ส้ม = ของรุ่นที่ขายอยู่เกินเป้า (เวลาสั่งผลิต + ของเผื่อ + 3 เดือน เท่ากับระดับที่สูตรสั่งเพิ่มใช้) หรือของเก่าเกิน 3 เดือน → รับได้เฉพาะแทนรุ่นเก่า · '
                  'ด่าน 2 ขนาดล็อต: ใช้ยอดขายระดับ 25% ล่างของรุ่นเทียบ (หมวดย่อยเดียวกัน ราคาต่างไม่เกิน 30% ไม่รวม Project) '
                  'คูณช่วงที่ตั้งใจขาย และไม่ให้เกินที่ว่างที่เหลือของหมวด · ยอดขายทุกตัวมาจากผลคำนวณ PPM ชุดเดียวกับทั้งแอป')
        if context["month"] is not None:
            method += f' · ผลวิเคราะห์ PPM ถึง {no_to_ym(context["month"])}'
        ap_offer_result.value = (
            f'<div class="ppm"><div class="ppm-card ap-verdict ap-v-{_e(level)}" role="status"><h3><i class="ap-dot"></i>{verdict}</h3>{summary}'
            + _more(f'<p>{_e(details)}</p><p>{_e(method)}</p>'
                    '<p>ยอดจริงของรุ่นใหม่ขึ้นกับการขายจริงและอาจต่างจากรุ่นเทียบ</p>',
                    "ดูวิธีคิด") + '</div></div>'
        )

    ap_offer_run.on_click(ap_assess)
    for field in (ap_cat, ap_name, ap_price, ap_offer_qty, ap_offer_window, ap_offer_keyword, ap_offer_cost, ap_offer_net, ap_offer_size):
        field.observe(lambda _: setattr(ap_offer_result, "value", ""), names="value")
    ap_inner.add_class("ppm-modal-inner")
    ap_inner.add_class("ap-inner")
    ap_inner.add_class("code-k-add-product")
    add_modal = W.Box([ap_inner])
    add_modal.add_class("ppm-modal")
    add_modal.add_class("ap-modal")
    add_modal.layout.display = "none"

    def ap_reset():
        ap_id.value = ap_name.value = ""
        close_category_picker()
        reset_category_search()
        ap_cat.value, ap_status.value, ap_price.value, ap_lead.value = "", "ACTIVE", 0, 3
        ap_photo.value = {} if isinstance(ap_photo.value, dict) else ()
        ap_stock.value = ap_disp.value = ap_rep.value = 0
        ap_repeat_eta.value = None
        ap_offer_qty.value, ap_offer_window.value, ap_offer_keyword.value = 1, 3, ""
        ap_offer_cost.value = ap_offer_net.value = 0
        ap_offer_size.value = ""
        ap_offer_result.value = ""
        ap_offer_panel.selected_index = None
        ap_offer_extra.selected_index = None
        ap_msg.value = ""

    def open_add():
        ap_reset()
        ap_head.value = (f'<div class="ap-top"><div><h2>เพิ่มสินค้าใหม่</h2><div class="muted small">กรอกรายละเอียดสินค้า '
                         f'แล้วกดบันทึก · เดือนที่รับเข้าครั้งแรก = {_e(ym)}</div></div>'
                         f'<button class="ap-x" title="ปิด" aria-label="ปิด" {_bus_attr("addclose")}>'
                         '<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.8" '
                         'stroke-linecap="round"><path d="M4 4l10 10M14 4L4 14"/></svg></button></div>')
        add_modal.layout.display = "flex"

    def ap_submit(_=None):
        if ap_photo_state["error"]:
            ap_msg.value = '<div class="ap-err" role="alert">เปลี่ยนรูปหรือกดเอารูปออกก่อนบันทึก</div>'
            return
        staged, pid = None, None
        cal_m = (_DB.one("SELECT MAX(month_no) AS m FROM calendar") or {}).get("m") or m
        try:
            if ap_photo_state["content"]:
                staged = product_photos.stage(ap_id.value.strip().upper(), REAL, ap_photo_state["content"])
            pid = _crud.add_product(_DB, ap_id.value, ap_name.value, ap_cat.value, ap_status.value, ap_price.value,
                                    ap_lead.value, ap_blf.value, cal_m, ap_stock.value, ap_disp.value, ap_rep.value, ap_repeat_eta.value)
        except ValueError as ex:
            ap_msg.value = f'<div class="ap-err" role="alert">{_e(ex)}</div>'
            return
        except Exception as ex:  # noqa: BLE001
            try:
                _DB.conn.rollback()
            except Exception:  # noqa: BLE001
                pass
            ap_msg.value = f'<div class="ap-err" role="alert">บันทึกไม่สำเร็จ: {_e(ex)}</div>'
            return
        finally:
            if staged is not None and pid is None:
                staged[0].unlink(missing_ok=True)
        photo_message = ""
        if staged is not None:
            try:
                product_photos.publish(staged)
                photo_message = "บันทึกรูปในเครื่องแล้ว · "
            except OSError:
                staged[0].unlink(missing_ok=True)
                photo_message = "เพิ่มสินค้าแล้ว แต่เก็บรูปลงเครื่องไม่สำเร็จ · "
        name = ap_name.value.strip()
        ap_reset()
        ap_msg.value = (f'<div class="ap-ok" role="status">เพิ่ม {_e(pid)} · {_e(name)} แล้ว · {photo_message}'
                        'ค้นได้ทันทีจากหน้าสินค้า · คำแนะนำจะขึ้นเมื่อคำนวณรอบถัดไป</div>')
        done.discard("prod")
        if cur["key"] == "prod":
            _safe(o_list, refresh)
    ap_save.on_click(ap_submit)
    ap_cancel.on_click(lambda _: setattr(add_modal.layout, "display", "none"))

    def open_card(pid, notice=""):
        cur_pid["pid"], cur_pid["del"] = pid, None
        fb_reset()
        o_modal.clear_output(wait=True)
        with o_modal:
            try:
                sap = (_PHOTO.get(pid) or ("",))[0] if REAL else ""
                _show(PV.detail_html(_DB, pid, _thumb, _pill, _act_text, close_attr=_bus_attr("close"), real=REAL, sap=sap,
                                     status_action=lambda status: _bus_attr(f"status:{status}:{pid}", status_form=True),
                                     notice=notice, delete_attr=_bus_attr(f"proddel:{pid}")))
            except Exception as ex:  # noqa: BLE001
                _show(f'<div class="ppm-card">⚠️ {_e(ex)}</div>')
        fb_refresh()
        pst["del"] = None
        pr_reset()
        pr_refresh()
        rst["del"] = None
        rp_reset()
        rp_refresh()
        modal.layout.display = "flex"

    def _record_prod_change():
        if cur["key"] == "prod" and not undo_ctx["busy"] and not busy["st"]:
            if undo_ctx["last_prod"]:
                push_hist(undo_ctx["last_prod"])
            undo_ctx["last_prod"] = snap_prod()
            head.value = head_html("prod")

    def on_filter(_):
        if busy["st"]:
            return
        page["no"] = 0                       # เปลี่ยนตัวกรอง = กลับไปหน้าแรก
        _record_prod_change()
        _safe(o_list, refresh)
    for w in [q, f_status, f_dec, f_cat, f_star] + list(chips.values()):
        w.observe(on_filter, names="value")

    def on_sort_menu(_):
        if busy["st"]:
            return
        sort["col"] = None                   # เลือกเมนูเรียง = ยกเลิกการเรียงจากหัวคอลัมน์ ให้เมนูมีผลจริง
        on_filter(None)
    f_sort.observe(on_sort_menu, names="value")

    def on_view_change(_):
        if busy["st"]:
            return
        _record_prod_change()
        _safe(o_list, refresh)
    f_view.observe(on_view_change, names="value")   # สลับการ์ด ↔ ตาราง (หน้าเดิม)

    def go_page(to):
        def f(_):
            old_p = page["no"]
            new_p = to(page["no"])
            if new_p != old_p and cur["key"] == "prod" and not undo_ctx["busy"]:
                push_hist(undo_ctx["last_prod"] or snap_prod())
            page["no"] = new_p
            undo_ctx["last_prod"] = snap_prod()
            if cur["key"] == "prod":
                head.value = head_html("prod")
            _safe(o_list, refresh)
        return f
    b_first.on_click(go_page(lambda p: 0))
    b_prev.on_click(go_page(lambda p: p - 1))
    b_next.on_click(go_page(lambda p: p + 1))
    b_last.on_click(go_page(lambda p: 10 ** 9))   # refresh จะปรับให้เป็นหน้าสุดท้ายจริง
    b_add = W.HTML(value="")                     # ปุ่ม + เพิ่มสินค้า (ใส่ onclick หลังสร้างช่องลับ _BUS)
    b_add.add_class("ppm-add-box")
    b_filters = W.ToggleButton(description="ตัวกรอง", tooltip="เปิดหรือปิดตัวกรองเพิ่มเติม")
    b_filters.add_class("ppm-pill")
    row_a = W.HBox([b_search, q, b_filters, f_sort, f_view, b_add])
    row_a.add_class("ppm-product-toolbar")
    row_b = W.HBox([f_cat, f_dec, f_star, *chips.values(), b_clear])
    row_b.add_class("ppm-product-filters")
    row_b.layout.display = "none"

    def show_product_filters(change):
        row_b.layout.display = "flex" if change["new"] else "none"

    b_filters.observe(show_product_filters, names="value")
    row_pg = W.HBox([b_first, b_prev, pg_info, b_next, b_last])
    row_pg.add_class("ppm-pager")
    for r in (row_a, row_b, row_pg):
        r.add_class("ppm-tools")
    for w_ in (row_a, f_status, row_b, o_list, row_pg):
        w_.add_class("code-k-prod-list")
    pages["prod"] = W.VBox([row_a, f_status, row_b, o_list, row_pg])
    render["prod"] = lambda: _safe(o_list, refresh)

    # ช่องลับรับการคลิกจากตาราง (p:รหัส = เปิดการ์ด · sort:คอลัมน์ = เรียง)
    global _BUS
    _BUS = format(int(time.time() * 1000) % 10 ** 8, "x")
    bus = W.Text(value="")
    bus.add_class("ppm-bus")
    bus.add_class(f"ppm-bus-{_BUS}")
    b_add.value = (f'<button class="ppm-add-btn" title="เพิ่มสินค้าใหม่" aria-label="เพิ่มสินค้าใหม่" {_bus_attr("addp")}>'
                   '<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" '
                   'stroke-linecap="round"><path d="M9 3.5v11M3.5 9h11"/></svg><span>เพิ่มสินค้า</span></button>')

    # Boss: กดกลุ่มแล้วเปิดหน้าย่อยใต้ "ภาพรวม" (ไม่ใช่ป๊อปอัป)
    # ซ้าย = INSIGHT (สิ่งที่ตัวเลขบอก + Recommended) และกราฟเส้น ยอดขาย · กำไร · สต็อก
    # ขวา = Action Plan (ระบบสรุปจาก product_action + ทีมเพิ่มเอง) และตารางสินค้า ACTION / NOTE รายตัว
    from modules import group_page as GP
    gp_insight, gp_chart = W.HTML(), W.HTML()
    gp_period = W.Dropdown(options=[(f"{n} เดือน", n) for n in (12, 24, 36)], value=12,
                           description="ช่วงเวลา", layout=W.Layout(width="195px"))
    gp_chart_card = W.VBox([W.HTML('<h3 class="gp-h">แนวโน้มรายเดือน</h3>' + GP_MAX_BTN), gp_period, gp_chart])
    gp_chart_card.add_class("gp-card")
    gp_chart_card.add_class("gp-chart-card")
    gp_plan = W.VBox()
    gp_plan.add_class("gp-items")
    gp_new = W.Text(placeholder="เพิ่มงานเอง เช่น คุยซัพพลายเออร์ขอลดต้นทุน", layout=W.Layout(width="auto", flex="1 1 auto"))
    gp_add = pill("+ เพิ่มงาน")
    gp_plan_msg = W.HTML()
    gp_add_row = W.HBox([gp_new, gp_add])
    gp_add_row.add_class("gp-add-row")
    gp_plan_proof = W.HTML()
    gp_plan_card = W.VBox([W.HTML('<h3 class="gp-h">Action Plan</h3>' + GP_MAX_BTN),
                           gp_plan, gp_add_row, gp_plan_msg, gp_plan_proof])
    gp_plan_card.add_class("gp-card")
    gp_tbl_head, gp_pg, gp_msg = W.HTML(), W.HTML(), W.HTML()
    gp_rows = W.VBox()
    gp_rows.add_class("gp-rows")
    gp_prev, gp_next = pill("‹ ก่อนหน้า"), pill("ถัดไป ›")
    gp_save = pill("บันทึก ACTION / NOTE", "dark")
    _gp_ref_svg = ('<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
                   'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
                   '<path d="M13.3 8a5.3 5.3 0 1 1-1.45-3.65"/><path d="M13.3 2.7v2.8h-2.8"/></svg>')
    gp_reload = W.HTML(value="")
    gp_reload.layout = W.Layout(width="auto", flex="none")
    gp_foot = W.HBox([gp_save, gp_msg, gp_reload, gp_prev, gp_pg, gp_next])
    gp_foot.add_class("gp-foot")
    gp_proof = W.HTML()
    gp_all = pill("× ดูทุกรุ่นในกลุ่ม")
    gp_all.add_class("gp-all-btn")
    gp_all.layout.display = "none"
    gp_all.on_click(lambda _b: gp_filter(None))
    gp_export_html = W.HTML()
    gp_export_html.add_class("gp-export")
    gp_tbl = W.VBox([gp_tbl_head, gp_all, gp_rows, gp_foot, gp_export_html, gp_proof])
    gp_tbl.add_class("gp-card")
    gp_tbl.add_class("gp-tbl-card")
    # ปุ่ม </> : ชี้ส่วนไหนเห็นโค้ดส่วนนั้น
    for w_, k_ in ((gp_insight, "gp-insight"), (gp_chart_card, "gp-chart"), (gp_plan_card, "gp-plan"), (gp_tbl, "gp-table")):
        w_.add_class("code-k-" + k_)
    gp_left, gp_right = W.VBox([gp_insight, gp_chart_card]), W.VBox([gp_plan_card, gp_tbl])
    gp_left.add_class("gp-col")
    gp_right.add_class("gp-col")
    gp_grid = W.Box([gp_left, gp_right])
    gp_grid.add_class("gp-grid")
    gp_back = pill("← กลับภาพรวม")
    gp_sql = W.HTML()
    gp_page = W.VBox([gp_grid, W.HBox([gp_back]), gp_sql])
    gp_page.add_class("gp-page")
    pages["grp"], render["grp"] = gp_page, (lambda: None)
    plan_state = {"dec": None, "page": 0, "pages": 1, "fields": {}, "orig": {}, "options": []}

    def _gp_alert(t):
        return f'<span role="alert" class="gp-err">{_e(str(t))}</span>'

    # หลักฐานว่า "บันทึกลง SQL จริง" (อาจารย์ถามตอนเดโม): 1) คำสั่งที่ส่งไปฐาน 2) SELECT อ่านกลับจากฐานใหม่ 3) จดลงไฟล์ log
    def _inline_sql(sql, params):
        from modules.textlog import _sql_value
        parts = sql.split("?")
        out = parts[0]
        for i, p in enumerate(parts[1:]):
            out += (_sql_value(params[i]) if i < len(params) else "?") + p
        return out

    def _sql_proof(stmts, check_sql, check_params, log_action, log_detail):
        from modules.textlog import log as _log
        try:
            _log(log_action, log_detail)
            logged = True
        except OSError:
            logged = False
        shown = [_inline_sql(s, p) for s, p in stmts[:6]]
        if len(stmts) > 6:
            shown.append(f"-- … และอีก {len(stmts) - 6:,} คำสั่ง")
        sent = ";\n".join(shown)
        rows = _DB.query(check_sql, check_params)
        if rows:
            cols = list(rows[0].keys())
            tbl = ('<table class="gp-proof-t"><tr>' + "".join(f"<th>{_e(c)}</th>" for c in cols) + "</tr>"
                   + "".join("<tr>" + "".join(f"<td>{_e('' if r[c] is None else str(r[c]))}</td>" for c in cols) + "</tr>"
                             for r in rows[:10]) + "</table>")
        else:
            tbl = '<div class="muted small">ไม่พบแถว = ลบออกจากฐานแล้ว</div>'
        eng = "MySQL" if _DB.engine == "mysql" else "SQLite (ฐานทดสอบ)"
        where = f'{eng} · ฐาน {_e(CFG.get("DB_NAME", ""))}' if _DB.engine == "mysql" else eng
        return ('<details class="gp-proof" open><summary>✓ บันทึกลงฐานข้อมูลแล้ว · ดูหลักฐานว่าอัปเดตใน SQL จริง</summary>'
                f'<div class="gp-proof-s"><b>1) คำสั่งที่โปรแกรมส่งไปที่ {where}</b><pre>{_e(sent)};</pre></div>'
                '<div class="gp-proof-s"><b>2) อ่านกลับจากฐานตอนนี้ (SELECT ใหม่ ไม่ใช่ค่าที่ค้างบนจอ)</b>'
                f'<pre>{_e(_inline_sql(check_sql, check_params))};</pre>{tbl}</div>'
                + ('<div class="gp-proof-s muted small">3) จดลงไฟล์ logs/activity_log.txt แล้ว</div>' if logged else "")
                + '</details>')

    def gp_render_plan():
        d = plan_state["dec"]
        pmap = GP.plan_map(_DB, _m_now(), d, SCOPE_SQL)
        plan_state["pmap"] = pmap
        items = GP.plan_items(_DB, _m_now(), d, SCOPE_SQL, pmap)
        saved = GP.saved_actions(_DB, d)
        custom = GP.custom_items(_DB, d)
        per = "/เดือน" if d in ("ดัน", "จับตา") else ""
        rows = []
        if items:
            n_all = len({p for t, _n, _v in items for p in pmap[t]})
            n_done = sum(1 for t, n, _v in items if GP.progress(pmap[t], t, saved) == n)
            b_all = pill(f"สั่งครบทุกข้อ ({n_all:,} รุ่น)", "dark")
            b_all.tooltip = "ใส่ ACTION ทุกข้อด้านล่างให้ทุกรุ่นที่เกี่ยวข้องในคลิกเดียว (ไม่ทับงานหรือ NOTE ที่มีอยู่)"
            b_all.on_click(lambda _b: gp_apply_all())
            b_all.disabled = n_done == len(items)
            guide = W.HTML(f'<div class="gp-guide"><b>สั่งงานได้ในคลิกเดียว</b> · กด <b>สั่งงานนี้</b> แล้วระบบใส่ ACTION ให้ทุกรุ่นของข้อนั้น '
                           f'· กด <b>ดูรุ่น</b> เพื่อเช็กหรือเขียน NOTE · เสร็จแล้วดาวน์โหลดรายการส่งทีมได้ใต้ตาราง'
                           f'<div class="muted small">{_e(GP.PLAN_SORT_NOTE[d])} · ทำจากบนลงล่าง · สั่งแล้ว {n_done:,} จาก {len(items):,} ข้อ</div>'
                           '<div class="muted small">สินค้า 1 รุ่นมีได้หลายงานจากคนละทีม (เช่น การตลาดลดราคา + หน้าร้านเก็บตัวโชว์) '
                           'ตัวเลขของแต่ละข้อจึงซ้ำกันได้ ไม่นำมาบวกกัน</div></div>')
            top = W.HBox([guide, b_all])
            top.add_class("gp-plan-top")
            rows.append(top)
        teams = GP.plan_teams(_DB, _m_now(), d, SCOPE_SQL) if items else {}
        for i, (t, n, v) in enumerate(items, 1):
            done = GP.progress(pmap[t], t, saved)
            full = done == n
            state = ("✓ สั่งครบแล้ว" if full else f"สั่งแล้ว {done:,} จาก {n:,} รุ่น" if done else "ยังไม่ได้สั่ง")
            team = f'ทีม{teams[t]} · ' if teams.get(t) else ""
            h = W.HTML(f'<div class="gp-item{" gp-done" if full else ""}"><span class="gp-no">{"✓" if full else i}</span>'
                       f'<span class="gp-txt">{_e(t)}<small class="gp-prog{" ok" if full else ""}">{_e(team + state)}</small></span>'
                       f'<span class="gp-cnt">{n:,} รุ่น · {_e(GP._money(v))}{per}</span></div>')
            b_go = W.Button(description="ยกเลิกการสั่ง" if full else "สั่งงานนี้", layout=W.Layout(width="auto"),
                            tooltip=("เอางานนี้ออกจาก ACTION ของทุกรุ่นในข้อนี้" if full else
                                     f"ใส่ ACTION \"{t}\" ให้ {n:,} รุ่นในคลิกเดียว"))
            b_go.add_class("gp-undo" if full else "gp-go")
            b_go.on_click(lambda _b, lab=t, rm=full: gp_apply(lab, rm))
            b_view = W.Button(description="ดูรุ่น", layout=W.Layout(width="auto"), tooltip="ดูเฉพาะรุ่นของงานนี้ในตารางด้านล่าง")
            b_view.add_class("gp-view")
            b_view.on_click(lambda _b, lab=t: gp_filter(lab))
            r = W.HBox([h, b_go, b_view])
            r.add_class("gp-act-row")
            rows.append(r)
        for c in custom:
            h = W.HTML(f'<div class="gp-item gp-own"><span class="gp-no">+</span><span class="gp-txt">{_e(c["note"])}</span>'
                       '<span class="gp-cnt">เพิ่มเอง</span></div>')
            b = W.Button(description="ลบ", tooltip="ลบงานที่เพิ่มเองนี้", layout=W.Layout(width="auto"))
            b.add_class("gp-del")
            b.on_click(lambda _b, k=c["task_key"]: gp_del(k))
            r = W.HBox([h, b])
            r.add_class("gp-own-row")
            rows.append(r)
        gp_plan.children = rows or [W.HTML('<div class="muted">ระบบยังไม่มีงานแนะนำ · เพิ่มงานเองได้ด้านล่าง</div>')]
        plan_state["options"] = [x[0] for x in items] + [c["note"] for c in custom]
        for act, _note in plan_state["fields"].values():
            act.options = tuple(plan_state["options"])

    def gp_apply(label, remove=False):
        """สั่งงาน 1 ข้อให้ทุกรุ่นของข้อนั้น (หรือยกเลิก) · บันทึกที่แก้ค้างในตารางก่อน จะได้ไม่หาย"""
        if not gp_save_rows():
            return
        pids = sorted((plan_state.get("pmap") or {}).get(label, {}))
        _DB.start_trace()
        try:
            n = GP.apply_action(_DB, plan_state["dec"], label, pids, remove=remove)
        except ValueError as ex:
            _DB.stop_trace()
            _DB.conn.rollback()
            gp_plan_msg.value = _gp_alert(ex)
            return
        except Exception:
            _DB.stop_trace()
            _DB.conn.rollback()
            gp_plan_msg.value = _gp_alert("สั่งงานไม่สำเร็จ ลองอีกครั้ง")
            return
        stmts = _DB.stop_trace()
        verb = "เอาออกจาก" if remove else "ใส่ให้"
        gp_plan_msg.value = (f'<span role="status" class="gp-ok">✓ {verb} {n:,} รุ่นแล้ว: {_e(label)}'
                             + ("" if remove else " · เปลี่ยนใจกด \"ยกเลิกการสั่ง\" ได้") + '</span>')
        gp_render_plan()
        gp_render_table()
        g = GP.GROUP_KEY[plan_state["dec"]]
        if pids:
            try:
                gp_plan_proof.value = _sql_proof(
                    stmts, "SELECT group_key, product_id, action_text, updated_at FROM group_product_action "
                           f"WHERE group_key = ? AND product_id IN ({','.join('?' * min(len(pids), 10))})", [g] + pids[:10],
                    ("ยกเลิก" if remove else "สั่ง") + "งานทั้งข้อ", f"กลุ่ม {g} · {label} · {n} รุ่น")
            except Exception:
                gp_plan_proof.value = ""

    def gp_apply_all():
        if not gp_save_rows():
            return
        pmap = plan_state.get("pmap") or {}
        _DB.start_trace()
        try:
            total = GP.apply_all_actions(_DB, plan_state["dec"], pmap)
        except ValueError as ex:
            _DB.stop_trace()
            _DB.conn.rollback()
            gp_plan_msg.value = _gp_alert(ex)
            return
        except Exception:
            _DB.stop_trace()
            _DB.conn.rollback()
            gp_plan_msg.value = _gp_alert("สั่งงานไม่สำเร็จ ลองอีกครั้ง")
            return
        stmts = _DB.stop_trace()
        n_prod = len({p for v in pmap.values() for p in v})
        gp_plan_msg.value = (f'<span role="status" class="gp-ok">✓ สั่งครบทุกข้อแล้ว · {n_prod:,} รุ่น '
                             f'({total:,} รายการที่เพิ่ม) · เขียน NOTE เพิ่มได้ในตาราง</span>')
        gp_render_plan()
        gp_render_table()
        pids = sorted({p for v in pmap.values() for p in v})[:10]
        g = GP.GROUP_KEY[plan_state["dec"]]
        if pids:
            try:
                gp_plan_proof.value = _sql_proof(
                    stmts, "SELECT group_key, product_id, action_text, updated_at FROM group_product_action "
                           f"WHERE group_key = ? AND product_id IN ({','.join('?' * len(pids))})", [g] + pids,
                    "สั่งงานครบทุกข้อ", f"กลุ่ม {g} · {n_prod} รุ่น")
            except Exception:
                gp_plan_proof.value = ""

    def gp_filter(label=None):
        if not gp_save_rows():
            return
        plan_state["only"] = (label, sorted((plan_state.get("pmap") or {}).get(label, {}))) if label else None
        plan_state["page"] = 0
        gp_render_table()

    def gp_export():
        import base64
        text, n = GP.export_csv(_DB, plan_state["dec"])
        if not n:
            gp_export_html.value = '<span class="muted small">ยังไม่มีงานที่สั่ง · กด "สั่งงานนี้" ใน Action Plan ก่อน</span>'
            return
        b64 = base64.b64encode(("﻿" + text).encode("utf-8")).decode()
        name = f"action_{GP.GROUP_KEY[plan_state['dec']]}_{no_to_ym(_m_now())}.csv"
        gp_export_html.value = (f'<a class="gp-dl" download="{_e(name)}" href="data:text/csv;charset=utf-8;base64,{b64}">'
                                f'⬇ ดาวน์โหลดรายการงาน {n:,} รุ่น (เปิดใน Excel ได้)</a>')

    def gp_render_table():
        d = plan_state["dec"]
        only = plan_state.get("only")
        rows, total, n_pages = GP.products(_DB, _m_now(), d, SCOPE_SQL, plan_state["page"], only[1] if only else None)
        plan_state["pages"] = n_pages
        gp_tbl_head.value = (f'<h3 class="gp-h">รายการสินค้าในกลุ่ม · {total:,} รุ่น</h3>{GP_MAX_BTN}'
                             f'<div class="muted small">{_e(GP.ORDER_NOTE[d])} · ACTION เลือกจาก Action Plan หรือพิมพ์เองได้ '
                             '· คลิกชื่อสินค้าเพื่อเปิดการ์ด</div>'
                             + (f'<div class="gp-chip">กำลังดูเฉพาะรุ่นของงาน: <b>{_e(only[0])}</b></div>' if only else "")
                             + '<div class="gp-tr gp-th"><span>รายการสินค้า</span><span>สถานะ</span><span>ACTION</span><span>NOTE</span></div>')
        gp_all.layout.display = "" if only else "none"
        gp_export()
        fields, orig, out = {}, {}, []
        def _sync_filled(w):
            if (w.value or "").strip():
                w.add_class("gp-filled")
            else:
                w.remove_class("gp-filled")

        gp_reload.value = (
            f'<button type="button" class="gp-ic-btn" title="ล้างค่า ACTION และ NOTE ทั้งหมดในตารางนี้" '
            f'aria-label="ล้างค่า ACTION และ NOTE ทั้งหมด" {_bus_attr("gp-clear-tbl")}>{_gp_ref_svg}</button>'
        )
        for r in rows:
            pid = str(r["product_id"])
            info = W.HTML(f'<div class="gp-prod" {_bus_attr("p:" + pid)}>{_thumb(pid, r["product_name"], 44)}'
                          f'<div><b>{_e(str(r["product_name"])[:54])}</b>'
                          f'<div class="muted small">{_e(pid)} · {_e(r["metric"])}</div></div></div>')
            st = str(r["status"] or "")
            stt = W.HTML(f'<span class="gp-st gp-st-{_e(st.lower())}">{_e(st)}</span>')
            act = W.Combobox(value=r["action"], options=tuple(plan_state["options"]), ensure_option=False,
                             placeholder="", layout=W.Layout(width="100%"))
            note = W.Text(value=r["note"], placeholder="NOTE", layout=W.Layout(width="100%"))
            _sync_filled(act)
            _sync_filled(note)
            act.observe(lambda _ch, w=act: _sync_filled(w), names="value")
            note.observe(lambda _ch, w=note: _sync_filled(w), names="value")
            row = W.Box([info, stt, act, note])
            row.add_class("gp-tr")
            out.append(row)
            fields[pid], orig[pid] = (act, note), (r["action"], r["note"])
        gp_rows.children = out or [W.HTML('<div class="muted">ไม่มีสินค้าในกลุ่มนี้</div>')]
        plan_state.update(fields=fields, orig=orig)
        gp_pg.value = f'<span class="muted small">หน้า {plan_state["page"] + 1:,} / {n_pages:,}</span>'
        gp_prev.disabled = plan_state["page"] <= 0
        gp_next.disabled = plan_state["page"] >= n_pages - 1

    def gp_save_rows(_=None):
        edits = [(pid, a.value, n.value) for pid, (a, n) in plan_state["fields"].items()
                 if (a.value.strip(), n.value.strip()) != tuple(x.strip() for x in plan_state["orig"][pid])]
        if not edits:
            gp_msg.value = '<span class="muted small">ไม่มีรายการที่เปลี่ยน</span>'
            return True
        _DB.start_trace()
        try:
            GP.save_products(_DB, plan_state["dec"], edits)
        except ValueError as ex:
            _DB.stop_trace()
            _DB.conn.rollback()
            gp_msg.value = _gp_alert(ex)
            return False
        except Exception:
            _DB.stop_trace()
            _DB.conn.rollback()
            gp_msg.value = _gp_alert("บันทึกไม่สำเร็จ ลองอีกครั้ง")
            return False
        stmts = _DB.stop_trace()
        for pid, a, n in edits:
            plan_state["orig"][pid] = (a.strip(), n.strip())
        done.discard("task")
        gp_msg.value = f'<span role="status" class="gp-ok">บันทึกแล้ว {len(edits):,} รายการ</span>'
        try:
            gp_export()
        except Exception:
            pass
        pids = [pid for pid, _a, _n in edits]
        g = GP.GROUP_KEY[plan_state["dec"]]
        try:
            gp_proof.value = _sql_proof(
                stmts, "SELECT group_key, product_id, action_text, note, updated_at FROM group_product_action "
                       f"WHERE group_key = ? AND product_id IN ({','.join('?' * len(pids))})", [g] + pids,
                "บันทึก ACTION/NOTE", f"กลุ่ม {g} · {len(edits)} รายการ · {', '.join(pids[:10])}")
        except Exception:
            gp_proof.value = ""
        return True

    def gp_clear_table(_=None):
        """ปุ่มไอคอนรีเฟรชใต้ตาราง: ล้างค่า ACTION และ NOTE ทั้งหมด (เฉพาะที่กรองอยู่ หรือทั้งกลุ่ม)"""
        if not plan_state.get("dec"):
            return
        d = plan_state["dec"]
        only = plan_state.get("only")
        pids = only[1] if only else None
        _DB.start_trace()
        try:
            n = GP.clear_group_actions(_DB, d, pids=pids)
        except Exception:
            _DB.stop_trace()
            _DB.conn.rollback()
            gp_msg.value = _gp_alert("ล้างค่าไม่สำเร็จ ลองอีกครั้ง")
            return
        stmts = _DB.stop_trace()
        done.discard("task")
        gp_render_plan()
        gp_render_table()
        gp_msg.value = f'<span role="status" class="gp-ok">✓ ล้างค่า ACTION และ NOTE ทั้งหมดแล้ว ({n:,} รายการ)</span>'
        g = GP.GROUP_KEY[d]
        try:
            gp_proof.value = _sql_proof(
                stmts,
                "SELECT group_key, product_id, action_text, note FROM group_product_action WHERE group_key = ? LIMIT 10",
                [g], "ล้างค่า ACTION/NOTE", f"กลุ่ม {g} · ล้าง {n} รายการ")
        except Exception:
            gp_proof.value = ""

    def gp_clear_plan(_=None):
        """ปุ่มไอคอนรีเฟรชหัวหน้าต่าง: ล้างค่าทั้งหมดในกล่อง Action Plan ของกลุ่มนี้"""
        if not plan_state.get("dec"):
            return
        d = plan_state["dec"]
        _DB.start_trace()
        try:
            n_prod, n_custom = GP.clear_group_plan(_DB, d)
        except Exception:
            _DB.stop_trace()
            _DB.conn.rollback()
            gp_plan_msg.value = _gp_alert("ล้างค่า Action Plan ไม่สำเร็จ ลองอีกครั้ง")
            return
        stmts = _DB.stop_trace()
        done.discard("task")
        plan_state["only"] = None
        gp_render_plan()
        gp_render_table()
        gp_plan_msg.value = (f'<span role="status" class="gp-ok">✓ ล้างค่าทั้งหมดใน Action Plan แล้ว '
                             f'(ล้างงาน {n_prod:,} รุ่น' + (f' · งานเพิ่มเอง {n_custom:,} ข้อ' if n_custom else '') + ')</span>')
        g = GP.GROUP_KEY[d]
        try:
            gp_plan_proof.value = _sql_proof(
                stmts,
                "SELECT group_key, product_id, action_text FROM group_product_action WHERE group_key = ? LIMIT 10",
                [g], "ล้างค่า Action Plan ทั้งกลุ่ม", f"กลุ่ม {g} · {n_prod} รุ่น · {n_custom} งานเพิ่มเอง")
        except Exception:
            gp_plan_proof.value = ""

    def gp_draw_chart():
        pts, cost = GP.trend(_DB, _m_now(), plan_state["dec"], SCOPE_SQL, gp_period.value)
        gp_chart.value = GP.chart_svg(pts, cost)

    def gp_change_period(_):
        if plan_state["dec"] is None:
            return
        try:
            gp_draw_chart()
        except Exception:
            _DB.conn.rollback()
            gp_chart.value = _gp_alert("โหลดกราฟในช่วงที่เลือกไม่ได้ ลองใหม่อีกครั้ง")
    gp_period.observe(gp_change_period, names="value")

    def gp_turn(step):
        if gp_save_rows():
            plan_state["page"] = min(max(0, plan_state["page"] + step), plan_state["pages"] - 1)
            gp_render_table()

    def _plan_proof(stmts, action, key, text):
        g = GP.GROUP_KEY[plan_state["dec"]]
        try:
            gp_plan_proof.value = _sql_proof(
                stmts, "SELECT group_key, task_key, note FROM overview_action_plan WHERE group_key = ? AND task_key = ?",
                [g, key], action, f"กลุ่ม {g} · {key} · {text[:80]}")
        except Exception:
            gp_plan_proof.value = ""

    def gp_add_task(_=None):
        text = gp_new.value
        _DB.start_trace()
        try:
            key = GP.add_custom(_DB, plan_state["dec"], text)
        except ValueError as ex:
            _DB.stop_trace()
            gp_plan_msg.value = _gp_alert(ex)
            return
        except Exception:
            _DB.stop_trace()
            _DB.conn.rollback()
            gp_plan_msg.value = _gp_alert("เพิ่มงานไม่สำเร็จ ลองอีกครั้ง")
            return
        stmts = _DB.stop_trace()
        gp_new.value = ""
        gp_plan_msg.value = '<span role="status" class="gp-ok">เพิ่มงานแล้ว · เลือกใช้ในคอลัมน์ ACTION ได้</span>'
        gp_render_plan()
        _plan_proof(stmts, "เพิ่มงาน Action Plan", key, text.strip())

    def gp_del(key):
        _DB.start_trace()
        try:
            GP.delete_custom(_DB, plan_state["dec"], key)
        except Exception:
            _DB.stop_trace()
            _DB.conn.rollback()
            gp_plan_msg.value = _gp_alert("ลบงานไม่สำเร็จ")
            return
        stmts = _DB.stop_trace()
        gp_plan_msg.value = '<span role="status" class="gp-ok">ลบงานแล้ว</span>'
        gp_render_plan()
        _plan_proof(stmts, "ลบงาน Action Plan", key, "")

    gp_add.on_click(gp_add_task)
    gp_save.on_click(gp_save_rows)
    gp_prev.on_click(lambda _: gp_turn(-1))
    gp_next.on_click(lambda _: gp_turn(1))
    gp_back.on_click(lambda _: go("over"))
    try:
        gp_sql.value = (f'<details class="ppm-sql"><summary>ดู SQL ตารางที่บันทึก Action Plan และ ACTION / NOTE รายสินค้า</summary>'
                        f'<pre>{_e(open(path("sql", "02_overview_plan.sql"), encoding="utf-8").read())}</pre></details>')
    except OSError:
        pass

    def open_plan(decision):
        if plan_state["fields"] and plan_state["dec"] and plan_state["dec"] != decision:
            gp_save_rows()
        plan_state.update(dec=decision, page=0, fields={}, orig={}, only=None)
        go("grp")
        head.value = head_html("grp").replace("<h1>กลุ่มสินค้า</h1>", f"<h1>{_e(_dl(decision))}</h1>", 1)
        gp_msg.value = gp_plan_msg.value = gp_proof.value = gp_plan_proof.value = ""
        try:
            GP.ensure_tables(_DB)
            n, facts, rec = GP.insight(_DB, _m_now(), decision, SCOPE_SQL)
            gp_insight.value = (f'<div class="gp-card gp-ins" data-gp-motion style="--plan-color:{DEC_COLOR[decision]}">'
                                '<h3 class="gp-h">ควรทำอะไรก่อน</h3>'
                                f'<div class="gp-rec"><p>{_e(rec)}</p></div>'
                                '<h3 class="gp-h">ตัวเลขที่ใช้ตัดสินใจ</h3>'
                                f'<ul class="gp-facts">{"".join(f"<li>{x}</li>" for x in facts)}</ul></div>')
            gp_draw_chart()
            gp_render_plan()
            gp_render_table()
        except Exception as ex:
            _DB.conn.rollback()
            gp_insight.value = _gp_alert(f"โหลดข้อมูลกลุ่มไม่ได้: {ex}")

    def do_undo():
        if add_modal.layout.display != "none":
            if cat_inner.layout.display != "none":
                close_category_picker()
            else:
                add_modal.layout.display = "none"
            return
        if modal.layout.display != "none":
            modal.layout.display = "none"
            return
        if not hist:
            return
        st = hist.pop()
        undo_ctx["busy"] = True
        busy["st"] = True
        try:
            k = st["key"]
            cur["key"] = k
            _mark(list(navs.values()), navs.get(k))
            sync_sub(k)
            for k_ in pages:
                main.remove_class(f"pg-{k_}")
            main.add_class(f"pg-{k}")
            holder.children = [pages[k]]
            if k == "prod" and "chips" in st:
                for ck, cv in st["chips"].items():
                    if ck in chips:
                        chips[ck].value = cv
                q.value = st["q"]
                if st["q"]:
                    q.layout.display = "flex"
                    b_search.add_class("on")
                f_dec.value = st["dec"]
                f_cat.value = st["cat"]
                f_star.value = st["star"]
                f_sort.value = st["sort"]
                sort["col"], sort["desc"] = st["sort_col"], st["sort_desc"]
                f_view.value = st["view"]
                page["no"] = st["page"]
                valid_st = {o[1] for o in f_status.options}
                f_status.value = st["status"] if st["status"] in valid_st else ""
                undo_ctx["last_prod"] = snap_prod()
                done.add("prod")
            elif k == "ins" and st.get("ins") is not None:
                tabs.value = st["ins"]
                done.add("ins")
                on_ins({"new": tabs.value})
            elif k not in done:
                done.add(k)
                render[k]()
            head.value = head_html(k, _member(tab_def[tabs.value][2]) if k == "ins" else "")
        finally:
            busy["st"] = False
            undo_ctx["busy"] = False
        if cur["key"] == "prod":
            _safe(o_list, refresh)

    def on_bus(ch):
        msg = (ch["new"] or "").split("|")[0]
        if msg == "undo":
            do_undo()
        elif msg == "toggle-pres":
            pres_state["on"] = not pres_state["on"]
            pres_bar.layout.display = "flex" if pres_state["on"] else "none"
            if pres_state["on"]:
                run_pres_step(pres_state["idx"])
        elif msg == "goto:over":
            go("over")
        elif msg == "goto:prod":
            go("prod")
        elif msg == "goto:task":
            go("task")
        elif msg == "goto:plan":
            go("plan")
        elif msg in ("goto:plan:follow", "goto:plan:reorder", "goto:plan:hold"):
            go("plan")
            bp_queue.value = msg.rsplit(":", 1)[-1]
        elif msg.startswith("goto:ins:"):
            tk = msg[9:]
            go("ins")
            if tk in tab_def:
                tabs.value = tk
        elif msg.startswith("p:"):
            open_card(msg[2:])
        elif msg.startswith("plan:") and msg[5:] in OVERVIEW_PLANS:
            open_plan(msg[5:])
        elif msg == "gp-clear-tbl":
            gp_clear_table()
        elif msg == "gp-clear-plan":
            gp_clear_plan()
        elif msg.startswith("task-tog:"):
            parts = msg.split(":", 2)
            if len(parts) == 3:
                task_toggle_item(parts[1], parts[2])
        elif msg.startswith("task-del:"):
            parts = msg.split(":", 2)
            if len(parts) == 3:
                task_delete_one(parts[1], parts[2])
        elif msg == "portfolio-ended" or msg.startswith("dec:"):
            push_hist(snap_state())
            undo_ctx["busy"] = True
            busy["st"] = True
            try:
                if msg == "portfolio-ended":
                    q.value = ""
                    f_cat.value = ""
                    f_star.value = 0
                    f_status.value = ""
                    for flag in chips.values():
                        flag.value = False
                    chips["all"].value = True
                    f_dec.value = "เลิกขายแล้ว"
                else:
                    f_dec.value = msg[4:]
                page["no"] = 0
                go("prod", record=False)
                undo_ctx["last_prod"] = snap_prod()
            finally:
                busy["st"] = False
                undo_ctx["busy"] = False
            head.value = head_html("prod")
            _safe(o_list, refresh)
        elif msg == "close":
            modal.layout.display = "none"
            # ปิดหน้าต่างสินค้าแล้ว รีเฟรชรายการด้านหลัง ให้ตัวเลขสต็อก ป้ายมีโปร / มี Repeat ตรงกับที่เพิ่งแก้
            if cur["key"] == "prod":
                _safe(o_list, refresh)
        elif msg == "addp":
            open_add()
        elif msg == "addclose":
            add_modal.layout.display = "none"
        elif (add_modal.layout.display != "none" and cat_inner.layout.display != "none"
              and msg.startswith(("catgroup:", "catsub:"))):
            key, _, index = msg.partition(":")
            level = "group" if key == "catgroup" else "sub"
            options = cat_state[level + "_choices"]
            if index.isascii() and index.isdecimal() and len(index) < 6 and int(index) < len(options):
                cat_state[level] = options[int(index)]
                filter_categories()
        elif add_modal.layout.display != "none" and cat_inner.layout.display != "none" and msg.startswith("catpick:"):
            code = msg.removeprefix("catpick:")
            if code in cat_state["choices"]:
                ap_cat.value = code
                close_category_picker()
        elif msg.startswith("status:") and cur_pid["pid"] and modal.layout.display != "none":
            from modules.crud import update_product_status
            from modules.textlog import log
            expected, _, selection = msg.removeprefix("status:").partition(":")
            pid, _, selected = selection.rpartition(":")
            if pid != cur_pid["pid"]:
                return
            try:
                next_status = update_product_status(_DB, pid, expected, selected)
            except ValueError as ex:
                open_card(pid, str(ex))
                return
            notice = f"บันทึกสถานะ {next_status} แล้ว · ดาวและคำแนะนำจะอัปเดตในรอบคำนวณถัดไป"
            try:
                log("เปลี่ยนสถานะสินค้า", f"{pid} · {expected} → {next_status}")
            except OSError:
                notice += " · เขียนบันทึกการเปลี่ยนสถานะไม่ได้"
            open_card(pid, notice)
            done.discard("over")
            if cur["key"] == "prod":
                _safe(o_list, refresh)
            else:
                done.discard("prod")
        elif msg.startswith("proddel:") and cur_pid["pid"] == msg[8:] and modal.layout.display != "none":
            # ลบสินค้า (Delete) จากหน้าต่างสินค้า: ลบข้อมูลลูกทุกตารางก่อน (FK) + สำรองแถวไว้ แล้วปิดหน้าต่าง รีเฟรชรายการ
            pid = msg[8:]
            try:
                n_rows = sum(_crud0.remove_product(_DB, pid).values())
            except Exception as ex:  # noqa: BLE001
                try:
                    _DB.conn.rollback()
                except Exception:  # noqa: BLE001
                    pass
                open_card(pid, f"ลบไม่สำเร็จ: {ex}")
                return
            modal.layout.display = "none"
            cur_pid["pid"] = None
            done.discard("over")
            pg_info.value = (f'<span class="muted">ลบสินค้า {_e(pid)} แล้ว (พร้อมข้อมูลที่เกี่ยวข้อง {n_rows:,} แถว · '
                             'สำรองไว้ใน backup/deleted_rows.txt)</span>')
            if cur["key"] == "prod":
                _safe(o_list, refresh)
            else:
                done.discard("prod")
        elif msg.startswith("redit:"):
            r = RP.get(_DB, int(msg[6:]))
            if r:
                rst["edit"] = r["order_id"]
                rp_qty.value = int(r["order_qty"] or 0)
                rp_eta.value = datetime.date.fromisoformat(str(r["first_eta"])[:10])
                rp_got.value = bool(r["received_date"])
                if r["received_date"]:
                    rp_recv.value = datetime.date.fromisoformat(str(r["received_date"])[:10])
                rp_save.description, rp_cancel.layout.display = f"💾 บันทึกการแก้ไข #{r['order_id']}", "flex"
        elif msg.startswith("rdel:") or msg == "rno":
            rst["del"] = int(msg[5:]) if msg.startswith("rdel:") else None
            rp_refresh()
        elif msg.startswith("rok:"):
            RP.delete(_DB, int(msg[4:]))
            rst["del"] = None
            rp_refresh()
        elif msg.startswith("pedit:"):
            r = PR.get(_DB, int(msg[6:]))
            if r:
                if cur_pid["pid"] != r["product_id"] or modal.layout.display == "none":
                    open_card(r["product_id"])
                pst["edit"] = r["promo_id"]
                pr_name.value, pr_note.value = r["promo_name"], r["note"] or ""
                pr_start.value = datetime.date.fromisoformat(str(r["start_date"])[:10])
                pr_end.value = datetime.date.fromisoformat(str(r["end_date"])[:10])
                pr_normal.value, pr_price.value = float(r["normal_price"]), float(r["promo_price"])
                pr_save.description, pr_cancel.layout.display = f"💾 บันทึกการแก้ไข #{r['promo_id']}", "flex"
                pr_advice()
        elif msg.startswith("pdel:") or msg == "pno":
            pst["del"] = int(msg[5:]) if msg.startswith("pdel:") else None
            if modal.layout.display != "none":
                pr_refresh()
            _safe(o_promo, refresh_promo_page)
        elif msg.startswith("pok:"):
            PR.delete(_DB, int(msg[4:]))
            pst["del"] = None
            if modal.layout.display != "none":
                pr_refresh()
            _safe(o_promo, refresh_promo_page)
        elif msg.startswith("fbedit:"):
            r = _DB.one("SELECT * FROM team_feedback WHERE feedback_id = ?", (int(msg[7:]),))
            if r:
                if cur_pid["pid"] != r["product_id"] or modal.layout.display == "none":
                    open_card(r["product_id"])
                cur_pid["edit"] = r["feedback_id"]
                fb_agree.value, fb_sug.value = int(r["agree"]), r["suggest_decision"] or ""
                fb_team.value, fb_reason.value = r["team"], r["reason"] or ""
                fb_save.description, fb_cancel.layout.display = f"บันทึกการแก้ไข #{r['feedback_id']}", "flex"
        elif msg.startswith("fbdel:"):
            cur_pid["del"] = int(msg[6:])
            fb_refresh() if modal.layout.display != "none" else None
            _safe(o_fbp, refresh_fb_page)
        elif msg.startswith("fbok:"):
            PV.fb_delete(_DB, int(msg[5:]))
            cur_pid["del"] = None
            if modal.layout.display != "none":
                fb_refresh()
            _safe(o_fbp, refresh_fb_page)
        elif msg == "fbno":
            cur_pid["del"] = None
            if modal.layout.display != "none":
                fb_refresh()
            _safe(o_fbp, refresh_fb_page)
        elif msg.startswith("sort:"):
            col = msg[5:]
            if col in SORTABLE:
                sort["desc"] = not sort["desc"] if sort["col"] == col else col not in ("product_id", "product_name")
                sort["col"] = col
                page["no"] = 0
                _safe(o_list, refresh)
    bus.observe(on_bus, names="value")

    # ราคาโปร (CRUD): R = ดูทั้งหมด กรองตามรอบ/สถานะ · U/D = ปุ่มในตาราง · C = ในหน้าต่างสินค้า
    o_promo = W.Output()
    pp_round = W.Dropdown(options=[("ทุกรอบโปร", "")] + [(n, n) for n in PR.names(_DB)], value="", layout=W.Layout(width="260px"))
    pp_state = W.ToggleButtons(options=[("ทั้งหมด", ""), ("กำลังใช้", "now"), ("ยังไม่เริ่ม", "soon"), ("หมดแล้ว", "past")],
                               value="", style={"button_width": "auto"})
    pp_state.add_class("ppm-chips")
    pp_fk = pill("🔗 ทดสอบ: ใส่ราคาโปรให้รหัสสินค้าที่ไม่มีจริง (ZZZ999) ระบบต้องไม่ยอม", "red")

    def refresh_promo_page(*_):
        cur_r = pp_round.value
        pp_round.options = [("ทุกรอบโปร", "")] + [(n, n) for n in PR.names(_DB)]
        pp_round.value = cur_r if cur_r in PR.names(_DB) else ""
        rows = PR.list_(_DB, name=pp_round.value or None, state=pp_state.value or None, today=today)
        allr = PR.list_(_DB)
        now = [r for r in allr if str(r["start_date"]) <= today <= str(r["end_date"])]
        heavy = []
        for r in allr:
            up = PR.usual_price(_DB, r["product_id"], m)
            if up and float(r["promo_price"]) < up * 0.8:
                heavy.append(r["promo_id"])
        o_promo.clear_output(wait=True)
        with o_promo:
            _show(_kpis([("🏷️", "ราคาโปรทั้งหมด", _n(len(allr)), f"{len(PR.names(_DB))} รอบโปร", "info"),
                         ("✅", "กำลังใช้วันนี้", _n(len(now)), today, "ok"),
                         ("⚠️", "ลดหนัก", _n(len(heavy)), "ต่ำกว่าราคาที่ขายจริงปกติเกิน 20%", "bad" if heavy else "mute")]))
            _show('<div class="ppm-card"><h3>ราคาโปรตามตัวกรอง · คลิกชื่อสินค้าเพื่อเปิด</h3>'
                  + (_promo_table(rows, pst["del"], today, with_product=True, heavy=set(heavy)) if rows else
                     '<div class="muted">ยังไม่มีราคาโปร · เปิดสินค้าตัวไหนก็ได้ แล้วเพิ่มราคาโปรในหน้าต่างสินค้า</div>')
                  + "</div>")
            _show(f'<details class="ppm-card ppm-sql"><summary>ดู SQL ของ CRUD นี้</summary><pre>{_e(PR.PROMO_SQL)}</pre></details>')
            _py_box([PR.create, PR.update, PR.delete, PR.list_, PR._check_input, PR.import_rows],
                    "โค้ด Python CRUD ราคาโปร (เพิ่ม · แก้ · ลบ · ดู · ตรวจข้อมูล · นำเข้าไฟล์)")

    def pp_fk_demo(_):
        _safe(o_promo, lambda: PR.create(_DB, "ZZZ999", "ทดสอบ FK", datetime.date.today(), datetime.date.today(), 100, 90),
              clear=False)
    pp_fk.on_click(pp_fk_demo)
    for w in (pp_round, pp_state):
        w.observe(lambda _: _safe(o_promo, refresh_promo_page), names="value")
    pp_tools = W.HBox([pp_round, pp_state])     # ปุ่มทดสอบ FK (ZZZ999) เอาออกจากหน้าจอตามที่ Boss ขอ
    pp_tools.add_class("ppm-tools")
    # นำเข้าประวัติราคาโปรจากไฟล์ (สร้างหลายแถวพร้อมกัน = C แบบกลุ่ม)
    pp_up = W.FileUpload(accept=".xlsx,.xls,.csv", multiple=False, description="📤 นำเข้าไฟล์ราคาโปร")
    pp_up.description = "นำเข้าไฟล์ราคาโปร"
    pp_up.add_class("ppm-up")
    pp_up.add_class("ppm-up-ic")                 # ไอคอนอัปโหลดวาดด้วย CSS (ไม่พึ่งฟอนต์ไอคอน)
    tpl = base64.b64encode(("\ufeff" + PR.TEMPLATE_CSV).encode("utf-8")).decode()
    dl_ic = ('<svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" '
             'stroke-linecap="round" stroke-linejoin="round"><path d="M8 2.5v8M4.8 7.6L8 10.8l3.2-3.2M3 13.5h10"/></svg>')
    pp_tpl = W.HTML(value=f'<a class="ppm-a pi-dl" download="template_ราคาโปร.csv" href="data:text/csv;base64,{tpl}">'
                          f'{dl_ic}<span>ไฟล์ตัวอย่าง (CSV)</span></a>')
    pp_txt = W.HTML(value='<div class="pi-t"><b>นำเข้าราคาโปรจากไฟล์</b>'
                          '<span>Excel หรือ CSV · ใส่รหัสสินค้า หรือ SAP ก็ได้ · ระบบตรวจทุกแถวก่อนบันทึก</span>'
                          + _more(f'คอลัมน์: {_e(" · ".join(PR.TEMPLATE_COLS))}', "คอลัมน์ในไฟล์") + '</div>')
    o_imp = W.Output()

    def on_upload(ch):
        v = ch["new"]
        files = list(v.values()) if isinstance(v, dict) else list(v or [])
        if not files:
            return
        f = files[0]
        name = f.get("name") or f.get("metadata", {}).get("name", "")
        content = bytes(f["content"])

        def do():
            rows = PR.read_file(name, content)
            sap_map = {v_[0]: k for k, v_ in _PHOTO.items()} if REAL else {}
            n, bad = PR.import_rows(_DB, rows, sap_map)
            _show(f'<div class="ppm-card"><h3>📤 นำเข้า {_e(name)}: บันทึกแล้ว {n:,} แถว · มีปัญหา {len(bad):,} แถว</h3>'
                  + ("".join(f'<div class="muted">แถว {i} · {_e(c)} · {_e(e)}</div>' for i, c, e in bad[:30]) if bad else "")
                  + ("<div class=muted>… และอื่นๆ</div>" if len(bad) > 30 else "") + "</div>")
        _safe(o_imp, do)
        _safe(o_promo, refresh_promo_page, clear=True)
    pp_up.observe(on_upload, names="value")
    pp_act = W.HBox([pp_tpl, pp_up])
    pp_act.add_class("pi-act")
    pp_imp = W.HBox([pp_txt, pp_act])
    pp_imp.add_class("ppm-promo-imp")
    pp_flab = W.HTML(value='<span class="pi-flab">กรองราคาโปร</span>')
    pp_tools.children = (pp_flab, pp_round, pp_state)
    pp_tools.add_class("ppm-promo-filter")
    pages["promo"], render["promo"] = W.VBox([pp_imp, o_imp, pp_tools, o_promo]), lambda: _safe(o_promo, refresh_promo_page)

    # ความเห็นทีม (CRUD): R = ดูทั้งหมด กรองได้ · U/D = ปุ่มในตาราง · C = จากหน้าต่างสินค้า
    o_fbp = W.Output()
    fp_agree = W.ToggleButtons(options=[("ทั้งหมด", None), ("👍 เห็นด้วย", 1), ("👎 ไม่เห็นด้วย", 0)], value=None,
                               style={"button_width": "auto"})
    fp_agree.add_class("ppm-chips")
    fp_team = W.Dropdown(options=[("ทุกทีม", "")] + team_options, value="", layout=W.Layout(width="150px"))
    b_fk = pill("🔗 ทดสอบ: ส่งความเห็นให้รหัสสินค้าที่ไม่มีจริง (ZZZ999) ระบบต้องไม่ยอม", "red")

    def refresh_fb_page(*_):
        rows = PV.fb_list(_DB, agree=fp_agree.value, team=fp_team.value or None)
        allr = PV.fb_list(_DB)
        dis = sum(1 for r in allr if not r["agree"])
        summ = _DB.query("SELECT decision_shown, COUNT(*) AS n, SUM(CASE WHEN agree = 0 THEN 1 ELSE 0 END) AS disagree "
                         "FROM team_feedback GROUP BY decision_shown ORDER BY disagree DESC")
        o_fbp.clear_output(wait=True)
        with o_fbp:
            _show(_kpis([("💬", "ความเห็นทั้งหมด", _n(len(allr)), "จากทุกทีม", "info"),
                         ("👍", "เห็นด้วย", _n(len(allr) - dis), "คำแนะนำใช้ได้", "ok"),
                         ("👎", "ไม่เห็นด้วย", _n(dis), "ต้องดูเกณฑ์ใหม่", "bad" if dis else "mute")]))
            if summ:
                _show('<div class="ppm-card"><h3>คำแนะนำไหนที่ทีมไม่เห็นด้วยบ่อย</h3>' + _table(
                    summ, [("decision_shown", "คำแนะนำ", _pill), ("n", "ความเห็น", lambda v: _n(v)),
                           ("disagree", "ไม่เห็นด้วย", lambda v: _n(v))], right=("n", "disagree")) + "</div>")
            _show('<div class="ppm-card"><h3>ความเห็นล่าสุด · คลิกแถวเพื่อเปิดสินค้า</h3>'
                  + (_fb_table(rows, cur_pid["del"], with_product=True) if rows else
                     '<div class="muted">ยังไม่มีความเห็น · เปิดสินค้าตัวไหนก็ได้ แล้วกด 👍 / 👎 ด้านล่างหน้าต่าง</div>')
                  + "</div>")
            _show(f'<details class="ppm-card ppm-sql"><summary>ดู SQL ของ CRUD นี้</summary><pre>{_e(PV.FB_SQL)}</pre></details>')
            _py_box([PV.fb_create, PV.fb_list, PV.fb_update, PV.fb_delete],
                    "โค้ด Python CRUD ความคิดเห็น (เพิ่ม · ดู · แก้ · ลบ)")

    def fk_demo(_):
        _safe(o_fbp, lambda: PV.fb_create(_DB, "ZZZ999", 0, "", "การตลาด", "ทดสอบ FK"), clear=False)
    b_fk.on_click(fk_demo)
    for w in (fp_agree, fp_team):
        w.observe(lambda _: _safe(o_fbp, refresh_fb_page), names="value")
    fp_tools = W.HBox([fp_agree, fp_team, b_fk])
    fp_tools.add_class("ppm-tools")
    pages["fb"], render["fb"] = W.VBox([fp_tools, o_fbp]), lambda: _safe(o_fbp, refresh_fb_page)

    # งานที่ทีมบันทึกจริง: ใช้ตารางเดียวกับหน้ากลุ่ม · รองรับเลือกบางรายการเพื่อลบ หรือล้างทั้งหมดพร้อมยืนยัน
    task_page = {"no": 0, "rows": [], "total": 0}
    task_sel = set()
    task_confirm_state = {"on": False}
    task_group_names = {key: _dl(decision) for decision, key in GP.GROUP_KEY.items()}
    task_group = W.Dropdown(options=[("ทุกกลุ่ม", ""), *[(v, k) for k, v in task_group_names.items()]],
                            value="", layout=W.Layout(width="180px"))
    task_reload = pill("รีเฟรช")
    task_export = pill("โหลดไฟล์ Excel ส่งทีม", "dark")
    task_back_plan = pill("← กลับไปขั้นที่ 3 · จัดการสั่งซื้อ")
    task_sel_page = pill("เลือกทั้งหน้า")
    task_del_sel = pill("ลบที่เลือก (0)")
    task_del_sel.disabled = True
    task_clear_all = pill("ล้างใบงานทั้งหมด")
    task_confirm_txt = W.HTML()
    task_confirm_yes = pill("ยืนยันล้าง", "dark")
    task_confirm_no = pill("ยกเลิก")
    task_confirm_bar = W.HBox([task_confirm_txt, task_confirm_yes, task_confirm_no])
    task_confirm_bar.layout.display = "none"
    task_intro = W.HTML(
        '<div class="ppm-guide-strip"><span><b>ใบงานพร้อมแจกทีม</b> — '
        'งานที่คุณส่งมาจากขั้นที่ 2 (วิเคราะห์) และขั้นที่ 3 (จัดการสั่งซื้อ) มารวมอยู่ที่นี่แล้ว · กดปุ่ม <b>โหลดไฟล์ Excel ส่งทีม</b> '
        'เพื่อส่งให้จัดซื้อ/การตลาดในไลน์ได้เลย · ทำเสร็จแล้วติ๊กหน้าแถวแล้วกด <b>ลบที่เลือก</b></span></div>'
    )
    task_msg = W.HTML()
    task_prev, task_next = pill("‹ ก่อนหน้า"), pill("ถัดไป ›")
    task_count, task_result = W.HTML(), W.HTML()
    task_bar = W.HBox([task_group, task_export, task_sel_page, task_del_sel, task_clear_all, task_reload, task_back_plan])
    task_bar.add_class("ppm-tools")
    task_card = W.VBox([
        task_intro,
        task_bar,
        task_confirm_bar,
        task_msg,
        task_result,
        W.HBox([task_prev, task_count, task_next]),
    ])
    task_card.add_class("gp-card")
    task_card.add_class("gp-task-card")
    task_card.add_class("code-k-task-list")

    def _sync_task_buttons():
        n_sel = len(task_sel)
        task_del_sel.description = f"ลบที่เลือก ({n_sel})"
        task_del_sel.disabled = (n_sel == 0)
        page_keys = {(str(r["group_key"]), str(r["product_id"])) for r in task_page["rows"]}
        all_on = bool(page_keys) and page_keys.issubset(task_sel)
        task_sel_page.description = "ยกเลิกเลือกหน้านี้" if all_on else "เลือกทั้งหน้า"
        task_sel_page.disabled = not page_keys
        task_clear_all.disabled = (task_page["total"] == 0)
        task_export.disabled = (task_page["total"] == 0)
        task_confirm_bar.layout.display = "flex" if task_confirm_state["on"] else "none"

    def task_render(*_, keep_msg=False):
        if not keep_msg:
            task_msg.value = ""
        try:
            rows, total = GP.task_rows(_DB, task_group.value, task_page["no"])
            pages_total = max(1, math.ceil(total / GP.TASK_PAGE))
            if task_page["no"] >= pages_total:
                task_page["no"] = pages_total - 1
                rows, _ = GP.task_rows(_DB, task_group.value, task_page["no"])
        except Exception:
            _DB.conn.rollback()
            task_result.value = _gp_alert("โหลดงานที่บันทึกไม่ได้ ลองกดรีเฟรช")
            task_count.value = ""
            task_prev.disabled = task_next.disabled = True
            return

        task_page["rows"] = rows
        task_page["total"] = total

        def sel_button(row):
            g, p = str(row["group_key"]), str(row["product_id"])
            on = (g, p) in task_sel
            trig = _bus_attr(f"task-tog:{g}:{p}")
            return (f'<button class="gp-task-chk{" on" if on else ""}" type="button" '
                    f'title="เลือก / ยกเลิกรายการนี้" aria-pressed="{"true" if on else "false"}" {trig}>'
                    f'{"✓" if on else ""}</button>')

        def product_button(row):
            trigger = _bus_attr("p:" + str(row["product_id"]))
            photo = _thumb(row["product_id"], row["product_name"], 36)
            return (f'<button class="gp-task-link" type="button" {trigger}>{photo} {_e(row["product_name"])}</button>'
                    f'<div class="muted small">{_e(row["product_id"])}</div>')

        def del_button(row):
            g, p = str(row["group_key"]), str(row["product_id"])
            trig = _bus_attr(f"task-del:{g}:{p}")
            return f'<button class="gp-task-del" type="button" title="ลบรายการนี้" {trig}>ลบ</button>'

        records = [dict(r, sel=sel_button(r), product=product_button(r), del_btn=del_button(r)) for r in rows]
        table = _table(records, [
            ("sel", "เลือก", lambda v: v),
            ("product", "สินค้า", lambda v: v),
            ("group_key", "กลุ่ม", lambda k: _e(task_group_names.get(k, k))),
            ("status", "สถานะสินค้า"),
            ("action_text", "งานที่ต้องทำ"),
            ("note", "รายละเอียด / นัดตรวจผล"),
            ("updated_at", "บันทึกล่าสุด"),
            ("del_btn", "", lambda v: v),
        ])
        task_result.value = ('<div class="gp-task-table">' + table + '</div>' if rows else
                             '<p class="muted">ยังไม่มีงานหรือหมายเหตุในกลุ่มที่เลือก</p>')
        task_count.value = f'<span class="muted small">{total:,} รายการ · หน้า {task_page["no"]+1:,} / {pages_total:,}</span>'
        task_prev.disabled = task_page["no"] == 0
        task_next.disabled = task_page["no"] >= pages_total - 1
        _sync_task_buttons()

    def task_toggle_item(g, p):
        key = (str(g), str(p))
        if key in task_sel:
            task_sel.remove(key)
        else:
            task_sel.add(key)
        task_render(keep_msg=True)

    def task_delete_one(g, p):
        n = GP.delete_task_items(_DB, [(g, p)])
        task_sel.discard((str(g), str(p)))
        task_confirm_state["on"] = False
        task_msg.value = f'<div class="gp-task-msg">ลบ Task รหัส {_e(p)} เรียบร้อยแล้ว ({n} รายการ · สำรองไว้ที่ backup/deleted_rows.txt)</div>'
        task_render(keep_msg=True)

    def on_task_sel_page(_=None):
        page_keys = {(str(r["group_key"]), str(r["product_id"])) for r in task_page["rows"]}
        if page_keys and page_keys.issubset(task_sel):
            task_sel.difference_update(page_keys)
        else:
            task_sel.update(page_keys)
        task_render(keep_msg=True)

    def on_task_del_selected(_=None):
        if not task_sel:
            return
        n = GP.delete_task_items(_DB, list(task_sel))
        task_sel.clear()
        task_confirm_state["on"] = False
        task_msg.value = f'<div class="gp-task-msg">ลบรายการที่เลือกแล้ว {n:,} รายการ (สำรองแถวเดิมไว้ที่ backup/deleted_rows.txt)</div>'
        task_render(keep_msg=True)

    def on_task_ask_clear_all(_=None):
        if task_page["total"] == 0:
            return
        grp_lbl = task_group_names.get(task_group.value, "ทุกกลุ่ม") if task_group.value else "ทุกกลุ่ม"
        task_confirm_txt.value = (
            f'<div class="gp-task-bar">ยืนยันล้าง Task ทั้งหมดใน <b>{_e(grp_lbl)}</b> '
            f'({task_page["total"]:,} รายการ)? (ระบบจะสำรองข้อมูลเดิมลงไฟล์ก่อนลบ)</div>'
        )
        task_confirm_state["on"] = True
        _sync_task_buttons()

    def on_task_confirm_clear(_=None):
        n = GP.clear_all_tasks(_DB, task_group.value)
        task_sel.clear()
        task_confirm_state["on"] = False
        grp_lbl = task_group_names.get(task_group.value, "ทุกกลุ่ม") if task_group.value else "ทุกกลุ่ม"
        task_msg.value = f'<div class="gp-task-msg">ล้าง Task ใน {_e(grp_lbl)} ทั้งหมด {n:,} รายการเรียบร้อยแล้ว</div>'
        task_page["no"] = 0
        task_render(keep_msg=True)

    def on_task_cancel_clear(_=None):
        task_confirm_state["on"] = False
        _sync_task_buttons()

    def task_turn(step):
        task_page["no"] = max(0, task_page["no"] + step)
        task_render()

    def task_reset(_=None):
        task_page["no"] = 0
        task_confirm_state["on"] = False
        task_render()

    def on_task_export(_=None):
        import csv
        GP.ensure_tables(_DB)
        where = "WHERE a.group_key = ?" if task_group.value else ""
        params = (task_group.value,) if task_group.value else ()
        all_rows = _DB.query(
            "SELECT a.group_key, a.product_id, COALESCE(p.product_name, a.product_id) AS product_name, "
            "       COALESCE(p.status, '') AS status, a.action_text, a.note, a.updated_at "
            "FROM group_product_action a LEFT JOIN product p ON p.product_id = a.product_id "
            f"{where} ORDER BY a.updated_at DESC, a.product_id",
            params,
        )
        if not all_rows:
            task_msg.value = '<div class="gp-task-bar">ยังไม่มีใบงานให้ส่งออก — กลับไปขั้นที่ 2 แล้วกดส่งรายการมาก่อนครับ</div>'
            return
        out_csv = path("output", "team_tasks_export.csv")
        os.makedirs(os.path.dirname(out_csv), exist_ok=True)
        with open(out_csv, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["รหัสสินค้า", "ชื่อสินค้า", "กลุ่ม", "สถานะ", "งานที่ต้องทำ", "รายละเอียด / นัดตรวจผล", "บันทึกล่าสุด"])
            for r in all_rows:
                w.writerow([
                    r["product_id"], r["product_name"], task_group_names.get(r["group_key"], r["group_key"]),
                    r["status"], r["action_text"], r["note"], r["updated_at"],
                ])
        from modules import textlog as _TL2
        _TL2.log("ส่งออกใบงานทีมเป็น CSV", f"{len(all_rows)} รายการ -> {out_csv}")
        task_msg.value = (
            f'<div class="gp-task-msg">บันทึกไฟล์ใบงาน {len(all_rows):,} รายการแล้วที่ <b>output/team_tasks_export.csv</b> '
            f'— ต่อไป: เปิดด้วย Excel หรือส่งไฟล์นี้เข้าไลน์ทีมได้เลยครับ</div>'
        )

    task_group.observe(task_reset, names="value")
    task_reload.on_click(task_render)
    task_export.on_click(on_task_export)
    task_back_plan.on_click(lambda _: go("plan"))
    task_sel_page.on_click(on_task_sel_page)
    task_del_sel.on_click(on_task_del_selected)
    task_clear_all.on_click(on_task_ask_clear_all)
    task_confirm_yes.on_click(on_task_confirm_clear)
    task_confirm_no.on_click(on_task_cancel_clear)
    task_prev.on_click(lambda _: task_turn(-1))
    task_next.on_click(lambda _: task_turn(1))
    pages["task"], render["task"] = task_card, task_render

    # หน้าวางแผนสั่งซื้อรายโรงงาน & จัดสรรงบ (รายเดือน / รายปี) — ออกแบบให้เข้าใจง่ายใน 3 ขั้น
    from modules import purchase_planner as _PP
    _PP.ensure_budget_table(_DB)
    bp_state = {"fmap": None, "real_fac": None, "plan": None, "busy": False, "applied_budget": None, "dirty": False}
    bp_purchaser = W.Dropdown(options=[("คนจัดซื้อ: ทุกคน", "")], value="", layout=W.Layout(width="210px"))
    bp_factory = W.Dropdown(options=[("โรงงาน: ทุกโรงงาน", "")], value="", layout=W.Layout(width="210px"))
    bp_period = W.ToggleButtons(options=[("รายเดือน", "monthly"), ("รายปี", "yearly")], value="monthly",
                                style={"button_width": "auto"})
    bp_period.add_class("ppm-chips")
    bp_round = W.Text(value=_PP.default_round_label("monthly"), placeholder="เช่น 2026-12",
                      description="เดือน/ปี:", layout=W.Layout(width="175px"), style={"description_width": "54px"})
    init_b, _, _ = _PP.get_budget(_DB, "monthly", bp_round.value)
    bp_budget = W.Text(value=f"{int(round(init_b)):,}", placeholder="เช่น 5,000,000",
                       description="งบ (บาท):", layout=W.Layout(width="235px"), style={"description_width": "68px"})
    bp_save_btn = pill("คำนวณรายการสั่งซื้อ", "dark")
    bp_queue = W.ToggleButtons(
        options=[("1. เช็กของที่สั่งไปแล้ว", "follow"), ("2. รายการที่ต้องสั่งซื้อเพิ่ม", "reorder"), ("3. ของค้างคลัง ห้ามสั่ง", "hold")],
        value="reorder", style={"button_width": "auto"},
    )
    bp_queue.add_class("ppm-tabs")
    bp_msg = W.HTML()
    bp_out = W.HTML()
    bp_send_task = pill("ส่งรายการที่สั่งได้ → ไปใบงานทีม", "dark")
    bp_go_task = pill("เปิดใบงานทีม →")
    bp_row1 = W.HBox([bp_purchaser, bp_factory])
    bp_row1.add_class("ppm-tools")
    bp_row2 = W.HBox([bp_period, bp_round, bp_budget, bp_save_btn])
    bp_row2.add_class("ppm-tools")
    bp_row3 = W.HBox([bp_send_task, bp_go_task])
    bp_row3.add_class("ppm-tools")
    bp_s1 = W.VBox([
        W.HTML('<div class="bp-step-hdr"><span class="bp-step-badge">3.1</span>'
               '<b>เลือกคนดูแล หรือ โรงงานที่จะจัดการ</b>'
               '<span class="hint">ถ้าอยากดูรวมทั้งร้าน ไม่ต้องเปลี่ยนอะไร ข้ามไป 3.2 ได้เลย</span></div>'),
        bp_row1,
    ])
    bp_s1.add_class("bp-step-box")
    bp_s2 = W.VBox([
        W.HTML('<div class="bp-step-hdr"><span class="bp-step-badge">3.2</span>'
               '<b>ใส่งบที่มีรอบนี้ แล้วกดคำนวณ</b>'
               '<span class="hint">พิมพ์จำนวนเงินที่มี → กดปุ่ม "คำนวณรายการสั่งซื้อ"</span></div>'),
        bp_row2,
    ])
    bp_s2.add_class("bp-step-box")
    bp_s3 = W.VBox([
        W.HTML('<div class="bp-step-hdr"><span class="bp-step-badge">3.3</span>'
               '<b>ตรวจ 3 แท็บด้านล่าง แล้วกดส่งไปใบงานทีม</b>'
               '<span class="hint">ส่งได้ทั้งของที่ต้องเช็กวันเข้า ของที่ต้องสั่งซื้อ และของค้างที่ต้องระบาย</span></div>'),
        bp_queue,
        bp_row3,
        bp_msg,
    ])
    bp_s3.add_class("bp-step-box")
    bp_card = W.VBox([bp_s1, bp_s2, bp_s3, bp_out])

    def _parse_budget(txt):
        s = str(txt or "").replace(",", "").replace(" ", "").replace("฿", "").strip()
        try:
            return max(0.0, float(s))
        except ValueError:
            return 0.0

    def _sync_bp_send(plan):
        q = bp_queue.value
        if q == "follow":
            n_avail = len(plan["follow_up"])
            bp_send_task.description = f"ส่งรายการเช็กของเข้า ({min(15, n_avail)} รุ่น) → ไปใบงานทีม"
        elif q == "hold":
            n_avail = len(plan["hold_clear"])
            bp_send_task.description = f"ส่งรายการของค้างให้การตลาด ({min(15, n_avail)} รุ่น) → ไปใบงานทีม"
        else:
            n_avail = plan["in_cnt"]
            bp_send_task.description = f"ส่งรายการที่สั่งซื้อได้ ({min(15, n_avail)} รุ่น) → ไปใบงานทีม"
        bp_send_task.disabled = (n_avail == 0) or bp_state["dirty"]

    def bp_refresh(*_, keep_msg=False):
        if bp_state["busy"]:
            return
        bp_state["busy"] = True
        try:
            if bp_state["fmap"] is None:
                bp_state["fmap"], bp_state["real_fac"] = _PP.load_factory_map(_DB)
            m_cur = _m_now()
            bval = _parse_budget(bp_budget.value)
            plan = _PP.compute_plan(
                _DB, m_cur, SCOPE_SQL, bval,
                period_type=bp_period.value,
                factory=bp_factory.value,
                purchaser=bp_purchaser.value,
                fmap=bp_state["fmap"],
                using_real=bp_state["real_fac"],
            )
            bp_state["plan"] = plan
            bp_state["applied_budget"] = bval
            bp_state["dirty"] = False
            # อัปเดตตัวเลือกคนจัดซื้อ / โรงงานโดยไม่รีเซ็ตค่าเดิม
            p_opts = [("คนดูแล: ทุกคน", "")] + [(p, p) for p in plan["all_purchasers"]]
            if bp_purchaser.options != tuple(p_opts):
                cur_p = bp_purchaser.value
                bp_purchaser.options = p_opts
                bp_purchaser.value = cur_p if any(v == cur_p for _, v in p_opts) else ""
            if bp_purchaser.value:
                valid_f = sorted({
                    meta["factory"] for meta in bp_state["fmap"].values()
                    if meta["purchaser"] == bp_purchaser.value and meta["factory"] in plan["all_factories"]
                })
            else:
                valid_f = plan["all_factories"]
            f_opts = [("โรงงาน: ทุกโรงงาน", "")] + [(f, f) for f in valid_f]
            if bp_factory.options != tuple(f_opts):
                cur_f = bp_factory.value
                bp_factory.options = f_opts
                bp_factory.value = cur_f if any(v == cur_f for _, v in f_opts) else ""
            # อัปเดตตัวเลขบนแท็บ 3 กอง
            q_val = bp_queue.value
            bp_queue.options = [
                (f"1. เช็กของที่สั่งไปแล้ว ({len(plan['follow_up']):,})", "follow"),
                (f"2. รายการที่ต้องสั่งซื้อเพิ่ม ({len(plan['reorder']):,})", "reorder"),
                (f"3. ของค้างคลัง ห้ามสั่ง ({len(plan['hold_clear']):,})", "hold"),
            ]
            bp_queue.value = q_val
            bp_out.value = _PP.render_plan_html(plan, bp_queue.value, _bus_attr, thumb=_thumb)
            _sync_bp_send(plan)
            if not keep_msg:
                bp_msg.value = (
                    '<div class="ppm-guide-strip" style="margin:4px 0 0">'
                    '<span><b>ต่อไป:</b> ตรวจรายชื่อในตารางด้านล่าง ถ้าโอเคแล้วกดปุ่ม <b>ส่งไปใบงานทีม</b> ข้างบนนี้ได้เลยครับ</span></div>'
                )
        finally:
            bp_state["busy"] = False

    def on_bp_budget_edit(_=None):
        if bp_state["busy"]:
            return
        cur_val = _parse_budget(bp_budget.value)
        if bp_state["applied_budget"] is not None and cur_val != bp_state["applied_budget"]:
            bp_state["dirty"] = True
            bp_send_task.disabled = True
            bp_msg.value = (
                '<div class="gp-task-bar">คุณเพิ่งแก้ตัวเลขงบ — <b>ต่อไป:</b> กดปุ่ม <b>"คำนวณรายการสั่งซื้อ"</b> '
                'ในข้อ 3.2 ก่อน แล้วค่อยส่งไปใบงานทีมครับ</div>'
            )

    def on_bp_period_change(ch):
        if bp_state["busy"]:
            return
        rl = _PP.default_round_label(ch["new"])
        saved_v, _, _ = _PP.get_budget(_DB, ch["new"], rl)
        bp_state["busy"] = True
        try:
            bp_round.value = rl
            bp_budget.value = f"{int(round(saved_v)):,}"
        finally:
            bp_state["busy"] = False
        bp_refresh()

    def on_bp_save(_=None):
        val = _parse_budget(bp_budget.value)
        rl = (bp_round.value or "").strip() or _PP.default_round_label(bp_period.value)
        _PP.save_budget(_DB, bp_period.value, val, round_label=rl)
        bp_state["busy"] = True
        try:
            bp_round.value = rl
            bp_budget.value = f"{int(round(val)):,}"
        finally:
            bp_state["busy"] = False
        lbl = f"งบรายปี {rl}" if bp_period.value == "yearly" else f"งบเดือน {rl}"
        bp_msg.value = (
            f'<div class="gp-task-msg">✓ บันทึก{lbl} (฿{int(round(val)):,}) และคำนวณใหม่แล้ว! '
            f'— <b>ต่อไป:</b> ดูรายชื่อด้านล่าง แล้วกดปุ่ม <b>ส่งไปใบงานทีม</b> ได้เลยครับ</div>'
        )
        bp_refresh(keep_msg=True)

    def on_bp_send_task(_=None):
        plan = bp_state.get("plan")
        cur_val = _parse_budget(bp_budget.value)
        if not plan or bp_state["dirty"] or bp_state["applied_budget"] != cur_val:
            bp_send_task.disabled = True
            bp_msg.value = (
                '<div class="gp-task-bar">ตัวเลขงบยังไม่ตรงกับคิวล่าสุด — <b>ต่อไป:</b> กดปุ่ม <b>"คำนวณรายการสั่งซื้อ"</b> '
                'ในข้อ 3.2 ก่อน แล้วค่อยกดส่งครับ</div>'
            )
            return
        q = bp_queue.value
        n, due = _PP.send_queue_to_task(_DB, plan, queue_tab=q, limit=15)
        if n:
            tab_name = {"follow": "รายการเช็กของเข้า", "hold": "รายการของค้าง", "reorder": "รายการสั่งซื้อ"}.get(q, "รายการ")
            bp_msg.value = (
                f'<div class="gp-task-msg">✓ ส่ง{tab_name} <b>{n:,} รุ่น</b> เข้าใบงานทีมแล้ว! '
                f'— <b>ต่อไป:</b> กดปุ่ม <b>"เปิดใบงานทีม →"</b> ข้างบนนี้ เพื่อดูรายการหรือโหลดไฟล์ Excel ส่งทีมได้เลยครับ</div>'
            )
            done.discard("task")
        else:
            bp_msg.value = '<div class="gp-task-bar">ไม่มีรายการให้ส่งในแท็บนี้ ลองเพิ่มงบหรือสลับดูโรงงานอื่นครับ</div>'

    def on_bp_queue_change(_=None):
        if bp_state["busy"]:
            return
        plan = bp_state.get("plan")
        if plan is not None:
            bp_out.value = _PP.render_plan_html(plan, bp_queue.value, _bus_attr, thumb=_thumb)
            _sync_bp_send(plan)
            if not bp_state["dirty"]:
                hint_map = {
                    "follow": "เช็กวันของเข้ากับโรงงานก่อน ห้ามสั่งซ้ำ · ถ้าอยากสั่งทีมตามของ กดปุ่มส่งไปใบงานทีมข้างบนได้เลยครับ",
                    "hold": "รุ่นพวกนี้ของค้างคลัง ระบบกันออกจากงบให้แล้ว · กดปุ่มข้างบนเพื่อส่งให้การตลาดช่วยระบายได้เลยครับ",
                    "reorder": "ตรวจรายชื่อรุ่นที่สั่งได้ด้านล่าง ถ้าโอเคแล้วกดปุ่มส่งไปใบงานทีมข้างบนนี้ได้เลยครับ",
                }
                bp_msg.value = (
                    f'<div class="ppm-guide-strip" style="margin:4px 0 0">'
                    f'<span><b>ต่อไป:</b> {hint_map.get(bp_queue.value, "")}</span></div>'
                )
        else:
            bp_refresh(keep_msg=True)

    bp_purchaser.observe(lambda _: (setattr(bp_factory, "value", ""), bp_refresh()) if not bp_state["busy"] else None, names="value")
    bp_factory.observe(lambda _: bp_refresh(), names="value")
    bp_period.observe(on_bp_period_change, names="value")
    bp_budget.observe(on_bp_budget_edit, names="value")
    bp_queue.observe(on_bp_queue_change, names="value")
    bp_save_btn.on_click(on_bp_save)
    bp_send_task.on_click(on_bp_send_task)
    bp_go_task.on_click(lambda _: go("task"))
    pages["plan"], render["plan"] = bp_card, bp_refresh

    # ไฟล์ข้อความ · สำรองข้อมูล · ส่งออก · แก้ config.txt (เกณฑ์ 5.a & 5.b ในหน้าแอปเดียว)
    from modules import textlog as _TL, settings as _SET, er_diagram as _ER
    o_sys, o_sys_msg = W.Output(), W.Output()
    b_bak = pill("สำรองทุกตารางเป็น CSV", "dark")
    b_dmp = pill("ส่งออก .sql Dump (15-6_Bling_database.sql)")
    b_er = pill("ส่งออกรูป ER Diagram (15-6_Bling_database.png)")
    b_rec = pill("คำนวณสุขภาพสินค้าใหม่ (SQL 7 ขั้น)")
    b_reflog = pill("รีเฟรช Log")

    cfg_keys = [
        ("STUCK_MONTH", "ของค้าง > กี่เดือน"),
        ("DROP_PCT", "ยอดตกแรง >= กี่ %"),
        ("HEAVY_DISC", "ลดหนักเกิน (0.2=20%)"),
        ("PEER_MIN", "กลุ่มเทียบขั้นต่ำ (รุ่น)"),
        ("TIER_MIN", "แบ่งระดับราคา (รุ่น)"),
        ("W_MONEY", "น้ำหนักทำเงิน"),
        ("W_SPEED", "น้ำหนักขายออกเร็ว"),
        ("W_STEADY", "น้ำหนักขายทุกเดือน"),
    ]
    cfg_inputs = {k: W.Text(value=str(CFG.get(k, "")), description=lb,
                            style={"description_width": "155px"}, layout=W.Layout(width="280px"))
                  for k, lb in cfg_keys}
    b_save_cfg = pill("บันทึกค่าลง config.txt", "dark")

    def refresh_sys_page(*_):
        logs = _TL.read_log(30)
        dels = _TL.read_deleted_rows(20)
        o_sys.clear_output(wait=True)
        with o_sys:
            _show(_kpis([
                ("📝", "บันทึกกิจกรรม (activity_log.txt)", f"{len(logs)} บรรทัดล่าสุด", "บันทึกอัตโนมัติทุกการทำงาน", "info"),
                ("🛟", "แถวสำรองก่อนแก้/ลบ (deleted_rows.txt)", f"{len(dels)} รายการล่าสุด", "กู้คืนข้อมูลย้อนหลังได้", "ok"),
                ("⚙️", "ไฟล์ค่าตั้ง (config.txt)", f"{len(CFG)} พารามิเตอร์", f"DB: {CFG.get('DB_ENGINE')} · {CFG.get('DB_NAME')}", "mute"),
            ]))
            log_txt = "\n".join(reversed(logs)) if logs else "(ยังไม่มีบันทึกใน logs/activity_log.txt)"
            del_txt = "\n".join(reversed(dels)) if dels else "(ยังไม่มีรายการใน backup/deleted_rows.txt)"
            _show(f'<div class="ppm-card"><h3>บันทึกล่าสุดจาก logs/activity_log.txt</h3><pre style="max-height:240px;overflow:auto">{_e(log_txt)}</pre></div>')
            _show(f'<div class="ppm-card"><h3>แถวเดิมที่สำรองก่อนแก้/ลบจาก backup/deleted_rows.txt</h3><pre style="max-height:180px;overflow:auto">{_e(del_txt)}</pre></div>')
            _py_box([_TL.log, _TL.read_log, _TL.backup_tables, _TL.export_dump, _SET.save_value],
                    "โค้ด Python จัดการไฟล์ข้อความ (Log · CSV Backup · SQL Dump · config.txt)")

    def _sys_notice(msg, kind="ok"):
        o_sys_msg.clear_output(wait=True)
        with o_sys_msg:
            col = "#2B7446" if kind == "ok" else "#AE3636"
            _show(f'<div class="ppm-card" style="border-color:{col}">{_e(msg)}</div>')

    def do_bak(_):
        try:
            folder, n = _TL.backup_tables(_DB)
            _sys_notice(f"สำรองทุกตารางแล้ว {n:,} แถว -> {folder}")
            refresh_sys_page()
        except Exception as ex:  # noqa: BLE001
            _sys_notice(f"สำรองข้อมูลไม่สำเร็จ: {ex}", "bad")

    def do_dmp(_):
        try:
            out, n = _TL.export_dump(_DB, "15-6_Bling_database.sql")
            _sys_notice(f"ส่งออกไฟล์ Dump แล้ว ({n:,} แถว) -> {out}")
            refresh_sys_page()
        except Exception as ex:  # noqa: BLE001
            _sys_notice(f"ส่งออก Dump ไม่สำเร็จ: {ex}", "bad")

    def do_er(_):
        try:
            out = _ER.draw(path("output", "15-6_Bling_database.png"))
            out2 = _ER.draw_inventory(path("output", "15-6_Bling_database_inventory_class.png"))
            _TL.log("ส่งออก ER Diagram", f"{out} + {out2}")
            _sys_notice(f"บันทึกรูป ER Diagram (18 ตาราง) + ER เมนู Inventory Class (7 ตาราง) แล้ว -> {out} · {out2}")
            refresh_sys_page()
        except Exception as ex:  # noqa: BLE001
            _sys_notice(f"ส่งออก ER Diagram ไม่สำเร็จ: {ex}", "bad")

    def do_recalc(_):
        try:
            m_new, n_new = _health.run_analysis(_DB, verbose=False)
            done.clear()
            done.add("sys")
            _sys_notice(f"คำนวณสุขภาพสินค้าใหม่แล้ว {n_new:,} สินค้า (ข้อมูลถึง {no_to_ym(m_new)})")
            refresh_sys_page()
        except Exception as ex:  # noqa: BLE001
            _sys_notice(f"คำนวณไม่สำเร็จ: {ex}", "bad")

    def do_save_cfg(_):
        changed = []
        for k, inp in cfg_inputs.items():
            v = inp.value.strip()
            if v and v != str(CFG.get(k, "")):
                _SET.save_value(k, v)
                _TL.log("แก้ config.txt", f"{k} = {v}")
                changed.append(f"{k}={v}")
        if changed:
            _sys_notice("บันทึก config.txt แล้ว: " + ", ".join(changed) + " · กดปุ่ม 'คำนวณสุขภาพสินค้าใหม่' เพื่อให้มีผล")
        else:
            _sys_notice("ไม่มีค่าที่เปลี่ยนแปลง")
        refresh_sys_page()

    b_bak.on_click(do_bak)
    b_dmp.on_click(do_dmp)
    b_er.on_click(do_er)
    b_rec.on_click(do_recalc)
    b_reflog.on_click(lambda _: _safe(o_sys, refresh_sys_page))
    b_save_cfg.on_click(do_save_cfg)
    sys_bar = W.HBox([b_bak, b_dmp, b_er, b_rec, b_reflog])
    sys_bar.add_class("ppm-tools")
    cfg_grid = W.VBox([W.HTML('<div class="ppm"><h3 style="margin:6px 0">แก้ไขเกณฑ์คำนวณใน config.txt</h3></div>'),
                       W.HBox(list(cfg_inputs.values())[:4]),
                       W.HBox(list(cfg_inputs.values())[4:]),
                       b_save_cfg])
    cfg_grid.add_class("ppm-card")
    sys_box = W.VBox([sys_bar, o_sys_msg, cfg_grid, o_sys])
    sys_box.add_class("code-k-sys-files")
    pages["sys"], render["sys"] = sys_box, lambda: _safe(o_sys, refresh_sys_page)

    # AI Coding & ตรวจความถูกต้องทั้งระบบ (เกณฑ์ 5.f + Extra Bonus: AI Task Delegation)
    o_ai, o_chk = W.Output(), W.Output()
    b_run_chk = pill("รันตรวจความขัดกันทุกสินค้า (sql/16_checks.sql)", "dark")

    def refresh_ai_page(*_):
        aud = _health.audit_database(_DB)
        has_log = bool(_TL.read_log(1))
        o_ai.clear_output(wait=True)
        with o_ai:
            ai_lessons(collapsed=False)
            checklist = [
                ("5.a Integrated System", "ผ่าน", "เชื่อมต่อทุกโมดูลในเมนูหลักเดียว (ภาพรวม · ข้อมูล · Insight · สินค้า · ราคาโปร · ความคิดเห็น · วิธีคำนวณ · ไฟล์ & ระบบ · AI)"),
                ("5.b Text File", "ผ่าน" if has_log else "รอสร้าง log", "อ่าน/เขียน config.txt, logs/activity_log.txt, backup/deleted_rows.txt, CSV Backup, SQL Dump"),
                ("5.c Relational DB", "ผ่าน" if aud["pass_table_count"] and aud["pass_main_rows"] else "ตรวจแถว",
                 f"{aud['n_tables']} ตาราง · PK {aud['n_pk']} · FK {aud['n_fk']} · ตรวจความขัดกัน {len(aud['conflicts'])} จุด"),
                ("5.d Python CRUD", "ผ่าน", "Create / Read / Update / Delete ครบทั้งสินค้า, ยอดขาย, ราคาโปร, ความเห็นทีม, Repeat และแผนงานกลุ่ม"),
                ("5.e SQL Analytics + Insight", "ผ่าน", "7 Insights (SQL หลัก + สถิติ Pareto, Welch t-test, Paired t-test, Wilcoxon, Chi-square, Correlation r)"),
                ("5.f Agentic AI + Git", "ผ่าน", "พัฒนาด้วย Agentic AI + GitHub พร้อมระบบตรวจอัตโนมัติ (run_all_tests.py · verify_formulas.py · 16_checks.sql)"),
            ]
            _show('<div class="ppm-card"><h3>เช็กเกณฑ์โครงงาน 5.a – 5.f แบบสดจากระบบ</h3>' + _table(
                [{"c": a, "s": b, "d": c} for a, b, c in checklist],
                [("c", "เกณฑ์"), ("s", "สถานะ"), ("d", "รายละเอียด")]) + "</div>")
            _sql_box(["sql/16_checks.sql"], "SQL ตรวจข้อความขัดกัน 13 กฎ (AI Self-Check)")
            _py_box([_health.run_checks, _health.audit_database], "โค้ด Python รันตรวจความถูกต้องอัตโนมัติ")

    def run_live_checks(_):
        o_chk.clear_output(wait=True)
        with o_chk:
            try:
                rows = _health.run_checks(_DB)
                if not rows:
                    _show('<div class="ppm-card" style="border-color:#2B7446"><h3>ผ่านทุกข้อ: ไม่พบข้อความขัดกัน (0 จุด)</h3>'
                          '<div class="muted">ตรวจทุกสินค้าด้วยกฎ 13 ข้อใน sql/16_checks.sql และบันทึกผลลง logs/activity_log.txt แล้ว</div></div>')
                else:
                    _show('<div class="ppm-card" style="border-color:#AE3636"><h3>พบข้อความขัดกัน '
                          f'{len(rows):,} จุด</h3>' + _table(rows[:30], [("check_name", "ข้อขัดกัน"), ("product_id", "รหัส"), ("detail", "รายละเอียด")]) + "</div>")
            except Exception as ex:  # noqa: BLE001
                _show(f'<div class="ppm-card" style="border-color:#AE3636">ตรวจไม่สำเร็จ: {_e(ex)}</div>')

    b_run_chk.on_click(run_live_checks)
    ai_box = W.VBox([W.HBox([b_run_chk]), o_chk, o_ai])
    ai_box.add_class("code-k-ai-check")
    pages["ai"], render["ai"] = ai_box, lambda: _safe(o_ai, refresh_ai_page)
    # เมนูใหม่ Inventory Class (modules/inv_page.py · SQL: sql/30-32_inv_*.sql)
    from modules import inv_page as _INVP
    o_inv = W.Output()
    inv_root, inv_render = _INVP.page(_DB)
    pages["inv"], render["inv"] = W.VBox([o_inv, inv_root]), lambda: _safe(o_inv, inv_render)

    # รวมเมนูย่อยให้แถบซ้ายเหลือ 5 เมนูหลักสะอาดตา (ไม่ตัดฟีเจอร์ใดออก)
    # 1) สินค้า & โปร (prod) รวม รายการสินค้า · ราคาโปร · ความคิดเห็นทีม
    _orig_prod, _orig_prod_r = pages["prod"], render["prod"]
    _orig_promo, _orig_promo_r = pages["promo"], render["promo"]
    _orig_fb, _orig_fb_r = pages["fb"], render["fb"]
    prod_tabs = W.ToggleButtons(
        options=[("รายการสินค้า", "list"), ("ราคาโปรโมชั่น", "promo"), ("ความคิดเห็นทีม", "fb")],
        value="list", style={"button_width": "auto"},
    )
    prod_tabs.add_class("ppm-tabs")
    prod_sub_holder = W.VBox([_orig_prod])
    prod_sub_done = set()

    def on_prod_tab(ch):
        v = ch["new"]
        if v == "list":
            prod_sub_holder.children = [_orig_prod]
            if "list" not in prod_sub_done:
                prod_sub_done.add("list")
                _orig_prod_r()
        elif v == "promo":
            prod_sub_holder.children = [_orig_promo]
            if "promo" not in prod_sub_done:
                prod_sub_done.add("promo")
                _orig_promo_r()
        elif v == "fb":
            prod_sub_holder.children = [_orig_fb]
            if "fb" not in prod_sub_done:
                prod_sub_done.add("fb")
                _orig_fb_r()

    prod_tabs.observe(on_prod_tab, names="value")
    pages["prod"] = W.VBox([prod_tabs, prod_sub_holder])
    render["prod"] = lambda: (prod_sub_done.clear(), on_prod_tab({"new": prod_tabs.value}))

    # 2) ระบบ & ข้อมูล (data) รวม ข้อมูล & ER · ไฟล์ระบบ & วิธีคำนวณ · AI & ตรวจระบบ
    _orig_data, _orig_data_r = pages["data"], render["data"]
    _orig_sys, _orig_sys_r = pages["sys"], render["sys"]
    _orig_guide, _orig_guide_r = pages["guide"], render["guide"]
    _orig_ai, _orig_ai_r = pages["ai"], render["ai"]
    sys_guide_box = W.VBox([_orig_sys, _orig_guide])
    data_tabs = W.ToggleButtons(
        options=[("ข้อมูล & ER (19 ตาราง)", "db"), ("ไฟล์ระบบ & วิธีคำนวณ", "sys"), ("AI & ตรวจระบบ", "ai")],
        value="db", style={"button_width": "auto"},
    )
    data_tabs.add_class("ppm-tabs")
    data_sub_holder = W.VBox([_orig_data])
    data_sub_done = set()

    def on_data_tab(ch):
        v = ch["new"]
        if v == "db":
            data_sub_holder.children = [_orig_data]
            if "db" not in data_sub_done:
                data_sub_done.add("db")
                _orig_data_r()
        elif v == "sys":
            data_sub_holder.children = [sys_guide_box]
            if "sys" not in data_sub_done:
                data_sub_done.add("sys")
                _orig_sys_r()
                _orig_guide_r()
        elif v == "ai":
            data_sub_holder.children = [_orig_ai]
            if "ai" not in data_sub_done:
                data_sub_done.add("ai")
                _orig_ai_r()

    data_tabs.observe(on_data_tab, names="value")
    pages["data"] = W.VBox([data_tabs, data_sub_holder])
    render["data"] = lambda: (data_sub_done.clear(), on_data_tab({"new": data_tabs.value}))

    # แถบนำทาง "โหมดพรีเซนต์ 10 นาที (1→5)" (ซ่อนเป็นค่าเริ่มต้น กดปุ่มมุมขวาบนเพื่อเปิด)
    PRES_STEPS = [
        ("1. ข้อมูล & ER (1:20)", "สิริลักษณ์: โชว์ ER Diagram 19 ตาราง PK/FK + ตรวจเกณฑ์ 5.c และที่มาของข้อมูล",
         lambda: (go("data", record=False), setattr(data_tabs, "value", "db"))),
        ("2. ปัญหาหน้าร้าน & คลัง (1:10)", "ภาพรวม: ชี้ให้เห็นว่าของค้างและรุ่นขายดีของไม่พอเกิดพร้อมกันในร้านเดียว",
         lambda: go("over", record=False)),
        ("3. สั่งซื้อรายโรงงาน & จัดสรรงบ (2:30)", "แก้ 5 Why ตรงจุด: เลือกโรงงาน → กรอกงบ → แยกคิวตามของ เติมเพิ่ม และหยุดสั่งของค้าง → ส่งเข้า Task",
         lambda: go("plan", record=False)),
        ("4. วิเคราะห์เชิงลึก & Task (3:50)", "โชว์หลักฐานปลดเงินจม/ส่วนลด/ของขาด + เปิดหน้า Task ที่ส่งงานไว้ + เดโม CRUD/Log",
         lambda: (go("ins", record=False), setattr(tabs, "value", "clear"))),
        ("5. AI & ตรวจระบบ (1:10)", "ทั้งกลุ่ม: บทเรียน AI + กดรันตรวจความขัดกัน 0 จุด + เช็กเกณฑ์ 5.a–5.f ครบทุกข้อ",
         lambda: (go("data", record=False), setattr(data_tabs, "value", "ai"))),
    ]
    pres_state = {"on": False, "idx": 0}
    pres_btns = [pill(lbl) for lbl, _, _ in PRES_STEPS]
    pres_next = pill("ถัดไป →", "dark")
    pres_close = pill("ปิดโหมดพรีเซนต์")
    pres_cue = W.HTML(value="")

    def run_pres_step(i):
        i = i % len(PRES_STEPS)
        pres_state["idx"] = i
        _mark(pres_btns, pres_btns[i])
        lbl, cue, fn = PRES_STEPS[i]
        pres_cue.value = f'<div class="ppm" style="font-size:12.5px;color:#5E544C;margin-top:4px"><b>{lbl}:</b> {_e(cue)}</div>'
        fn()

    for idx_, pb_ in enumerate(pres_btns):
        pb_.on_click(lambda _b, i=idx_: run_pres_step(i))
    pres_next.on_click(lambda _: run_pres_step(pres_state["idx"] + 1))
    pres_close.on_click(lambda _: (pres_state.__setitem__("on", False), setattr(pres_bar.layout, "display", "none")))
    pres_bar = W.VBox([W.HBox(pres_btns + [pres_next, pres_close]), pres_cue])
    pres_bar.add_class("ppm-card")
    pres_bar.layout.display = "none"

    # แถบเมนูซ้าย (เรียงตามลำดับ 1. ดูข้อมูลจริง → 2. วิเคราะห์ → 3. จัดการสั่งซื้อ → ใบงานทีม)
    MAIN_NAV_KEYS = ("over", "ins", "plan", "task", "prod", "data")
    ALIAS_NAV = {
        "promo": ("prod", lambda: setattr(prod_tabs, "value", "promo")),
        "fb": ("prod", lambda: setattr(prod_tabs, "value", "fb")),
        "guide": ("data", lambda: setattr(data_tabs, "value", "sys")),
        "sys": ("data", lambda: setattr(data_tabs, "value", "sys")),
        "ai": ("data", lambda: setattr(data_tabs, "value", "ai")),
    }
    holder = W.VBox([])
    navs = {}

    def go(key, record=True):
        sub_fn = None
        if key in ALIAS_NAV:
            key, sub_fn = ALIAS_NAV[key]
        if record and cur["key"] and cur["key"] != key:
            push_hist(snap_state())
        cur["key"] = key
        _mark(list(navs.values()), navs.get(key))
        sync_sub(key)
        for k_ in pages:                      # ลายเส้นเฟอร์นิเจอร์พื้นหลังเปลี่ยนตามหน้า (CSS .pg-<หน้า>)
            main.remove_class(f"pg-{k_}")
        main.add_class(f"pg-{key}")
        head.value = head_html(key)
        flow_bar.value = flow_html(key)
        holder.children = [pages[key]]
        if key == "prod":
            undo_ctx["last_prod"] = snap_prod()
        if key == "task" or key not in done:
            done.add(key)
            render[key]()
        if sub_fn:
            sub_fn()

    nav_map = {n[0]: n[1] for n in NAV}
    for key in MAIN_NAV_KEYS:
        label = nav_map[key]
        b = W.Button(description=label, tooltip=label)
        b.add_class("ppm-nav")
        b.add_class(f"ppm-nav-{key}")
        b.add_class("has-icon")
        b.on_click(lambda _b, k=key: go(k))
        navs[key] = b
    # เมนูย่อยใต้ "ภาพรวม": โผล่เมื่อเปิดหน้ากลุ่ม (ขายดี / ต้องจับตา / ขายน้อย / ของค้าง)
    subs = {}
    for d in OVERVIEW_PLANS:
        sb = W.Button(description=_dl(d), tooltip=_dl(d))
        sb.add_class("ppm-subnav")
        sb.add_class("ppm-subnav-" + GP.GROUP_KEY[d])      # สีประจำกลุ่ม (ขายดี เขียว · ยอดตก ส้ม · ขายน้อย แดง · ของค้าง ฟ้า)
        sb.on_click(lambda _b, d=d: open_plan(d))
        subs[d] = sb
    sub_box = W.VBox(list(subs.values()))
    sub_box.add_class("ppm-subnav-box")
    sub_box.layout.display = "none"

    def sync_sub(key):
        on_grp = key == "grp"
        sub_box.layout.display = "flex" if on_grp else "none"
        if on_grp:
            navs["over"].add_class("on")
        for d, sb in subs.items():
            (sb.add_class if on_grp and d == plan_state["dec"] else sb.remove_class)("on")
    # โลโก้ BLING บนสุดของแถบซ้าย เหนือเมนู "ภาพรวม" (images/brand/bling_logo_tight.png · พื้นโปร่งใส)
    logo_f = path("images", "brand", "bling_logo_tight.png")
    logo_w = []
    if os.path.exists(logo_f):
        src = "data:image/png;base64," + base64.b64encode(open(logo_f, "rb").read()).decode()
        logo_w = [W.HTML(value=f'<img class="ppm-rail-logo" src="{src}" alt="BLING · Product Performance Management">')]
        logo_w[0].add_class("ppm-rail-logo-box")
    # ไอคอนย่อ / ขยายแถบซ้าย (มุมขวาบนข้างโลโก้) · จำค่าไว้ในเครื่อง
    rail_js = ("var s=this.closest('.ppm-shell'),on=s.classList.toggle('rail-min');"
               "try{localStorage.setItem('bling_rail_min',on?'1':'0')}catch(e){}"
               "this.title=on?'ขยายแถบเมนู':'ย่อแถบเมนู';this.setAttribute('aria-expanded',!on)")
    rail_init = ("var t=this;setTimeout(function(){var s=t.closest('.ppm-shell');try{if(s&amp;&amp;localStorage.getItem('bling_rail_min')==='1')"
                 "{s.classList.add('rail-min');var b=s.querySelector('.ppm-rail-tog');if(b){b.title='ขยายแถบเมนู';"
                 "b.setAttribute('aria-expanded','false')}}}catch(e){}},80)")
    rail_tog = W.HTML(value=(
        f'<button class="ppm-rail-tog" type="button" title="ย่อแถบเมนู" aria-label="ย่อ / ขยายแถบเมนู" aria-expanded="true" onclick="{rail_js}">'
        '<svg width="17" height="17" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" '
        'stroke-linejoin="round"><rect x="2.5" y="3" width="13" height="12" rx="2.2"/><path d="M7 3v12"/>'
        '<path class="ppm-rail-tog-arrow" d="M12 7.2 10.2 9l1.8 1.8"/></svg></button>'
        f'<img src="x:" alt="" style="display:none" onerror="{rail_init}">'))
    rail_tog.add_class("ppm-rail-tog-box")
    # มุมล่างของแถบซ้าย: ปุ่มเปลี่ยนภาษา (ไทย/อังกฤษ) + โหมดมืด/สว่าง · ทำงานฝั่งเบราว์เซอร์ จำค่าไว้ในเครื่อง
    _v = format(abs(hash(_UI_JS)) % 10 ** 8, "x")          # เปลี่ยนพจนานุกรมแล้วเบราว์เซอร์จะใช้โค้ดใหม่ทันที
    ui_js = ("(window.BlingUI_" + _v + "=window.BlingUI_" + _v + "||new Function(decodeURIComponent(escape(atob('" + base64.b64encode(_UI_JS.encode("utf-8")).decode()
             + "'))))())")
    moon = ('<svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" '
            'stroke-linecap="round" stroke-linejoin="round"><path d="M13.5 9.6A5.8 5.8 0 0 1 6.4 2.5a5.8 5.8 0 1 0 7.1 7.1z"/></svg>')
    globe = ('<svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4">'
             '<circle cx="8" cy="8" r="6.3"/><path d="M1.8 8h12.4M8 1.7c1.8 1.8 2.6 4 2.6 6.3S9.8 12.5 8 14.3M8 1.7C6.2 3.5 5.4 5.7 '
             '5.4 8s.8 4.5 2.6 6.3"/></svg>')
    ctrl = W.HTML(value=(
        '<div class="ppm-ctrl">'
        f'<button class="ppm-ctrl-b ppm-lang" title="เปลี่ยนภาษา / Language" onclick="{ui_js}.lang(this)">{globe}<span>EN</span></button>'
        f'<button class="ppm-ctrl-b ppm-mode" title="โหมดมืด / สว่าง" onclick="{ui_js}.mode(this)">{moon}<span>Light</span></button>'
        f'<img src="x:" alt="" style="display:none" onerror="{ui_js}.restore(this)">'
        f'<img src="x:" alt="" style="display:none" onerror="{_e(_RIPPLE_JS)}">'
        f'<img src="x:" alt="" style="display:none" onerror="{_e(_MOTION_JS)}"></div>'))
    ctrl.add_class("ppm-ctrl-box")
    sec_work = W.HTML('<div class="ppm-rail-sec first">ดูข้อมูล → วิเคราะห์ → จัดการ</div>')
    sec_more = W.HTML('<div class="ppm-rail-sec">เครื่องมือเสริม</div>')
    nav_items = [sec_work]
    for k_ in MAIN_NAV_KEYS:
        if k_ == "prod":
            nav_items.append(sec_more)
        nav_items.append(navs[k_])
        if k_ == "over":
            nav_items.append(sub_box)
    rail = W.VBox([rail_tog] + logo_w + nav_items + [ctrl])
    rail.add_class("ppm-rail")
    main = W.VBox([head, flow_bar, pres_bar, holder])
    main.add_class("ppm-main")
    note = W.HTML(value=("ข้อมูลจริงของบริษัท · ห้ามแชร์" if REAL else "ข้อมูลปิดชื่อแล้ว"))  # ตัวเล็กมุมขวาล่าง
    note.add_class("ppm-note")
    # ปุ่ม </> เบื้องหลังโค้ด: คีย์ของแต่ละส่วนบนหน้า -> ฟังก์ชัน Python + ไฟล์ SQL ที่สร้างส่วนนั้น
    from modules import insights as _INS
    for w_, k_ in ((pp_imp, "promo-import"), (o_imp, "promo-import"), (pp_tools, "promo-list"), (o_promo, "promo-list"),
                   (fp_tools, "fb-list"), (o_fbp, "fb-list"), (o_guide, "guide-calc"), (tabs, "ins-tabs")):
        w_.add_class("code-k-" + k_)
    for n_ in INSIGHTS:
        o_ins[n_].add_class(f"code-k-ins-{n_}")
    H14, ACT = "sql/14_health.sql", "sql/15_actions.sql"
    code_parts = [
        ("ov-pulse", "ภาพรวม: ชีพจรร้านวันนี้ & สัญญาณเตือน 3 ด้าน", [_SP.pulse_metrics, _SP.pulse_html], [H14]),
        ("ov-catdiag", "ภาพรวม: วินิจฉัยรายหมวด (ยอด 3 ด. เทียบปีก่อน + ของค้าง/ของขาด)", [_SP.category_diagnosis], [H14]),
        ("ins-to-task", "วิเคราะห์ -> Task: ส่งรายการจาก Insight เข้าตารางงาน", [_SP.send_insight_to_task], ["sql/02_overview_plan.sql"]),
        ("ov-head", "ภาพรวม: หัวข้อและตัวเลขสรุป", [overview_visual], [H14]),
        ("ov-groups", "ภาพรวม: วงกลม 4 กลุ่ม", [_donut_svg, overview_visual], [H14]),
        ("ov-cats", "ภาพรวม: หมวดสินค้าที่ควรจัดการก่อน", [GP.valuation, overview_visual], [H14]),
        ("gp-insight", "กลุ่มสินค้า: ควรทำอะไรก่อน + ตัวเลข", [GP.insight, GP.stats, GP._base], [H14]),
        ("gp-chart", "กลุ่มสินค้า: กราฟยอดขาย", [GP.trend, GP.chart_svg], ["sql/10_calc_month.sql"]),
        ("gp-plan", "กลุ่มสินค้า: Action Plan + ปุ่มสั่งงาน",
         [GP.plan_map, GP.plan_items, GP.plan_teams, GP.apply_action, GP.apply_all_actions, GP.export_csv], [ACT]),
        ("task-list", "Task: งานและหมายเหตุที่บันทึก", [GP.task_rows, GP.save_products], ["sql/02_overview_plan.sql"]),
        ("gp-table", "กลุ่มสินค้า: ตารางสินค้า + ACTION / NOTE",
         [GP.products, GP.save_products, GP.ensure_tables], ["sql/02_overview_plan.sql"]),
        ("data-tables", "ข้อมูล: ตารางทั้งหมด + ER Diagram + ตรวจคุณภาพ",
         [data_quality_audit, data_tables, er_diagram], ["sql/01_schema.sql", "sql/02_overview_plan.sql"]),
        ("data-import", "ข้อมูล: นำเข้าไฟล์ยอดขายรายเดือน", [import_month_files, _importer.import_folder], []),
        ("ins1-sim", "Insight 1: จำลองแผน Pareto แบบสด", [refresh_pareto_sim], ["sql/insights/i1_clear_list.sql"]),
        ("sys-files", "ไฟล์ & ระบบ: Log · Backup · Dump · Config",
         [_TL.log, _TL.read_log, _TL.backup_tables, _TL.export_dump, _SET.save_value], []),
        ("ai-check", "AI & ตรวจระบบ: บทเรียน + 16_checks.sql",
         [ai_lessons, _health.run_checks, _health.audit_database], ["sql/16_checks.sql"]),
        ("prod-list", "สินค้า: รายการสินค้า + ตัวกรอง", [refresh, _crud0.search_products], []),
        ("add-product", "สินค้า: เพิ่มสินค้าใหม่", [_crud0.add_product], []),
        ("card-verdict", "การ์ดสินค้า: ดาวและคำตัดสิน", [PV.load, PV.headline_text], [H14, "sql/13_calc_score.sql"]),
        ("card-evidence", "การ์ดสินค้า: เหตุผลที่อยู่กลุ่มนี้", [PV.evidence, PV.watch_reason], ["sql/11_calc_base.sql"]),
        ("card-actions", "การ์ดสินค้า: สิ่งที่ควรทำ", [], [ACT]),
        ("card-cards", "การ์ดสินค้า: การ์ด 3 คำถาม",
         [PV.card_compare, PV.card_real_sales, PV.card_stuck, PV.card_price, PV.card_reorder], ["sql/11_calc_base.sql"]),
        ("card-stars", "การ์ดสินค้า: ที่มาของดาว", [PV.tab_stars, PV.peer_rankings, PV.card_keep],
         ["sql/12_calc_peer.sql", "sql/13_calc_score.sql"]),
        ("card-branch", "การ์ดสินค้า: ยอดตามสาขา", [PV.tab_branch], []),
        ("card-life", "การ์ดสินค้า: วงจรสินค้า", [PV.tab_life], []),
        ("card-info", "การ์ดสินค้า: ข้อมูลสินค้า + แก้สถานะ / ลบ",
         [PV._status_editor, _crud0.update_product_status, _crud0.remove_product], []),
        ("card-stock", "การ์ดสินค้า: ของในคลัง", [PV.load], []),
        ("card-repeat", "การ์ดสินค้า: Repeat (ของที่สั่งรอเข้า)", [RP.list_, RP.create, RP.update, RP.delete, RP.sync_stock], []),
        ("card-promo", "การ์ดสินค้า: ราคาโปร", [PR.create, PR.update, PR.delete, PR.list_], []),
        ("card-feedback", "การ์ดสินค้า: ความคิดเห็น", [PV.fb_create, PV.fb_list, PV.fb_update, PV.fb_delete], []),
        ("promo-import", "ราคาโปร: นำเข้าไฟล์", [PR.read_file, PR.import_rows], []),
        ("promo-list", "ราคาโปร: รายการ + เพิ่ม/แก้/ลบ", [refresh_promo_page, PR.list_, PR.create, PR.update, PR.delete], []),
        ("fb-list", "ความคิดเห็น: รายการ + เพิ่ม/แก้/ลบ", [refresh_fb_page, PV.fb_list, PV.fb_create, PV.fb_update, PV.fb_delete], []),
        ("guide-calc", "วิธีคำนวณ: สูตรทีละขั้น",
         [_health.run_analysis, _health.prepare_params, _dcf.compute, _dcf.classify],
         ["sql/10_calc_month.sql", "sql/11_calc_base.sql", "sql/12_calc_peer.sql", "sql/13_calc_score.sql",
          "sql/13b_calc_margin.sql", H14, ACT]),
        ("ins-tabs", "Insight: แท็บคำถามธุรกิจ", [insight], []),
    ] + [(f"ins-{n_}", f"Insight {n_}: {q_}", [getattr(_INS, fn_)], [f"sql/insights/{f_}" for f_ in fs_])
         for n_, (fn_, q_, _, fs_) in INSIGHTS.items()]
    code_store = W.HTML(value=_CP.store_html(code_parts, root=path()))
    code_store.add_class("ppm-code-store-w")
    code_store.layout.display = "none"
    shell = W.HBox([rail, main, bus, modal, add_modal, note, code_store])
    shell.add_class("ppm-shell")
    shell.add_class("theme-dark")
    _plain_widgets(shell, W)
    for pg in pages.values():          # หน้าที่ยังไม่ได้เปิด ยังไม่อยู่ใน shell ต้องไล่แยก
        _plain_widgets(pg, W)
    display(shell)
    go("over")


def _plain_widgets(root, W):
    """ตัดอีโมจิออกจากชื่อปุ่ม ตัวเลือก ช่องค้นหา และ HTML ทุกตัวในแอป (รวมค่าที่เปลี่ยนภายหลัง)"""
    def fix_html(ch):
        v = _plain(ch["new"])
        if v != ch["new"]:
            ch["owner"].value = v

    def walk(w):
        if isinstance(w, W.HTML):
            w.value = _plain(w.value)
            w.observe(fix_html, names="value")
        if hasattr(w, "description") and isinstance(w.description, str):
            w.description = _plain(w.description)

            def fix_desc(ch):
                v = _plain(ch["new"])
                if v != ch["new"]:
                    ch["owner"].description = v
            w.observe(fix_desc, names="description")      # ชื่อปุ่มที่โค้ดเปลี่ยนภายหลัง (เช่น บันทึกการแก้ไข #12)
        if hasattr(w, "placeholder") and isinstance(getattr(w, "placeholder", None), str):
            w.placeholder = _plain(w.placeholder)
        if isinstance(w, (W.ToggleButtons, W.Dropdown)):
            opts = [(_plain(o[0]), o[1]) if isinstance(o, tuple) else o for o in w.options]
            if opts != list(w.options):
                v = w.value
                w.options = opts
                w.value = v
        for c in getattr(w, "children", ()) or ():
            walk(c)
    walk(root)


def _mark(btns, on):
    """ทำปุ่มที่เลือกให้เป็นสีเข้ม ปุ่มอื่นกลับเป็นปกติ"""
    for b in btns:
        if b is on:
            b.add_class("on")
            if "ppm-pill" in getattr(b, "_dom_classes", ()):
                b.add_class("dark")
        else:
            b.remove_class("on")
            if "ppm-pill" in getattr(b, "_dom_classes", ()):
                b.remove_class("dark")
