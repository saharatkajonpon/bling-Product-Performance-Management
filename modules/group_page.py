"""หน้ากลุ่มสินค้า (ขายดี / ต้องจับตา / ขายน้อย / ของค้าง) ใต้เมนูภาพรวม

INSIGHT      = สิ่งที่ตัวเลขของกลุ่มกำลังบอก + Recommended (ข้อสรุปที่ควรทำ)
ACTION PLAN  = งานที่ระบบสรุปจากผล SQL 15_actions (product_action) นับรุ่นต่องาน + งานที่ทีมเพิ่มเอง
ตารางสินค้า  = ทุกรุ่นในกลุ่ม เรียงตามความสำคัญ · ACTION / NOTE รายตัว บันทึกในตาราง group_product_action
"""
import datetime
import math
from html import escape

VAT = 1.07
PAGE = 20
GROUP_KEY = {"ดัน": "good", "จับตา": "watch", "หยุด": "low", "เคลียร์": "clear"}
CUSTOM = "c"            # task_key ที่ขึ้นต้นด้วย c = งานที่ทีมเพิ่มเอง (เก็บใน overview_action_plan)

# งานจาก product_action → ข้อความใน Action Plan (ขึ้นต้นของ action_text, ข้อความ, หน่วยนับ)
ACTION_LABEL = [
    ("สั่งเพิ่ม", "สั่งเติมรุ่นที่ของไม่พอขาย"),
    ("ระบายด้วยการลองลดราคา", "ลองลดราคา (ยังไม่เคยลดเกิน 20%)"),
    ("ระบายด้วยการลดราคา", "ลดราคาระบาย (เคยลดแล้วขายได้มากขึ้น)"),
    ("ระบายด้วยการจัดชุด", "จัดชุด หรือย้ายไปโชว์สาขาอื่น (ลดราคาแล้วยอดไม่เพิ่ม)"),
    ("หาสาเหตุก่อน", "หาสาเหตุที่ยอดตกก่อน ถ้าอีก 1 เดือนยอดยังไม่ขึ้น ค่อยทำโปรระบาย"),
    ("หยุดสั่ง", "หยุดสั่ง และทบทวนของที่สั่งไว้แต่ยังไม่เข้า"),
    ("ลด Repeat", "ลดจำนวนของที่สั่งไว้แต่ยังไม่เข้า (สั่งไว้มากเกินยอดขาย)"),
    ("ย้ายตัวโชว์", "ย้ายตัวโชว์ไปสาขาที่ขายได้ดีกว่า"),
    ("เก็บตัวโชว์", "เก็บตัวโชว์กลับคลัง ลดพื้นที่โชว์"),
    ("เทียบส่วนลดจริง", "เทียบส่วนลดจริงกับรุ่นที่คล้ายกัน"),
    ("แจ้งจัดซื้อ", "แจ้งจัดซื้อก่อนรับงานใหม่"),
]
# เกณฑ์เดียวกันสำหรับคำอธิบายและแถวแรกที่ทีมควรเปิด
LOW_STOCK = "(h.stock_qty <= 0 OR (h.cover_month IS NOT NULL AND h.cover_month < h.should_have_month))"
WATCH_CRASH = "(h.lifecycle = 'ยอดตกแรง' OR h.headline LIKE '3 ด. ล่าสุด ยอดตกแรง%')"
ORDER = {
    "ดัน": f"CASE WHEN {LOW_STOCK} THEN 0 ELSE 1 END, h.normal_baht DESC",
    "จับตา": f"CASE WHEN {WATCH_CRASH} AND h.repeat_qty > 0 THEN 0 WHEN {WATCH_CRASH} THEN 1 ELSE 2 END, h.drop3_pct DESC",
    "หยุด": "val DESC", "เคลียร์": "val DESC",
}
ORDER_NOTE = {
    "ดัน": "เห็นรุ่นที่ของหมดหรืออาจไม่พอขายก่อน แล้วเรียงตามยอดขายต่อเดือน",
    "จับตา": "เห็นรุ่นที่ยอดตกแรงและมีของสั่งรอเข้าก่อน",
    "หยุด": "เริ่มจากรุ่นที่มีมูลค่าของในคลังสูงสุด",
    "เคลียร์": "เริ่มระบายรุ่นที่มีมูลค่าของในคลังสูงสุด",
}

TABLE_SQL = """CREATE TABLE IF NOT EXISTS group_product_action (
    group_key   VARCHAR(16)   NOT NULL,
    product_id  VARCHAR(20)   NOT NULL,
    action_text VARCHAR(500)  NOT NULL DEFAULT '',
    note        VARCHAR(2000) NOT NULL DEFAULT '',
    updated_at  VARCHAR(19),
    PRIMARY KEY (group_key, product_id),
    CONSTRAINT fk_gpa_product FOREIGN KEY (product_id) REFERENCES product(product_id)
)"""
PLAN_SQL = """CREATE TABLE IF NOT EXISTS overview_action_plan (
    group_key VARCHAR(16) NOT NULL,
    task_key VARCHAR(24) NOT NULL,
    note VARCHAR(2000) NOT NULL,
    is_done INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (group_key, task_key)
)"""


def ensure_tables(db):
    for name, sql in (("overview_action_plan", PLAN_SQL), ("group_product_action", TABLE_SQL)):
        if not db.table_exists(name):
            db.execute(sql)
    db.conn.commit()


def label_of(text):
    """ข้อความงานของระบบ → ข้อความสั้นที่ใช้ใน Action Plan"""
    t = str(text or "")
    for key, lab in ACTION_LABEL:
        if t.startswith(key):
            return lab
    return t.split(" (")[0].split(" · ")[0].strip()


def _has_cost(db):
    return bool(db.table_exists("product_cost")
                and (db.one("SELECT COUNT(*) AS n FROM product_cost WHERE coi > 0") or {}).get("n"))


def valuation(db):
    """คืนฐานมูลค่าและตารางที่ใช้ร่วมกันทั้งภาพรวมและหน้ากลุ่ม"""
    fallback = "COALESCE(cb.own_price, p.price)"
    joins = " LEFT JOIN calc_price_now cb ON cb.product_id = h.product_id "
    if _has_cost(db):
        return f"CASE WHEN pc.coi > 0 THEN pc.coi ELSE {fallback} END", (
            joins + "LEFT JOIN product_cost pc ON pc.product_id = h.product_id "), True
    return fallback, joins, False


def _base(scope, joins=""):
    return ("FROM product_health h JOIN product p ON p.product_id = h.product_id "
            "LEFT JOIN stock_now sn ON sn.product_id = h.product_id " + joins +
            "WHERE h.as_of_month_no = ? AND " + scope)


def stats(db, m, scope):
    value, joins, _ = valuation(db)
    rows = db.query("SELECT h.decision, COUNT(*) AS n, SUM(h.normal_baht) AS sales, SUM(h.stock_qty) AS stock, "
                    f"SUM(h.stock_qty * ({value})) AS val, AVG(h.drop3_pct) AS drop3, AVG(h.cover_month) AS cover, "
                    f"SUM(CASE WHEN {LOW_STOCK} THEN 1 ELSE 0 END) AS low, "
                    "SUM(CASE WHEN h.stock_qty <= 0 THEN 1 ELSE 0 END) AS out_n, "
                    "SUM(CASE WHEN h.stock_qty > 0 THEN 1 ELSE 0 END) AS has_stock, "
                    "SUM(CASE WHEN h.repeat_qty > 0 THEN 1 ELSE 0 END) AS rep_n, SUM(h.repeat_qty) AS rep_q "
                    + _base(scope, joins) + " GROUP BY h.decision", (m,))
    return {r["decision"]: {k: (v or 0) for k, v in r.items()} for r in rows}


def trend(db, m, d, scope, months=12):
    """แนวโน้มของรุ่นที่อยู่ในกลุ่มปัจจุบัน แยกเดือนไม่มีข้อมูลออกจากยอดศูนย์"""
    cost = _has_cost(db)
    ids = "SELECT h.product_id " + _base(scope) + " AND h.decision = ?"
    lo = m - months + 1
    sales = db.query("SELECT s.month_no, SUM(s.sales_baht) AS baht, "
                     + ("SUM(CASE WHEN pc.coi > 0 THEN s.qty * pc.coi ELSE 0 END) AS cogs, "
                        "SUM(CASE WHEN pc.coi > 0 THEN s.sales_baht ELSE 0 END) AS baht_c, "
                        "SUM(CASE WHEN pc.coi > 0 THEN 1 ELSE 0 END) AS cost_n "
                        if cost else "0 AS cogs, 0 AS baht_c, 0 AS cost_n ")
                     + "FROM sales_month s " + ("LEFT JOIN product_cost pc ON pc.product_id = s.product_id " if cost else "")
                     + "WHERE s.month_no BETWEEN ? AND ? AND s.product_id IN (" + ids + ") GROUP BY s.month_no",
                     (lo, m, m, d))
    recorded_sales = {r["month_no"] for r in db.query(
        "SELECT DISTINCT month_no FROM sales_month WHERE month_no BETWEEN ? AND ?", (lo, m))}
    stock = db.query("SELECT st.month_no, SUM(st.stock_begin) AS q FROM stock_month st "
                     "WHERE st.month_no BETWEEN ? AND ? AND st.product_id IN (" + ids + ") GROUP BY st.month_no",
                     (lo, m, m, d))
    cal = {r["month_no"]: r["ym"] for r in db.query(
        "SELECT month_no, ym FROM calendar WHERE month_no BETWEEN ? AND ?", (lo, m))}
    s = {r["month_no"]: r for r in sales}
    q = {r["month_no"]: float(r["q"] or 0) for r in stock}
    out = []
    for no in range(lo, m + 1):
        ym = cal.get(no)
        if ym is None:
            continue
        r = s.get(no) or {}
        baht = float(r.get("baht") or 0) / VAT if no in recorded_sales else None
        profit = float(r["baht_c"]) / VAT - float(r["cogs"]) if r.get("cost_n") else None
        out.append({"ym": str(ym), "sales": baht, "profit": profit, "stock": q.get(no)})
    return out, cost


TASK_PAGE = 25
TASK_SQL = ("FROM group_product_action g JOIN product p ON p.product_id = g.product_id "
            "WHERE (g.action_text <> '' OR g.note <> '')")


def task_rows(db, group, page):
    """รายการที่บันทึกอยู่จริง แสดงได้ทั้งงานจากปุ่มสั่งงานและที่ทีมพิมพ์เอง"""
    if not db.table_exists("group_product_action"):
        return [], 0
    source = TASK_SQL + (" AND g.group_key = ?" if group else "")
    args = (group,) if group else ()
    total = db.one("SELECT COUNT(*) AS n " + source, args)["n"]
    rows = db.query("SELECT g.group_key, g.product_id, p.product_name, p.status, g.action_text, g.note, g.updated_at "
                    + source + " ORDER BY g.updated_at DESC, g.product_id, g.group_key LIMIT ? OFFSET ?",
                    (*args, TASK_PAGE, page * TASK_PAGE))
    return rows, int(total)


def insight(db, m, d, scope):
    """คืน (จำนวนรุ่น, ประโยค insight, ประโยค Recommended)"""
    st = stats(db, m, scope)
    g = st.get(d, {})
    f = lambda k: float(g.get(k) or 0)  # noqa: E731
    all_sales = sum(float(x["sales"]) for x in st.values()) or 1
    all_val = sum(float(x["val"]) for x in st.values()) or 1
    all_n = sum(int(x["n"]) for x in st.values()) or 1
    n = int(f("n"))
    sales_pct = 100 * f("sales") / all_sales
    val_pct = 100 * f("val") / all_val
    n_pct = 100 * n / all_n
    value, joins, has_cost = valuation(db)
    basis = "ต้นทุนเมื่อมีข้อมูล · ที่เหลือใช้ราคาขายประมาณ" if has_cost else "ประมาณจากราคาขาย"
    tr, _ = trend(db, m, d, scope, 6)
    last3 = sum(x["sales"] or 0 for x in tr[-3:])
    prev3 = sum(x["sales"] or 0 for x in tr[:3])
    chg = (100 * (last3 / prev3 - 1)) if prev3 else None
    chg_txt = (f"ยอดขายรวมทั้งกลุ่ม (บาท) 3 เดือนหลังนี้{'เพิ่มขึ้น' if chg >= 0 else 'ลดลง'} <b>{abs(chg):.0f}%</b> จาก 3 เดือนก่อนหน้านั้น"
               if chg is not None else "")
    if d == "ดัน":
        facts = [f"กลุ่มนี้มี <b>{n:,} รุ่น</b> ({n_pct:.0f}% ของรุ่นที่วิเคราะห์แล้ว) แต่ทำยอดขายได้ <b>{sales_pct:.0f}%</b> "
                 f"ของยอดขายทั้งหมด (ขายได้เฉลี่ย {_money(f('sales'))}/เดือน) เป็นกลุ่มที่สร้างรายได้หลัก",
                 f"<b>{int(f('low')):,} รุ่น</b> ของหมดหรือสต็อกต่ำกว่าระดับที่ควรมี (ในนี้ <b>{int(f('out_n')):,} รุ่น</b> ของหมดแล้ว) "
                 "เช็กวันรับของที่สั่งไว้ก่อนตัดสินใจเติม", chg_txt]
        rec = (f"เช็กวันรับของของ {int(f('low')):,} รุ่นที่เสี่ยงขาดก่อน เริ่มจากรุ่นที่ขายได้มากที่สุด "
               "แล้วค่อยตัดสินใจว่าจะเร่งล็อตเดิมหรือสั่งเพิ่ม")
    elif d == "จับตา":
        # จับตามี 3 เหตุผล (ลำดับเดียวกับ sql/14_health.sql) แยกนับให้เห็นว่าไม่ใช่ทุกรุ่นที่ยอดตก
        w = db.one("SELECT SUM(CASE WHEN h.lifecycle = 'ยอดตกแรง' OR h.headline LIKE '3 ด. ล่าสุด ยอดตกแรง%' THEN 1 ELSE 0 END) AS crash, "
                   "AVG(CASE WHEN h.lifecycle = 'ยอดตกแรง' OR h.headline LIKE '3 ด. ล่าสุด ยอดตกแรง%' THEN h.drop3_pct END) AS crash_drop, "
                   "SUM(CASE WHEN NOT (h.lifecycle = 'ยอดตกแรง' OR h.headline LIKE '3 ด. ล่าสุด ยอดตกแรง%') AND h.stars >= 4 THEN 1 ELSE 0 END) AS yoy, "
                   "SUM(h.repeat_qty * p.price) AS rep_val "
                   + _base(scope) + " AND h.decision = ?", (m, d)) or {}
        crash, yoy = int(w.get("crash") or 0), int(w.get("yoy") or 0)
        mid = n - crash - yoy
        facts = [f"กลุ่มนี้มี <b>{n:,} รุ่น</b> แบ่งเป็น <b>{crash:,} รุ่นยอดตกแรง</b> "
                 f"(3 เดือนหลังนี้ขายได้น้อยลงเฉลี่ย {float(w.get('crash_drop') or 0):.0f}% จากที่เคยขายได้) · "
                 f"{yoy:,} รุ่นขายดีแต่ยอดลดลงจากปีก่อน · {mid:,} รุ่นขายได้ระดับกลาง (3 ดาว)",
                 f"ยังทำยอดขาย <b>{sales_pct:.0f}%</b> ของทั้งหมด และมีของในคลัง {_n(f('stock'))} ชิ้น "
                 f"(มูลค่า {_money(f('val'))} = {val_pct:.0f}% ของคลัง) ถ้ายอดตกต่อ ของจะกลายเป็นของค้าง",
                 (f"<b>{int(f('rep_n')):,} รุ่น</b> ยังมีของที่สั่งไว้แต่ยังไม่เข้า รวม {_n(f('rep_q'))} ชิ้น "
                  f"(มูลค่าตามราคาป้าย {_money(w.get('rep_val') or 0)})") if f("rep_n") else "", chg_txt]
        rec = ("รุ่นยอดตกแรง: หาสาเหตุก่อนตัดสินใจ (ของขาด ตัวโชว์ ราคา หรือคู่แข่ง) "
               "ชะลอของที่สั่งไว้แต่ยังไม่เข้า ถ้าอีก 1 เดือนยอดยังไม่ขึ้น ค่อยทำโปรระบาย · "
               "รุ่นขายได้ระดับกลาง: ยังไม่ต้องสั่งเพิ่ม ดูอีก 1 เดือนว่าจะขึ้นไปขายดีหรือลงไปขายน้อย")
    elif d == "หยุด":
        facts = [f"กลุ่มนี้มี <b>{n:,} รุ่น</b> แต่ทำยอดขายรวมแค่ <b>{sales_pct:.1f}%</b> ({_money(f('sales'))}/เดือน)",
                 f"ยังมีของค้างใน <b>{int(f('has_stock')):,} รุ่น</b> รวม {_n(f('stock'))} ชิ้น ({_money(f('val'))} · {basis})",
                 f"<b>{int(f('rep_n')):,} รุ่น</b> ยังมีของที่สั่งไว้แต่ยังไม่เข้า {_n(f('rep_q'))} ชิ้น ทั้งที่ขายไม่ออก" if f("rep_n") else "",
                 chg_txt]
        rec = "หยุดสั่งเพิ่มทุกรุ่นในกลุ่มนี้ ทบทวนของที่สั่งไว้แต่ยังไม่เข้า แล้วค่อยระบายของที่เหลือ หรือแทนด้วยรุ่นที่ขายดีกว่า"
    else:
        facts = [f"กลุ่มนี้มี <b>{n:,} รุ่น</b> ของในคลัง <b>{_n(f('stock'))} ชิ้น</b> มูลค่า <b>{_money(f('val'))}</b> "
                 f"({basis}) = {val_pct:.0f}% ของมูลค่าคลังทั้งหมด แต่ทำยอดขายแค่ {sales_pct:.0f}%",
                 f"ถ้าขายเท่าเดิม ต้องใช้เวลาเฉลี่ย <b>{f('cover'):.0f} เดือน</b> กว่าจะขายหมด เงินจมอยู่ในของ", chg_txt]
        top = db.query(f"SELECT h.stock_qty * ({value}) AS v " + _base(scope, joins)
                       + " AND h.decision = ? ORDER BY v DESC, h.product_id LIMIT 20",
                       (m, d))
        top_pct = 100 * sum(float(r["v"] or 0) for r in top) / (f("val") or 1)
        rec = (f"ระบายจากรุ่นที่เงินจมมากที่สุดก่อน {len(top):,} รุ่นแรกคิดเป็น {top_pct:.0f}% ของมูลค่าของค้างทั้งกลุ่ม "
               "เลือกวิธีตามประวัติราคา และหยุดสั่งเพิ่มรุ่นในกลุ่มนี้")
    return n, [x for x in facts if x], rec


def plan_map(db, m, d, scope):
    """{ข้อความงาน: {product_id: เงินที่เกี่ยวข้อง}} จาก product_action ของกลุ่มนี้"""
    value, joins, _ = valuation(db)
    money = "h.normal_baht" if d in ("ดัน", "จับตา") else f"h.stock_qty * ({value})"
    rows = db.query(f"SELECT a.action_text, a.product_id, {money} AS v FROM product_action a "
                    "JOIN product_health h ON h.product_id = a.product_id AND h.as_of_month_no = a.as_of_month_no "
                    "JOIN product p ON p.product_id = a.product_id LEFT JOIN stock_now sn ON sn.product_id = a.product_id "
                    + joins + "WHERE a.as_of_month_no = ? AND h.decision = ? AND " + scope, (m, d))
    cnt = {}
    for r in rows:
        cnt.setdefault(label_of(r["action_text"]), {})[str(r["product_id"])] = max(float(r["v"] or 0), 0.0)
    return cnt


def plan_teams(db, m, d, scope):
    """{ข้อความงาน: ทีมที่รับผิดชอบ} จาก product_action (การตลาด / จัดซื้อ / VM ...)"""
    rows = db.query("SELECT a.action_text, a.team FROM product_action a "
                    "JOIN product_health h ON h.product_id = a.product_id AND h.as_of_month_no = a.as_of_month_no "
                    "JOIN product p ON p.product_id = a.product_id LEFT JOIN stock_now sn ON sn.product_id = a.product_id "
                    "WHERE a.as_of_month_no = ? AND h.decision = ? AND " + scope, (m, d))
    out = {}
    for r in rows:
        out.setdefault(label_of(r["action_text"]), TEAM_LABEL.get(r["team"], r["team"]))
    return out


TEAM_LABEL = {"VM": "หน้าร้าน (VM)"}


def plan_items(db, m, d, scope, pmap=None):
    """งานที่ระบบสรุปจาก product_action: [(ข้อความ, จำนวนรุ่น, เงินที่เกี่ยวข้อง)]
    เรียงตามเงินที่งานนั้นแตะ (ของค้าง/ขายน้อย = มูลค่าของในคลัง · ขายดี/ต้องจับตา = ยอดขายต่อเดือน) แล้วจึงจำนวนรุ่น"""
    cnt = plan_map(db, m, d, scope) if pmap is None else pmap
    out = [(k, len(v), sum(v.values())) for k, v in cnt.items()]
    return sorted(out, key=lambda x: (-x[2], -x[1], x[0]))


# ---- สั่งงานทีละข้อ ไม่ต้องใส่ ACTION ทีละรุ่น ----
SEP = " · "      # 1 รุ่นมีได้หลายงาน: เก็บใน action_text คั่นด้วย " · "


def _split(text):
    return [x.strip() for x in str(text or "").split(SEP) if x.strip()]


def saved_actions(db, d):
    """{product_id: (action_text, note)} ที่บันทึกไว้ของกลุ่มนี้"""
    if not db.table_exists("group_product_action"):
        return {}
    return {str(r["product_id"]): (r["action_text"] or "", r["note"] or "") for r in db.query(
        "SELECT product_id, action_text, note FROM group_product_action WHERE group_key = ?", (GROUP_KEY[d],))}


def progress(pids, label, saved):
    """จำนวนรุ่นในงานนี้ที่ใส่ ACTION นี้แล้ว"""
    return sum(1 for p in pids if label in _split(saved.get(p, ("", ""))[0]))


def apply_action(db, d, label, pids, remove=False):
    """ใส่ (หรือเอาออก) งาน label ให้ทุกรุ่นใน pids ในคลิกเดียว · ไม่ทับงานอื่นและ NOTE ที่มีอยู่
    คืนจำนวนรุ่นที่เปลี่ยนจริง"""
    ensure_tables(db)
    saved = saved_actions(db, d)
    edits = []
    for pid in pids:
        act, note = saved.get(pid, ("", ""))
        items = _split(act)
        if remove and label in items:
            items = [x for x in items if x != label]
        elif not remove and label not in items:
            items.append(label)
        else:
            continue
        new = SEP.join(items)
        if len(new) > 500:
            raise ValueError(f"{pid}: ACTION ยาวเกิน 500 ตัวอักษร")
        edits.append((pid, new, note))
    if edits:
        save_products(db, d, edits)
    return len(edits)


def apply_all_actions(db, d, pmap):
    """เพิ่มงานที่ยังไม่มี แล้วบันทึกรายการที่ผ่านการตรวจพร้อมกัน"""
    ensure_tables(db)
    saved = saved_actions(db, d)
    additions = {}
    for label, pids in pmap.items():
        for pid in pids:
            additions.setdefault(pid, []).append(label)
    edits = []
    count = 0
    for pid, labels in additions.items():
        act, note = saved.get(pid, ("", ""))
        items = _split(act)
        missing = [label for label in labels if label not in items]
        if missing:
            edits.append((pid, SEP.join(items + missing), note))
            count += len(missing)
    if edits:
        save_products(db, d, edits)
    return count


def export_csv(db, d):
    """รายการงานของกลุ่ม (เฉพาะรุ่นที่มี ACTION หรือ NOTE) เป็น CSV ให้ส่งต่อทีม"""
    import csv
    import io
    ensure_tables(db)
    rows = db.query("SELECT g.product_id, p.product_name, p.status, g.action_text, g.note, g.updated_at "
                    "FROM group_product_action g JOIN product p ON p.product_id = g.product_id "
                    "WHERE g.group_key = ? ORDER BY g.product_id", (GROUP_KEY[d],))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["รหัสสินค้า", "ชื่อสินค้า", "สถานะ", "ACTION", "NOTE", "บันทึกเมื่อ"])
    for r in rows:
        w.writerow([r["product_id"], r["product_name"], r["status"], r["action_text"], r["note"], r["updated_at"]])
    return buf.getvalue(), len(rows)


PLAN_SORT_NOTE = {"ดัน": "เรียงตามยอดขายต่อเดือนของรุ่นที่เกี่ยวข้อง", "จับตา": "เรียงตามยอดขายต่อเดือนของรุ่นที่เกี่ยวข้อง",
                  "หยุด": "เรียงตามมูลค่าของในคลังของรุ่นที่เกี่ยวข้อง", "เคลียร์": "เรียงตามมูลค่าของในคลังของรุ่นที่เกี่ยวข้อง"}


def custom_items(db, d):
    if not db.table_exists("overview_action_plan"):
        return []
    return db.query("SELECT task_key, note FROM overview_action_plan WHERE group_key = ? AND task_key LIKE ? "
                    "ORDER BY task_key", (GROUP_KEY[d], CUSTOM + "%"))


def add_custom(db, d, text):
    text = (text or "").strip()
    if not text:
        raise ValueError("พิมพ์งานที่จะเพิ่มก่อน")
    if len(text) > 300:
        raise ValueError("ข้อความยาวเกิน 300 ตัวอักษร")
    ensure_tables(db)
    key = CUSTOM + datetime.datetime.now().strftime("%Y%m%d%H%M%S%f")[:20]
    db.execute("INSERT INTO overview_action_plan (group_key, task_key, note, is_done) VALUES (?, ?, ?, 0)",
               (GROUP_KEY[d], key, text))
    db.conn.commit()
    return key


def delete_custom(db, d, key):
    db.execute("DELETE FROM overview_action_plan WHERE group_key = ? AND task_key = ?", (GROUP_KEY[d], key))
    db.conn.commit()


def products(db, m, d, scope, page=0, only=None):
    """รุ่นในกลุ่มทีละหน้า พร้อม ACTION / NOTE ที่บันทึกไว้ และงานที่ระบบแนะนำ
    only = รายการรหัสสินค้า (กดดูเฉพาะรุ่นของงานหนึ่งข้อใน Action Plan)"""
    extra, xp = "", []
    if only is not None:
        only = list(only) or ["-"]
        extra, xp = f" AND h.product_id IN ({','.join('?' * len(only))})", only
    total = db.one("SELECT COUNT(*) AS n " + _base(scope) + " AND h.decision = ?" + extra, [m, d] + xp)["n"]
    value, joins, _ = valuation(db)
    rows = db.query("SELECT h.product_id, p.product_name, p.status, h.normal_baht, h.drop3_pct, h.stock_qty, "
                    f"h.lifecycle, h.headline, h.stars, h.trend_pct, h.repeat_qty, CASE WHEN {LOW_STOCK} THEN 1 ELSE 0 END AS low, "
                    f"h.stock_qty * ({value}) AS val, h.cover_month " + _base(scope, joins) + " AND h.decision = ?" + extra
                    + " ORDER BY " + ORDER[d] + ", h.product_id LIMIT ? OFFSET ?", [m, d] + xp + [PAGE, page * PAGE])
    ids = [r["product_id"] for r in rows]
    saved, sys_act = {}, {}
    if ids:
        ph = ",".join("?" * len(ids))
        if db.table_exists("group_product_action"):
            saved = {r["product_id"]: r for r in db.query(
                f"SELECT product_id, action_text, note FROM group_product_action WHERE group_key = ? AND product_id IN ({ph})",
                [GROUP_KEY[d]] + ids)}
        for r in db.query(f"SELECT product_id, action_text FROM product_action WHERE as_of_month_no = ? "
                          f"AND product_id IN ({ph}) ORDER BY priority_no", [m] + ids):
            sys_act.setdefault(r["product_id"], label_of(r["action_text"]))
    for r in rows:
        s = saved.get(r["product_id"]) or {}
        r["action"], r["note"] = s.get("action_text", ""), s.get("note", "")
        r["suggest"] = sys_act.get(r["product_id"], "")
        if d == "ดัน":
            lead = ("ของหมดแล้ว · " if r["stock_qty"] <= 0 else "ของอาจไม่พอขาย · ") if r["low"] else ""
            r["metric"] = f"{lead}ขายได้เฉลี่ย {_money(r['normal_baht'])}/เดือน"
        elif d == "จับตา":     # เหตุผลเดียวกับการ์ดสินค้า (product_view.watch_reason)
            if r["lifecycle"] == "ยอดตกแรง" or str(r["headline"] or "").startswith("3 ด. ล่าสุด ยอดตกแรง"):
                r["metric"] = f"ยอดตกแรง · ขายลดลง {float(r['drop3_pct'] or 0):.0f}%"
                if r["repeat_qty"] > 0:
                    r["metric"] += f" · สั่งไว้ยังไม่เข้า {_n(r['repeat_qty'])} ชิ้น"
            elif int(r["stars"] or 0) >= 4:
                r["metric"] = f"ยอดลดจากปีก่อน {abs(float(r['trend_pct'] or 0)):.0f}%"
            else:
                r["metric"] = f"ขายได้ระดับกลาง ({int(r['stars'] or 0)} ดาว)"
        else:
            r["metric"] = f"{_n(r['stock_qty'])} ชิ้น · {_money(r['val'])}"
    return rows, total, max(1, math.ceil(total / PAGE))


def save_products(db, d, edits):
    """edits = [(product_id, action, note)] · ว่างทั้งคู่ = ลบแถว"""
    ensure_tables(db)
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    g = GROUP_KEY[d]
    up = []
    for pid, action, note in edits:
        action, note = (action or "").strip(), (note or "").strip()
        if len(action) > 500 or len(note) > 2000:
            raise ValueError(f"{pid}: ACTION ไม่เกิน 500 ตัวอักษร · NOTE ไม่เกิน 2,000 ตัวอักษร")
        if action or note:
            up.append((g, pid, action, note, now))
        else:
            db.execute("DELETE FROM group_product_action WHERE group_key = ? AND product_id = ?", (g, pid))
    if up:
        db.upsert("group_product_action", ["group_key", "product_id", "action_text", "note", "updated_at"],
                  up, ["group_key", "product_id"])
    db.conn.commit()
    return len(up)


def clear_group_actions(db, d, pids=None):
    """ล้างค่า ACTION และ NOTE ในตารางสินค้าของกลุ่ม (ถ้าส่ง pids จะล้างเฉพาะรุ่นที่กรองอยู่)"""
    ensure_tables(db)
    g = GROUP_KEY[d]
    if pids is not None:
        pids = [str(p) for p in pids if p]
        if not pids:
            return 0
        ph = ",".join("?" * len(pids))
        n = db.execute(f"DELETE FROM group_product_action WHERE group_key = ? AND product_id IN ({ph})", [g] + pids)
    else:
        n = db.execute("DELETE FROM group_product_action WHERE group_key = ?", (g,))
    db.conn.commit()
    return n


def clear_group_plan(db, d):
    """ล้างค่าทั้งหมดในกล่อง Action Plan ของกลุ่ม (งานที่สั่งไว้ทั้งหมด + งานที่ทีมเพิ่มเอง)"""
    ensure_tables(db)
    g = GROUP_KEY[d]
    n_prod = db.execute("DELETE FROM group_product_action WHERE group_key = ?", (g,))
    n_custom = db.execute("DELETE FROM overview_action_plan WHERE group_key = ? AND task_key LIKE ?",
                          (g, CUSTOM + "%"))
    db.conn.commit()
    return n_prod, n_custom


def delete_task_items(db, items):
    """ลบ Task เฉพาะรายการที่เลือก [(group_key, product_id), ...] พร้อมสำรองแถวเดิมลง backup/deleted_rows.txt"""
    ensure_tables(db)
    pairs = [(str(g), str(p)) for g, p in (items or []) if g and p]
    if not pairs:
        return 0
    from modules.textlog import backup_rows, log
    old_rows = []
    deleted = 0
    for g, p in pairs:
        rows = db.query("SELECT * FROM group_product_action WHERE group_key = ? AND product_id = ?", (g, p))
        if rows:
            old_rows.extend(rows)
            deleted += db.execute("DELETE FROM group_product_action WHERE group_key = ? AND product_id = ?", (g, p))
    db.conn.commit()
    if old_rows:
        backup_rows("group_product_action", old_rows, "ลบ Task ที่เลือก")
        log("ลบ Task ที่เลือก", f"{deleted} รายการ")
    return deleted


def clear_all_tasks(db, group_key=""):
    """ล้าง Task ทั้งหมด (หรือเฉพาะกลุ่มที่กรองอยู่) พร้อมสำรองแถวเดิมลง backup/deleted_rows.txt"""
    ensure_tables(db)
    from modules.textlog import backup_rows, log
    g = (group_key or "").strip()
    if g:
        old_rows = db.query("SELECT * FROM group_product_action WHERE group_key = ?", (g,))
        deleted = db.execute("DELETE FROM group_product_action WHERE group_key = ?", (g,))
    else:
        old_rows = db.query("SELECT * FROM group_product_action")
        deleted = db.execute("DELETE FROM group_product_action")
    db.conn.commit()
    if old_rows:
        backup_rows("group_product_action", old_rows, f"ล้าง Task ทั้งหมด ({g or 'ทุกกลุ่ม'})")
        log("ล้าง Task ทั้งหมด", f"group={g or 'all'} | {deleted} รายการ")
    return deleted


def chart_svg(points, has_cost):
    """กราฟย่อยแยกหน่วย ใช้แกนเดือนตรงกัน และเปิดดูค่ารายเดือนได้"""
    if not points:
        return '<p>ไม่มีข้อมูลรายเดือนในช่วงที่เลือก</p>'
    width, left, right, top, bottom = 600, 65, 20, 18, 104
    n = len(points)
    colors = [("sales", "ยอดขายไม่รวม VAT", "บาท", "#ef85d0"),
              ("profit", "กำไรขั้นต้น", "บาท", "#80e7cd"),
              ("stock", "สต็อกต้นเดือน", "ชิ้น", "#ffd683")]
    series = [spec for spec in colors if any(point[spec[0]] is not None for point in points)]
    pace = 3 if n <= 12 else 6 if n <= 24 else 9
    period = escape(str(points[0]["ym"])) + " ถึง " + escape(str(points[-1]["ym"]))

    def position(i):
        return left + (width - left - right) * i / max(1, n - 1)

    def amount(value, unit):
        return "ไม่มีข้อมูล" if value is None else f"{value:,.0f} {unit}"

    charts = []
    for key, label, unit, color in series:
        values = [p[key] for p in points if p[key] is not None]
        low = min([0] + values)
        high = max([1] + values) * 1.04

        def height(value):
            return bottom - (bottom - top) * (value - low) / (high - low)

        out = [f'<section class="gp-series"><div class="gp-series-head" style="--series-color:{color}">'
               f'<b>{label}</b><span>{escape(str(points[-1]["ym"]))} · {amount(points[-1][key], unit)}</span></div>',
               f'<svg class="gp-chart" viewBox="0 0 {width} 133" role="group" aria-label="{label} ({unit})">']
        for v in (low, (low + high) / 2, high):
            y = height(v)
            out.append(f'<line class="gp-gl" x1="{left}" x2="{width-right}" y1="{y:.2f}" y2="{y:.2f}"/>'
                       f'<text class="gp-ax" x="{left-8}" y="{y+4:.2f}" text-anchor="end">{_short(v)}</text>')
        path = []
        dots = []
        previous = False
        for i, month in enumerate(points):
            x = position(i)
            label_month = escape(str(month["ym"]))
            if i == 0 or i == n - 1 or (i % pace == 0 and n - 1 - i >= pace - 1):
                out.append(f'<text class="gp-ax" x="{x:.2f}" y="124" text-anchor="middle">{label_month}</text>')
            value = month[key]
            if value is None:
                previous = False
                continue
            y = height(value)
            path.append(f'{"L" if previous else "M"} {x:.2f} {y:.2f}')
            previous = True
            detail = f'{label_month} · {label} {amount(value, unit)}'
            dots.append(f'<circle class="gp-point" cx="{x:.2f}" cy="{y:.2f}" r="3" fill="{color}" '
                        f'role="img" aria-label="{detail}"><title>{detail}</title></circle>')
        if path:
            out.append(f'<path class="gp-curve gp-curve-{key}" pathLength="1" d="{" ".join(path)}" stroke="{color}"/>')
        charts.append("".join(out + dots + ["</svg></section>"]))
    rows = "".join(
        f'<tr><th scope="row">{escape(str(point["ym"]))}</th>'
        + "".join(f'<td>{amount(point[key], unit)}</td>' for key, _, unit, _ in series) + '</tr>'
        for point in reversed(points))
    columns = "".join(f'<th scope="col">{label}</th>' for _, label, _, _ in series)
    if not series:
        return f'<p>ไม่มีข้อมูลในช่วง {period}</p>'
    note = ("กำไรแสดงเฉพาะรายการที่มีต้นทุน" if has_cost and any(x[0]=="profit" for x in series)
            else "ยังไม่มีข้อมูลต้นทุนเพียงพอสำหรับแสดงกำไร")
    return (f'<div class="gp-chart-range">ข้อมูล {period} · อิงรุ่นในกลุ่มปัจจุบัน</div>'
            + "".join(charts) + f'<p class="gp-chart-note">{note} · กราฟเว้นช่วงเมื่อไม่มีข้อมูล</p>'
            + f'<details class="gp-chart-data"><summary>ดูตัวเลขรายเดือน</summary><div class="gp-chart-scroll">'
            f'<table><thead><tr><th scope="col">เดือน</th>{columns}</tr></thead><tbody>{rows}</tbody></table></div></details>')


def _n(v):
    return f"{float(v or 0):,.0f}"


def _money(v):
    v = float(v or 0)
    return f"฿{v / 1e6:,.1f} ล้าน" if abs(v) >= 1e6 else f"฿{v:,.0f}"


def _short(v):
    v = float(v or 0)
    return f"{v / 1e6:.1f}M" if abs(v) >= 1e6 else (f"{v / 1e3:.0f}K" if abs(v) >= 1e3 else f"{v:.0f}")
