"""
verify_inv_class.py : ตรวจว่า SQL (sql/32_inv_calc.sql) ให้ผลตรงกับ Python ต้นแบบ (work/inventory_class/build_3layer.py) ทุกสินค้า
ใช้ข้อมูลจริงในเครื่อง (data/raw_private) · ถ้าไม่มีข้อมูลจริง = ข้าม
รัน:  python tests/verify_inv_class.py [ไฟล์ sqlite ชั่วคราว]
"""
import csv
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from modules.settings import CFG, path  # noqa: E402

REAL = path("data", "raw_private", "import_real")
PY_OUT = path("work", "inventory_class", "output", "inventory_3layer_2026-10.csv")


def build(db_file):
    CFG["SQLITE_PATH"] = db_file
    CFG["DB_NAME"] = "product_health_real_verify"   # ฐานทดสอบจริงในเครื่อง (ไม่ใช่ฐานทีม) จึงโหลดต้นทุนได้
    from modules.db import DB
    from modules import importer
    fresh = not os.path.exists(db_file)
    db = DB("sqlite").connect()
    if fresh:
        t = time.time()
        db.run_file(path("sql", "01_schema.sql"))
        importer.import_folder(db, REAL, replace=True)
        import load_cost_private
        load_cost_private.load_cost(db, ROOT)
        print(f"สร้างฐานทดสอบจากข้อมูลจริง {time.time() - t:.0f} วินาที")
    return db


def compare(db):
    from modules import inv_class
    t = time.time()
    r = inv_class.run(db)
    print(f"SQL คำนวณ {r['products']:,} สินค้า เดือน {r['month']} ใน {time.time() - t:.1f} วินาที · สต็อกจากไฟล์ = {r['stock_from_file']}")
    m = inv_class.current_month(db)
    sql = {x["product_id"]: x for x in db.query("SELECT * FROM inv_result WHERE month_no = ?", (m,))}
    py = {x["product_id"]: x for x in csv.DictReader(open(PY_OUT, encoding="utf-8-sig"))}
    f = lambda v: float(v) if v not in ("", None) else 0.0  # noqa: E731
    bad = {"missing": [], "class": [], "inv": [], "rule": [], "status": [], "money": []}
    for pid, p in py.items():
        s = sql.get(pid)
        if not s:
            bad["missing"].append(pid)
            continue
        if s["class_code"] != p["blf_class"]:
            bad["class"].append((pid, p["blf_class"], s["class_code"]))
        if s["inv_status"] != p["inventory_status"]:
            bad["inv"].append((pid, p["inventory_status"], s["inv_status"]))
        if str(s["rule_no"]) != p["rule_no"]:
            bad["rule"].append((pid, p["rule_no"], s["rule_no"]))
        if s["product_status"] != p["product_status"]:
            bad["status"].append(pid)
        for a, b in (("excess_coi", "excess_coi"), ("profit_restock", "profit_per_month_if_restock"), ("coi_stock", "coi_stock")):
            if abs(f(s[a]) - f(p[b])) > max(1.0, 0.001 * abs(f(p[b]))):
                bad["money"].append((pid, a, f(p[b]), f(s[a])))
    print(f"Python {len(py):,} ตัว · SQL {len(sql):,} ตัว")
    for k, v in bad.items():
        print(f"  ไม่ตรง {k:8s}: {len(v)}  {v[:5]}")
    tot = lambda rows, k: sum(f(x[k]) for x in rows)  # noqa: E731
    print(f"  ของเกินรวม  Python {tot(py.values(), 'excess_coi') / 1e6:,.2f} ล้าน · SQL {tot(sql.values(), 'excess_coi') / 1e6:,.2f} ล้าน")
    return sum(len(v) for v in bad.values())


if __name__ == "__main__":
    if not os.path.isdir(REAL) or not os.path.exists(PY_OUT):
        print("ไม่มีข้อมูลจริง/ผล Python ในเครื่องนี้ ข้าม")
        sys.exit(0)
    dbf = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), "inv_verify.sqlite")
    n = compare(build(dbf))
    sys.exit(1 if n else 0)
