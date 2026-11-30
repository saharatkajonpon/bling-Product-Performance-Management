"""
load_real_data.py : โหลดข้อมูลจริงเข้า MySQL ในขั้นตอนเดียว (ใช้กับ load_real_data.bat)

1) แปลงไฟล์ดาวน์โหลดใน data/raw_private/downloads/ -> data/raw_private/import_real/ (BigQuery + Google Sheet)
   ไม่เขียนทับ data/import/ ซึ่งเป็นข้อมูลปิดชื่อสำหรับทีม
2) สร้างตารางใหม่ (สำรองของเดิมไว้ก่อน) แล้วนำเข้าทั้งหมด
3) คำนวณสุขภาพสินค้า + ตรวจว่าไม่มีส่วนไหนพูดขัดกัน
ผลสรุปเขียนไว้ที่ logs/load_real_result.txt
"""
import io
import os
import sys
import contextlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import convert_bigquery  # noqa: E402
import convert_sheets  # noqa: E402
from modules.settings import path  # noqa: E402
from modules.db import DB  # noqa: E402
from modules import importer, health, textlog  # noqa: E402


def main():
    src = path("data", "raw_private", "downloads")
    out = path("data", "raw_private", "import_real")   # ข้อมูลจริงอยู่ในโฟลเดอร์ลับเท่านั้น
    os.makedirs(out, exist_ok=True)
    lines = []

    def say(t=""):
        print(t)
        lines.append(t)

    say("=== 1/3 แปลงไฟล์ดาวน์โหลด ===")
    b = convert_bigquery.main(src, out)
    s = convert_sheets.main(src, out)
    convert_sheets.publish_private(ROOT, out)
    say(f"ยอดขายถึง {b['last']} · สต็อกล่าสุดสิ้นเดือน {s['last']} · สินค้า {b['products']:,} รายการ · {b['mch']} หมวด")

    say("\n=== 2/3 สร้างตาราง + นำเข้า MySQL ===")
    db = DB().connect(create_db=True)
    if db.table_exists("product"):
        textlog.backup_tables(db)
    db.drop_all()
    db.run_file(path("sql", "01_schema.sql"))
    counts = importer.import_folder(db, out, replace=True)
    for t, n in counts.items():
        say(f"  {t:22s} {n:>9,} แถว")

    if os.environ.get("PH_WITH_COST") == "1":       # เฉพาะ load_real_private.bat (ฐานข้อมูลจริงในเครื่อง)
        import load_cost_private
        n_cost, cm = load_cost_private.load_cost(db, ROOT)
        say(f"  product_cost (ต้นทุน · ลับ) {n_cost:>9,} แถว · ต้นทุนเดือน {cm}")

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
    textlog.log("โหลดข้อมูลจริง", f"{b['products']} สินค้า ถึง {b['last']}")

    os.makedirs(path("logs"), exist_ok=True)
    with open(path("logs", "load_real_result.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    say("\n✅ เสร็จแล้ว เปิดโปรแกรม (open_program.bat) แล้วกด S ดูสรุป หรือ P โหมดนำเสนอ")


if __name__ == "__main__":
    main()
