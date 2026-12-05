"""
inventory_main.py : โปรแกรมหลัก "Inventory Class" (Python + MySQL) · 15-6 Bling · DADS4002
หน้าร้านว่าของขาด คลังว่าของล้น → จัดสินค้าทุกตัว 3 ชั้น แล้วบอกว่าต้องทำอะไร ใครทำ ใครอนุมัติ

  python inventory_main.py            เมนูในหน้าจอดำ (โหลดฐานข้อมูล · คำนวณ · Insight · KPI · CRUD · ส่งออก)
  เปิดแอปหน้าตาเต็ม: 15-6_Bling_InventoryClass.ipynb (Jupyter) → Shift+Enter
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from modules.settings import CFG, path  # noqa: E402

CFG["DB_NAME"] = os.environ.get("PH_DB_NAME", "bling_inventory_class")
from modules.db import DB  # noqa: E402
from modules import inv_class as IC  # noqa: E402
from modules.importer import no_to_ym  # noqa: E402
from modules.textlog import log  # noqa: E402

# ไฟล์ฐานข้อมูลที่ส่งอาจารย์ชื่อ 15-6_Bling_database.sql (ชื่อเดิม 15-6_Bling_inventory_class.sql ก็ใช้ได้)
DUMP = next((p for p in (path("15-6_Bling_database.sql"), path("15-6_Bling_inventory_class.sql")) if os.path.exists(p)),
            path("15-6_Bling_database.sql"))


def load_dump():
    """สร้างฐานข้อมูล bling_inventory_class แล้วรันไฟล์ .sql (16 ตาราง + ข้อมูล) ด้วย Python"""
    db = DB().connect(create_db=True)
    print(f"  กำลังโหลด {os.path.basename(DUMP)} เข้า MySQL ฐาน {CFG['DB_NAME']} ...")
    db.run_file(DUMP)
    n = db.one("SELECT COUNT(*) AS n FROM inv_result")["n"]
    log("โหลดฐานข้อมูล Inventory Class", f"{CFG['DB_NAME']} · inv_result {n} แถว")
    print(f"  ✅ เสร็จ · ผลจัด 3 ชั้น {n:,} แถว")
    return db


def show(rows, cols):
    from tabulate import tabulate
    print(tabulate([[("-" if r.get(k) is None else r.get(k)) for k, _ in cols] for r in rows],
                   headers=[h for _, h in cols], disable_numparse=True))


def main():
    db = DB().connect(create_db=True)
    if not db.table_exists("inv_result"):
        print("  ยังไม่มีตาราง → โหลดไฟล์ฐานข้อมูลให้ก่อน")
        db = load_dump()
    IC.ensure(db)
    log("เปิดโปรแกรม inventory_main.py", CFG["DB_NAME"])
    while True:
        m = IC.current_month(db)
        print("\n" + "═" * 70 + f"\n  Inventory Class · ผลเดือน {no_to_ym(m) if m else '-'} · ฐาน {CFG['DB_NAME']}\n" + "═" * 70)
        for k, t in [("1", "คำนวณ 3 ชั้นใหม่ (SQL)"), ("2", "ตาราง 3 ชั้น → action · คนทำ · คนอนุมัติ"),
                     ("3", "KPI: ฐาน · เป้า · ตอนนี้ · เหตุผล"), ("4", "Insight IC-1..IC-4"),
                     ("5", "งาน action: เพิ่ม / ดู / แก้ / ลบ (CRUD)"), ("6", "นำเข้าสต็อกสิ้นเดือนจากไฟล์ CSV"),
                     ("7", "ส่งออกผลเป็น CSV + ดู log (ไฟล์ text)"), ("8", "โหลดฐานข้อมูลจากไฟล์ .sql ใหม่"), ("0", "ออก")]:
            print(f"  {k}. {t}")
        c = input("เลือก: ").strip()
        try:
            if c == "0":
                log("ปิดโปรแกรม inventory_main.py")
                return
            if c == "1":
                r = IC.run(db)
                print(f"  ✅ {r['products']:,} สินค้า เดือน {r['month']}")
            elif c == "2":
                show(IC.matrix(db, m), [("inv_status", "สต็อก"), ("product_status", "สินค้า"), ("class_code", "Class"), ("rule_no", "#"),
                                        ("action_th", "ต้องทำอะไร"), ("approver", "คนอนุมัติ"), ("sku", "ตัว")])
            elif c == "3":
                b = IC.kpi_board(db, m)
                show(b, [("kpi_code", "KPI"), ("kpi_name", "วัดอะไร"), ("baseline_value", "ฐาน"), ("target_value", "เป้า"),
                         ("due_ym", "ภายใน"), ("current", "ตอนนี้"), ("ok", "ถึงเป้า")])
                for k in b:
                    print(f"  {k['kpi_code']} ทำไม: {k['why_th']}")
            elif c == "4":
                for i in range(1, 5):
                    rows = IC.insight(db, i)
                    print(f"\n── Insight IC-{i} ──")
                    if rows:
                        show(rows, [(k, k) for k in rows[0].keys()])
            elif c == "5":
                show(IC.task_list(db), [("log_id", "#"), ("product_id", "รหัส"), ("rule_no", "action"), ("action_th", "ต้องทำอะไร"),
                                        ("task_state", "สถานะ"), ("owner_name", "คนรับ")])
                a = input("a = เพิ่ม · u = แก้สถานะ · d = ลบ · Enter = กลับ: ").strip()
                if a == "a":
                    IC.task_create(db, input("รหัสสินค้า: "), input("คนรับงาน: "), input("หมายเหตุ: "))
                elif a == "u":
                    IC.task_update(db, int(input("งาน #: ")), input("สถานะ (" + " / ".join(IC.STATES) + "): ").strip())
                elif a == "d":
                    IC.task_delete(db, int(input("งาน #: ")))
                print("  ✅ บันทึกแล้ว")
            elif c == "6":
                f, rp = input("ไฟล์สต็อก: ").strip(), input("ไฟล์ของกำลังมา (เว้นว่างได้): ").strip()
                r = IC.load_stock(db, IC.read_csv(open(f, "rb").read()), IC.read_csv(open(rp, "rb").read()) if rp else None, save_copy=True)
                print(f"  ✅ สต็อก {r['ym']}: {r['rows']:,} สินค้า · ข้าม {r['skipped']} รหัส")
            elif c == "7":
                print("  ✅ " + IC.export_csv(db, m))
                from modules.textlog import read_log
                print("\n".join(read_log(15)))
            elif c == "8":
                db = load_dump()
        except Exception as ex:  # noqa: BLE001
            print(f"  ❌ {type(ex).__name__}: {ex}")
            log("ผิดพลาด", f"inventory_main เมนู {c}: {ex}")


if __name__ == "__main__":
    main()
