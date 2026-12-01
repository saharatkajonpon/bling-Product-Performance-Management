"""
repeat.py : CRUD ของ Repeat (ของที่สั่งรอเข้า) ตาราง repeat_order
C = เพิ่มรายการสั่ง · R = ดูรายการของสินค้า · U = แก้จำนวน / วันที่จะเข้า (ETA) / วันที่รับจริง · D = ลบ
ทุกครั้งที่แก้ ระบบอัปเดตยอด "รอเข้า" ใน stock_now ของสินค้านั้นให้ตรงกับรายการที่ยังไม่รับ
"""

REPEAT_SQL = """-- C : เพิ่มรายการสั่ง
INSERT INTO repeat_order (product_id, order_qty, first_eta, received_date) VALUES (?, ?, ?, ?);  -- received_date ว่าง = ยังไม่เข้า
-- R : รายการของสินค้า (ยังไม่เข้าขึ้นก่อน)
SELECT * FROM repeat_order WHERE product_id = ? ORDER BY received_date IS NOT NULL, first_eta DESC;
-- U : แก้จำนวน / ETA / วันที่รับจริง
UPDATE repeat_order SET order_qty = ?, first_eta = ?, received_date = ? WHERE order_id = ?;
-- D : ลบรายการ
DELETE FROM repeat_order WHERE order_id = ?;
-- อัปเดตยอดรอเข้าใน stock_now ให้ตรงกับรายการที่ยังไม่รับ
UPDATE stock_now SET repeat_qty = (SELECT COALESCE(SUM(order_qty), 0) FROM repeat_order
       WHERE product_id = ? AND received_date IS NULL) WHERE product_id = ?;"""


def list_(db, pid):
    return db.query("SELECT * FROM repeat_order WHERE product_id = ? "
                    "ORDER BY CASE WHEN received_date IS NULL THEN 0 ELSE 1 END, first_eta DESC, order_id DESC", (pid,))


def get(db, oid):
    return db.one("SELECT * FROM repeat_order WHERE order_id = ?", (oid,))


def _check(qty, eta):
    if qty is None or int(qty) <= 0:
        raise ValueError("จำนวนต้องมากกว่า 0")
    if not eta:
        raise ValueError("ใส่วันที่จะเข้า (ETA)")


def sync_stock(db, pid):
    """ยอด 'รอเข้า' ของสินค้า = ผลรวมรายการที่ยังไม่รับ"""
    if not db.one("SELECT product_id FROM stock_now WHERE product_id = ?", (pid,)):
        db.execute("INSERT INTO stock_now (product_id, stock_qty, display_qty, repeat_qty, reserved_qty, updated_at) "
                   "VALUES (?, 0, 0, 0, 0, NULL)", (pid,))
    db.execute("UPDATE stock_now SET repeat_qty = (SELECT COALESCE(SUM(order_qty), 0) FROM repeat_order "
               "WHERE product_id = ? AND received_date IS NULL) WHERE product_id = ?", (pid, pid))


def create(db, pid, qty, eta, received=None):
    """received = วันที่รับจริง (ติ๊ก 'รับของแล้ว' ตอนสร้าง) · ว่าง = ยังไม่เข้า"""
    _check(qty, eta)
    n = db.execute("INSERT INTO repeat_order (product_id, order_qty, first_eta, received_date) VALUES (?, ?, ?, ?)",
                   (pid, int(qty), str(eta), str(received) if received else None))
    sync_stock(db, pid)
    return n


def update(db, oid, qty, eta, received=None):
    _check(qty, eta)
    r = get(db, oid)
    n = db.execute("UPDATE repeat_order SET order_qty = ?, first_eta = ?, received_date = ? WHERE order_id = ?",
                   (int(qty), str(eta), str(received) if received else None, oid))
    if r:
        sync_stock(db, r["product_id"])
    return n


def delete(db, oid):
    r = get(db, oid)
    n = db.execute("DELETE FROM repeat_order WHERE order_id = ?", (oid,))
    if r:
        sync_stock(db, r["product_id"])
    return n
