"""
load_masked_data.py : ปิดชื่อข้อมูลจริง แล้วโหลดฉบับปิดชื่อเข้า MySQL ในขั้นตอนเดียว (ใช้กับ load_masked_data.bat)

1) อ่านข้อมูลจริงจาก data/raw_private/ -> ปิดชื่อ -> เขียนทับ data/import/
   (รหัส P0001.., ชื่อสินค้า "หมวด #n", สาขา B01.., เงินทุกช่อง × ตัวคูณลับที่พิมพ์ตอนรัน ไม่บันทึกลงไฟล์)
2) สร้างตารางใหม่ (สำรองของเดิมไว้ก่อน) แล้วนำเข้า
3) คำนวณสุขภาพสินค้า + ตรวจความขัดกัน
ผลสรุปเขียนไว้ที่ logs/load_masked_result.txt
"""
import contextlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from modules.settings import path  # noqa: E402
from modules.db import DB  # noqa: E402
from modules import importer, health, textlog  # noqa: E402
from modules.mask_data import mask  # noqa: E402


def main(factor=None):
    lines = []

    def say(t=""):
        print(t)
        lines.append(t)

    say("=== 1/3 ปิดชื่อข้อมูลจริง ===")
    if factor is None:
        print("พิมพ์ตัวคูณลับสำหรับยอดเงิน เช่น 0.73 แล้วกด Enter (ตอนพิมพ์จะไม่มีตัวอักษรขึ้น · จดไว้เอง ห้ามบอกใคร)")
    n_files, n_prod, warn = mask(path("data", "raw_private"), path("data", "import"), factor)
    say(f"ปิดชื่อแล้ว {n_files} ไฟล์ · สินค้า {n_prod:,} รายการ -> data/import/")
    for w in warn:
        say(f"  ⚠️ {w}")

    say("\n=== 2/3 สร้างตาราง + นำเข้า MySQL ===")
    db = DB().connect(create_db=True)
    if db.table_exists("product"):
        textlog.backup_tables(db)
    db.drop_all()
    db.run_file(path("sql", "01_schema.sql"))
    counts = importer.import_folder(db, path("data", "import"), replace=True)
    for t, n in counts.items():
        say(f"  {t:22s} {n:>9,} แถว")

    say("\n=== 3/3 คำนวณสุขภาพสินค้า ===")
    health.run_analysis(db)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        problems = health.run_checks(db)
    say("ตรวจความขัดกัน: " + ("ผ่านทุกข้อ ✓" if not problems else f"พบ {len(problems)} ข้อ"))
    rows = db.query("SELECT decision, COUNT(*) AS n FROM product_health "
                    "WHERE as_of_month_no = (SELECT MAX(as_of_month_no) FROM product_health) GROUP BY decision")
    for r in rows:
        say(f"  {r['decision']:12s} {int(r['n']):>6,} ตัว")
    sample = db.one("SELECT product_id, product_name FROM product ORDER BY product_id LIMIT 1")
    say(f"ตัวอย่างสินค้าหลังปิดชื่อ: {sample['product_id']} · {sample['product_name']}")
    textlog.log("โหลดข้อมูลปิดชื่อ", f"{n_prod} สินค้า")

    os.makedirs(path("logs"), exist_ok=True)
    with open(path("logs", "load_masked_result.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    say("\n✅ เสร็จแล้ว ตอนนี้ในระบบเป็นข้อมูลปิดชื่อ ส่งให้ทีมได้ (ห้ามส่งโฟลเดอร์ data/raw_private/)")


if __name__ == "__main__":
    main()
