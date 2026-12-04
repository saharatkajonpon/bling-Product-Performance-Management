"""
health.py : สั่ง SQL คำนวณสุขภาพสินค้าทีละขั้น (ตัวคำนวณจริงอยู่ในโฟลเดอร์ sql/)
Python ทำแค่: ตั้งค่าเดือน as-of + ค่าจาก config.txt แล้วรันไฟล์ SQL ตามลำดับ
"""
import time

from modules.settings import CFG, path
from modules.textlog import log
from modules.importer import no_to_ym

STEPS = [
    ("10_calc_month.sql", "ขั้น 1 ตารางสินค้า x เดือน"),
    ("11_calc_base.sql",  "ขั้น 2 ตัวเลขพื้นฐาน (ยอดปกติ, พอขายอีก, แนวโน้ม, ราคา)"),
    ("12_calc_peer.sql",  "ขั้น 3 เลือกกลุ่มเทียบ"),
    ("13_calc_score.sql", "ขั้น 4 อันดับ + คะแนนในกลุ่ม"),
    ("13b_calc_margin.sql", "ขั้น 4b กำไร (ถ้ามีข้อมูลต้นทุน)"),
    ("14_health.sql",     "ขั้น 5 ดาว + คำตัดสิน"),
    ("15_actions.sql",    "ขั้น 6 สิ่งที่แต่ละทีมต้องทำ"),
]


def latest_month(db):
    """เดือนล่าสุดที่จบแล้ว: ไม่นับเดือนปัจจุบันที่ยังไม่จบ (เอกสารสูตร ข้อ 1)"""
    from datetime import date
    today = date.today()
    this_month = today.year * 12 + today.month - 1
    r = db.one("SELECT MAX(month_no) AS m FROM sales_month WHERE month_no < ?", (this_month,))
    return r["m"]


def prepare_params(db, as_of=None):
    """ตั้งเดือน as-of + ค่าจาก config.txt ลงตาราง calc_param (ทุกไฟล์ SQL อ่านค่าจากตารางนี้)"""
    latest = latest_month(db)
    if latest is None:
        raise ValueError("ยังไม่มีข้อมูลยอดขาย (นำเข้าข้อมูลที่เมนู 9 ก่อน)")
    m = int(as_of) if as_of is not None else int(latest)
    db.execute("DELETE FROM calc_param")
    db.execute(
        "INSERT INTO calc_param (m, latest_m, w_money, w_speed, w_steady, peer_min, tier_min, "
        "seasoned_min, stuck_month, drop_pct, heavy_disc, w_margin) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (m, int(latest), float(CFG["W_MONEY"]), float(CFG["W_SPEED"]), float(CFG["W_STEADY"]),
         int(CFG["PEER_MIN"]), int(CFG["TIER_MIN"]), int(CFG["SEASONED_MIN"]),
         float(CFG["STUCK_MONTH"]), float(CFG["DROP_PCT"]), float(CFG["HEAVY_DISC"]),
         float(CFG.get("W_MARGIN", 0.3))))
    return m


PRICE_NOW_DDL = """CREATE TABLE IF NOT EXISTS calc_price_now (
    product_id  VARCHAR(20) NOT NULL PRIMARY KEY,
    own_price   DOUBLE,
    qty_disc    DOUBLE,
    qty_nodisc  DOUBLE
)"""


def save_price_now(db):
    """ราคาขายจริงปกติ + ยอดตอนลดหนัก/ไม่ลด ของเดือนล่าสุด (ใช้ในหน้าภาพรวมและหน้าต่างสินค้า)"""
    db.execute(PRICE_NOW_DDL)
    db.execute("DELETE FROM calc_price_now")
    db.execute("INSERT INTO calc_price_now (product_id, own_price, qty_disc, qty_nodisc) "
               "SELECT product_id, own_price, qty_disc, qty_nodisc FROM calc_base")


def ensure_latest(db):
    """ถ้าครั้งก่อนปิดโปรแกรมระหว่างทดสอบย้อนหลัง ตารางคำนวณจะค้างที่เดือนเก่า -> คำนวณเดือนล่าสุดใหม่"""
    try:
        cur = db.one("SELECT m FROM calc_param")
    except Exception:  # noqa: BLE001
        cur = None
    latest = latest_month(db)
    if latest is not None and (not cur or int(cur["m"]) != int(latest)):
        run_analysis(db, verbose=False)
        return True
    return False


def run_analysis(db, as_of=None, verbose=True):
    m = prepare_params(db, as_of)
    t0 = time.time()
    # ขั้น 0: Class คำนวณเองจากยอดขายถึงเดือน m (กติกา DC Forecast) ให้ขั้น 2 ใช้คิดของเผื่อแทนค่าจากชีต
    from modules import dcf_calc
    dcf_rows = dcf_calc.compute(db, m)
    dcf_calc.save_class(db, m, dcf_rows)
    if verbose:
        print(f"   ✓ ขั้น 0 Class คำนวณจากยอดขาย  ({time.time() - t0:.1f} วิ)")
    for f, label in STEPS:
        t = time.time()
        db.run_file(path("sql", f))
        if verbose:
            print(f"   ✓ {label}  ({time.time() - t:.1f} วิ)")
    if m == latest_month(db):
        # ผลของเดือนล่าสุดที่หน้าจอใช้ เก็บแยกไว้ ตอนทดสอบย้อนหลัง (คิดเดือนเก่า) จะได้ไม่ทับค่าที่หน้าจอกำลังแสดง
        t = time.time()
        dcf_calc.run(db, m, dcf_rows)
        save_price_now(db)
        if verbose:
            print(f"   ✓ ขั้น 7 Demand / Class / สถานะสต็อก แบบ DC Forecast  ({time.time() - t:.1f} วิ)")
    n = db.one("SELECT COUNT(*) AS n FROM product_health WHERE as_of_month_no = ?", (m,))["n"]
    log("คำนวณสุขภาพสินค้า", f"ข้อมูลถึง {no_to_ym(m)} | {n} สินค้า | {time.time() - t0:.1f} วิ")
    return m, n


def run_checks(db):
    rows = db.run_file(path("sql", "16_checks.sql"), return_last=True) or []
    log("ตรวจข้อความขัดกัน", f"พบ {len(rows)} จุด")
    return rows


# ตารางอ้างอิง/ตารางทีมที่อาจมีน้อยกว่า 30 แถวตามธรรมชาติของระบบ (เกณฑ์ 5.c ยกเว้นตาราง lookup)
LOOKUP_OR_OPTIONAL_TABLES = {
    "category", "blf_class", "branch", "calendar",
    "product_cost", "promo_price", "team_feedback",
    "overview_action_plan", "group_product_action", "purchase_budget",
    "inv_setting", "inv_group_rule", "inv_kpi_target", "inv_action_rule", "inv_action_log", "inv_stock_month", "inv_result",
}


def audit_database(db):
    """ตรวจคุณภาพฐานข้อมูลเทียบเกณฑ์ 5.c (จำนวนตาราง >= 3, มี PK/FK, ตารางข้อมูลหลัก >= 30 แถว, ไม่มีข้อขัดกัน)"""
    from modules.db import DATA_TABLES
    from modules.er_diagram import parse_schema
    schema = parse_schema()
    rows = []
    main_ok = True
    n_pk, n_fk = 0, 0
    for t in DATA_TABLES:
        exists = db.table_exists(t)
        cnt = int((db.one(f"SELECT COUNT(*) AS n FROM `{t}`") or {}).get("n") or 0) if exists else -1
        info = schema.get(t, {"pk": set(), "fks": []})
        has_pk = bool(info["pk"])
        has_fk = bool(info["fks"])
        if exists and has_pk:
            n_pk += 1
        if exists and has_fk:
            n_fk += 1
        kind = "lookup/ทีม" if t in LOOKUP_OR_OPTIONAL_TABLES else "ข้อมูลหลัก"
        if not exists:
            status = "ยังไม่สร้าง"
            if kind == "ข้อมูลหลัก":
                main_ok = False
        elif kind == "ข้อมูลหลัก":
            status = "ผ่าน (>=30)" if cnt >= 30 else "ต่ำกว่า 30 แถว"
            if cnt < 30:
                main_ok = False
        else:
            status = f"{cnt:,} แถว" if cnt > 0 else "ว่าง (เพิ่มผ่าน CRUD ได้)"
        rows.append(dict(
            table=t, kind=kind, exists=exists, rows=cnt,
            pk=", ".join(sorted(info["pk"])) or "-",
            fk=", ".join(f"{c}->{r}" for c, r in info["fks"]) or "-",
            status=status,
        ))
    existing = [r for r in rows if r["exists"]]
    conflicts = run_checks(db) if db.table_exists("product_health") and db.one("SELECT m FROM calc_param") else []
    return dict(
        tables=rows,
        n_tables=len(existing),
        n_pk=n_pk,
        n_fk=n_fk,
        pass_table_count=len(existing) >= 3,
        pass_main_rows=main_ok,
        conflicts=conflicts,
        pass_conflicts=len(conflicts) == 0,
    )
