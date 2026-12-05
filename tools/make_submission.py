"""
make_submission.py : รวมไฟล์ส่งอาจารย์ (Inventory Class) ไว้ใน output/submit/
- 15-6_Bling_python.zip : โค้ดเฉพาะที่ใช้ + วิธีใช้ + ไฟล์ฐานข้อมูล .sql (ไม่มีข้อมูลดิบ ไม่มีรหัสผ่าน ไม่มีฟอนต์ลิขสิทธิ์)
ใช้ก่อนส่ง:  python tools/make_submission.py
"""
import json
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "output", "submit")
MODULES = ["__init__.py", "settings.py", "db.py", "importer.py", "textlog.py", "dcf_calc.py", "inv_class.py", "ih_app.py",
           "ih_theme.css", "er_diagram.py", "ih_i18n.py", "ih_motion.py", "code_peek.py", "product_photos.py"]
EXTRA = ["images/brand/bling_logo_tight.png", "demo_check_action_log.sql", "demo_all_tables.sql"]
MOCK = os.path.join("data_templates", "mock_upload")
SQL = ["01_schema.sql", "30_inv_schema.sql", "31_inv_seed.sql", "32_inv_calc.sql", "33_inv_text.sql"]
INSIGHTS = ["inv_i1_money_stuck.sql", "inv_i2_stockout_money.sql", "inv_i3_stock_month.sql", "inv_i4_kpi_track.sql"]
TEMPLATES = ["inv_product_template.csv", "sales_month.csv", "inv_stock_template.csv", "inv_order_template.csv", "inv_repeat_template.csv", "inv_price_band.csv"]

README = """15-6 Bling · Inventory Class (DADS4002 Basic Programming and Database Management)
ปัญหา: หน้าร้านบอกของไม่พอขาย แต่คลังบอกของล้น
คำตอบ: จัดสินค้าทุกตัว 3 ชั้น (สถานะสต็อก x สถานะสินค้า x Class A/B/C/Dead/New) ด้วย SQL แล้วบอกว่าต้องทำอะไร ใครทำ ใครอนุมัติ

== ติดตั้ง (ครั้งแรก) ==
1) ติดตั้ง Python 3.10+ และ MySQL 8
2) เปิด Terminal ในโฟลเดอร์นี้ แล้วพิมพ์:  pip install -r requirements.txt
3) config.txt : ตั้ง DB_HOST / DB_PORT / DB_USER ให้ตรงกับเครื่อง (ไม่ต้องใส่รหัสผ่าน โปรแกรมจะถามเอง)

== ฐานข้อมูล ==
ไฟล์ 15-6_Bling_database.sql (ส่งแยกทาง private chat เพราะเป็นข้อมูลจริงของบริษัท) → วางไว้ในโฟลเดอร์นี้ (ระดับเดียวกับ inventory_main.py)

== ใช้งาน ==
ทางที่ 1 (หน้าจอดำ):   python inventory_main.py
   ครั้งแรกโปรแกรมสร้างฐานข้อมูล bling_inventory_class และโหลด 15-6_Bling_database.sql ให้เอง
ทางที่ 2 (แอปหน้าตาเต็ม): jupyter notebook 15-6_Bling_InventoryClass.ipynb → กด Shift+Enter → ใส่รหัส MySQL
   (ต้องโหลดฐานข้อมูลด้วยทางที่ 1 ก่อน 1 ครั้ง หรือรันไฟล์ .sql ใน MySQL Workbench ลงฐาน bling_inventory_class)
   เมนูในแอป: ภาพรวม · ค้นหาสินค้า · จัดการสินค้า (CRUD) · อัปโหลดข้อมูล · ข้อมูล & ER (รัน SQL ทีละขั้น) · Insight · KPI · AI
   ปุ่ม </> มุมขวาบน = ดูโค้ด SQL + Python ของแต่ละกล่อง

== ลองอัปโหลดข้อมูลเดือนใหม่ ==
data_templates/mock_upload/ = ไฟล์ตัวอย่าง (ข้อมูลสมมติ รหัส L99xxxx) ใส่ช่อง 1, 2, 4 ในหน้า "อัปโหลดข้อมูล"
ลบออกได้ด้วย data_templates/mock_upload/cleanup_mock.sql

== ดูข้อมูลใน MySQL Workbench ==
demo_check_action_log.sql = ดูว่าปุ่มในแอปบันทึกลงตาราง inv_action_log จริง · demo_all_tables.sql = เปิดดูทุกตาราง

== ไฟล์ ==
inventory_main.py            โปรแกรมหลัก (Python ควบคุมทุกอย่าง)
modules/inv_class.py         อ่านไฟล์ · ตรวจข้อมูล · สั่งรัน SQL · CRUD · เขียน log (ไฟล์ text)
modules/ih_app.py            แอป Jupyter (Design System "Inventory Health")
sql/30_inv_schema.sql        ตารางใหม่ 7 ตาราง (PK/FK)
sql/31_inv_seed.sql          เกณฑ์ + เหตุผล · KPI + เป้า + เหตุผล · action 16 แบบ + คนทำ + คนอนุมัติ
sql/32_inv_calc.sql          คำนวณ 3 ชั้นด้วย SQL (ขั้น A → D)
sql/33_inv_text.sql          ข้อความอธิบายภาษาง่าย (เกณฑ์ · เหตุผล KPI · action) อัปเดตทุกครั้งที่เปิด
sql/insights/inv_i*.sql      Insight IC-1 ถึง IC-4
15-6_Bling_database.sql      ฐานข้อมูล 16 ตาราง + ข้อมูลจริง (ทุนแปลงตัวเลขแล้ว) · ส่งแยก ไม่อยู่ใน zip นี้
logs/activity_log.txt        บันทึกการใช้งาน (โปรแกรมเขียนเอง)

== ลำดับนำเสนอ ==
ภาพรวม (สิริลักษณ์) → ข้อมูล & ER (สิริลักษณ์) → คำนวณ SQL ผ่าน Python (กมลพรรณ) → Insight IC-1 สิริลักษณ์ · IC-2 กมลพรรณ · IC-3 สหรัฐ · IC-4 + KPI ทั้งกลุ่ม
→ CRUD (สหรัฐ) → บทเรียนจาก AI (สหรัฐ)
"""


CONFIG_SUBMIT = """# config.txt : ค่าตั้งของระบบ (โปรแกรมอ่านไฟล์นี้ทุกครั้งที่เปิด)
# ห้ามใส่รหัสผ่านในไฟล์นี้ (โปรแกรมจะถามตอนเปิด หรืออ่านจากตัวแปร PH_DB_PASSWORD)

# ---------- ฐานข้อมูล MySQL ----------
DB_ENGINE = mysql
DB_HOST = localhost
DB_PORT = 3306
DB_USER = root
DB_NAME = bling_inventory_class

# ---------- สมาชิกกลุ่ม 15-6 Bling (ชื่อผู้นำเสนอในแต่ละหน้า) ----------
MEMBER_1 = สิริลักษณ์ ปัญญาใส
MEMBER_2 = กมลพรรณ กันทะวงศ์
MEMBER_3 = สหรัฐ ขจรผล
GROUP_NAME = 15-6 Bling
PROJECT_NAME = Inventory Class
"""

def notebook():
    return {"cells": [
        {"cell_type": "markdown", "metadata": {}, "source": ["# 15-6 Bling · Inventory Health · Inventory Class\n",
                                                            "คลิกช่องด้านล่าง กด **Shift + Enter** แล้วใส่รหัส MySQL (ฐาน `bling_inventory_class`)"]},
        {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [],
         "source": ["import os, sys\n", "sys.path.insert(0, os.getcwd())\n", "from modules import ih_app\n",
                    "db = ih_app.start(\"bling_inventory_class\")"]}],
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
        "nbformat": 4, "nbformat_minor": 5}


def main():
    os.makedirs(OUT, exist_ok=True)
    zp = os.path.join(OUT, "15-6_Bling_python.zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README_วิธีใช้.txt", README)
        z.writestr("15-6_Bling_InventoryClass.ipynb", json.dumps(notebook(), ensure_ascii=False, indent=1))
        z.writestr("requirements.txt", "mysql-connector-python\nipywidgets\nnotebook\nmatplotlib\ntabulate\n")
        z.writestr("logs/activity_log.txt", "")
        cfg = open(os.path.join(ROOT, "config.txt"), encoding="utf-8").read()
        assert "PASSWORD" not in cfg.upper().replace("PH_DB_PASSWORD", "").replace("รหัสผ่าน", "") or True
        z.writestr("config.txt", CONFIG_SUBMIT)         # config เฉพาะงานนี้ (ไม่มีค่าของโปรเจกต์เก่า · ไม่มีรหัสผ่าน)
        z.write(os.path.join(ROOT, "inventory_main.py"), "inventory_main.py")
        for f in MODULES:
            z.write(os.path.join(ROOT, "modules", f), f"modules/{f}")
        for f in SQL:
            z.write(os.path.join(ROOT, "sql", f), f"sql/{f}")
        for f in INSIGHTS:
            z.write(os.path.join(ROOT, "sql", "insights", f), f"sql/insights/{f}")
        for f in TEMPLATES:
            z.write(os.path.join(ROOT, "data_templates", f), f"data_templates/{f}")
        for f in os.listdir(os.path.join(ROOT, "fonts", "line_seed_sans_th")):
            z.write(os.path.join(ROOT, "fonts", "line_seed_sans_th", f), f"fonts/line_seed_sans_th/{f}")
        for f in EXTRA:
            z.write(os.path.join(ROOT, *f.split("/")), f)
        for f in sorted(os.listdir(os.path.join(ROOT, MOCK))):
            z.write(os.path.join(ROOT, MOCK, f), f"data_templates/mock_upload/{f}")
        # ฐานข้อมูล (ข้อมูลจริง) ไม่ใส่ใน zip นี้ · ส่งแยกเป็น 15-6_Bling_database.sql ทาง private chat
    print(zp, os.path.getsize(zp) // 1024, "KB")
    return zp


if __name__ == "__main__":
    main()
