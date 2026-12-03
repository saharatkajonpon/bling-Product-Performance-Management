"""
load_team_data.py : สำหรับเพื่อนในทีม · โหลดข้อมูลปิดชื่อใน data/team_demo/ เข้า MySQL ของเครื่องตัวเอง แล้วคำนวณ
(ใช้กับ load_team_data.bat · ไม่ต้องมีข้อมูลจริง)
"""
import contextlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from modules.settings import CFG, path  # noqa: E402
from modules.db import DB  # noqa: E402
from modules import importer, health  # noqa: E402


def main():
    print("=== 1/2 สร้างตาราง + นำเข้า MySQL ===")
    if CFG.get("DB_ENGINE", "mysql") == "mysql" and CFG["DB_NAME"] != "product_health_team":
        raise SystemExit("ตัวโหลดทีมใช้ฐาน product_health_team เท่านั้น กรุณาตรวจ DB_NAME ใน config.txt")
    db = DB().connect(create_db=True)
    db.drop_all()
    db.run_file(path("sql", "01_schema.sql"))
    if os.path.exists(path("sql", "02_overview_plan.sql")):
        db.run_file(path("sql", "02_overview_plan.sql"))
    for t, n in importer.import_folder(db, path("data", "team_demo"), replace=True).items():
        print(f"  {t:22s} {n:>9,} แถว")
    print("\n=== 2/2 คำนวณสุขภาพสินค้า ===")
    health.run_analysis(db)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        problems = health.run_checks(db)
    if problems:
        print(buf.getvalue())
        raise SystemExit(f"ตรวจความขัดกันไม่ผ่าน {len(problems)} ข้อ")
    print("ตรวจความขัดกัน: ผ่านทุกข้อ ✓")
    for r in db.query("SELECT decision, COUNT(*) AS n FROM product_health "
                      "WHERE as_of_month_no = (SELECT MAX(as_of_month_no) FROM product_health) GROUP BY decision"):
        print(f"  {r['decision']:12s} {int(r['n']):>6,} ตัว")
    print("\n✅ เสร็จแล้ว ดับเบิลคลิก open_program.bat แล้วกด S ดูสรุป")


if __name__ == "__main__":
    main()
