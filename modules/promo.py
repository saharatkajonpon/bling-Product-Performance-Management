"""
promo.py : CRUD ราคาโปรโมชั่น (ตาราง promo_price) แบบโมดูลราคาโปรในระบบ LIFESTYLE MKT
C = เพิ่มราคาโปร 1 รอบ · R = ดูราคาโปรของสินค้า / ทุกสินค้า · U = แก้ · D = ลบ
ระบบเตือนเมื่อราคาไม่สมเหตุผล โดยใช้ผลวิเคราะห์ที่มีอยู่ (ราคาที่ขายจริง · คำแนะนำ · ของค้างไหม)
ใช้แค่ราคาขาย ไม่ใช้ต้นทุนหรือกำไร
"""
from datetime import date

PROMO_SQL = """-- C : เพิ่มราคาโปร 1 รอบ
INSERT INTO promo_price (product_id, promo_name, start_date, end_date, normal_price, promo_price, note)
VALUES (?, ?, ?, ?, ?, ?, ?);
-- R : ราคาโปรทั้งหมด + ส่วนลด % (คำนวณใน SQL) + ชื่อสินค้า + คำแนะนำล่าสุด
SELECT pp.*, p.product_name, h.decision,
       ROUND(100 * (1 - pp.promo_price / pp.normal_price), 1) AS discount_pct
FROM promo_price pp
JOIN product p ON p.product_id = pp.product_id
LEFT JOIN product_health h ON h.product_id = pp.product_id
     AND h.as_of_month_no = (SELECT MAX(as_of_month_no) FROM product_health)
WHERE pp.promo_name = ?
ORDER BY pp.start_date DESC;
-- U : แก้ราคาโปร / วันที่ / ราคาปกติ
UPDATE promo_price SET promo_name = ?, start_date = ?, end_date = ?, normal_price = ?, promo_price = ?,
       note = ?, updated_at = CURRENT_TIMESTAMP
WHERE promo_id = ?;
-- D : ลบรอบโปรที่ยกเลิก
DELETE FROM promo_price WHERE promo_id = ?;"""


def ensure_table(db):
    if db.engine == "sqlite":
        db.execute("""CREATE TABLE IF NOT EXISTS promo_price (
            promo_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id VARCHAR(20) NOT NULL, promo_name VARCHAR(100) NOT NULL,
            start_date DATE NOT NULL, end_date DATE NOT NULL,
            normal_price DECIMAL(12,2) NOT NULL, promo_price DECIMAL(12,2) NOT NULL, note VARCHAR(300),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME,
            FOREIGN KEY (product_id) REFERENCES product(product_id))""")
    else:
        db.execute("""CREATE TABLE IF NOT EXISTS promo_price (
            promo_id INT AUTO_INCREMENT PRIMARY KEY,
            product_id VARCHAR(20) NOT NULL, promo_name VARCHAR(100) NOT NULL,
            start_date DATE NOT NULL, end_date DATE NOT NULL,
            normal_price DECIMAL(12,2) NOT NULL, promo_price DECIMAL(12,2) NOT NULL, note VARCHAR(300) NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NULL,
            CONSTRAINT fk_promo_product FOREIGN KEY (product_id) REFERENCES product(product_id))""")


def _check_input(name, start, end, normal, price):
    if not (name or "").strip():
        raise ValueError("ใส่ชื่อรอบโปรก่อน")
    if not start or not end or str(end) < str(start):
        raise ValueError("วันที่สิ้นสุดต้องไม่ก่อนวันที่เริ่ม")
    if not normal or float(normal) <= 0 or price is None or float(price) <= 0:
        raise ValueError("ราคาต้องมากกว่า 0")
    if float(price) > float(normal):
        raise ValueError("ราคาโปรต้องไม่สูงกว่าราคาปกติ")


def create(db, pid, name, start, end, normal, price, note=""):
    _check_input(name, start, end, normal, price)
    return db.execute("INSERT INTO promo_price (product_id, promo_name, start_date, end_date, normal_price, promo_price, note) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)", (pid, name.strip(), str(start), str(end), normal, price, note or None))


def update(db, promo_id, name, start, end, normal, price, note=""):
    _check_input(name, start, end, normal, price)
    return db.execute("UPDATE promo_price SET promo_name = ?, start_date = ?, end_date = ?, normal_price = ?, promo_price = ?, "
                      "note = ?, updated_at = CURRENT_TIMESTAMP WHERE promo_id = ?",
                      (name.strip(), str(start), str(end), normal, price, note or None, promo_id))


def delete(db, promo_id):
    return db.execute("DELETE FROM promo_price WHERE promo_id = ?", (promo_id,))


def get(db, promo_id):
    return db.one("SELECT * FROM promo_price WHERE promo_id = ?", (promo_id,))


def list_(db, pid=None, name=None, state=None, today=None):
    """R : state = 'now' กำลังใช้ · 'soon' ยังไม่เริ่ม · 'past' หมดแล้ว"""
    today = str(today or date.today())
    where, args = [], []
    if pid:
        where.append("pp.product_id = ?")
        args.append(pid)
    if name:
        where.append("pp.promo_name = ?")
        args.append(name)
    if state == "now":
        where.append("pp.start_date <= ? AND pp.end_date >= ?")
        args += [today, today]
    elif state == "soon":
        where.append("pp.start_date > ?")
        args.append(today)
    elif state == "past":
        where.append("pp.end_date < ?")
        args.append(today)
    return db.query(
        "SELECT pp.*, p.product_name, h.decision, ROUND(100 * (1 - pp.promo_price / pp.normal_price), 1) AS discount_pct "
        "FROM promo_price pp JOIN product p ON p.product_id = pp.product_id "
        "LEFT JOIN product_health h ON h.product_id = pp.product_id "
        "AND h.as_of_month_no = (SELECT MAX(as_of_month_no) FROM product_health)"
        + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY pp.start_date DESC, pp.promo_id DESC", tuple(args))


def names(db):
    return [r["promo_name"] for r in db.query("SELECT promo_name, MAX(start_date) AS s FROM promo_price "
                                              "GROUP BY promo_name ORDER BY s DESC")]


def active_ids(db, today=None):
    today = str(today or date.today())
    return {r["product_id"] for r in db.query("SELECT DISTINCT product_id FROM promo_price WHERE start_date <= ? AND end_date >= ?",
                                              (today, today))}


def usual_price(db, pid, m):
    """ราคาที่ขายจริงปกติ = ค่ากลางของ (ยอดเงิน ÷ จำนวนชิ้น) 12 เดือนล่าสุดที่มียอด"""
    rows = db.query("SELECT qty, sales_baht FROM sales_month WHERE product_id = ? AND month_no BETWEEN ? AND ? "
                    "AND qty > 0 AND sales_baht > 0", (pid, m - 11, m))
    ps = sorted(float(r["sales_baht"]) / float(r["qty"]) for r in rows)
    if not ps:
        return None
    k = len(ps) // 2
    return ps[k] if len(ps) % 2 else (ps[k - 1] + ps[k]) / 2


def advice(db, pid, normal, price):
    """คำเตือน/คำแนะนำ ก่อนบันทึกราคาโปร (ใช้ผลวิเคราะห์ชุดเดิม)"""
    out = []
    if not normal or not price:
        return out
    normal, price = float(normal), float(price)
    disc = 100 * (1 - price / normal)
    h = db.one("SELECT h.*, p.status FROM product_health h JOIN product p ON p.product_id = h.product_id "
               "WHERE h.product_id = ? AND h.as_of_month_no = (SELECT MAX(as_of_month_no) FROM product_health)", (pid,))
    if not h:
        return out
    up = usual_price(db, pid, h["as_of_month_no"])
    out.append(("info", f"ส่วนลด {disc:.0f}% จากราคาปกติ"))
    if up:
        vs = 100 * (1 - price / up)
        if vs > 20:
            out.append(("bad", f"ลดหนัก: ต่ำกว่าราคาที่ขายได้จริงปกติ (฿{up:,.0f}) อยู่ {vs:.0f}%"))
        elif vs < -5:
            out.append(("bad", f"ราคาโปรยังสูงกว่าราคาที่ขายได้จริงปกติ (฿{up:,.0f}) อยู่ {-vs:.0f}% ลูกค้าอาจไม่รู้สึกว่าลด"))
        else:
            out.append(("ok", f"ใกล้เคียงราคาที่ขายได้จริงปกติ ฿{up:,.0f} (ต่ำกว่า {vs:.0f}%)"))
        out.append(("info", "ราคาที่ขายได้จริงปกติ = ค่ากลางของ ยอดเงิน ÷ จำนวนชิ้น ใน 12 เดือนล่าสุด (มีโปรเกือบตลอด จึงต่ำกว่าราคาป้าย)"))
    d = h["decision"]
    cover, should = h["cover_month"], h["should_have_month"]
    if d == "ดัน" and cover is not None and should and float(cover) < float(should):
        out.append(("bad", "ขายดีและของใกล้หมด ไม่ควรลดราคา ควรสั่งของเพิ่มแทน"))
    elif d == "ดัน":
        out.append(("info", "สินค้ากลุ่ม ดัน · ลดราคาช่วยดันยอดได้ แต่ระวังของหมด"))
    elif d == "เคลียร์":
        out.append(("ok", "สินค้ากลุ่ม เคลียร์ · ลดราคาเพื่อระบายของ เหมาะสม"))
    elif d == "หยุด":
        out.append(("info", "สินค้ากลุ่ม หยุด · ลดได้ แต่อย่าสั่งของเพิ่ม"))
    elif d == "เลิกขายแล้ว" and (h["stock_qty"] or 0) <= 0:
        out.append(("bad", "เลิกขายแล้วและไม่มีของ ไม่จำเป็นต้องทำโปร"))
    return out


# ---------------- นำเข้าประวัติราคาโปรจากไฟล์ (Excel / CSV) ----------------
TEMPLATE_COLS = ["รหัสสินค้า", "รอบโปร", "วันเริ่ม", "วันสิ้นสุด", "ราคาปกติ", "ราคาโปร", "หมายเหตุ"]
TEMPLATE_CSV = ("รหัสสินค้า,รอบโปร,วันเริ่ม,วันสิ้นสุด,ราคาปกติ,ราคาโปร,หมายเหตุ\n"
                "L032813,LIFESTYLE REWARDS M10-11,2026-10-01,2026-11-30,108000,79900,ตัวอย่าง (ลบแถวนี้ได้)\n")
_ALIAS = {"รหัสสินค้า": ["รหัสสินค้า", "product_id", "รหัส", "odoo", "sap", "sku"],
          "รอบโปร": ["รอบโปร", "promo_name", "ชื่อโปร", "promotion"],
          "วันเริ่ม": ["วันเริ่ม", "start_date", "start", "เริ่ม"],
          "วันสิ้นสุด": ["วันสิ้นสุด", "end_date", "end", "สิ้นสุด", "ถึง"],
          "ราคาปกติ": ["ราคาปกติ", "normal_price", "normal price", "ราคาป้าย"],
          "ราคาโปร": ["ราคาโปร", "promo_price", "promo price", "ราคาโปรโมชั่น"],
          "หมายเหตุ": ["หมายเหตุ", "note"]}


def read_file(name, content):
    """อ่านไฟล์ที่อัปโหลด -> list ของ dict (คอลัมน์ตาม TEMPLATE_COLS)"""
    import io
    import csv
    name = (name or "").lower()
    if name.endswith((".xlsx", ".xlsm", ".xls")):
        import pandas as pd
        df = pd.read_excel(io.BytesIO(content), dtype=str).fillna("")
        raw = df.to_dict("records")
    else:
        text = bytes(content).decode("utf-8-sig", errors="replace")
        raw = list(csv.DictReader(io.StringIO(text)))
    rows = []
    for r in raw:
        low = {str(k).strip().lower(): v for k, v in r.items()}
        rows.append({c: str(next((low[a.lower()] for a in _ALIAS[c] if a.lower() in low), "") or "").strip()
                     for c in TEMPLATE_COLS})
    return rows


def _date(x):
    from datetime import datetime as _dt
    x = str(x).strip()[:10]
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            d = _dt.strptime(x, f).date()
            return d.replace(year=d.year - 543) if d.year > 2400 else d
        except ValueError:
            pass
    return None


def import_rows(db, rows, sap_map=None):
    """ตรวจทุกแถวก่อน แล้วบันทึกเฉพาะแถวที่ถูกต้อง · คืน (จำนวนที่บันทึก, รายการปัญหา)"""
    sap_map = sap_map or {}
    good, bad = [], []
    for i, r in enumerate(rows, start=2):
        code = r["รหัสสินค้า"].upper()
        pid = code if db.one("SELECT product_id FROM product WHERE product_id = ?", (code,)) else sap_map.get(code)
        try:
            if not pid:
                raise ValueError(f"ไม่พบรหัสสินค้า {code or '(ว่าง)'}")
            s0, e0 = _date(r["วันเริ่ม"]), _date(r["วันสิ้นสุด"])
            nm = float(str(r["ราคาปกติ"]).replace(",", "") or 0)
            pr = float(str(r["ราคาโปร"]).replace(",", "") or 0)
            _check_input(r["รอบโปร"], s0, e0, nm, pr)
            good.append((pid, r["รอบโปร"].strip(), str(s0), str(e0), nm, pr, r["หมายเหตุ"] or None))
        except Exception as ex:  # noqa: BLE001
            bad.append((i, code, str(ex)))
    if good:
        db.executemany("INSERT INTO promo_price (product_id, promo_name, start_date, end_date, normal_price, promo_price, note) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?)", good)
    return len(good), bad
