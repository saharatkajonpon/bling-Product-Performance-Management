"""
main.py : โปรแกรมหลัก "ระบบวิเคราะห์สุขภาพสินค้า" (Python + MySQL)
ผู้ใช้เปิดโปรแกรมนี้ที่เดียว แล้วเลือกทุกอย่างจากเมนู ไม่ต้องเปิด MySQL Workbench หรือ Notepad

วิธีเปิด:   python main.py
โหมดทดสอบ (ไม่ต้องมี MySQL):   python main.py --test
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from modules.settings import CFG, save_value, path  # noqa: E402

if "--test" in sys.argv:
    CFG["DB_ENGINE"] = "sqlite"

from modules.db import DB  # noqa: E402
from modules import crud, views, insights, health, textlog, importer, sqlview, present  # noqa: E402
from modules.ui import title, section, ask, confirm, pause, table  # noqa: E402

MENU = [
    ("P", "🎤 โหมดพรีเซนต์ (ER → SQL ทีละขั้น → Insight ทีละคน → CRUD → AI)"),
    ("1", "📊 ภาพรวม: ดัน / จับตา / หยุด / เคลียร์"),
    ("2", "🔎 ดูสินค้า 1 ตัว (ดาว · คำตัดสิน · สิ่งที่ต้องทำ)"),
    ("3", "📋 รายการสินค้าตามคำตัดสิน (ดัน / หยุด / เคลียร์ / ...)"),
    ("4", "💡 Insight + แผนทำต่อ"),
    ("5", "⚙️  คำนวณสุขภาพสินค้าใหม่"),
    ("6", "✅ ตรวจข้อความขัดกัน"),
    ("7", "✏️  จัดการข้อมูล (เพิ่ม / ดู / แก้ / ลบ)"),
    ("8", "💾 สำรองข้อมูล / ส่งออก dump / ดู log"),
    ("9", "🛠️  ตั้งค่าระบบ (สร้างฐานข้อมูล · นำเข้า · ปิดชื่อข้อมูล · ER diagram)"),
    ("C", "📦 Inventory Class: ของขาด / ของเกิน · 3 ชั้น → action · KPI · อัปโหลดสต็อก · งาน (CRUD)"),
    ("S", "🧭 สรุปคำตอบ 3 คำถามของกลุ่ม (ทุก insight บนหน้าเดียว)"),
    ("E", "🗂️  ดู ER diagram"),
    ("0", "ออก"),
]


def menu_inventory(db):
    """เมนู Inventory Class (คำนวณด้วย sql/32_inv_calc.sql · ตารางใน sql/30_inv_schema.sql)"""
    from modules import inv_class as IC
    from modules.ui import num
    IC.ensure(db)
    while True:
        m = IC.current_month(db)
        title(f"Inventory Class · หน้าร้านว่าขาด คลังว่าล้น · ผลเดือน {importer.no_to_ym(m) if m else '-'}")
        print("  1. คำนวณ 3 ชั้นใหม่ (SQL)")
        print("  2. ตาราง 3 ชั้น → action · คนทำ · คนอนุมัติ")
        print("  3. KPI: ฐาน · เป้า · ตอนนี้ · เหตุผล")
        print(f"  4. Insight IC-1 เงินจมอยู่ตรงไหน                 ({CFG['MEMBER_1']})")
        print(f"  5. Insight IC-2 ของขาดเสียเงินเท่าไร เติมแล้วได้คืน ({CFG['MEMBER_2']})")
        print(f"  6. Insight IC-3 มูลค่าสต็อกรายเดือน              ({CFG['MEMBER_3']})")
        print("  7. นำเข้าสต็อกสิ้นเดือน (+ ของกำลังมา) จากไฟล์ CSV")
        print("  8. งาน action: เพิ่ม / ดู / แก้สถานะ / ลบ")
        print("  9. ส่งออกผลทั้งเดือนเป็น CSV")
        print("  0. กลับ")
        c = ask("เลือก")
        if c == "0":
            return
        if c == "1":
            r = IC.run(db)
            print(f"  ✅ คำนวณ {r['products']:,} สินค้า เดือน {r['month']} · สต็อกจาก{'ไฟล์สิ้นเดือน' if r['stock_from_file'] else 'สต็อกวันนี้'}")
        elif c == "2":
            table(IC.matrix(db, m), [("inv_status", "สต็อก"), ("product_status", "สินค้า"), ("class_code", "Class"), ("rule_no", "#"),
                                     ("action_th", "ต้องทำอะไร"), ("approver", "คนอนุมัติ"), ("sku", "ตัว"), ("excess_coi", "ของเกิน (บาท)")],
                  {"excess_coi": lambda v: num(v, 0)})
        elif c == "3":
            table(IC.kpi_board(db, m), [("kpi_code", "KPI"), ("kpi_name", "วัดอะไร"), ("baseline_value", "ฐาน"), ("target_value", "เป้า"),
                                        ("due_ym", "ภายใน"), ("current", "ตอนนี้"), ("ok", "ถึงเป้า")], {"current": lambda v: num(v, 2)})
            for k in IC.kpi_board(db, m):
                print(f"  {k['kpi_code']} ทำไม: {k['why_th']}")
        elif c in ("4", "5", "6"):
            rows = IC.insight(db, int(c) - 3)
            if rows:
                keys = list(rows[0].keys())
                table(rows, [(k, k) for k in keys])
        elif c == "7":
            f = ask("ไฟล์สต็อก (เช่น data/raw_private/inventory/stock_2026-11.csv)")
            rp = ask("ไฟล์ของกำลังมา (เว้นว่างได้)", "")
            r = IC.load_stock(db, IC.read_csv(open(f, "rb").read()), IC.read_csv(open(rp, "rb").read()) if rp else None, save_copy=True)
            print(f"  ✅ สต็อก {r['ym']}: {r['rows']:,} สินค้า · ของกำลังมา {r['repeat_qty']:,} ชิ้น · ข้าม {r['skipped']} รหัส")
        elif c == "8":
            table(IC.task_list(db), [("log_id", "#"), ("product_id", "รหัส"), ("rule_no", "action"), ("action_th", "ต้องทำอะไร"),
                                     ("task_state", "สถานะ"), ("owner_name", "คนรับ"), ("inv_now", "สต็อกตอนนี้")])
            a = ask("a = เพิ่ม · u = แก้สถานะ · d = ลบ · Enter = กลับ", "")
            if a == "a":
                IC.task_create(db, ask("รหัสสินค้า"), ask("คนรับงาน", ""), ask("หมายเหตุ", ""))
            elif a == "u":
                IC.task_update(db, int(ask("งาน #")), ask("สถานะ (" + " / ".join(IC.STATES) + ")"))
            elif a == "d" and confirm("ลบงานนี้"):
                IC.task_delete(db, int(ask("งาน #")))
        elif c == "9":
            print("  ✅ " + IC.export_csv(db, m))
        pause()


def menu_insights(db):
    while True:
        title("Insight + แผนทำต่อ")
        print(f"  1. สินค้าจมโดยไม่รู้ตัว -> เคลียร์ตัวไหนก่อน          ({CFG['MEMBER_1']})")
        print(f"  2. เคลียร์ด้วยส่วนลดเท่าไหร่ถึงได้ผล               ({CFG['MEMBER_2']})")
        print(f"  3. ดันที่สาขาไหน -> ย้ายตัวโชว์ตัวไหนไปไหน          ({CFG['MEMBER_3']})")
        print(f"  4. คำตัดสิน ดัน/หยุด ทายถูกจริงไหม (ทดสอบย้อนหลัง)   ({CFG['MEMBER_3']})")
        print("  ── เสริม ──")
        print(f"  5. ดันด้วยการมีของ: ยอดที่เสียไปเพราะของขาด         ({CFG['MEMBER_2']})")
        print(f"  6. สัญญาณเตือน: สินค้าที่หลุดจาก 'ดัน' ใน 3 ด.       ({CFG['MEMBER_1']})")
        print(f"  7. สินค้าใหม่ดาวรุ่ง: ตัวไหนควรดันต่อ                ({CFG['MEMBER_3']})")
        print("  8. ทดสอบย้อนหลังใหม่ (ใช้เวลาสักครู่)")
        print("  0. กลับ")
        c = ask("เลือก")
        if c == "0":
            return
        fn = {"1": insights.insight1, "2": insights.insight2, "3": insights.insight3,
              "4": insights.insight4, "5": insights.insight5, "6": insights.insight6,
              "7": insights.insight7}.get(c)
        if fn:
            fn(db, show_sql=True)
            pause()
        elif c == "8":
            insights.run_backtest(db)
            pause()


def menu_backup(db):
    while True:
        title("สำรองข้อมูล / ส่งออก / log (Text File)")
        print("  1. สำรองทุกตารางเป็น CSV (backup/วันเวลา/)")
        print("  2. ส่งออกไฟล์ dump .sql (สำหรับส่งอาจารย์)")
        print("  3. ดู log 20 บรรทัดล่าสุด (logs/activity_log.txt)")
        print("  4. ดูแถวเดิมที่สำรองก่อนแก้/ลบ (backup/deleted_rows.txt)")
        print("  5. ส่งออกรูป ER Diagram (output/15-6_Bling_database.png)")
        print("  0. กลับ")
        c = ask("เลือก")
        if c == "0":
            return
        if c == "1":
            folder, n = textlog.backup_tables(db)
            print(f"  ✅ สำรอง {n} แถว -> {folder}")
        elif c == "2":
            name = ask("ชื่อไฟล์", "15-6_Bling_database.sql")
            out, n = textlog.export_dump(db, name)
            print(f"  ✅ {out} ({n} แถว)")
        elif c == "3":
            for line in textlog.read_log(20):
                print("  " + line)
        elif c == "4":
            rows = textlog.read_deleted_rows(20)
            for line in rows or ["(ยังไม่มีรายการใน backup/deleted_rows.txt)"]:
                print("  " + line)
        elif c == "5":
            from modules.er_diagram import draw
            out = draw(path("output", "15-6_Bling_database.png"))
            textlog.log("ส่งออก ER Diagram", out)
            print(f"  ✅ {out}")
        pause()


def menu_setup(db):
    while True:
        title("ตั้งค่าระบบ")
        print(f"  ฐานข้อมูล: {CFG['DB_ENGINE']} · {CFG.get('DB_NAME')} @ {CFG.get('DB_HOST')}")
        print("  1. สร้างฐานข้อมูลใหม่ (ลบตารางเดิมทั้งหมด)")
        print("  2. นำเข้าข้อมูลจาก CSV (data/import/) · ล้างแล้วนำเข้าใหม่ หรือ เพิ่มเดือนใหม่ต่อจากเดิม")
        print("  3. ปิดชื่อข้อมูลจริง (data/raw_private/ -> data/import/)")
        print("  4. วาด ER diagram ใหม่ (output/ER_diagram.png)")
        print("  5. แก้ค่าใน config.txt (น้ำหนักดาว, เกณฑ์, ชื่อสมาชิก)")
        print("  0. กลับ")
        c = ask("เลือก")
        if c == "0":
            return
        try:
            if c == "1" and confirm("ลบตารางเดิมทั้งหมดแล้วสร้างใหม่"):
                textlog.backup_tables(db) if db.table_exists("product") else None
                db.drop_all()
                db.run_file(path("sql", "01_schema.sql"))
                if os.path.exists(path("sql", "02_overview_plan.sql")):
                    db.run_file(path("sql", "02_overview_plan.sql"))
                textlog.log("สร้างฐานข้อมูลใหม่", "01_schema.sql + 02_overview_plan.sql")
                print("  ✅ สร้างตารางครบแล้ว ต่อด้วยข้อ 2 นำเข้าข้อมูล")
            elif c == "2":
                folder = ask("โฟลเดอร์", path("data", "import"))
                mode = ask("1 = ล้างข้อมูลเดิมแล้วนำเข้าใหม่ทั้งหมด · 2 = เพิ่มข้อมูลใหม่ต่อจากของเดิม (เช่น เดือนล่าสุด)", "2")
                if mode == "1" and not confirm("ลบข้อมูลเดิมทั้งหมด (สำรองไว้ให้ก่อน)"):
                    continue
                counts = importer.import_folder(db, folder, replace=(mode == "1"))
                table([{"t": k, "n": v} for k, v in counts.items()], [("t", "ตาราง"), ("n", "แถว")])
                if confirm("คำนวณสุขภาพสินค้าเลยไหม"):
                    health.run_analysis(db)
            elif c == "3":
                from modules.mask_data import mask
                n_files, n_prod, warn = mask()
                print(f"  ✅ ปิดชื่อ {n_files} ไฟล์ {n_prod} สินค้า -> data/import/")
                for w in warn:
                    print(f"  ⚠️ {w}")
                print("  ⚠️ ห้ามส่งโฟลเดอร์ data/raw_private/ (มีตารางเทียบรหัสจริง)")
            elif c == "4":
                from modules.er_diagram import draw
                print(f"  ✅ {draw()}")
            elif c == "5":
                for k in ["W_MONEY", "W_SPEED", "W_STEADY", "PEER_MIN", "TIER_MIN", "STUCK_MONTH",
                          "DROP_PCT", "HEAVY_DISC", "MEMBER_1", "MEMBER_2", "MEMBER_3", "SHOW_CHARTS"]:
                    v = ask(f"  {k}", CFG.get(k))
                    if v != CFG.get(k):
                        save_value(k, v)
                        textlog.log("แก้ config.txt", f"{k} = {v}")
                print("  ✅ บันทึกใน config.txt แล้ว (ค่าคำนวณมีผลเมื่อคำนวณใหม่ เมนู 5)")
        except Exception as e:     # แสดงข้อผิดพลาดแบบอ่านง่าย ไม่ปิดโปรแกรม
            print(f"  ❌ {e}")
            textlog.log("ผิดพลาด", f"ตั้งค่าข้อ {c}: {e}")
        pause()


def main():
    print(f"\n  {CFG.get('PROJECT_NAME', 'Product Health')} · กลุ่ม {CFG.get('GROUP_NAME', '')} (Python + MySQL)")
    if CFG["DB_ENGINE"] == "sqlite":
        print("  ⚠️ โหมดทดสอบ (SQLite) ไม่ใช่ฐานข้อมูลจริง")
    db = DB().connect(create_db=True)
    textlog.log("เปิดโปรแกรม", f"{CFG['DB_ENGINE']}")
    if not db.table_exists("product"):
        print("  ยังไม่มีตาราง: ไปที่เมนู 9 > 1 สร้างฐานข้อมูล แล้ว 9 > 2 นำเข้าข้อมูล")
    else:
        try:
            health.ensure_latest(db)
        except Exception:  # noqa: BLE001
            pass
    actions = {
        "1": views.overview, "2": views.product_card, "3": views.product_list,
        "4": menu_insights, "7": crud.menu, "8": menu_backup, "9": menu_setup,
    }
    while True:
        title("เมนูหลัก")
        for k, label in MENU:
            print(f"  {k}. {label}")
        c = ask("เลือก")
        if c == "0":
            textlog.log("ปิดโปรแกรม")
            db.close()
            print("  ลาก่อนค่ะ")
            return
        try:
            if c == "5":
                section("คำนวณ (SQL 6 ขั้น)")
                if ask("โชว์ SQL ทีละขั้นไหม (y/n)", "n").lower() == "y":
                    m = sqlview.run_step_by_step(db)
                    n = db.one("SELECT COUNT(*) AS n FROM product_health WHERE as_of_month_no = ?", (m,))["n"]
                    textlog.log("คำนวณสุขภาพสินค้า (ทีละขั้น)", f"ข้อมูลถึง {importer.no_to_ym(m)} | {n} สินค้า")
                else:
                    m, n = health.run_analysis(db)
                print(f"  ✅ คำนวณ {n} สินค้า ข้อมูลถึง {importer.no_to_ym(m)}")
                pause()
            elif c.upper() == "P":
                present.run(db)
                pause()
            elif c.upper() == "C":
                menu_inventory(db)
            elif c.upper() == "S":
                present.summary(db)
                pause()
            elif c.upper() == "E":
                present.show_er()
                pause()
            elif c == "6":
                aud = health.audit_database(db)
                section(f"ตรวจคุณภาพฐานข้อมูล (เกณฑ์ 5.c) · {aud['n_tables']} ตาราง · PK {aud['n_pk']} · FK {aud['n_fk']}")
                table(aud["tables"], [("table", "ตาราง"), ("kind", "ประเภท"), ("rows", "แถว"), ("status", "สถานะ")])
                section("ตรวจข้อความขัดกันทุกสินค้า (sql/16_checks.sql)")
                rows = aud["conflicts"]
                if rows:
                    table(rows, [("check_name", "ข้อขัดกัน"), ("product_id", "รหัส"), ("detail", "รายละเอียด")])
                else:
                    print("  ✅ ไม่พบข้อความขัดกัน (ตรวจทุกสินค้า)")
                pause()
            elif c in actions:
                actions[c](db)
                if c in ("1", "2", "3"):
                    pause()
        except KeyboardInterrupt:
            print("\n  (ยกเลิก)")
        except Exception as e:
            print(f"  ❌ เกิดข้อผิดพลาด: {e}")
            textlog.log("ผิดพลาด", f"เมนู {c}: {e}")
            pause()


if __name__ == "__main__":
    main()
