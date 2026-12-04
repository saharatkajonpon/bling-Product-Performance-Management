"""
check_mysql.py : ทดสอบระบบบน MySQL จริงของเครื่องคุณ (ไม่แตะฐานข้อมูลงาน)

   python tests/check_mysql.py

สร้างฐานข้อมูลแยกชื่อ product_health_selftest -> ใส่ข้อมูลทดสอบ -> คำนวณทุกขั้น
-> เทียบสูตรกับ pandas -> ตรวจข้อขัดกัน -> รัน insight ทั้ง 4 -> ลบฐานข้อมูลทดสอบทิ้ง
ถ้าผ่านหมด = SQL ทุกไฟล์ใช้กับ MySQL ของเครื่องนี้ได้
"""
import contextlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["PH_NO_WINDOW"] = "1"
from modules.settings import CFG  # noqa: E402

CFG["DB_ENGINE"] = "mysql"
REAL_DB = CFG["DB_NAME"]
CFG["DB_NAME"] = "product_health_selftest"

from modules.db import DB  # noqa: E402
from modules.importer import import_folder  # noqa: E402
from modules.health import run_analysis, run_checks  # noqa: E402
from modules import insights  # noqa: E402
import tests.verify_formulas as vf  # noqa: E402

TEST_DATA = os.path.join(ROOT, "tests", "test_import")


class _Tee:
    """พิมพ์ขึ้นจอ และเก็บสำเนาลง logs/check_mysql_result.txt (ไฟล์ text)"""
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            st.write(s)
            st.flush()

    def flush(self):
        for st in self.streams:
            st.flush()


def main():
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    result = open(os.path.join(ROOT, "logs", "check_mysql_result.txt"), "w", encoding="utf-8")
    sys.stdout = _Tee(sys.__stdout__, result)
    if not os.path.exists(os.path.join(TEST_DATA, "product.csv")):
        print("สร้างข้อมูลทดสอบก่อน ...")
        import runpy
        runpy.run_path(os.path.join(ROOT, "tests", "make_test_data.py"))
    db = DB("mysql").connect(create_db=True)
    v = db.one("SELECT VERSION() AS v")["v"]
    print(f"MySQL {v} · ฐานข้อมูลทดสอบ {CFG['DB_NAME']} (ฐานข้อมูลงาน {REAL_DB} ไม่ถูกแตะ)")
    if not v.startswith("8"):
        print("⚠️ ต้องใช้ MySQL 8 ขึ้นไป (มี WITH และ window function)")
    ok = True
    try:
        db.drop_all()
        db.run_file(os.path.join(ROOT, "sql", "01_schema.sql"))
        print("✓ สร้างตาราง")
        import_folder(db, TEST_DATA, replace=False)
        print("✓ นำเข้าข้อมูลทดสอบ")
        m, n = run_analysis(db)
        print(f"✓ คำนวณ {n} สินค้า")
        bad = vf.main(db, TEST_DATA, m)
        ok &= bad == 0
        rows = run_checks(db)
        print(f"{'✓' if not rows else '✗'} ข้อขัดกัน {len(rows)} จุด")
        ok &= not rows
        with contextlib.redirect_stdout(io.StringIO()):
            insights.insight1(db)
            insights.insight2(db)
            insights.insight3(db)
            insights.insight4(db)
        print("✓ Insight 1-4 + ทดสอบย้อนหลัง รันได้")
        from modules import inv_class as IC
        r = IC.run(db)
        ok_inv = r["products"] > 0 and all(isinstance(IC.insight(db, i), list) for i in range(1, 5)) and len(IC.kpi_board(db, IC.current_month(db))) == 4
        print(f"{'✓' if ok_inv else '✗'} เมนู Inventory Class: จัด 3 ชั้น {r['products']} สินค้า + Insight IC-1..4 + KPI")
        ok &= ok_inv
    except Exception as e:
        ok = False
        print(f"✗ ผิดพลาด: {e}")
        print("  ส่งข้อความนี้มาให้แก้ได้เลย")
    finally:
        db.execute(f"DROP DATABASE IF EXISTS `{CFG['DB_NAME']}`")
        db.close()
    print("\n" + ("✅ ใช้กับ MySQL เครื่องนี้ได้ทุกขั้น" if ok else "❌ ยังมีจุดที่ต้องแก้"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
