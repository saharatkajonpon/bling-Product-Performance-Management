"""
crud.py : เพิ่ม / ดู / แก้ / ลบ ข้อมูล (Create, Read, Update, Delete)
ทุกการแก้หรือลบ: เก็บแถวเดิมไว้ในไฟล์ backup/deleted_rows.txt และบันทึก log
"""
from modules.importer import ym_to_no, no_to_ym
from modules.textlog import log, backup_rows
from modules.ui import table, title, section, ask, ask_float, confirm, baht, num

STATUSES = ["ACTIVE", "JYSK", "ORDER", "Clearance", "Discontinued", "Other"]   # Other = สถานะต้นทางที่ระบบไม่รู้จัก
APP_STATUSES = ["ACTIVE", "Discontinued", "Clearance"]     # ตัวเลือกในแอป: ขอบเขตโปรเจกต์มีแค่ 3 สถานะนี้
STATUS_NEXT = {"ACTIVE": "Discontinued", "Discontinued": "Clearance"}


def update_product_status(db, pid, expected_status, next_status=None):
    if next_status is None:
        next_status = STATUS_NEXT.get(expected_status)
    if next_status not in APP_STATUSES or next_status == expected_status:
        raise ValueError("กรุณาเลือกสถานะใหม่จากรายการ")
    changed = db.execute(
        "UPDATE product SET status = ? WHERE product_id = ? AND status = ?",
        (next_status, pid, expected_status),
    )
    if not changed:
        raise ValueError("สถานะเปลี่ยนไปแล้ว กรุณาเปิดข้อมูลสินค้าใหม่")
    return next_status


ADD_PRODUCT_SQL = """-- เพิ่มสินค้าใหม่จากปุ่ม + ในหน้าสินค้า (Create)
INSERT INTO product (product_id, product_name, mch_code, status, price,
                     lead_time_month, blf_class, demand_status, first_in_month_no)
VALUES (?, ?, ?, ?, ?, ?, ?, 'Normal', ?);

INSERT INTO stock_now (product_id, stock_qty, display_qty, repeat_qty, reserved_qty)
VALUES (?, ?, ?, ?, 0);

-- เมื่อมีจำนวนรอเข้า ให้สร้างประวัติ Repeat เริ่มต้นในธุรกรรมเดียวกัน
INSERT INTO repeat_order (product_id, order_qty, first_eta) VALUES (?, ?, ?);"""


def add_product(db, pid, name, mch, status, price, lead, blf, first_month_no, stock=0, display=0, repeat=0, repeat_eta=None):
    """เพิ่มสินค้า 1 ตัวพร้อมสต็อกเริ่มต้น · ตรวจข้อมูลก่อน ถ้าไม่ผ่านจะ raise ValueError พร้อมข้อความภาษาไทย"""
    pid, name = (pid or "").strip().upper(), (name or "").strip()
    if not pid:
        raise ValueError("กรุณาใส่รหัสสินค้า")
    if len(pid) > 20:
        raise ValueError("รหัสสินค้ายาวเกิน 20 ตัวอักษร")
    if not name:
        raise ValueError("กรุณาใส่ชื่อสินค้า")
    if db.one("SELECT product_id FROM product WHERE product_id = ?", (pid,)):
        raise ValueError(f"มีสินค้ารหัส {pid} อยู่แล้ว")
    if not db.one("SELECT mch_code FROM category WHERE mch_code = ?", (mch,)):
        raise ValueError("กรุณาเลือกหมวดสินค้า")
    if status not in APP_STATUSES:
        raise ValueError("กรุณาเลือกสถานะ")
    if not price or float(price) <= 0:
        raise ValueError("ราคาป้ายต้องมากกว่า 0")
    if lead is None or float(lead) < 0:
        raise ValueError("เวลาสั่งผลิตต้องไม่ติดลบ")
    if not db.one("SELECT blf_class FROM blf_class WHERE blf_class = ?", (blf,)):
        raise ValueError("กรุณาเลือก BLF Class")
    if min(int(stock or 0), int(display or 0), int(repeat or 0)) < 0:
        raise ValueError("จำนวนสต็อก ตัวโชว์ และของรอเข้า ต้องไม่ติดลบ")
    if repeat and not repeat_eta:
        raise ValueError("ใส่วันที่คาดว่าจะเข้าของ Repeat")
    cursor = db.conn.cursor()
    try:
        cursor.execute(db._p("INSERT INTO product (product_id, product_name, mch_code, status, price, lead_time_month, "
                             "blf_class, demand_status, first_in_month_no) VALUES (?,?,?,?,?,?,?,?,?)"),
                       (pid, name, mch, status, float(price), float(lead), blf, "Normal", int(first_month_no)))
        cursor.execute(db._p("INSERT INTO stock_now (product_id, stock_qty, display_qty, repeat_qty, reserved_qty) "
                             "VALUES (?, ?, ?, ?, 0)"), (pid, int(stock or 0), int(display or 0), int(repeat or 0)))
        if repeat:
            cursor.execute(db._p("INSERT INTO repeat_order (product_id, order_qty, first_eta) VALUES (?,?,?)"),
                           (pid, int(repeat), str(repeat_eta)))
        db.conn.commit()
    except Exception:
        db.conn.rollback()
        raise
    finally:
        cursor.close()
    try:
        log("เพิ่มสินค้า", f"{pid} {name} {mch} {status} ราคา {price} สต็อก {stock} ตัวโชว์ {display}")
    except OSError:
        pass  # สินค้าและสต็อกบันทึกแล้ว ไฟล์บันทึกอาจเขียนไม่ได้
    return pid


# ---------------------------------------------------------------- READ
def search_products(db, text):
    like = f"%{text}%"
    return db.query(
        "SELECT p.product_id, p.product_name, c.mch_name, p.status, p.price, "
        "       COALESCE(sn.stock_qty, 0) AS stock_qty "
        "FROM product p JOIN category c ON c.mch_code = p.mch_code "
        "LEFT JOIN stock_now sn ON sn.product_id = p.product_id "
        "WHERE p.product_id LIKE ? OR p.product_name LIKE ? OR c.mch_name LIKE ? "
        "ORDER BY p.product_id LIMIT 30", (like, like, like))


def read_products(db):
    text = ask("ค้นหา (รหัส / ชื่อ / หมวด)")
    rows = search_products(db, text)
    table(rows, [("product_id", "รหัส"), ("product_name", "ชื่อ"), ("mch_name", "หมวด"),
                 ("status", "สถานะ"), ("price", "ราคา"), ("stock_qty", "สต็อก")],
          {"price": baht})
    print(f"  พบ {len(rows)} รายการ (แสดงไม่เกิน 30)")


def read_sales(db):
    pid = ask("รหัสสินค้า")
    rows = db.query("SELECT c.ym, s.qty, s.sales_baht, s.project_qty, s.promo_qty "
                    "FROM sales_month s JOIN calendar c ON c.month_no = s.month_no "
                    "WHERE s.product_id = ? ORDER BY s.month_no DESC LIMIT 24", (pid,))
    table(rows, [("ym", "เดือน"), ("qty", "ชิ้น"), ("sales_baht", "บาท"),
                 ("project_qty", "Project"), ("promo_qty", "ขายช่วงโปร")], {"sales_baht": baht})


# ---------------------------------------------------------------- CREATE
def create_product(db):
    section("เพิ่มสินค้าใหม่")
    pid = ask("รหัสสินค้า").upper()
    if not pid or db.one("SELECT product_id FROM product WHERE product_id = ?", (pid,)):
        print("  ❌ รหัสว่าง หรือมีอยู่แล้ว")
        return
    cats = db.query("SELECT mch_code, mch_name FROM category ORDER BY mch_code")
    print("  หมวด: " + ", ".join(f"{c['mch_code']}={c['mch_name']}" for c in cats))
    mch = ask("รหัสหมวด").upper()
    if mch not in {c["mch_code"] for c in cats}:
        print("  ❌ ไม่มีหมวดนี้")
        return
    name = ask("ชื่อสินค้า")
    status = ask("สถานะ " + "/".join(APP_STATUSES), "ACTIVE")
    if status not in APP_STATUSES:
        print("  ❌ สถานะไม่ถูกต้อง")
        return
    price = ask_float("ราคาป้าย (บาท)")
    lead = ask_float("Lead Time (เดือน)", 3)
    blf = ask("BLF Class (A/B/C)", "B").upper()
    first = ask("เดือนที่รับเข้าครั้งแรก (YYYY-MM)")
    _ensure_month(db, first)
    db.execute("INSERT INTO product (product_id, product_name, mch_code, status, price, lead_time_month, "
               "blf_class, demand_status, first_in_month_no) VALUES (?,?,?,?,?,?,?,?,?)",
               (pid, name, mch, status, price, lead, blf, "Normal", ym_to_no(first)))
    db.execute("INSERT INTO stock_now (product_id, stock_qty, display_qty, repeat_qty, reserved_qty) "
               "VALUES (?, 0, 0, 0, 0)", (pid,))
    log("เพิ่มสินค้า", f"{pid} {name} {mch} {status} ราคา {price}")
    print(f"  ✅ เพิ่ม {pid} แล้ว")


def create_or_update_sales(db):
    """สมาชิกช่วยกันเพิ่มยอดขายเดือนใหม่ได้ (ถ้ามีเดือนนั้นแล้ว = แก้)"""
    section("เพิ่ม/แก้ยอดขายรายเดือน")
    pid = ask("รหัสสินค้า").upper()
    if not db.one("SELECT product_id FROM product WHERE product_id = ?", (pid,)):
        print("  ❌ ไม่พบสินค้า")
        return
    ym = ask("เดือน (YYYY-MM)")
    _ensure_month(db, ym)
    m = ym_to_no(ym)
    old = db.one("SELECT * FROM sales_month WHERE product_id = ? AND month_no = ?", (pid, m))
    qty = int(ask_float("จำนวนชิ้น", old["qty"] if old else None))
    sales = ask_float("ยอดขาย บาท (รวม VAT)", old["sales_baht"] if old else None)
    proj = int(ask_float("ในนี้เป็น Project กี่ชิ้น", old["project_qty"] if old else 0))
    price = db.one("SELECT price FROM product WHERE product_id = ?", (pid,))["price"]
    normal = ask_float("ราคาเต็มในบิล x ชิ้น (บาท)", old["normal_price_baht"] if old else float(price) * qty)
    if old:
        backup_rows("sales_month", [old], "แก้ยอดขาย")
        db.execute("UPDATE sales_month SET qty = ?, sales_baht = ?, project_qty = ?, normal_price_baht = ? "
                   "WHERE product_id = ? AND month_no = ?", (qty, sales, proj, normal, pid, m))
        log("แก้ยอดขาย", f"{pid} {ym}: {old['qty']}->{qty} ชิ้น, {old['sales_baht']}->{sales} บาท")
    else:
        db.execute("INSERT INTO sales_month (product_id, month_no, qty, sales_baht, project_qty, "
                   "normal_price_baht, promo_qty, bills) VALUES (?,?,?,?,?,?,0,0)",
                   (pid, m, qty, sales, proj, normal))
        log("เพิ่มยอดขาย", f"{pid} {ym}: {qty} ชิ้น {sales} บาท")
    print("  ✅ บันทึกแล้ว (เมนู 5 เพื่อคำนวณใหม่)")


# ---------------------------------------------------------------- UPDATE
def update_product(db):
    section("แก้ข้อมูลสินค้า")
    pid = ask("รหัสสินค้า").upper()
    p = db.one("SELECT * FROM product WHERE product_id = ?", (pid,))
    if not p:
        print("  ❌ ไม่พบสินค้า")
        return
    print(f"  {p['product_id']} {p['product_name']} · สถานะ {p['status']} · ราคา {baht(p['price'])} "
          f"· Lead Time {p['lead_time_month']} ด. · Class {p['blf_class']}")
    status = ask("สถานะ " + "/".join(APP_STATUSES), p["status"])
    price = ask_float("ราคาป้าย", p["price"])
    lead = ask_float("Lead Time (เดือน)", p["lead_time_month"])
    blf = ask("BLF Class", p["blf_class"]).upper()
    if status not in APP_STATUSES:
        print("  ❌ สถานะไม่ถูกต้อง")
        return
    backup_rows("product", [p], "แก้สินค้า")
    db.execute("UPDATE product SET status = ?, price = ?, lead_time_month = ?, blf_class = ? "
               "WHERE product_id = ?", (status, price, lead, blf, pid))
    log("แก้สินค้า", f"{pid}: สถานะ {p['status']}->{status}, ราคา {p['price']}->{price}, "
                     f"LT {p['lead_time_month']}->{lead}, Class {p['blf_class']}->{blf}")
    print("  ✅ แก้แล้ว")


def update_stock(db):
    section("อัปเดตสต็อกวันนี้")
    pid = ask("รหัสสินค้า").upper()
    s = db.one("SELECT * FROM stock_now WHERE product_id = ?", (pid,))
    if not s:
        print("  ❌ ไม่พบสินค้า")
        return
    stock = int(ask_float("ในคลัง (ชิ้น)", s["stock_qty"]))
    disp = int(ask_float("ตัวโชว์ทุกสาขา", s["display_qty"]))
    rep = int(ask_float("สั่งแล้วรอเข้า (Repeat)", s["repeat_qty"]))
    backup_rows("stock_now", [s], "แก้สต็อก")
    db.execute("UPDATE stock_now SET stock_qty = ?, display_qty = ?, repeat_qty = ? WHERE product_id = ?",
               (stock, disp, rep, pid))
    log("แก้สต็อก", f"{pid}: คลัง {s['stock_qty']}->{stock}, โชว์ {s['display_qty']}->{disp}, "
                    f"Repeat {s['repeat_qty']}->{rep}")
    print("  ✅ แก้แล้ว")


# ---------------------------------------------------------------- DELETE
def delete_sales_month(db):
    section("ลบยอดขาย 1 เดือน (เช่น กรอกผิด)")
    pid = ask("รหัสสินค้า").upper()
    ym = ask("เดือน (YYYY-MM)")
    m = ym_to_no(ym)
    old = db.query("SELECT * FROM sales_month WHERE product_id = ? AND month_no = ?", (pid, m))
    if not old:
        print("  ❌ ไม่พบ")
        return
    print(f"  จะลบ: {pid} {ym} {old[0]['qty']} ชิ้น {baht(old[0]['sales_baht'])} บาท")
    if confirm("ยืนยันลบ"):
        backup_rows("sales_month", old, "ลบยอดขาย")
        db.execute("DELETE FROM sales_month WHERE product_id = ? AND month_no = ?", (pid, m))
        log("ลบยอดขาย", f"{pid} {ym}")
        print("  ✅ ลบแล้ว (แถวเดิมเก็บไว้ใน backup/deleted_rows.txt)")


DELETE_PRODUCT_SQL = """-- ลบสินค้า 1 ตัว (Delete): ลบข้อมูลลูกทุกตารางที่อ้างถึง product_id ด้วย Foreign Key ก่อน แล้วค่อยลบตัวสินค้า
DELETE FROM team_feedback WHERE product_id = ?;   -- ความเห็นทีม
DELETE FROM promo_price   WHERE product_id = ?;   -- ราคาโปร
DELETE FROM product_cost  WHERE product_id = ?;   -- ต้นทุน
DELETE FROM repeat_order  WHERE product_id = ?;   -- ของที่สั่งรอเข้า
DELETE FROM sales_month   WHERE product_id = ?;   -- ... และตารางลูกอื่นทุกตาราง (สต็อก ตัวโชว์ ผลคำนวณ)
DELETE FROM product       WHERE product_id = ?;"""


def child_counts(db, pid):
    """จำนวนแถวที่อ้างถึงสินค้านี้ในแต่ละตารางลูก (ตารางที่ยังไม่มีในฐานข้ามไป)"""
    from modules.importer import PRODUCT_CHILD_TABLES
    out = {}
    for t in PRODUCT_CHILD_TABLES:
        if db.table_exists(t):
            n = db.one(f"SELECT COUNT(*) AS n FROM {t} WHERE product_id = ?", (pid,))["n"]
            if n:
                out[t] = int(n)
    return out


def remove_product(db, pid):
    """ลบสินค้าพร้อมข้อมูลลูกทุกตาราง · สำรองทุกแถวไว้ใน backup/deleted_rows.txt ก่อนลบ · คืน dict จำนวนแถวที่ลบ"""
    from modules.importer import PRODUCT_CHILD_TABLES
    p = db.one("SELECT * FROM product WHERE product_id = ?", (pid,))
    if not p:
        raise ValueError(f"ไม่พบสินค้ารหัส {pid}")
    counts = child_counts(db, pid)
    for t in PRODUCT_CHILD_TABLES:
        if t in counts:
            backup_rows(t, db.query(f"SELECT * FROM {t} WHERE product_id = ?", (pid,)), f"ลบสินค้า {pid}")
            db.execute(f"DELETE FROM {t} WHERE product_id = ?", (pid,))
    backup_rows("product", [p], f"ลบสินค้า {pid}")
    db.execute("DELETE FROM product WHERE product_id = ?", (pid,))
    log("ลบสินค้า", f"{pid} {p['product_name']} + ข้อมูลลูก {sum(counts.values())} แถว")
    return counts


def delete_product(db):
    section("ลบสินค้า (ลบทุกข้อมูลของสินค้านี้)")
    pid = ask("รหัสสินค้า").upper()
    p = db.one("SELECT * FROM product WHERE product_id = ?", (pid,))
    if not p:
        print("  ❌ ไม่พบสินค้า")
        return
    counts = child_counts(db, pid)
    print(f"  {pid} {p['product_name']} · มีข้อมูลที่เกี่ยวข้อง: "
          + ", ".join(f"{t} {n} แถว" for t, n in counts.items()))
    print("  (ตารางอื่นอ้างถึงสินค้าด้วย Foreign Key จึงต้องลบข้อมูลลูกก่อน)")
    if not confirm("ยืนยันลบทั้งหมด"):
        return
    remove_product(db, pid)
    print("  ✅ ลบแล้ว")


# ----------------------------------------------------------------
def _ensure_month(db, ym):
    m = ym_to_no(ym)
    if not db.one("SELECT month_no FROM calendar WHERE month_no = ?", (m,)):
        db.execute("INSERT INTO calendar (month_no, ym, yr, mo) VALUES (?,?,?,?)",
                   (m, no_to_ym(m), m // 12, m % 12 + 1))


def manage_promo(db):
    """CRUD ราคาโปรโมชั่นผ่าน CLI (เรียก modules/promo.py)"""
    from modules import promo
    promo.ensure_table(db)
    section("จัดการราคาโปรโมชั่น (promo_price)")
    act = ask("1=ดูรายการ 2=เพิ่ม 3=ลบ", "1")
    if act == "1":
        pid = ask("รหัสสินค้า (ว่าง = ทั้งหมด)", "").upper() or None
        rows = promo.list_(db, pid=pid)
        table(rows[:30], [("promo_id", "ID"), ("product_id", "รหัส"), ("promo_name", "รอบโปร"),
                          ("start_date", "เริ่ม"), ("end_date", "สิ้นสุด"),
                          ("normal_price", "ปกติ"), ("promo_price", "โปร"), ("discount_pct", "ลด%")],
              {"normal_price": baht, "promo_price": baht})
    elif act == "2":
        pid = ask("รหัสสินค้า").upper()
        name = ask("ชื่อรอบโปร")
        s_d = ask("วันที่เริ่ม (YYYY-MM-DD)")
        e_d = ask("วันที่สิ้นสุด (YYYY-MM-DD)")
        np = ask_float("ราคาปกติ")
        pp = ask_float("ราคาโปร")
        promo.create(db, pid, name, s_d, e_d, np, pp)
        log("เพิ่มราคาโปร", f"{pid} {name} {pp}")
        print("  ✅ เพิ่มราคาโปรแล้ว")
    elif act == "3":
        oid = int(ask_float("ID ที่จะลบ"))
        old = promo.get(db, oid)
        if not old:
            print("  ❌ ไม่พบ")
            return
        backup_rows("promo_price", [old], "ลบราคาโปร")
        promo.delete(db, oid)
        log("ลบราคาโปร", f"#{oid} {old['product_id']}")
        print("  ✅ ลบแล้ว")


def manage_repeat(db):
    """CRUD รายการสั่งซื้อซ้ำ Repeat ผ่าน CLI (เรียก modules/repeat.py)"""
    from modules import repeat
    section("จัดการรอบสั่งซื้อ Repeat (repeat_order)")
    act = ask("1=ดูรายการของสินค้า 2=เพิ่ม 3=ลบ", "1")
    if act == "1":
        pid = ask("รหัสสินค้า").upper()
        rows = repeat.list_(db, pid)
        table(rows, [("order_id", "ID"), ("product_id", "รหัส"), ("order_qty", "จำนวน"),
                     ("first_eta", "กำหนดเข้า"), ("received_date", "รับจริง")])
    elif act == "2":
        pid = ask("รหัสสินค้า").upper()
        qty = int(ask_float("จำนวน (ชิ้น)"))
        eta = ask("กำหนดเข้า (YYYY-MM-DD)")
        repeat.create(db, pid, qty, eta)
        log("เพิ่ม Repeat", f"{pid} {qty} ชิ้น ETA {eta}")
        print("  ✅ เพิ่ม Repeat และอัปเดต stock_now แล้ว")
    elif act == "3":
        oid = int(ask_float("order_id ที่จะลบ"))
        old = repeat.get(db, oid)
        if not old:
            print("  ❌ ไม่พบ")
            return
        backup_rows("repeat_order", [old], "ลบ Repeat")
        repeat.delete(db, oid)
        log("ลบ Repeat", f"#{oid} {old['product_id']}")
        print("  ✅ ลบแล้ว")


def manage_feedback(db):
    """CRUD ความเห็นทีมผ่าน CLI (เรียก modules/product_view.py)"""
    from modules import product_view as pv
    pv.ensure_feedback_table(db)
    section("จัดการความเห็นทีม (team_feedback)")
    act = ask("1=ดูความเห็นล่าสุด 2=เพิ่มความเห็น 3=ลบความเห็น", "1")
    if act == "1":
        rows = pv.fb_list(db)
        table(rows[:30], [("feedback_id", "ID"), ("product_id", "รหัส"), ("decision_shown", "คำแนะนำ"),
                          ("agree", "เห็นด้วย"), ("team", "ทีม"), ("reason", "เหตุผล")])
    elif act == "2":
        pid = ask("รหัสสินค้า").upper()
        agree = 1 if ask("เห็นด้วยไหม (y/n)", "y").lower() == "y" else 0
        sug = "" if agree else ask("คิดว่าควรเป็น (ดัน/จับตา/หยุด/เคลียร์)", "จับตา")
        team = ask("ทีม (การตลาด/จัดซื้อ/VM/สาขา)", "การตลาด")
        reason = ask("เหตุผล", "")
        pv.fb_create(db, pid, agree, sug, team, reason)
        log("เพิ่มความเห็นทีม", f"{pid} agree={agree} team={team}")
        print("  ✅ บันทึกความเห็นแล้ว")
    elif act == "3":
        fid = int(ask_float("feedback_id ที่จะลบ"))
        old = db.one("SELECT * FROM team_feedback WHERE feedback_id = ?", (fid,))
        if not old:
            print("  ❌ ไม่พบ")
            return
        backup_rows("team_feedback", [old], "ลบความเห็นทีม")
        pv.fb_delete(db, fid)
        log("ลบความเห็นทีม", f"#{fid} {old['product_id']}")
        print("  ✅ ลบแล้ว")


def menu(db):
    items = [
        ("1", "ค้นหา / ดูสินค้า (Read)", read_products),
        ("2", "ดูยอดขายรายเดือนของสินค้า (Read)", read_sales),
        ("3", "เพิ่มสินค้าใหม่ (Create)", create_product),
        ("4", "เพิ่ม/แก้ยอดขายรายเดือน (Create/Update)", create_or_update_sales),
        ("5", "แก้ข้อมูลสินค้า: สถานะ ราคา Lead Time (Update)", update_product),
        ("6", "อัปเดตสต็อกวันนี้ (Update)", update_stock),
        ("7", "ลบยอดขาย 1 เดือน (Delete)", delete_sales_month),
        ("8", "ลบสินค้า (Delete)", delete_product),
        ("9", "จัดการราคาโปรโมชั่น (promo_price CRUD)", manage_promo),
        ("10", "จัดการรอบสั่งซื้อ Repeat (repeat_order CRUD)", manage_repeat),
        ("11", "จัดการความเห็นทีม (team_feedback CRUD)", manage_feedback),
    ]
    while True:
        title("จัดการข้อมูล (CRUD)")
        for k, label, _ in items:
            print(f"  {k}. {label}")
        print("  0. กลับ")
        c = ask("เลือก")
        if c == "0":
            return
        for k, _, fn in items:
            if c == k:
                try:
                    fn(db)
                except ValueError as e:
                    print(f"  ❌ ข้อมูลไม่ถูกต้อง: {e}")
                input("\n(Enter)")
