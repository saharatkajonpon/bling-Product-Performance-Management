"""
inv_class.py : เมนู "Inventory Class" (ปัญหา: หน้าร้านว่าของขาด แต่คลังว่าของล้น)

จัดสินค้าทุกตัว 3 ชั้น แล้วบอกว่าต้องทำอะไร ใครทำ ใครอนุมัติ
  ชั้น 1 สถานะสต็อก   : Stock Out / Balanced / Over Stock / Inactive
  ชั้น 2 สถานะสินค้า  : ACTIVE / Discontinued (Clearance นับเป็น Discontinued)
  ชั้น 3 Class        : A / B / C / Dead / New (สะสมยอดแบบ Pareto ตาม MKT)

งานคำนวณทั้งหมดเป็น SQL (sql/32_inv_calc.sql) · Python ทำหน้าที่ อ่านไฟล์ ตรวจข้อมูล สั่งรัน SQL และ CRUD
ตาราง: sql/30_inv_schema.sql · ค่าเริ่มต้น + เหตุผลของเกณฑ์: sql/31_inv_seed.sql
"""
import csv
import io
import os
import re
from datetime import date

from modules import dcf_calc
from modules.db import split_sql
from modules.importer import ym_to_no, no_to_ym
from modules.settings import ROOT, path
from modules.textlog import log, backup_rows

SCHEMA, SEED, CALC = path("sql", "30_inv_schema.sql"), path("sql", "31_inv_seed.sql"), path("sql", "32_inv_calc.sql")
TEXT = path("sql", "33_inv_text.sql")      # ข้อความอธิบายภาษาง่าย (อัปเดตทุกครั้งที่เปิด)
INSIGHT_SQL = ["inv_i1_money_stuck.sql", "inv_i2_stockout_money.sql", "inv_i3_stock_month.sql", "inv_i4_kpi_track.sql"]
PRICE_BAND = path("data_templates", "inv_price_band.csv")
INV_DIR = os.path.join(ROOT, "data", "raw_private", "inventory")   # ไฟล์สต็อกจริงที่อัปโหลด (ไม่ขึ้น GitHub)

STATES = ["รอทำ", "กำลังทำ", "เสร็จ", "ไม่ทำ"]
INV_TH = {"Stock Out": "ของขาด", "Balanced": "พอดี", "Over Stock": "ของเกิน", "Inactive": "ไม่เคลื่อนไหว"}
CLASS_ORDER = ["A", "B", "C", "Dead", "New"]
LEVEL_TH = {1: "หมวดย่อย (MCH1) และช่วงราคาเดียวกัน", 2: "ทั้งหมวดย่อย (MCH1) เพราะกลุ่มราคาเล็กไป", 3: "ทั้งหมวดใหญ่ (MCH2) เพราะหมวดย่อยเล็กไป"}


# ---------------- เตรียมตาราง ----------------
def ensure(db):
    """สร้างตาราง inv_* (ถ้ายังไม่มี) · ใส่ค่าเริ่มต้นเฉพาะตารางที่ว่าง · อัปเดตกติกาหมวดสินค้า · โหลดไฟล์สต็อกที่เก็บไว้"""
    db.run_file(SCHEMA)
    empty = {t for t in ("inv_setting", "inv_kpi_target", "inv_action_rule")
             if not (db.one(f"SELECT COUNT(*) AS n FROM {t}") or {}).get("n")}
    if empty:
        for stmt in split_sql(open(SEED, encoding="utf-8").read()):
            t = re.search(r"INSERT INTO (\w+)", stmt)
            if t and t.group(1) in empty:
                db.execute(stmt)
        log("Inventory Class: ใส่ค่าเริ่มต้น", ", ".join(sorted(empty)))
    if os.path.exists(TEXT):
        for stmt in split_sql(open(TEXT, encoding="utf-8").read()):
            db.execute(stmt)
    sync_group_rule(db)
    if not (db.one("SELECT COUNT(*) AS n FROM inv_stock_month") or {}).get("n"):
        load_saved_stock(db)


def _norm(s):
    return " ".join(str(s or "").lower().replace("/", "&").split())


def sync_group_rule(db):
    """inv_group_rule 1 แถว/หมวด: ขายเร็วหรือช้า (ตาม MKT) + จุดแบ่งราคาถูก/แพง (ไฟล์ inv_price_band.csv ของทีม)"""
    split = {}
    if os.path.exists(PRICE_BAND):
        with open(PRICE_BAND, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                v = (r.get("split_price") or "").strip()
                if v:
                    split[_norm(r["mch1"])] = float(v)
    rows = [(c["mch_code"], dcf_calc.fs_of(c["mch2_name"], c["mch1_name"], ""), split.get(_norm(c["mch1_name"])))
            for c in db.query("SELECT mch_code, mch1_name, mch2_name FROM category")]
    db.upsert("inv_group_rule", ["mch_code", "speed", "split_price"], rows, ["mch_code"])
    return len(rows)


# ---------------- อ่านไฟล์ + ตรวจข้อมูล ----------------
def read_csv(content):
    """bytes หรือ str -> list ของ dict (ตัดช่องว่าง/ขึ้นบรรทัดในหัวตารางและค่าออก)"""
    if isinstance(content, bytes):
        content = content.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(content.lstrip("﻿"))))
    return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in rows]


def _num(v, name, line, errs, allow_blank=True):
    v = str(v or "").replace(",", "").strip()
    if v == "":
        if not allow_blank:
            errs.append(f"แถว {line}: {name} ว่าง")
        return None
    try:
        return float(v)
    except ValueError:
        errs.append(f"แถว {line}: {name} = '{v}' ไม่ใช่ตัวเลข")
        return None


def check_stock(rows, need=("product_id", "stock_qty")):
    errs = []
    if not rows:
        return ["ไฟล์ว่าง"]
    miss = [c for c in need if c not in rows[0]]
    if miss:
        return ["ขาดคอลัมน์: " + ", ".join(miss)]
    for i, r in enumerate(rows, start=2):
        if not r["product_id"]:
            errs.append(f"แถว {i}: ไม่มีรหัสสินค้า")
        for c in need[1:]:
            _num(r.get(c), c, i, errs, allow_blank=False)
    return errs[:20]


def load_stock(db, stock_rows, repeat_rows=None, ym=None, save_copy=False):
    """นำสต็อกสิ้นเดือน (+ ของกำลังมา) เข้า inv_stock_month
    stock_rows : product_id, stock_qty, [reserved_qty, display_qty, coi, updated_at]
    repeat_rows: product_id, repeat_qty (ของที่สั่งแล้วยังไม่เข้า ณ สิ้นเดือน)
    สินค้าที่มีแต่ของกำลังมา (ไม่มีแถวสต็อก) = สต็อก 0 + ของกำลังมา"""
    errs = check_stock(stock_rows)
    if repeat_rows:
        errs += check_stock(repeat_rows, ("product_id", "repeat_qty"))
    if errs:
        raise ValueError("ไฟล์ไม่ผ่านการตรวจ: " + " · ".join(errs))
    ym = ym or (stock_rows[0].get("updated_at") or "")[:7]
    if not re.fullmatch(r"\d{4}-\d{2}", ym or ""):
        raise ValueError("ไม่รู้ว่าเป็นสต็อกเดือนไหน: ใส่เดือนแบบ 2026-10 หรือใส่คอลัมน์ updated_at")
    m = ym_to_no(ym)
    if not db.one("SELECT month_no FROM calendar WHERE month_no = ?", (m,)):
        raise ValueError(f"ยังไม่มีเดือน {ym} ในฐานข้อมูล: อัปโหลดยอดขายเดือนนั้นก่อน")
    known = {r["product_id"] for r in db.query("SELECT product_id FROM product")}
    rep, rep_src = {}, "ไฟล์ของกำลังมา"
    for r in repeat_rows or []:
        pid = r["product_id"].strip()
        rep[pid] = rep.get(pid, 0) + int(float(r["repeat_qty"] or 0))
    if not repeat_rows:
        # ไม่มีไฟล์สรุป: รวมจากใบสั่งซื้อ Repeat ที่ยังไม่เข้า ณ สิ้นเดือน (วิธีเดียวกับเดือนย้อนหลัง)
        rep_src = "ใบสั่งซื้อ Repeat ที่ยังไม่เข้า" if db.table_exists("repeat_order") else "ไม่มี"
        if db.table_exists("repeat_order"):
            end = _month_end(ym)
            for r in db.query(REPEAT_EST_SQL, (end, end)):
                rep[r["product_id"]] = int(r["q"] or 0)
    data, skipped = {}, set()
    for r in stock_rows:
        pid = r["product_id"].strip()
        if pid not in known:
            skipped.add(pid)
            continue
        coi = float(str(r.get("coi") or "0").replace(",", "") or 0)
        data[pid] = [pid, m, int(float(r["stock_qty"] or 0)), rep.get(pid, 0), int(float(r.get("reserved_qty") or 0)),
                     int(float(r.get("display_qty") or 0)), coi if coi > 0 else None]
    for pid, q in rep.items():
        if pid in known and pid not in data:
            data[pid] = [pid, m, 0, q, 0, 0, None]
        elif pid not in known:
            skipped.add(pid)
    old = db.query("SELECT * FROM inv_stock_month WHERE month_no = ?", (m,))
    if old:
        backup_rows("inv_stock_month", old[:5], f"แทนที่สต็อกเดือน {ym} ({len(old)} แถว)")
    db.execute("DELETE FROM inv_stock_month WHERE month_no = ?", (m,))
    db.executemany("INSERT INTO inv_stock_month (product_id, month_no, stock_qty, repeat_qty, reserved_qty, display_qty, coi_unit) "
                   "VALUES (?,?,?,?,?,?,?)", [tuple(v) for v in data.values()])
    neg = sum(1 for v in data.values() if v[2] < 0)
    if save_copy:
        _save_copy(ym, stock_rows, repeat_rows)
    log("Inventory Class: นำเข้าสต็อก", f"{ym} | {len(data):,} สินค้า | ของกำลังมา {sum(rep.values()):,} ชิ้น | "
        f"ข้ามรหัสที่ไม่มีในระบบ {len(skipped):,} | สต็อกติดลบ {neg}")
    return {"ym": ym, "rows": len(data), "repeat_qty": sum(v[3] for v in data.values()), "skipped": len(skipped), "negative": neg,
            "repeat_src": rep_src}


def _month_end(ym):
    import calendar
    y, mo = int(ym[:4]), int(ym[5:7])
    return f"{ym}-{calendar.monthrange(y, mo)[1]:02d}"


# ---------------- สินค้าใหม่ / ใบสั่งซื้อ Repeat ----------------
PRODUCT_COLS = ["product_id", "product_name", "mch_code", "status", "price", "lead_time_month", "first_in"]
STATUS_OK = {"ACTIVE": "ACTIVE", "DISCONTINUED": "Discontinued", "CLEARANCE": "Clearance"}


def load_products(db, rows):
    """เพิ่ม/แก้ข้อมูลสินค้า (product.csv) · รหัสใหม่ = เพิ่ม · รหัสเดิม = แก้เป็นค่าใหม่
    ตรวจ: คอลัมน์ครบ หมวด (mch_code) มีจริง สถานะเป็น ACTIVE / Discontinued / Clearance ราคาและ Lead Time เป็นตัวเลข เดือนแบบ 2026-11"""
    if not rows:
        raise ValueError("ไฟล์ว่าง")
    miss = [c for c in PRODUCT_COLS if c not in rows[0]]
    if miss:
        raise ValueError("ขาดคอลัมน์: " + ", ".join(miss))
    cats = {r["mch_code"] for r in db.query("SELECT mch_code FROM category")}
    blfs = {r["blf_class"] for r in db.query("SELECT blf_class FROM blf_class")}
    errs, out = [], []
    for i, r in enumerate(rows, start=2):
        pid = r["product_id"].strip()
        if not pid or not r["product_name"].strip():
            errs.append(f"แถว {i}: ไม่มีรหัสหรือชื่อสินค้า")
        if r["mch_code"] not in cats:
            errs.append(f"แถว {i}: หมวด {r['mch_code'] or '(ว่าง)'} ไม่มีในตาราง category")
        st = STATUS_OK.get(r["status"].strip().upper())
        if not st:
            errs.append(f"แถว {i}: สถานะต้องเป็น ACTIVE / Discontinued / Clearance (ได้ '{r['status']}')")
        price = _num(r["price"], "price", i, errs, allow_blank=False)
        lead = _num(r["lead_time_month"], "lead_time_month", i, errs, allow_blank=False)
        if price is not None and price <= 0:
            errs.append(f"แถว {i}: ราคาต้องมากกว่า 0")
        if lead is not None and lead < 0:
            errs.append(f"แถว {i}: Lead Time ติดลบไม่ได้")
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", r["first_in"]):
            errs.append(f"แถว {i}: first_in ต้องเป็นเดือนแบบ 2026-11")
        blf = (r.get("blf_class") or "N").strip() or "N"
        if blf not in blfs:
            errs.append(f"แถว {i}: blf_class '{blf}' ไม่มีในตาราง blf_class")
        out.append({"product_id": pid, "product_name": r["product_name"].strip(), "mch_code": r["mch_code"], "status": st or "",
                    "price": r["price"].replace(",", ""), "lead_time_month": r["lead_time_month"], "blf_class": blf,
                    "demand_status": r.get("demand_status") or "", "first_in": r["first_in"]})
    if errs:
        raise ValueError("ไฟล์ไม่ผ่านการตรวจ: " + " · ".join(errs[:15]))
    known = {r["product_id"] for r in db.query("SELECT product_id FROM product")}
    new = sum(1 for r in out if r["product_id"] not in known)
    import tempfile
    from modules import importer as imp
    tmp = tempfile.mkdtemp(prefix="ic_prod_")
    with open(os.path.join(tmp, "product.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    imp.import_folder(db, tmp, replace=False)
    log("Inventory Class: นำเข้าสินค้า", f"ใหม่ {new} · แก้ {len(out) - new}")
    return {"new": new, "updated": len(out) - new}


def load_orders(db, rows):
    """นำใบสั่งซื้อ Repeat (repeat_order.csv) เข้าตาราง repeat_order
    คอลัมน์ product_id, order_qty, first_eta (วันกำหนดถึง), received_date (วันรับจริง ว่าง = ยังไม่เข้า)
    สินค้าเดิม + วันกำหนดถึงเดิม = แทนที่รอบเดิม · รหัสที่ไม่มีในระบบจะข้ามและแจ้งจำนวน"""
    if not rows:
        raise ValueError("ไฟล์ว่าง")
    miss = [c for c in ("product_id", "order_qty", "first_eta") if c not in rows[0]]
    if miss:
        raise ValueError("ขาดคอลัมน์: " + ", ".join(miss))
    known = {r["product_id"] for r in db.query("SELECT product_id FROM product")}
    errs, out, skipped = [], [], set()
    day = r"\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])"
    for i, r in enumerate(rows, start=2):
        q = _num(r["order_qty"], "order_qty", i, errs, allow_blank=False)
        if q is not None and q <= 0:
            errs.append(f"แถว {i}: จำนวนสั่งต้องมากกว่า 0")
        if not re.fullmatch(day, r["first_eta"]):
            errs.append(f"แถว {i}: first_eta ต้องเป็นวันที่แบบ 2026-12-15")
        rd = (r.get("received_date") or "").strip()
        if rd and not re.fullmatch(day, rd):
            errs.append(f"แถว {i}: received_date ต้องเป็นวันที่แบบ 2026-12-20 หรือเว้นว่าง")
        pid = r["product_id"].strip()
        if pid not in known:
            skipped.add(pid)
            continue
        out.append((pid, int(q or 0), r["first_eta"], rd or None))
    if errs:
        raise ValueError("ไฟล์ไม่ผ่านการตรวจ: " + " · ".join(errs[:15]))
    for r in out:
        db.execute("DELETE FROM repeat_order WHERE product_id = ? AND first_eta = ?", (r[0], r[2]))
    db.executemany("INSERT INTO repeat_order (product_id, order_qty, first_eta, received_date) VALUES (?,?,?,?)", out)
    open_q = sum(r[1] for r in out if not r[3])
    log("Inventory Class: นำเข้าใบสั่งซื้อ", f"{len(out)} รอบ · ยังไม่เข้า {open_q:,} ชิ้น · ข้าม {len(skipped)}")
    return {"rows": len(out), "open_qty": open_q, "skipped": len(skipped)}


def _save_copy(ym, stock_rows, repeat_rows):
    """เก็บไฟล์ที่อัปโหลดไว้ในเครื่อง (data/raw_private/inventory) เพื่อโหลดกลับได้เมื่อโหลดฐานข้อมูลใหม่"""
    os.makedirs(INV_DIR, exist_ok=True)
    for name, rows in ((f"stock_{ym}.csv", stock_rows), (f"repeat_{ym}.csv", repeat_rows)):
        if rows:
            with open(os.path.join(INV_DIR, name), "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)


def load_saved_stock(db):
    """โหลดไฟล์ stock_YYYY-MM.csv (+ repeat_YYYY-MM.csv) ที่เคยอัปโหลดไว้ กลับเข้าฐาน"""
    if not os.path.isdir(INV_DIR):
        return 0
    n = 0
    for f in sorted(os.listdir(INV_DIR)):
        mt = re.fullmatch(r"stock_(\d{4}-\d{2})\.csv", f)
        if not mt:
            continue
        ym = mt.group(1)
        rp = os.path.join(INV_DIR, f"repeat_{ym}.csv")
        try:
            load_stock(db, read_csv(open(os.path.join(INV_DIR, f), "rb").read()),
                       read_csv(open(rp, "rb").read()) if os.path.exists(rp) else None, ym)
            n += 1
        except ValueError as ex:
            log("Inventory Class: ข้ามไฟล์สต็อก", f"{f}: {ex}")
    return n


# ---------------- คำนวณ (SQL) ----------------
def latest_sales_month(db):
    return (db.one("SELECT MAX(month_no) AS m FROM sales_month") or {}).get("m")


def run(db, as_of=None):
    """คำนวณ 3 ชั้นของเดือน as_of (ค่าเริ่มต้น = เดือนล่าสุดที่มียอดขาย) ด้วย sql/32_inv_calc.sql"""
    ensure(db)
    as_of = int(as_of or latest_sales_month(db))
    db.execute("UPDATE inv_setting SET setting_value = ? WHERE setting_key = 'as_of_month_no'", (as_of,))
    db.run_file(CALC)
    n = (db.one("SELECT COUNT(*) AS n FROM inv_result WHERE month_no = ?", (as_of,)) or {}).get("n", 0)
    snap = (db.one("SELECT COUNT(*) AS n FROM inv_stock_month WHERE month_no = ?", (as_of,)) or {}).get("n", 0)
    log("Inventory Class: คำนวณ 3 ชั้น (SQL)", f"เดือน {no_to_ym(as_of)} | {n:,} สินค้า | "
        f"สต็อกจาก{'ไฟล์สิ้นเดือน' if snap else 'สต็อกวันนี้ (ไม่มีไฟล์สิ้นเดือน)'}")
    return {"month": no_to_ym(as_of), "products": n, "stock_from_file": bool(snap)}


def current_month(db):
    r = db.one("SELECT setting_value AS m FROM inv_setting WHERE setting_key = 'as_of_month_no'")
    m = int(r["m"]) if r and r["m"] else 0
    if not m or not (db.one("SELECT COUNT(*) AS n FROM inv_result WHERE month_no = ?", (m,)) or {}).get("n"):
        m = (db.one("SELECT MAX(month_no) AS m FROM inv_result") or {}).get("m") or 0
    return int(m)


def result_months(db):
    return [r["month_no"] for r in db.query("SELECT DISTINCT month_no FROM inv_result ORDER BY month_no")]


# ---------------- ผลภาพรวม ----------------
INCOMING_COST_SQL = "COALESCE(r.repeat_qty * r.coi_unit, 0)"
# Allocate the projected excess to incoming stock first, then to stock already in the warehouse.
WAREHOUSE_EXCESS_SQL = f"GREATEST(0, r.excess_coi - GREATEST(0, {INCOMING_COST_SQL}))"


def matrix(db, m):
    """ชั้น 1 x ชั้น 2 x ชั้น 3 : จำนวนสินค้า มูลค่าสต็อก (ทุน) และมูลค่าของเกิน"""
    return db.query(
        "SELECT r.inv_status, r.product_status, r.class_code, r.rule_no, a.action_th, a.owner_team, a.approver, "
        "COUNT(*) AS sku, SUM(COALESCE(r.coi_stock, 0)) AS coi_stock, SUM(r.excess_coi) AS excess_coi, "
        "SUM(r.lost_baht_month) AS lost_baht "
        "FROM inv_result r JOIN inv_action_rule a ON a.rule_no = r.rule_no WHERE r.month_no = ? "
        "GROUP BY r.inv_status, r.product_status, r.class_code, r.rule_no, a.action_th, a.owner_team, a.approver "
        "ORDER BY SUM(r.excess_coi) DESC, COUNT(*) DESC", (m,))


def summary(db, m):
    return db.one(
        "SELECT COUNT(*) AS sku, SUM(COALESCE(coi_stock, 0)) AS coi_stock, SUM(excess_coi) AS excess_coi, "
        f"SUM({INCOMING_COST_SQL}) AS incoming_cost, SUM({WAREHOUSE_EXCESS_SQL}) AS warehouse_excess, "
        "SUM(CASE WHEN inv_status = 'Stock Out' AND product_status = 'ACTIVE' THEN 1 ELSE 0 END) AS out_active, "
        "SUM(CASE WHEN inv_status = 'Over Stock' THEN 1 ELSE 0 END) AS over_n, "
        "SUM(CASE WHEN inv_status = 'Balanced' THEN 1 ELSE 0 END) AS bal_n, "
        "SUM(CASE WHEN inv_status = 'Inactive' THEN 1 ELSE 0 END) AS inactive_n, "
        "SUM(profit_restock) AS profit_restock, SUM(profit_lost_fixed) AS profit_fixed, "
        "SUM(CASE WHEN data_check IS NOT NULL THEN 1 ELSE 0 END) AS check_n "
        "FROM inv_result r WHERE month_no = ?", (m,))


def products(db, m, inv=None, pstat=None, cls=None, rule=None, text="", limit=200):
    """รายชื่อสินค้าตามตัวกรอง เรียงตามเงินที่เกี่ยวข้องมากสุดก่อน"""
    where, args = ["r.month_no = ?"], [m]
    for col, v in (("r.inv_status", inv), ("r.product_status", pstat), ("r.class_code", cls), ("r.rule_no", rule)):
        if v not in (None, "", "ทั้งหมด"):
            where.append(f"{col} = ?")
            args.append(v)
    if text:
        where.append("(r.product_id LIKE ? OR p.product_name LIKE ?)")
        args += [f"%{text}%", f"%{text}%"]
    return db.query(
        "SELECT r.product_id, p.product_name, c.mch1_name, r.product_status, r.class_code, r.inv_status, r.demand, "
        "r.trim_qty, r.stock_qty, r.repeat_qty, r.cover_month, r.need_month, r.coi_stock, r.excess_coi, "
        "r.profit_restock, r.rule_no, a.action_th, a.owner_team, a.approver, r.group_level, r.data_check "
        "FROM inv_result r JOIN product p ON p.product_id = r.product_id JOIN category c ON c.mch_code = p.mch_code "
        "JOIN inv_action_rule a ON a.rule_no = r.rule_no WHERE " + " AND ".join(where) +
        " ORDER BY r.excess_coi + r.profit_restock * 12 DESC, r.coi_stock DESC LIMIT " + str(int(limit)), tuple(args))


# ---------------- KPI (ค่าจริงทุกเดือน เทียบเป้า) ----------------
KPI_SQL = """
SELECT r.month_no,
       SUM(r.excess_coi) / 1000000 AS k1,
       100.0 * SUM(CASE WHEN r.product_status = 'ACTIVE' AND r.class_code = 'A' AND r.inv_status = 'Stock Out' THEN 1 ELSE 0 END)
             / NULLIF(SUM(CASE WHEN r.product_status = 'ACTIVE' AND r.class_code = 'A' THEN 1 ELSE 0 END), 0) AS k2,
       100.0 * SUM(CASE WHEN r.product_status = 'ACTIVE' AND r.inv_status = 'Balanced' THEN 1 ELSE 0 END)
             / NULLIF(SUM(CASE WHEN r.product_status = 'ACTIVE' THEN 1 ELSE 0 END), 0) AS k3,
       SUM(CASE WHEN r.product_status = 'ACTIVE' THEN r.profit_restock ELSE 0 END) / 1000000 AS k4
FROM inv_result r
GROUP BY r.month_no
ORDER BY r.month_no
"""


def kpi_history(db):
    return db.query(KPI_SQL)


def kpi_board(db, m):
    """ตาราง KPI: ฐาน · เป้า · ค่าล่าสุด · ถึงเป้าหรือยัง · เหตุผล"""
    hist = {r["month_no"]: r for r in kpi_history(db)}
    now = hist.get(m, {})
    out = []
    for k in db.query("SELECT * FROM inv_kpi_target ORDER BY kpi_code"):
        v = now.get(k["kpi_code"].lower())
        ok = None if v is None else (v <= k["target_value"] if k["direction"] == "down" else v >= k["target_value"])
        out.append(dict(k, current=v, ok=ok, baseline_ym=no_to_ym(k["baseline_month"])))
    return out


# ---------------- Insight (ไฟล์ SQL ใน sql/insights/) ----------------
def insight(db, no):
    """รัน sql/insights/inv_iN_*.sql แล้วคืนผลของ SELECT สุดท้าย (เดือน = เดือนที่คำนวณล่าสุด)"""
    return db.run_file(path("sql", "insights", INSIGHT_SQL[no - 1]), return_last=True) or []


# ---------------- CRUD ----------------
def update_setting(db, key, value):
    """แก้เกณฑ์ 1 ตัว (ตรวจช่วงค่าก่อนบันทึก) · มีผลเมื่อกดคำนวณใหม่"""
    old = db.one("SELECT * FROM inv_setting WHERE setting_key = ?", (key,))
    if not old:
        raise ValueError(f"ไม่มีค่าตั้งชื่อ {key}")
    if key == "as_of_month_no":
        raise ValueError("เดือนข้อมูลระบบใส่ให้เองตอนคำนวณ")
    v = float(value)
    if v < 0 or (key.endswith("_pct") and key != "trim_pct" and v > 100) or (key == "trim_pct" and v >= 1):
        raise ValueError("ค่านอกช่วงที่ใช้ได้")
    if key == "class_b_pct" and v >= float(db.one("SELECT setting_value AS v FROM inv_setting WHERE setting_key='class_a_pct'")["v"]):
        raise ValueError("เกณฑ์ B ต้องน้อยกว่าเกณฑ์ A")
    db.execute("UPDATE inv_setting SET setting_value = ? WHERE setting_key = ?", (v, key))
    log("Inventory Class: แก้เกณฑ์", f"{key}: {old['setting_value']} -> {v}")
    return v


def update_kpi(db, code, target, due_ym):
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", due_ym or ""):
        raise ValueError("เดือนเป้าหมายต้องเขียนแบบ 2027-01 (เดือน 01 ถึง 12)")
    if target is None or float(target) < 0:
        raise ValueError("เป้าต้องเป็นตัวเลขตั้งแต่ 0 ขึ้นไป")
    old = db.one("SELECT * FROM inv_kpi_target WHERE kpi_code = ?", (code,))
    if not old:
        raise ValueError(f"ไม่มี KPI {code}")
    db.execute("UPDATE inv_kpi_target SET target_value = ?, due_ym = ? WHERE kpi_code = ?", (float(target), due_ym, code))
    log("Inventory Class: แก้เป้า KPI", f"{code}: {old['target_value']} ({old['due_ym']}) -> {target} ({due_ym})")


def update_rule(db, rule_no, owner, approver):
    if not str(owner or "").strip() or not str(approver or "").strip():
        raise ValueError("ต้องใส่ทั้งคนทำและคนอนุมัติ")
    db.execute("UPDATE inv_action_rule SET owner_team = ?, approver = ? WHERE rule_no = ?", (owner, approver, int(rule_no)))
    log("Inventory Class: แก้คนทำ/คนอนุมัติ", f"กติกา {rule_no}: {owner} / {approver}")


def task_create(db, pid, owner="", note="", m=None):
    """สร้างงานจากผลล่าสุดของสินค้า (กติกา = แถว action ที่ระบบเลือกให้)"""
    m = m or current_month(db)
    r = db.one("SELECT rule_no FROM inv_result WHERE product_id = ? AND month_no = ?", (pid.strip(), m))
    if not r:
        raise ValueError(f"ไม่พบสินค้า {pid} ในผลเดือน {no_to_ym(m)}")
    db.execute("INSERT INTO inv_action_log (product_id, month_no, rule_no, task_state, owner_name, note, updated_at) "
               "VALUES (?,?,?,?,?,?,?)", (pid.strip(), m, r["rule_no"], STATES[0], owner or None, note or None,
                                          date.today().isoformat()))
    log("Inventory Class: เพิ่มงาน", f"{pid} กติกา {r['rule_no']} | {owner} | {note}")


QUICK = {"order": ("กำลังทำ", "สั่งซื้อแล้ว {q} ชิ้น รอของเข้า"), "hold": ("กำลังทำ", "งดสั่งแล้ว"),
         "clear": ("กำลังทำ", "เริ่มระบาย{q_txt}"), "ack": ("เสร็จ", "รับทราบ ไม่ต้องเติม")}


def task_quick(db, pid, kind, qty="", note="", owner=""):
    """บันทึกเร็วจากหน้ารายละเอียดสินค้า: สั่งซื้อแล้วกี่ชิ้น / งดสั่ง / เริ่มระบาย / รับทราบ
    เก็บเป็นงานใน inv_action_log (ไม่เปลี่ยนตัวเลขวิเคราะห์ จนกว่าจะอัปโหลดใบสั่งซื้อ/สต็อกเดือนถัดไป)"""
    if kind not in QUICK:
        raise ValueError("ไม่รู้จักการบันทึกแบบนี้")
    qty = str(qty or "").replace(",", "").strip()
    if kind == "order" and not re.fullmatch(r"[1-9]\d{0,5}", qty):
        raise ValueError("ใส่จำนวนที่สั่งเป็นตัวเลขเต็มมากกว่า 0")
    if kind == "clear" and qty and not re.fullmatch(r"[1-9]\d{0,5}", qty):
        raise ValueError("จำนวนที่จะระบายต้องเป็นตัวเลขเต็ม")
    state, txt = QUICK[kind]
    txt = txt.format(q=f"{int(qty):,}" if qty else "", q_txt=f" {int(qty):,} ชิ้น" if qty else "")
    note = (note or "").strip()[:200]
    if not owner:
        o = db.one("SELECT a.owner_team FROM inv_result r JOIN inv_action_rule a ON a.rule_no = r.rule_no "
                   "WHERE r.product_id = ? AND r.month_no = ?", (pid.strip(), current_month(db)))
        owner = (o or {}).get("owner_team") or ""
    task_create(db, pid, owner[:60], (txt + (" · " + note if note else ""))[:300])
    last = db.one("SELECT MAX(log_id) AS i FROM inv_action_log WHERE product_id = ?", (pid.strip(),))["i"]
    if state != STATES[0]:
        task_update(db, last, state)
    return last


def task_of(db, pid, limit=3):
    return db.query("SELECT log_id, task_state, note, updated_at FROM inv_action_log WHERE product_id = ? "
                    "ORDER BY log_id DESC LIMIT " + str(int(limit)), (pid,))


def task_list(db, state=None):
    q = ("SELECT l.log_id, l.product_id, p.product_name, l.month_no, l.rule_no, a.action_th, a.approver, l.task_state, "
         "l.owner_name, l.note, l.updated_at, r.inv_status AS inv_now "
         "FROM inv_action_log l JOIN product p ON p.product_id = l.product_id "
         "JOIN inv_action_rule a ON a.rule_no = l.rule_no "
         "LEFT JOIN inv_result r ON r.product_id = l.product_id "
         "AND r.month_no = (SELECT MAX(month_no) FROM inv_result) ")
    if state and state != "ทั้งหมด":
        return db.query(q + "WHERE l.task_state = ? ORDER BY l.log_id DESC", (state,))
    return db.query(q + "ORDER BY l.log_id DESC")


def task_update(db, log_id, state, note=None):
    if state not in STATES:
        raise ValueError("สถานะต้องเป็น: " + " / ".join(STATES))
    old = db.one("SELECT * FROM inv_action_log WHERE log_id = ?", (int(log_id),))
    if not old:
        raise ValueError(f"ไม่มีงานเลขที่ {log_id}")
    db.execute("UPDATE inv_action_log SET task_state = ?, note = COALESCE(?, note), updated_at = ? WHERE log_id = ?",
               (state, note or None, date.today().isoformat(), int(log_id)))
    log("Inventory Class: แก้สถานะงาน", f"#{log_id} {old['task_state']} -> {state}")


def task_edit(db, log_id, product_id, rule_no, state, owner="", note="", *, month=None):
    """แก้งานได้ทุกช่อง (รหัสสินค้า · เดือน · action · สถานะ · คนรับ · หมายเหตุ) · FK ของฐานข้อมูลกันรหัสที่ไม่มีจริง"""
    if state not in STATES:
        raise ValueError("สถานะต้องเป็น: " + " / ".join(STATES))
    old = db.one("SELECT * FROM inv_action_log WHERE log_id = ?", (int(log_id),))
    if not old:
        raise ValueError(f"ไม่มีงานเลขที่ {log_id}")
    pid = str(product_id or "").strip()
    if not pid:
        raise ValueError("ต้องใส่รหัสสินค้า")
    if not db.one("SELECT product_id FROM product WHERE product_id = ?", (pid,)):
        raise ValueError(f"ไม่มีสินค้า {pid} ในตาราง product")
    if not db.one("SELECT rule_no FROM inv_action_rule WHERE rule_no = ?", (int(rule_no),)):
        raise ValueError(f"ไม่มี action #{rule_no} ในตาราง inv_action_rule")
    if month is None:
        month = old["month_no"]
    elif not db.one("SELECT month_no FROM calendar WHERE month_no = ?", (month,)):
        raise ValueError("ไม่พบเดือนที่เลือกในปฏิทิน")
    db.execute("UPDATE inv_action_log SET product_id = ?, month_no = ?, rule_no = ?, task_state = ?, owner_name = ?, note = ?, updated_at = ? "
               "WHERE log_id = ?", (pid, month, int(rule_no), state, (owner or "").strip()[:60] or None,
                                    (note or "").strip()[:300] or None, date.today().isoformat(), int(log_id)))
    log("Inventory Class: แก้งาน", f"#{log_id} {old['product_id']}/{old['rule_no']}/{old['task_state']} -> {pid}/{rule_no}/{state}")


def task_delete(db, log_id):
    old = db.query("SELECT * FROM inv_action_log WHERE log_id = ?", (int(log_id),))
    if not old:
        raise ValueError(f"ไม่มีงานเลขที่ {log_id}")
    backup_rows("inv_action_log", old, "ลบงาน Inventory Class")
    db.execute("DELETE FROM inv_action_log WHERE log_id = ?", (int(log_id),))
    log("Inventory Class: ลบงาน", f"#{log_id} {old[0]['product_id']}")


# ---------------- ส่งออก ----------------
def export_csv(db, m, filename=None):
    """ส่งออกผลทั้งเดือนเป็น CSV (output/ ไม่ขึ้น GitHub)"""
    rows = products(db, m, limit=100000)
    filename = filename or path("output", f"inventory_class_{no_to_ym(m)}.csv")
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    with open(filename, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["product_id"])
        w.writeheader()
        w.writerows(rows)
    log("Inventory Class: ส่งออก CSV", f"{filename} | {len(rows):,} แถว")
    return filename


# ---------------- คำนวณย้อนหลังรายเดือน (ใช้ทำแนวโน้ม KPI / เทียบปีก่อน) ----------------
BACKFILL_SQL = """
INSERT INTO inv_stock_month (product_id, month_no, stock_qty, repeat_qty, reserved_qty, display_qty, coi_unit)
SELECT sm.product_id, ?, sm.stock_begin, 0, 0, 0, NULL
FROM stock_month sm JOIN product p ON p.product_id = sm.product_id
WHERE sm.month_no = ?
"""
# ของกำลังมา ณ สิ้นเดือน (ประมาณจากตาราง repeat_order): ยังไม่รับเข้า ณ สิ้นเดือน และวันสั่งโดยประมาณ (ETA - Lead Time) ไม่เกินสิ้นเดือน
REPEAT_EST_SQL = """
SELECT o.product_id, SUM(o.order_qty) AS q
FROM repeat_order o JOIN product p ON p.product_id = o.product_id
WHERE (o.received_date IS NULL OR o.received_date > ?)
  AND DATEDIFF(o.first_eta, ?) <= 30 * (CASE WHEN p.lead_time_month > 0 THEN p.lead_time_month ELSE 2.5 END)
GROUP BY o.product_id
"""


# เดือนย้อนหลัง: ไม่นับสินค้าที่ "ยังไม่เกิด" ในเดือนนั้น
# (ยังไม่เคยรับเข้าคลัง ตาม product.first_in_month_no + ไม่มีของ ไม่มีของกำลังมา ไม่มียอดขาย) ไม่ให้ถูกนับเป็นของขาด/ไม่เคลื่อนไหว
PRELAUNCH_SQL = """
DELETE FROM inv_result
WHERE stock_qty = 0 AND repeat_qty = 0 AND sold_months = 0
  AND EXISTS (SELECT 1 FROM product p
              WHERE p.product_id = inv_result.product_id AND p.first_in_month_no > inv_result.month_no)
"""


def drop_prelaunch(db):
    """ลบผลของสินค้าที่ยังไม่เข้าคลังในเดือนนั้น (ทำซ้ำได้ ไม่มีผลกับเดือนล่าสุด) · คืนจำนวนแถวที่ลบ"""
    if not db.table_exists("inv_result"):
        return 0
    before = (db.one("SELECT COUNT(*) AS n FROM inv_result") or {}).get("n") or 0
    db.execute(PRELAUNCH_SQL)
    after = (db.one("SELECT COUNT(*) AS n FROM inv_result") or {}).get("n") or 0
    if before != after:
        log("Inventory Class: ตัดสินค้าที่ยังไม่เข้าคลังออกจากเดือนย้อนหลัง", f"{before - after:,} แถว")
    return before - after


def backfill(db, months=24, progress=None):
    """จัด 3 ชั้นย้อนหลังทีละเดือน (เดือนที่ยังไม่มีผล) แล้วกลับมาที่เดือนล่าสุด
    สต็อกสิ้นเดือน = สต็อกต้นเดือนถัดไป (ตาราง stock_month) · ของกำลังมา = ประมาณจาก repeat_order (ETA - Lead Time)
    สถานะสินค้า / Lead Time ใช้ค่าปัจจุบัน (ไม่มีประวัติ)"""
    ensure(db)
    last = int(latest_sales_month(db))
    have = set(result_months(db))
    done = []
    for m in range(last - months, last):
        if m in have or not (db.one("SELECT COUNT(*) AS n FROM stock_month WHERE month_no = ?", (m + 1,)) or {}).get("n"):
            continue
        if not (db.one("SELECT COUNT(*) AS n FROM inv_stock_month WHERE month_no = ?", (m,)) or {}).get("n"):
            db.execute(BACKFILL_SQL, (m, m + 1))
            end = db.one("SELECT LAST_DAY(CONCAT(ym, '-01')) AS d FROM calendar WHERE month_no = ?", (m,))["d"]
            end = str(end)[:10]
            have_ids = {r["product_id"] for r in db.query("SELECT product_id FROM inv_stock_month WHERE month_no = ?", (m,))}
            rep = db.query(REPEAT_EST_SQL, (end, end)) if db.table_exists("repeat_order") else []
            db.executemany("UPDATE inv_stock_month SET repeat_qty = ? WHERE product_id = ? AND month_no = ?",
                           [(int(r["q"]), r["product_id"], m) for r in rep if r["product_id"] in have_ids])
            db.executemany("INSERT INTO inv_stock_month (product_id, month_no, stock_qty, repeat_qty) VALUES (?, ?, 0, ?)",
                           [(r["product_id"], m, int(r["q"])) for r in rep if r["product_id"] not in have_ids])
        run(db, m)
        done.append(m)
        if progress:
            progress(m)
    run(db, last)
    drop_prelaunch(db)
    if done:
        log("Inventory Class: คำนวณย้อนหลัง", f"{len(done)} เดือน ({no_to_ym(done[0])} ถึง {no_to_ym(done[-1])})")
    return done


def month_series(db, cls=None, problem=False):
    """ตัวเลขสรุปรายเดือนจาก inv_result (กรองตาม Class / เฉพาะมีปัญหาได้)"""
    where, args = ["1 = 1"], []
    if cls:
        where.append("class_code = ?")
        args.append(cls)
    if problem:
        where.append("inv_status IN ('Stock Out', 'Over Stock')")
    return db.query(
        "SELECT month_no, SUM(COALESCE(coi_stock, 0)) AS stock, SUM(excess_coi) AS excess, "
        "SUM(CASE WHEN trim_qty > 0 AND coi_unit IS NOT NULL THEN stock_qty * coi_unit ELSE 0 END) "
        "  / NULLIF(SUM(CASE WHEN trim_qty > 0 AND coi_unit IS NOT NULL THEN trim_qty * coi_unit ELSE 0 END), 0) AS cover, "
        "100.0 * SUM(CASE WHEN product_status = 'ACTIVE' AND class_code = 'A' AND inv_status = 'Stock Out' THEN 1 ELSE 0 END) "
        "  / NULLIF(SUM(CASE WHEN product_status = 'ACTIVE' AND class_code = 'A' THEN 1 ELSE 0 END), 0) AS out_a, "
        "100.0 * SUM(CASE WHEN product_status = 'ACTIVE' AND inv_status = 'Balanced' THEN 1 ELSE 0 END) "
        "  / NULLIF(SUM(CASE WHEN product_status = 'ACTIVE' THEN 1 ELSE 0 END), 0) AS bal "
        "FROM inv_result WHERE " + " AND ".join(where) + " GROUP BY month_no ORDER BY month_no", tuple(args))
