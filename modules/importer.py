"""
importer.py : นำเข้าข้อมูลจากไฟล์ CSV (ส่งออกจาก BigQuery / Google Sheet) เข้า MySQL

วางไฟล์ไว้ในโฟลเดอร์ data/import/ ตามรูปแบบใน data_templates/
เดือนเขียนเป็น YYYY-MM (เช่น 2026-10) โปรแกรมแปลงเป็น month_no ให้เอง
"""
import csv
import os

from modules.settings import path
from modules.textlog import log, backup_tables

# ชื่อไฟล์ -> (ตาราง, คอลัมน์ในตาราง, คอลัมน์ที่เป็นเดือน YYYY-MM)
FILES = [
    ("category.csv",           "category",           ["mch_code", "mch_name", "mch1_name", "mch2_name"], []),
    ("blf_class.csv",          "blf_class",          ["blf_class", "buffer_month", "note"], []),
    ("branch.csv",             "branch",             ["branch_code", "branch_name", "is_ecom", "no_display"], []),
    ("product.csv",            "product",            ["product_id", "product_name", "mch_code", "status", "price",
                                                      "lead_time_month", "blf_class", "demand_status", "first_in"], ["first_in"]),
    ("sales_month.csv",        "sales_month",        ["product_id", "ym", "qty", "sales_baht", "project_qty",
                                                      "normal_price_baht", "promo_qty", "bills"], ["ym"]),
    ("sales_branch_month.csv", "sales_branch_month", ["product_id", "branch_code", "ym", "qty", "sales_baht"], ["ym"]),
    ("stock_month.csv",        "stock_month",        ["product_id", "ym", "stock_begin"], ["ym"]),
    ("stock_now.csv",          "stock_now",          ["product_id", "stock_qty", "display_qty", "repeat_qty",
                                                      "reserved_qty", "updated_at"], []),
    ("display_branch.csv",     "display_branch",     ["product_id", "branch_code", "display_qty"], []),
    ("repeat_order.csv",       "repeat_order",       ["product_id", "order_qty", "first_eta", "received_date"], []),
]
# ชื่อคอลัมน์จริงในตาราง เมื่อแปลงเดือนแล้ว
RENAME = {"ym": "month_no", "first_in": "first_in_month_no"}
# Primary Key ของแต่ละตาราง (ใช้ตอนเพิ่มข้อมูลแบบไม่ลบของเดิม)
KEYS = {"calendar": ["month_no"], "category": ["mch_code"], "blf_class": ["blf_class"],
        "branch": ["branch_code"], "product": ["product_id"], "sales_month": ["product_id", "month_no"],
        "sales_branch_month": ["product_id", "branch_code", "month_no"],
        "stock_month": ["product_id", "month_no"], "stock_now": ["product_id"],
        "display_branch": ["product_id", "branch_code"]}


def ym_to_no(ym):
    y, m = str(ym).strip()[:7].split("-")
    return int(y) * 12 + int(m) - 1


def no_to_ym(n):
    n = int(n)
    return f"{n // 12}-{n % 12 + 1:02d}"


def _read(folder, name):
    p = os.path.join(folder, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _clean(v):
    v = (v or "").strip()
    return None if v == "" else v


def import_folder(db, folder=None, replace=True):
    """นำเข้าทุกไฟล์ในโฟลเดอร์
    replace=True  : ล้างข้อมูลเดิมก่อน แล้วนำเข้าใหม่ทั้งหมด (สำรองไว้ให้ก่อนล้าง)
    replace=False : เพิ่มข้อมูลใหม่ต่อจากของเดิม เช่น ยอดขายเดือนล่าสุด (แถวที่ซ้ำ = แก้เป็นค่าใหม่)
                    มีแค่บางไฟล์ก็ได้ สมาชิกแต่ละคนช่วยกันเติมข้อมูลได้เรื่อย ๆ"""
    folder = folder or path("data", "import")
    data = {name: _read(folder, name) for name, *_ in FILES}
    if not any(data.values()):
        raise ValueError(f"ไม่พบไฟล์ CSV ใน {folder}")
    missing = [n for n in ("category.csv", "product.csv", "sales_month.csv") if not data[n]]
    if replace and missing:
        raise ValueError(f"ขาดไฟล์จำเป็นใน {folder}: {', '.join(missing)}")

    # สร้างปฏิทินให้ครอบคลุมทุกเดือนในข้อมูล (+1 เดือน สำหรับสต็อกต้นเดือนถัดไป)
    months = set()
    for name, _t, _c, ymcols in FILES:
        for r in data[name] or []:
            for c in ymcols:
                if _clean(r.get(c)):
                    months.add(ym_to_no(r[c]))
    lo, hi = min(months), max(months) + 1

    if replace and db.table_exists("product"):
        backup_tables(db)
        # ตารางเมนู Inventory Class ที่อ้างถึงสินค้า/เดือน/หมวด ต้องล้างก่อน (ค่าตั้ง inv_setting เก็บไว้ · เปิดเมนูแล้วใส่ค่าเริ่มต้นกลับให้เอง)
        for t in ["inv_action_log", "inv_result", "inv_stock_month", "inv_group_rule", "inv_action_rule", "inv_kpi_target"]:
            if db.table_exists(t):
                db.execute(f"DELETE FROM {t}")
        for t in ["product_action", "product_health", "repeat_order", "display_branch", "stock_now",
                  "stock_month", "sales_branch_month", "sales_month", "product",
                  "branch", "blf_class", "category", "calendar"]:
            db.execute(f"DELETE FROM {t}")

    if not replace:
        old = db.one("SELECT MIN(month_no) AS lo, MAX(month_no) AS hi FROM calendar")
        if old and old["lo"] is not None:
            lo, hi = min(lo, int(old["lo"])), max(hi, int(old["hi"]))
    cal = [(n, no_to_ym(n), n // 12, n % 12 + 1) for n in range(lo, hi + 1)]
    if replace:
        db.executemany("INSERT INTO calendar (month_no, ym, yr, mo) VALUES (?, ?, ?, ?)", cal)
    else:
        db.upsert("calendar", ["month_no", "ym", "yr", "mo"], cal, ["month_no"])
    counts = {"calendar": hi - lo + 1}

    for name, table, cols, ymcols in FILES:
        rows = data[name]
        if not rows:
            counts[table] = 0
            continue
        out = []
        for r in rows:
            vals = []
            for c in cols:
                v = _clean(r.get(c))
                if c in ymcols and v is not None:
                    v = ym_to_no(v)
                vals.append(v)
            out.append(tuple(vals))
        db_cols = [RENAME.get(c, c) for c in cols]
        ph = ", ".join("?" for _ in cols)
        if replace:
            db.executemany(f"INSERT INTO {table} ({', '.join(db_cols)}) VALUES ({ph})", out)
        elif table == "repeat_order":
            # รอบสั่งไม่มีรหัสจากต้นทาง: ลบรอบเดิมที่สินค้า + วันกำหนดถึงซ้ำกัน แล้วใส่ใหม่
            for r in out:
                db.execute("DELETE FROM repeat_order WHERE product_id = ? AND first_eta = ?", (r[0], r[2]))
            db.executemany(f"INSERT INTO {table} ({', '.join(db_cols)}) VALUES ({ph})", out)
        else:
            db.upsert(table, db_cols, out, KEYS[table])
        counts[table] = len(out)

    mode = "ล้างแล้วนำเข้าใหม่" if replace else "เพิ่ม/อัปเดตต่อจากของเดิม"
    log("นำเข้าข้อมูล CSV", f"{mode} | {folder} | " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    keep_core_status(db)
    return counts


# ---------------- เก็บเฉพาะสินค้า 3 สถานะ (Boss สั่ง 30 พ.ย. 2569) ----------------
# ACTIVE / Discontinued / Clearance เท่านั้น · JYSK, ORDER (สั่งผลิตตามออเดอร์) และสถานะอื่นไม่อยู่ในขอบเขตโปรเจกต์
CORE_STATUSES = ("ACTIVE", "DISCONTINUED", "CLEARANCE")
PRODUCT_CHILD_TABLES = ["inv_action_log", "inv_result", "inv_stock_month", "group_product_action", "team_feedback", "promo_price", "product_cost", "product_action", "product_health",
                        "repeat_order", "display_branch", "stock_now", "stock_month", "sales_branch_month",
                        "sales_month", "calc_class", "calc_dcf", "calc_price_now", "calc_margin", "calc_fit",
                        "calc_score", "calc_peer", "calc_base", "calc_life", "calc_month"]


def keep_core_status(db):
    """ลบสินค้าที่สถานะไม่ใช่ ACTIVE / DISCONTINUED / CLEARANCE พร้อมข้อมูลลูกทุกตาราง (สำรองไว้ก่อนลบ)
    คืนค่า = จำนวนสินค้าที่ลบ · ไม่มีอะไรต้องลบ = 0 (เรียกซ้ำได้)"""
    cond = "UPPER(status) NOT IN ('ACTIVE', 'DISCONTINUED', 'CLEARANCE')"
    n = (db.one(f"SELECT COUNT(*) AS n FROM product WHERE {cond}") or {}).get("n") or 0
    if not n:
        return 0
    backup_tables(db)
    sub = f"SELECT product_id FROM product WHERE {cond}"
    for t in PRODUCT_CHILD_TABLES:
        if db.table_exists(t):
            db.execute(f"DELETE FROM {t} WHERE product_id IN ({sub})")
    db.execute(f"DELETE FROM product WHERE {cond}")
    log("เก็บเฉพาะสินค้า 3 สถานะ", f"ลบสินค้านอกขอบเขต {int(n):,} ตัว (เก็บ ACTIVE / Discontinued / Clearance)")
    return int(n)
