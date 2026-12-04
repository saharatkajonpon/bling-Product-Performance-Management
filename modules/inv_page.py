"""
inv_page.py : หน้า "Inventory Class" ในแอป Jupyter (เมนูซ้าย) · หน้าร้านว่าของขาด คลังว่าของล้น
แท็บย่อย: ภาพรวม 3 ชั้น · Insight 4 เรื่อง · เป้าหมาย KPI · งาน action (CRUD) · อัปโหลด + คำนวณ · เกณฑ์ + วิธีคิด
ตัวเลขทุกตัวมาจาก SQL (sql/32_inv_calc.sql + sql/insights/inv_*.sql) ผ่าน modules/inv_class.py
"""
import base64
import os

from modules import inv_class as IC
from modules.importer import no_to_ym
from modules.settings import CFG, path

CSS = """<style>
.ic-cls{white-space:nowrap;display:inline-block;min-width:44px;text-align:center;border-radius:999px;padding:1px 9px;font-size:12px;font-weight:700;color:#fff}
.ic-A{background:#3F7D4E}.ic-B{background:#2E8B8B}.ic-C{background:#C9A227;color:#2E2622}.ic-Dead{background:#B5443B}
.ic-New{background:#5A6F8F}.ic-Inactive{background:#9A9A9A}
.ic-inv{white-space:nowrap;display:inline-block;border-radius:6px;padding:1px 8px;font-size:12px;font-weight:600}
.ic-StockOut{background:#F3DED6;color:#A44A3A}.ic-Balanced{background:#E7E9D6;color:#5B6B3A}
.ic-OverStock{background:#F4E7CF;color:#9A6B2E}.ic-Inactive2{background:#ECE6DE;color:#7A7067}
.ic-find{border-left:4px solid #3B302A;padding:8px 12px;margin:8px 0;background:#FBF7F1;border-radius:8px}
.ic-plan li{margin:3px 0}
.ic-why{color:#5E544C;font-size:12.5px;line-height:1.5}
.ic-ok{color:#5B6B3A;font-weight:700}.ic-bad{color:#A44A3A;font-weight:700}
</style>"""

MEMBERS = {1: "MEMBER_1", 2: "MEMBER_2", 3: "MEMBER_3"}


def _m(no):
    return CFG.get(MEMBERS.get(no, ""), "")


def cls_badge(c):
    return f'<span class="ic-cls ic-{c}">{c}</span>' if c else ""


def inv_badge(s):
    k = {"Stock Out": "StockOut", "Balanced": "Balanced", "Over Stock": "OverStock", "Inactive": "Inactive2"}.get(s, "")
    return f'<span class="ic-inv ic-{k}">{IC.INV_TH.get(s, s)}</span>'


def mb(v, d=1):
    """บาท -> ล้านบาท"""
    try:
        return f"{float(v) / 1e6:,.{d}f}"
    except (TypeError, ValueError):
        return "-"


def _line_svg(rows, keys, labels, colors, w=760, h=230):
    """กราฟเส้นง่าย ๆ (SVG) · rows = list ของ dict ที่มี ym + ค่าตาม keys"""
    if not rows:
        return ""
    vals = [float(r.get(k) or 0) for r in rows for k in keys]
    top = max(vals + [1]) * 1.1
    pl, pr, pt, pb = 46, 12, 14, 34
    X = lambda i: pl + (w - pl - pr) * i / max(1, len(rows) - 1)  # noqa: E731
    Y = lambda v: pt + (h - pt - pb) * (1 - float(v or 0) / top)  # noqa: E731
    g = "".join(f'<line x1="{pl}" x2="{w - pr}" y1="{Y(top * t / 4):.1f}" y2="{Y(top * t / 4):.1f}" stroke="#ECE3D7"/>'
                f'<text x="{pl - 6}" y="{Y(top * t / 4) + 4:.1f}" font-size="10" text-anchor="end" fill="#9A8F84">{top * t / 4:,.0f}</text>'
                for t in range(5))
    xl = "".join(f'<text x="{X(i):.1f}" y="{h - 14}" font-size="9.5" text-anchor="middle" fill="#9A8F84">{r["ym"][2:]}</text>'
                 for i, r in enumerate(rows) if i % 3 == 0 or i == len(rows) - 1)
    ln = ""
    for k, c in zip(keys, colors):
        pts = " ".join(f"{X(i):.1f},{Y(r.get(k)):.1f}" for i, r in enumerate(rows) if r.get(k) is not None)
        ln += f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="2.2"/>'
    lg = "".join(f'<span style="display:inline-flex;align-items:center;gap:5px;margin-right:14px;font-size:12px">'
                 f'<i style="width:14px;height:3px;background:{c};display:inline-block"></i>{lb}</span>'
                 for lb, c in zip(labels, colors))
    return f'<div>{lg}</div><svg viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px">{g}{xl}{ln}</svg>'


# =====================================================================
def page(db):
    """สร้างหน้า Inventory Class (คืน ipywidgets.VBox และฟังก์ชัน render)"""
    import ipywidgets as W
    from modules import nb_ui as U
    _e, _n, _show, _table, _kpis = U._e, U._n, U._show, U._table, U._kpis

    state = {"m": 0}
    tabs = W.ToggleButtons(options=[("ภาพรวม 3 ชั้น", "over"), ("Insight 4 เรื่อง", "ins"), ("เป้าหมาย KPI", "kpi"),
                                    ("งาน action", "task"), ("อัปโหลด + คำนวณ", "up"), ("เกณฑ์ + วิธีคิด", "rule")],
                           style={"button_width": "auto"})
    tabs.add_class("ppm-tabs")
    out = {k: W.Output() for k in ("over", "list", "ins", "kpi", "task", "up", "rule")}

    def month():
        state["m"] = IC.current_month(db)
        return state["m"]

    def need_calc():
        _show('<div class="ppm-card"><h3>ยังไม่ได้คำนวณ</h3><div class="muted">ไปที่แท็บ "อัปโหลด + คำนวณ" แล้วกด '
              '"คำนวณ 3 ชั้นใหม่" (ใช้เวลาไม่กี่วินาที)</div></div>')

    # ------------------------------------------------------------ ภาพรวม 3 ชั้น
    f_inv = W.Dropdown(options=[("สถานะสต็อก: ทั้งหมด", "")] + [(f"{IC.INV_TH[k]} ({k})", k) for k in IC.INV_TH], value="",
                       layout=W.Layout(width="210px"))
    f_st = W.Dropdown(options=[("สถานะสินค้า: ทั้งหมด", ""), ("ACTIVE (ยังขาย)", "ACTIVE"), ("Discontinued (เลิกขาย)", "Discontinued")],
                      value="", layout=W.Layout(width="210px"))
    f_cls = W.Dropdown(options=[("Class: ทั้งหมด", "")] + [(c, c) for c in IC.CLASS_ORDER], value="", layout=W.Layout(width="150px"))
    f_rule = W.Dropdown(options=[("action: ทั้งหมด", "")] + [(f"{i}", i) for i in range(1, 17)], value="", layout=W.Layout(width="140px"))
    f_txt = W.Text(placeholder="ค้นรหัส / ชื่อสินค้า", layout=W.Layout(width="200px"))
    b_find = W.Button(description="ค้นหา", layout=W.Layout(width="auto"))
    b_csv = W.Button(description="ส่งออก CSV ทั้งเดือน", layout=W.Layout(width="auto"))

    def render_over():
        m = month()
        if not m:
            return need_calc()
        s = IC.summary(db, m)
        snap = (db.one("SELECT COUNT(*) AS n FROM inv_stock_month WHERE month_no = ?", (m,)) or {}).get("n")
        _show(f'<div class="ppm-card"><h3 style="margin:0">หน้าร้านว่าของขาด · คลังว่าของล้น: ทั้งสองฝั่งพูดถูก</h3>'
              f'<div class="muted">เดือนข้อมูล {_e(no_to_ym(m))} · สต็อก{"จากไฟล์สิ้นเดือน" if snap else "วันนี้ (ยังไม่มีไฟล์สิ้นเดือน)"} · '
              f'สินค้า {_n(s["sku"])} ตัว (ACTIVE + Discontinued) · เงินเป็นทุน (แปลงตัวเลขแล้ว)</div></div>')
        _show(_kpis([
            ("📦", "มูลค่าสต็อกในคลัง (ทุน)", f"{mb(s['coi_stock'])} ล้าน",
             f"สั่งไว้ ยังไม่เข้าคลัง {mb(s['incoming_cost'])} ล้าน (ไม่รวมในตัวเลขนี้)", "info"),
            ("🧱", "ของเกินที่อยู่ในคลังแล้ว (ทุน)", f"{mb(s['warehouse_excess'])} ล้าน",
             f"= {((s['warehouse_excess'] or 0) / (s['coi_stock'] or 1) * 100):,.0f}% ของสต็อกในคลัง · ของที่สั่งไว้จะเกินเพิ่มอีก "
             f"{mb((s['excess_coi'] or 0) - (s['warehouse_excess'] or 0))} ล้าน", "wait"),
            ("🚫", "ของขาด (ยังขายอยู่)", f"{_n(s['out_active'])} ตัว",
             f"เติมแล้วได้กำไรคืน {mb(s['profit_restock'], 2)} ล้าน/เดือน", "bad"),
            ("✅", "สต็อกพอดี", f"{_n(s['bal_n'])} ตัว", f"ไม่เคลื่อนไหว (ซ่อน) {_n(s['inactive_n'])} ตัว", "ok"),
        ]))
        if s["check_n"]:
            _show(f'<div class="ppm-card" style="border-color:#A44A3A">⚠️ สต็อกติดลบ {_n(s["check_n"])} ตัว: แยกไว้กลุ่ม "ต้องตรวจข้อมูล" '
                  f'(ดูคอลัมน์ data_check)</div>')
        rows = IC.matrix(db, m)
        for r in rows:
            r["inv_b"], r["cls_b"] = inv_badge(r["inv_status"]), cls_badge(r["class_code"])
        _show('<div class="ppm-card"><h3 style="margin:0 0 6px">ตาราง 3 ชั้น: สถานะสต็อก x สถานะสินค้า x Class → action</h3>'
              '<div class="muted">เรียงตามของเกินมากสุด · คนทำ / คนอนุมัติ = ข้อเสนอของกลุ่ม (แก้ได้ในแท็บ งาน action)</div>' +
              _table(rows, [("inv_b", "สต็อก", lambda v: v), ("product_status", "สินค้า"), ("cls_b", "Class", lambda v: v),
                            ("rule_no", "#"), ("action_th", "ต้องทำอะไร"), ("owner_team", "คนทำ"), ("approver", "คนอนุมัติ"),
                            ("sku", "ตัว", lambda v: _n(v)), ("coi_stock", "ในคลัง (ล้าน)", lambda v: mb(v, 2)),
                            ("excess_coi", "เกินรวมกำลังเข้า (ล้าน)", lambda v: mb(v, 2))],
                     right=("sku", "coi_stock", "excess_coi")) + "</div>")
        U._sql_box(["sql/32_inv_calc.sql"], "SQL จัด 3 ชั้น (ขั้น A → D)")
        U._py_box([IC.run, IC.matrix, IC.summary], "โค้ด Python สั่งคำนวณ + สรุปตาราง 3 ชั้น")

    def render_list(*_):
        out["list"].clear_output(wait=True)
        m = state["m"] or month()
        if not m:
            return
        rows = IC.products(db, m, f_inv.value, f_st.value, f_cls.value, f_rule.value, f_txt.value.strip(), limit=60)
        for r in rows:
            r["cls_b"], r["inv_b"] = cls_badge(r["class_code"]), inv_badge(r["inv_status"])
            r["cover_t"] = "ไม่มียอดขาย" if r["cover_month"] is None else _n(r["cover_month"], 1)
        with out["list"]:
            _show('<div class="ppm-card"><h3 style="margin:0 0 6px">รายชื่อสินค้า (60 อันดับแรกตามเงินที่เกี่ยวข้อง)</h3>' +
                  _table(rows, [("product_id", "รหัส"), ("product_name", "ชื่อ"), ("mch1_name", "หมวด"),
                                ("product_status", "สินค้า"), ("cls_b", "Class", lambda v: v), ("inv_b", "สต็อก", lambda v: v),
                                ("trim_qty", "ขาย/ด.", lambda v: _n(v, 1)), ("stock_qty", "สต็อก", lambda v: _n(v)),
                                ("repeat_qty", "กำลังมา", lambda v: _n(v)), ("cover_t", "ขายได้อีก (ด.)"),
                                ("need_month", "ต้องมี (ด.)", lambda v: _n(v, 1)), ("excess_coi", "เกินรวมกำลังเข้า (บาท)", lambda v: _n(v)),
                                ("profit_restock", "กำไรคืน/ด.", lambda v: _n(v)), ("rule_no", "#"), ("action_th", "ต้องทำอะไร")],
                         right=("trim_qty", "stock_qty", "repeat_qty", "cover_t", "need_month", "excess_coi", "profit_restock"))
                  + "</div>")

    def do_csv(_):
        with out["list"]:
            f = IC.export_csv(db, state["m"] or month())
            _show(f'<div class="gp-ok">ส่งออกแล้ว: {_e(os.path.relpath(f, path()))}</div>')

    b_find.on_click(render_list)
    b_csv.on_click(do_csv)
    for w_ in (f_inv, f_st, f_cls, f_rule):
        w_.observe(render_list, names="value")
    over_box = W.VBox([out["over"], W.HBox([f_inv, f_st, f_cls, f_rule, f_txt, b_find, b_csv],
                                           layout=W.Layout(flex_flow="row wrap", gap="6px")), out["list"]])

    # ------------------------------------------------------------ Insight 4 เรื่อง
    def render_ins():
        m = month()
        if not m:
            return need_calc()
        s = IC.summary(db, m)
        # IC-1
        r1 = IC.insight(db, 1)
        tot = sum(r["excess_m"] or 0 for r in r1)
        top = r1[0] if r1 else {}
        clear = sum(r["excess_m"] or 0 for r in r1 if r["rule_no"] in (10, 11, 13))
        _show(f'<div class="ppm-card"><h3 style="margin:0">IC-1 · เงินจมอยู่ตรงไหน <span class="muted">· {_e(_m(1))}</span></h3>'
              f'<div class="ic-find">ของเกินรวม <b>{tot:,.1f} ล้าน</b> · มากสุดคือ action #{top.get("rule_no")} '
              f'<b>{_e(top.get("action_th"))}</b> = {top.get("excess_m", 0):,.1f} ล้าน ({top.get("excess_pct", 0)}%) '
              f'ในตัวขายดี {top.get("sku", 0):,} ตัว · ขายได้อีกเฉลี่ย {top.get("cover_avg")} เดือน (SD {top.get("cover_sd")}) '
              f'แปลว่า<b>ปัญหาหลักคือสั่งตัวขายดีเกิน ไม่ใช่ของขายไม่ออก</b></div>' +
              _table(r1, [("rule_no", "#"), ("inv_status", "สต็อก"), ("product_status", "สินค้า"), ("class_list", "Class"),
                          ("action_th", "ต้องทำอะไร"), ("sku", "ตัว", lambda v: _n(v)), ("stock_m", "ในคลัง (ล้าน)"), ("excess_m", "เกินรวมกำลังเข้า (ล้าน)"),
                          ("excess_pct", "% ของเกิน"), ("cover_avg", "ขายได้อีก เฉลี่ย"), ("cover_sd", "SD")],
                     right=("sku", "stock_m", "excess_m", "excess_pct", "cover_avg", "cover_sd")) +
              f'<ol class="ic-plan"><li>จัดซื้อ: งดเปิดใบสั่งใหม่ใน #9 จนกว่าจะกลับมาพอดี (ใบที่ส่งออกไปแล้วเลื่อนไม่ได้ เพราะมีค่าฝากของ)</li>'
              f'<li>การตลาด: ระบายกลุ่ม #10 #11 #13 ที่ขายช้า/เลิกขาย รวม {clear:,.1f} ล้าน ช่วงเซลปลายปี</li>'
              f'<li>VM: #14 เลิกขายแต่ยังขายดี ไม่ลดราคา ย้ายตัวโชว์ไปสาขาที่ขายได้</li></ol></div>')
        U._sql_box(["inv_i1_money_stuck.sql"], "SQL Insight IC-1")
        # IC-2
        r2 = IC.insight(db, 2)
        a = next((r for r in r2 if r["class_code"] == "A"), {})
        new = next((r for r in r2 if r["class_code"] == "New"), {})
        back = sum(r["profit_back_month"] or 0 for r in r2)
        fixed = sum(r["profit_lost_fixed"] or 0 for r in r2)
        _show(f'<div class="ppm-card"><h3 style="margin:0">IC-2 · ของขาดเสียเงินเท่าไร เติมแล้วได้คืนเท่าไร '
              f'<span class="muted">· {_e(_m(2))}</span></h3>'
              f'<div class="ic-find">สินค้าที่ยังขายอยู่ขาดของ {sum(r["sku"] for r in r2):,} ตัว · ตัวขายดี (A) ขาด {a.get("sku", 0)} ตัว '
              f'<b>และไม่มีของกำลังมาเลย {a.get("sku", 0) - a.get("sku_with_repeat", 0)} ตัว</b> · '
              f'กำไรที่เสียไปแล้วแน่ ๆ (สั่งวันนี้ก็มาไม่ทัน Lead Time) <b>{fixed / 1e6:,.2f} ล้าน</b> · '
              f'ถ้าเติมของ ได้กำไรคืนเดือนละ <b>{back / 1e6:,.2f} ล้าน</b> โดย {new.get("profit_back_month", 0) / max(back, 1) * 100:,.0f}% '
              f'มาจากสินค้าใหม่ที่เปิดตัวดี</div>' +
              _table(r2, [("class_code", "Class", cls_badge), ("sku", "ตัว"), ("sku_with_repeat", "มีของกำลังมา"),
                          ("sku_zero_stock", "สต็อก 0"), ("lost_sales_month", "ยอดขายที่หาย/ด.", lambda v: _n(v)),
                          ("profit_lost_fixed", "กำไรที่เสียแน่ๆ", lambda v: _n(v)), ("profit_back_month", "กำไรคืน/ด. ถ้าเติม", lambda v: _n(v)),
                          ("short_avg", "ขาดเฉลี่ย (ด.)"), ("normal_qty_avg", "ขายปกติ/ด.")],
                     right=("sku", "sku_with_repeat", "sku_zero_stock", "lost_sales_month", "profit_lost_fixed",
                            "profit_back_month", "short_avg", "normal_qty_avg")) +
              '<ol class="ic-plan"><li>จัดซื้อ: สั่งเติม A (#1) ทันที เรียงตามกำไรคืน/เดือน ไม่ใช่ตามจำนวนชิ้น</li>'
              '<li>ทีมสินค้า: สินค้าใหม่ (#4) เทียบยอดเปิดตัวกับกลุ่ม ถ้าอยู่ระดับ A/B ให้สั่งรอบสอง</li>'
              '<li>Dead / C ที่ขาด (#3) ไม่ต้องเติม ขายแบบสั่งตามออเดอร์ ไม่เสียเงินจม</li></ol></div>')
        U._sql_box(["inv_i2_stockout_money.sql"], "SQL Insight IC-2")
        # IC-3
        r3 = IC.insight(db, 3)
        if r3 and any(r["stock_all_m"] for r in r3):
            last6 = [r for r in r3 if r["inflow_a_m"] is not None][-6:]
            inA, soA = sum(r["inflow_a_m"] for r in last6), sum(r["sold_a_m"] for r in last6)
            first, lastr = r3[0], r3[-1]
            _show(f'<div class="ppm-card"><h3 style="margin:0">IC-3 · มูลค่าสต็อกรายเดือน: ตอนยอดตก ยังรับของเข้าต่อ '
                  f'<span class="muted">· {_e(_m(3))}</span></h3>'
                  f'<div class="ic-find">6 เดือนล่าสุด ตัวขายดี (A) รับเข้า <b>{inA:,.1f} ล้าน</b> แต่ขายออก <b>{soA:,.1f} ล้าน</b> '
                  f'(รับเข้า {inA / soA if soA else 0:,.2f} เท่าของที่ขาย) · สต็อก A จาก {first["stock_a_m"]} ล้าน ({first["ym"]}) '
                  f'เป็น {lastr["stock_a_m"]} ล้าน ({lastr["ym"]}) · ของเกินจึงมาจากการสั่งตามแผนเดิมตอนยอดขายชะลอ</div>' +
                  _line_svg(r3, ["stock_a_m", "inflow_a_m", "sold_a_m"],
                            ["สต็อก A ต้นเดือน (ล้าน)", "A รับเข้าในเดือน", "A ขายออกในเดือน"], ["#3F7D4E", "#C9A227", "#A44A3A"]) +
                  _more_tbl(U, r3) +
                  '<ol class="ic-plan"><li>จัดซื้อ: ทุกเดือนดูเส้น "รับเข้า" เทียบ "ขายออก" ของ A ถ้ารับเข้า > 1.2 เท่า 2 เดือนติด ให้ทบทวนใบสั่งถัดไป</li>'
                  '<li>ผูกการสั่งของกับ "ขายได้อีกกี่เดือน" ของแต่ละตัว (งดสั่งเมื่อเกินที่ต้องมี + 2 เดือน)</li></ol></div>')
        else:
            _show('<div class="ppm-card"><h3>IC-3 · มูลค่าสต็อกรายเดือน</h3><div class="muted">ฐานข้อมูลนี้ไม่มีทุนต่อชิ้น '
                  '(ฉบับทีมปิดข้อมูลทุน) จึงคิดมูลค่าไม่ได้ · ดูได้ในฐานข้อมูลจริงในเครื่อง</div></div>')
        U._sql_box(["inv_i3_stock_month.sql"], "SQL Insight IC-3")
        # IC-4
        lv = db.query("SELECT group_level, COUNT(*) AS n FROM inv_result WHERE month_no = ? GROUP BY group_level ORDER BY group_level", (m,))
        _show('<div class="ppm-card"><h3 style="margin:0">IC-4 · กลุ่มเทียบที่เล็กเกินไปทำให้ Class เพี้ยน → รวมกลุ่ม '
              '<span class="muted">· ทั้งกลุ่ม</span></h3>'
              '<div class="ic-find">ทดสอบย้อนหลัง (ใช้ Class ปีที่แล้วทาย "ปีนี้ยังขายดีไหม"): กลุ่มที่มีสินค้า 5-9 ตัว ทายถูกจาก 65% เป็น <b>88%</b> '
              'เมื่อเทียบกับทั้ง MCH1 · กลุ่ม 3-4 ตัว 65% → 78% · กลุ่ม 2 ตัวทายถูก 50% เท่ากับสุ่ม · กลุ่ม 10 ตัวขึ้นไปถูก 85% อยู่แล้ว '
              '→ <b>ตั้งขั้นต่ำ 10 ตัว</b></div>' +
              _table([{"lv": IC.LEVEL_TH.get(r["group_level"]), "n": r["n"]} for r in lv],
                     [("lv", "เทียบกับกลุ่ม"), ("n", "จำนวนสินค้าเดือนนี้", lambda v: _n(v))], right=("n",)) +
              '<div class="muted">ตรวจซ้ำได้ด้วย python work/inventory_class/backtest_group_size.py</div></div>')
        U._py_box([IC.insight], "โค้ด Python รัน Insight (ไฟล์ SQL)")

    # ------------------------------------------------------------ KPI
    k_code = W.Dropdown(options=[], layout=W.Layout(width="120px"))
    k_tgt = W.FloatText(description="เป้า", layout=W.Layout(width="170px"))
    k_due = W.Text(description="ภายใน", placeholder="2027-01", layout=W.Layout(width="180px"))
    k_save = W.Button(description="บันทึกเป้า", button_style="primary", layout=W.Layout(width="auto"))
    k_msg = W.HTML()

    def render_kpi():
        m = month()
        if not m:
            return need_calc()
        rows = IC.kpi_board(db, m)
        k_code.options = [(r["kpi_code"], r["kpi_code"]) for r in rows]
        for r in rows:
            r["now_t"] = "-" if r["current"] is None else f'{r["current"]:,.2f}'
            r["ok_t"] = ('<span class="ic-ok">ถึงเป้า</span>' if r["ok"] else '<span class="ic-bad">ยังไม่ถึง</span>'
                         if r["ok"] is not None else "-")
            r["dir_t"] = "ยิ่งน้อยยิ่งดี" if r["direction"] == "down" else "ยิ่งมากยิ่งดี"
            r["why_t"] = f'<div class="ic-why">{_e(r["why_th"])}</div>'
        _show('<div class="ppm-card"><h3 style="margin:0 0 4px">เป้าหมายของตัววัดผล: วัดอะไร · ตอนนี้เท่าไร · ต้องถึงเท่าไร เมื่อไร · ทำไม</h3>'
              '<div class="muted">ฐาน = ข้อมูลจริง ต.ค. 2569 · ค่าตอนนี้คิดจาก SQL ทุกครั้งที่เปิด · กดคำนวณทุกเดือนแล้วดูว่าขยับเข้าเป้าไหม</div>' +
              _table(rows, [("kpi_code", "KPI"), ("kpi_name", "วัดอะไร"), ("unit_th", "หน่วย"), ("dir_t", "ทิศ"),
                            ("baseline_value", f"ฐาน", lambda v: _n(v, 2)), ("target_value", "เป้า", lambda v: _n(v, 2)),
                            ("due_ym", "ภายใน"), ("now_t", "ตอนนี้"), ("ok_t", "ผล", lambda v: v), ("owner_team", "เจ้าของ"),
                            ("why_t", "ทำไมตั้งเกณฑ์นี้", lambda v: v)],
                     cell_override={"ok_t": "ok_t", "why_t": "why_t"}, right=("baseline_value", "target_value", "now_t")) + "</div>")
        hist = IC.insight(db, 4)
        _show('<div class="ppm-card"><h3 style="margin:0 0 4px">ติดตามรายเดือน</h3>' +
              _table(hist, [("ym", "เดือน"), ("sku", "สินค้า"), ("k1", "K1 ของเกิน (ล้าน)"), ("k2", "K2 A ขาด (%)"),
                            ("k3", "K3 พอดี (%)"), ("k4", "K4 กำไรเสีย/ด. (ล้าน)")], right=("sku", "k1", "k2", "k3", "k4")) +
              '<div class="muted">เดือนใหม่: อัปโหลดยอดขาย + สต็อกสิ้นเดือน แล้วกดคำนวณ ระบบเก็บผลแยกเดือน (inv_result มีเดือนอยู่ใน Primary Key)</div></div>')
        U._sql_box(["inv_i4_kpi_track.sql"], "SQL ติดตาม KPI")

    def save_kpi(_):
        try:
            IC.update_kpi(db, k_code.value, k_tgt.value, k_due.value.strip())
            k_msg.value = f'<div class="ppm"><div class="gp-ok">บันทึกเป้า {_e(k_code.value)} แล้ว (UPDATE inv_kpi_target)</div></div>'
            U._safe(out["kpi"], render_kpi)
        except Exception as ex:  # noqa: BLE001
            k_msg.value = f'<div class="ppm"><div class="muted" style="color:#A44A3A">{_e(ex)}</div></div>'

    def fill_kpi(ch=None):
        r = db.one("SELECT target_value, due_ym FROM inv_kpi_target WHERE kpi_code = ?", (k_code.value,)) if k_code.value else None
        if r:
            k_tgt.value, k_due.value = float(r["target_value"]), r["due_ym"]
    k_code.observe(fill_kpi, names="value")
    k_save.on_click(save_kpi)
    kpi_box = W.VBox([out["kpi"], W.HTML('<div class="ppm"><b>แก้เป้า (CRUD: Update)</b></div>'),
                      W.HBox([k_code, k_tgt, k_due, k_save], layout=W.Layout(gap="6px")), k_msg])

    # ------------------------------------------------------------ งาน action (CRUD)
    t_pid = W.Text(placeholder="รหัสสินค้า เช่น L031705", layout=W.Layout(width="190px"))
    t_owner = W.Text(placeholder="ชื่อคนรับงาน", layout=W.Layout(width="150px"))
    t_note = W.Text(placeholder="หมายเหตุ", layout=W.Layout(width="230px"))
    t_add = W.Button(description="เพิ่มงาน", button_style="primary", layout=W.Layout(width="auto"))
    t_filter = W.Dropdown(options=["ทั้งหมด"] + IC.STATES, value="ทั้งหมด", layout=W.Layout(width="130px"))
    t_id = W.IntText(description="งาน #", layout=W.Layout(width="150px"))
    t_state = W.Dropdown(options=IC.STATES, layout=W.Layout(width="120px"))
    t_upd = W.Button(description="แก้สถานะ", layout=W.Layout(width="auto"))
    t_del = W.Button(description="ลบงาน", button_style="danger", layout=W.Layout(width="auto"))
    t_msg = W.HTML()
    r_no = W.Dropdown(options=list(range(1, 17)), description="action #", layout=W.Layout(width="150px"))
    r_owner = W.Text(placeholder="คนทำ", layout=W.Layout(width="170px"))
    r_appr = W.Text(placeholder="คนอนุมัติ", layout=W.Layout(width="260px"))
    r_save = W.Button(description="บันทึกคนทำ/คนอนุมัติ", layout=W.Layout(width="auto"))

    def render_task():
        rows = IC.task_list(db, t_filter.value)
        for r in rows:
            r["inv_b"] = inv_badge(r["inv_now"]) if r["inv_now"] else "-"
            r["ym"] = no_to_ym(r["month_no"])
        _show('<div class="ppm-card"><h3 style="margin:0 0 4px">งาน action ที่รับไปแล้ว (inv_action_log)</h3>'
              '<div class="muted">เพิ่ม = INSERT · ดู = SELECT · แก้สถานะ = UPDATE · ลบ = DELETE (สำรองแถวที่ลบไว้ใน backup/deleted_rows.txt) · '
              'รหัสสินค้าต้องมีจริง ไม่งั้น FK ปฏิเสธ · "สต็อกตอนนี้" ดูว่างานได้ผลหรือยัง</div>' +
              (_table(rows, [("log_id", "#"), ("product_id", "รหัส"), ("product_name", "ชื่อ"), ("ym", "เดือน"), ("rule_no", "action"),
                             ("action_th", "ต้องทำอะไร"), ("approver", "คนอนุมัติ"), ("task_state", "สถานะ"), ("owner_name", "คนรับ"),
                             ("note", "หมายเหตุ"), ("updated_at", "แก้ล่าสุด"), ("inv_b", "สต็อกตอนนี้", lambda v: v)])
               if rows else '<div class="muted" style="margin-top:8px">ยังไม่มีงาน · ใส่รหัสสินค้าด้านล่างแล้วกด "เพิ่มงาน"</div>') + "</div>")
        rules = db.query("SELECT rule_no, inv_status, product_status, class_list, action_th, owner_team, approver, kpi_code "
                         "FROM inv_action_rule ORDER BY rule_no")
        _show('<div class="ppm-card"><h3 style="margin:0 0 4px">ใครทำ ใครอนุมัติ (ข้อเสนอของกลุ่ม รอบริษัทยืนยัน)</h3>'
              '<div class="muted">หลักคิด: งานที่ใช้เงินเพิ่ม (สั่งของ) → หัวหน้าจัดซื้อ · งานที่ลดราคา → ผู้จัดการการตลาด · '
              'งานที่เปลี่ยนสถานะสินค้า → ผู้จัดการหมวด · ตัดจำหน่าย / เปิดขายใหม่ กระทบงบ → ผู้บริหาร</div>' +
              _table(rules, [("rule_no", "#"), ("inv_status", "สต็อก"), ("product_status", "สินค้า"), ("class_list", "Class"),
                             ("action_th", "ต้องทำอะไร"), ("owner_team", "คนทำ"), ("approver", "คนอนุมัติ"), ("kpi_code", "วัดด้วย")]) + "</div>")

    def _do(fn, ok):
        try:
            fn()
            t_msg.value = f'<div class="ppm"><div class="gp-ok">{_e(ok)}</div></div>'
            U._safe(out["task"], render_task)
        except Exception as ex:  # noqa: BLE001
            t_msg.value = f'<div class="ppm"><div class="muted" style="color:#A44A3A">{_e(type(ex).__name__)}: {_e(ex)}</div></div>'

    t_add.on_click(lambda _: _do(lambda: IC.task_create(db, t_pid.value, t_owner.value, t_note.value), "เพิ่มงานแล้ว"))
    t_upd.on_click(lambda _: _do(lambda: IC.task_update(db, t_id.value, t_state.value), f"แก้สถานะงาน #{t_id.value} แล้ว"))
    t_del.on_click(lambda _: _do(lambda: IC.task_delete(db, t_id.value), f"ลบงาน #{t_id.value} แล้ว (สำรองไว้แล้ว)"))
    r_save.on_click(lambda _: _do(lambda: IC.update_rule(db, r_no.value, r_owner.value.strip(), r_appr.value.strip()),
                                  f"บันทึก action #{r_no.value} แล้ว"))

    def fill_rule(ch=None):
        r = db.one("SELECT owner_team, approver FROM inv_action_rule WHERE rule_no = ?", (r_no.value,))
        if r:
            r_owner.value, r_appr.value = r["owner_team"], r["approver"]
    r_no.observe(fill_rule, names="value")
    t_filter.observe(lambda ch: U._safe(out["task"], render_task), names="value")
    task_box = W.VBox([out["task"],
                       W.HTML('<div class="ppm"><b>เพิ่มงาน (Create)</b></div>'), W.HBox([t_pid, t_owner, t_note, t_add], layout=W.Layout(gap="6px")),
                       W.HTML('<div class="ppm"><b>ดู / แก้ / ลบ (Read · Update · Delete)</b></div>'),
                       W.HBox([t_filter, t_id, t_state, t_upd, t_del], layout=W.Layout(gap="6px")),
                       W.HTML('<div class="ppm"><b>แก้คนทำ / คนอนุมัติ</b></div>'), W.HBox([r_no, r_owner, r_appr, r_save], layout=W.Layout(gap="6px")),
                       t_msg])

    # ------------------------------------------------------------ อัปโหลด + คำนวณ
    def links():
        out_ = []
        for n in ("sales_month.csv", "inv_stock_template.csv", "inv_repeat_template.csv"):
            f = path("data_templates", n)
            if os.path.exists(f):
                out_.append(f'<a class="ppm-a" download="{n}" href="data:text/csv;base64,'
                            f'{base64.b64encode(open(f, "rb").read()).decode()}">{n}</a>')
        return " · ".join(out_)
    u_sales = W.FileUpload(accept=".csv", multiple=False, description="1) ยอดขายเดือนใหม่")
    u_stock = W.FileUpload(accept=".csv", multiple=False, description="2) สต็อกสิ้นเดือน")
    u_rep = W.FileUpload(accept=".csv", multiple=False, description="3) ของกำลังมา")
    for u in (u_sales, u_stock, u_rep):
        u.icon = ""
        u.layout = W.Layout(width="auto")
    u_ym = W.Text(placeholder="เดือนสต็อก เช่น 2026-11 (ว่าง = ดูจาก updated_at)", layout=W.Layout(width="330px"))
    u_go = W.Button(description="นำเข้าไฟล์ที่เลือก", button_style="primary", layout=W.Layout(width="auto"))
    c_go = W.Button(description="คำนวณ 3 ชั้นใหม่ (SQL)", button_style="success", layout=W.Layout(width="auto"))
    u_msg = W.HTML()

    def files_of(v):
        items = list(v.values()) if isinstance(v, dict) else list(v or [])
        return [((f.get("name") or f.get("metadata", {}).get("name", "")), bytes(f["content"])) for f in items]

    def render_up():
        sm = IC.latest_sales_month(db)
        st = db.query("SELECT month_no, COUNT(*) AS n, SUM(repeat_qty) AS rep FROM inv_stock_month GROUP BY month_no ORDER BY month_no")
        _show('<div class="ppm-card"><h3 style="margin:0 0 4px">อัปโหลดข้อมูลเดือนใหม่ แล้วคำนวณ</h3>'
              f'<div class="muted">ยอดขายล่าสุดในฐาน: <b>{_e(no_to_ym(sm) if sm else "-")}</b> · '
              'สต็อกสิ้นเดือนที่มี: ' + (", ".join(f'{no_to_ym(r["month_no"])} ({_n(r["n"])} ตัว · กำลังมา {_n(r["rep"])} ชิ้น)' for r in st) or "-") +
              '</div><ol class="ic-plan"><li><b>ยอดขายเดือนใหม่</b> (เช่น พ.ย.) ไฟล์ชื่อ sales_month.csv: product_id, ym, qty, sales_baht, ... '
              '(เพิ่มต่อจากของเดิม แถวซ้ำ = แก้เป็นค่าใหม่)</li>'
              '<li><b>สต็อกสิ้นเดือน</b>: product_id, stock_qty (คงคลัง - ติดจอง), reserved_qty, display_qty, coi, updated_at</li>'
              '<li><b>ของกำลังมา</b> ณ สิ้นเดือน: product_id, repeat_qty (ไม่มีไฟล์นี้ = ถือว่าไม่มีของกำลังมา)</li></ol>'
              '<div class="muted">ระบบตรวจก่อนนำเข้า: คอลัมน์ครบ · ตัวเลขถูกต้อง · รหัสสินค้ามีจริง (ไม่มีจะข้ามและแจ้งจำนวน) · สต็อกติดลบแยกไว้ "ต้องตรวจข้อมูล" · '
              'ไฟล์สต็อกเก็บสำเนาไว้ใน data/raw_private/inventory (ไม่ขึ้น GitHub)</div>'
              f'<div class="small" style="margin-top:6px">แบบฟอร์ม: {links()}</div></div>')

    def do_upload(_):
        u_go.disabled = True
        msgs = []
        try:
            fs = files_of(u_sales.value)
            if fs:
                name, b = fs[0]
                r = U.import_month_files(db, [("sales_month.csv", b)])
                msgs.append(f'ยอดขาย: นำเข้า {_n(r["counts"].get("sales_month", 0))} แถว · ยอดขายล่าสุด {r["after"]} '
                            f'(เดือนนั้น {_n(r["rows_after"])} แถว รวม {_n(r["qty_after"])} ชิ้น)')
            st = files_of(u_stock.value)
            if st:
                rp = files_of(u_rep.value)
                r = IC.load_stock(db, IC.read_csv(st[0][1]), IC.read_csv(rp[0][1]) if rp else None,
                                  u_ym.value.strip() or None, save_copy=True)
                msgs.append(f'สต็อก {r["ym"]}: {_n(r["rows"])} สินค้า · ของกำลังมา {_n(r["repeat_qty"])} ชิ้น · '
                            f'ข้ามรหัสที่ไม่มีในระบบ {_n(r["skipped"])} · สต็อกติดลบ {r["negative"]}')
            if not msgs:
                raise ValueError("ยังไม่ได้เลือกไฟล์")
            u_msg.value = '<div class="ppm"><div class="gp-ok">' + "<br>".join(_e(x) for x in msgs) + \
                          '<br>ต่อไป: กด "คำนวณ 3 ชั้นใหม่"</div></div>'
        except Exception as ex:  # noqa: BLE001
            u_msg.value = f'<div class="ppm"><div class="muted" style="color:#A44A3A">นำเข้าไม่สำเร็จ: {_e(ex)}</div></div>'
        finally:
            u_go.disabled = False
            U._safe(out["up"], render_up)

    def do_calc(_):
        c_go.disabled = True
        try:
            r = IC.run(db)
            u_msg.value = (f'<div class="ppm"><div class="gp-ok">คำนวณแล้ว เดือน {_e(r["month"])} · {_n(r["products"])} สินค้า · '
                           f'สต็อกจาก{"ไฟล์สิ้นเดือน" if r["stock_from_file"] else "สต็อกวันนี้ (ไม่มีไฟล์สิ้นเดือนของเดือนนี้)"}</div></div>')
            done.clear()
        except Exception as ex:  # noqa: BLE001
            u_msg.value = f'<div class="ppm"><div class="muted" style="color:#A44A3A">คำนวณไม่สำเร็จ: {_e(ex)}</div></div>'
        finally:
            c_go.disabled = False
    u_go.on_click(do_upload)
    c_go.on_click(do_calc)
    up_box = W.VBox([out["up"], W.HBox([u_sales, u_stock, u_rep], layout=W.Layout(gap="6px", flex_flow="row wrap")),
                     W.HBox([u_ym, u_go, c_go], layout=W.Layout(gap="6px")), u_msg])

    # ------------------------------------------------------------ เกณฑ์ + วิธีคิด
    s_key = W.Dropdown(options=[], layout=W.Layout(width="200px"))
    s_val = W.FloatText(description="ค่าใหม่", layout=W.Layout(width="180px"))
    s_save = W.Button(description="บันทึกเกณฑ์", layout=W.Layout(width="auto"))
    s_msg = W.HTML()

    def render_rule():
        rows = db.query("SELECT setting_key, setting_value, unit_th, label_th, why_th FROM inv_setting ORDER BY setting_key")
        s_key.options = [(r["setting_key"], r["setting_key"]) for r in rows if r["setting_key"] != "as_of_month_no"]
        _show('<div class="ppm-card"><h3 style="margin:0 0 4px">วิธีคิดใน 4 ขั้น (SQL ล้วน · ตรงกับ Python ต้นแบบทุกสินค้า 3,846 ตัว)</h3><ol class="ic-plan">'
              '<li><b>ขายปกติเดือนละกี่ชิ้น</b> = ค่าเฉลี่ย 12 เดือน ตัดเดือนสูงสุด/ต่ำสุดออกข้างละ 1 (กันเดือนยอดโปรเจกต์ก้อนใหญ่)</li>'
              '<li><b>Class</b> = เรียงยอดในกลุ่มเดียวกัน (MCH2 x MCH1 x ราคาถูก/แพง) สะสมจากตัวขายดีลงมา: ถึง 51% = A · ถึง 21% = B · ที่เหลือ C · '
              'ไม่มียอด 12 เดือน = Dead · ขายไม่ถึง 6 เดือน = New · กลุ่มเล็กกว่า 10 ตัว เทียบกับทั้ง MCH1 / MCH2</li>'
              '<li><b>ขายได้อีกกี่เดือน</b> = (สต็อก + ของกำลังมา) ÷ ขายปกติ เทียบ <b>ต้องมี</b> = Lead Time + ของเผื่อ (A 1.5 ด. · B 1 ด.) → '
              'น้อยกว่า = ของขาด · เกินไม่เกิน 2 ด. = พอดี · มากกว่า = ของเกิน</li>'
              '<li><b>action</b> 16 แบบ ตาม สถานะสต็อก x สถานะสินค้า x Class · ของเกิน (บาท) = (มีอยู่ - ต้องมี - 2 เดือน) x ขายปกติ x ทุน</li></ol></div>')
        _show('<div class="ppm-card"><h3 style="margin:0 0 4px">เกณฑ์ทุกตัว + เหตุผล (inv_setting · แก้ได้ แล้วกดคำนวณใหม่)</h3>' +
              _table(rows, [("setting_key", "ชื่อ"), ("label_th", "ความหมาย"), ("setting_value", "ค่า", lambda v: _n(v, 2).rstrip("0").rstrip(".")),
                            ("unit_th", "หน่วย"), ("why_th", "ทำไมใช้ค่านี้")], right=("setting_value",)) + "</div>")
        gl = [("ของขาด (Stock Out)", "ของที่มี + ของกำลังมา ขายได้ไม่ถึงเวลาที่ของรอบใหม่จะมาถึง"),
              ("พอดี (Balanced)", "มีพอขายจนของรอบใหม่มา และเกินไม่เกิน 2 เดือน"),
              ("ของเกิน (Over Stock)", "มีมากกว่าที่ต้องมีเกิน 2 เดือน · ของเกินคิดเฉพาะส่วนที่เกิน"),
              ("ไม่เคลื่อนไหว (Inactive)", "เลิกขายแล้ว ไม่มียอด ไม่มีของ → ซ่อน"),
              ("ขายได้อีกกี่เดือน", "เดิมเรียก Cover / วันคุ้มของ = ของที่มีทั้งหมด ÷ ขายปกติต่อเดือน"),
              ("ต้องมีพอขายกี่เดือน", "Lead Time (สั่งจนของเข้า) + ของเผื่อ"),
              ("กำไรที่เสียไปแล้วแน่ ๆ", "ช่วงที่สั่งวันนี้ก็มาไม่ทัน x ขายปกติ x กำไรต่อชิ้น"),
              ("กำไรคืนต่อเดือนถ้าเติม", "ขายปกติ x (ราคาขายจริงเฉลี่ย 12 ด. - ทุน)")]
        _show('<div class="ppm-card"><h3 style="margin:0 0 4px">คำศัพท์</h3>' +
              _table([{"a": a, "b": b} for a, b in gl], [("a", "คำ"), ("b", "แปลว่า")]) + "</div>")

    def save_set(_):
        try:
            v = IC.update_setting(db, s_key.value, s_val.value)
            s_msg.value = f'<div class="ppm"><div class="gp-ok">บันทึก {_e(s_key.value)} = {v:g} แล้ว · กด "คำนวณ 3 ชั้นใหม่" เพื่อใช้ค่าใหม่</div></div>'
            U._safe(out["rule"], render_rule)
        except Exception as ex:  # noqa: BLE001
            s_msg.value = f'<div class="ppm"><div class="muted" style="color:#A44A3A">{_e(ex)}</div></div>'

    def fill_set(ch=None):
        r = db.one("SELECT setting_value FROM inv_setting WHERE setting_key = ?", (s_key.value,)) if s_key.value else None
        if r:
            s_val.value = float(r["setting_value"])
    s_key.observe(fill_set, names="value")
    s_save.on_click(save_set)
    rule_box = W.VBox([out["rule"], W.HTML('<div class="ppm"><b>แก้เกณฑ์ (CRUD: Update)</b></div>'),
                       W.HBox([s_key, s_val, s_save], layout=W.Layout(gap="6px")), s_msg])

    # ------------------------------------------------------------ ประกอบหน้า
    boxes = {"over": over_box, "ins": W.VBox([out["ins"]]), "kpi": kpi_box, "task": task_box, "up": up_box, "rule": rule_box}
    renders = {"over": lambda: (render_over(), render_list()), "ins": render_ins, "kpi": render_kpi,
               "task": render_task, "up": render_up, "rule": render_rule}
    target = {"over": "over", "ins": "ins", "kpi": "kpi", "task": "task", "up": "up", "rule": "rule"}
    holder = W.VBox([boxes["over"]])
    done = set()

    def show(key):
        holder.children = [boxes[key]]
        if key not in done or key in ("task", "up"):
            done.add(key)
            U._loading(out[target[key]])
            U._safe(out[target[key]], renders[key])

    tabs.observe(lambda ch: show(ch["new"]), names="value")
    head = W.HTML(CSS)
    root = W.VBox([head, tabs, holder])

    def render():
        IC.ensure(db)
        if not IC.result_months(db):
            IC.run(db)
        done.clear()
        show(tabs.value)
    return root, render


def _more_tbl(U, rows):
    return U._more(U._table(rows, [("ym", "เดือน"), ("stock_all_m", "สต็อกทั้งหมด"), ("stock_a_m", "สต็อก A"),
                                   ("sold_all_m", "ขายออกทั้งหมด"), ("sold_a_m", "ขายออก A"),
                                   ("inflow_all_m", "รับเข้าทั้งหมด"), ("inflow_a_m", "รับเข้า A")],
                           right=("stock_all_m", "stock_a_m", "sold_all_m", "sold_a_m", "inflow_all_m", "inflow_a_m")),
                   "ตารางรายเดือน (ล้านบาท ทุน)")
