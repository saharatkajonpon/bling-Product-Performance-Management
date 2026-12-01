"""
sqlview.py : แสดง SQL ที่ระบบใช้ ให้เห็นบนจอระหว่าง live demo
- show_sql(file) : พิมพ์ SQL ของไฟล์นั้นพร้อมเลขบรรทัด (ตัดเฉพาะคอมเมนต์หัวไฟล์มาเป็นคำอธิบาย)
- run_step_by_step(db) : คำนวณทีละขั้น โชว์ SQL -> กด Enter -> รัน -> บอกว่าได้กี่แถว
"""
import time

from modules.settings import path
from modules.ui import section, ask

# ตารางผลลัพธ์ของแต่ละขั้น (ไว้นับแถวหลังรัน)
STEP_TABLE = {
    "10_calc_month.sql": "calc_month", "11_calc_base.sql": "calc_base", "12_calc_peer.sql": "calc_peer",
    "13_calc_score.sql": "calc_score", "14_health.sql": "product_health", "15_actions.sql": "product_action",
}


def show_sql(file_path, max_lines=None):
    lines = open(file_path, encoding="utf-8").read().splitlines()
    head = []
    body_start = 0
    for i, line in enumerate(lines):          # คอมเมนต์หัวไฟล์ = คำอธิบาย
        if line.startswith("--"):
            head.append(line.strip("- =").strip())
            body_start = i + 1
        else:
            break
    title = [h for h in head if h]
    if title:
        print("  💬 " + "\n  💬 ".join(title))
    body = lines[body_start:]
    if max_lines and len(body) > max_lines:
        body = body[:max_lines] + [f"... (อีก {len(body) - max_lines} บรรทัด · ดูทั้งหมดใน {file_path})"]
    print("  ┌" + "─" * 66)
    for i, line in enumerate(body, 1):
        print(f"  │{i:>3}  {line}")
    print("  └" + "─" * 66)


def ask_show(files):
    """ถามหลังแสดงผล insight ว่าจะดู SQL ที่ใช้ไหม"""
    if ask("\n  🔍 ดู SQL ที่ใช้คำนวณ insight นี้ไหม (y/n)", "n").lower() == "y":
        for f in files:
            section(f"SQL: {f}")
            show_sql(path("sql", "insights", f))


def run_step_by_step(db, as_of=None):
    """คำนวณสุขภาพสินค้าแบบโชว์ SQL ทีละขั้น (ใช้ตอนพรีเซนต์)"""
    from modules.health import STEPS, prepare_params
    m = prepare_params(db, as_of)
    for f, label in STEPS:
        section(label)
        show_sql(path("sql", f), max_lines=40)
        if ask("  ▶ กด Enter เพื่อรันขั้นนี้ (พิมพ์ s = ข้าม การแสดงที่เหลือ แล้วรันต่อจนจบ)", "") == "s":
            rest = STEPS[STEPS.index((f, label)):]
            for f2, l2 in rest:
                db.run_file(path("sql", f2))
                print(f"   ✓ {l2}")
            break
        t = time.time()
        db.run_file(path("sql", f))
        t_name = STEP_TABLE.get(f)
        n = db.one(f"SELECT COUNT(*) AS n FROM {t_name}")["n"] if t_name else "-"
        print(f"   ✓ รันแล้ว {time.time() - t:.1f} วิ · ตาราง {t_name} มี {n} แถว")
    return m
