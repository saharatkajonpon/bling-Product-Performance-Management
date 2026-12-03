"""
dev_db.py : ฐานข้อมูลสำหรับพัฒนาร่วมกัน (SQLite ในเครื่อง ไม่ต้องลง MySQL · ไม่มีข้อมูลจริงของบริษัท)

ใช้กับ Bling_app_DEV.ipynb
1) ยังไม่มีข้อมูลทดสอบ -> สร้างด้วย tests/make_test_data.py (ข้อมูลจำลองสำหรับทดสอบโค้ดเท่านั้น)
2) ยังไม่มีฐาน work/dev.sqlite -> สร้างตาราง (sql/01_schema.sql) + นำเข้า + คำนวณครบทุกขั้น
3) ตั้งค่าให้แอปใช้ฐานนี้ แล้วเปิดแอปเหมือนตัวจริง
อยากเริ่มใหม่หมด: ลบโฟลเดอร์ work/ แล้วรันเซลล์อีกครั้ง
"""
import os
import runpy
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
DEV_DB = os.path.join(ROOT, "work", "dev.sqlite")


def prepare(rebuild=False):
    """เตรียมฐาน SQLite สำหรับพัฒนา คืนค่า path ของฐาน"""
    os.environ["PH_NO_WINDOW"] = "1"
    from modules.settings import CFG
    CFG["DB_ENGINE"] = "sqlite"
    CFG["SQLITE_PATH"] = DEV_DB
    test_data = os.path.join(ROOT, "tests", "test_import")
    if not os.path.exists(os.path.join(test_data, "product.csv")):
        print("สร้างข้อมูลทดสอบ (ข้อมูลจำลอง) ...")
        runpy.run_path(os.path.join(ROOT, "tests", "make_test_data.py"), run_name="__main__")
    if rebuild and os.path.exists(DEV_DB):
        os.remove(DEV_DB)
    if not os.path.exists(DEV_DB):
        os.makedirs(os.path.dirname(DEV_DB), exist_ok=True)
        from modules.db import DB
        from modules.importer import import_folder
        from modules.health import run_analysis
        print("สร้างฐาน work/dev.sqlite + คำนวณครั้งแรก (ราว 1 นาที) ...")
        db = DB("sqlite").connect()
        db.run_file(os.path.join(ROOT, "sql", "01_schema.sql"))
        p2 = os.path.join(ROOT, "sql", "02_overview_plan.sql")
        if os.path.exists(p2):
            db.run_file(p2)
        import_folder(db, test_data, replace=False)
        m, n = run_analysis(db, verbose=False)
        db.conn.close()
        print(f"พร้อมแล้ว: {n} สินค้า")
    return DEV_DB
