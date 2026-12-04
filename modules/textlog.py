"""
textlog.py : งานกับไฟล์ text
- log ทุกการกระทำลง logs/activity_log.txt
- สำรองข้อมูลทุกตารางเป็น CSV (backup/วันเวลา/)
- ส่งออกไฟล์ dump .sql สำหรับส่งอาจารย์
- อ่าน log ย้อนหลังมาแสดง
"""
import csv
import getpass
import os
from datetime import datetime, date
from decimal import Decimal

from modules.settings import path
from modules.db import DATA_TABLES

LOG_FILE = path("logs", "activity_log.txt")


def log(action, detail=""):
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{stamp} | {action} | {detail}\n")


def log_session_open(real=False, operator=None):
    """บันทึกชื่อผู้ใช้งานที่ระบุ หรือบัญชีเครื่องที่รัน Jupyter."""
    operator = (operator or "").strip()
    identity = operator or getpass.getuser()
    identity = " ".join(identity.replace("|", " ").split())[:80] or "ไม่ระบุ"
    source = "ชื่อที่ระบุ" if operator else "บัญชีเครื่อง Jupyter"
    mode = "ข้อมูลจริง" if real else "ข้อมูลทีม"
    log("เปิด Bling", f"{source}={identity} · โหมด={mode}")


def read_log(last=20):
    if not os.path.exists(LOG_FILE):
        return []
    with open(LOG_FILE, encoding="utf-8") as f:
        lines = f.read().splitlines()
    return lines[-last:]


def read_deleted_rows(last=20):
    """อ่านแถวเดิมที่สำรองไว้ก่อนแก้หรือลบ (backup/deleted_rows.txt)"""
    p = path("backup", "deleted_rows.txt")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        lines = f.read().splitlines()
    return lines[-last:]


def backup_tables(db, tables=None):
    folder = path("backup", datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(folder, exist_ok=True)
    total, backed = 0, 0
    for t in tables or DATA_TABLES:
        if not db.table_exists(t):      # ตารางที่ยังไม่มี (เช่น โหลดครั้งก่อนหยุดกลางทาง) ข้ามไป
            continue
        rows = db.query(f"SELECT * FROM {t}")
        with open(os.path.join(folder, f"{t}.csv"), "w", newline="", encoding="utf-8-sig") as f:
            if rows:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)
        total += len(rows)
        backed += 1
    log("สำรองข้อมูล", f"{backed} ตาราง {total} แถว -> {folder}")
    return folder, total


def backup_rows(table, rows, reason):
    """เก็บแถวที่กำลังจะลบ/แก้ ไว้ในไฟล์ก่อน (กู้คืนได้)"""
    if not rows:
        return
    p = path("backup", "deleted_rows.txt")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(p, "a", encoding="utf-8") as f:
        for r in rows:
            f.write(f"{stamp} | {reason} | {table} | {r}\n")


def _sql_value(v):
    if v is None:
        return "NULL"
    if isinstance(v, (int, float, Decimal)):
        return str(v)
    if isinstance(v, (date, datetime)):
        return f"'{v.isoformat()[:10]}'"
    return "'" + str(v).replace("\\", "\\\\").replace("'", "''") + "'"


def export_dump(db, filename):
    """เขียนไฟล์ .sql ที่มีทั้งโครงตาราง (01_schema + 02_overview_plan) + ข้อมูลทุกตาราง (นำไปรันใน MySQL ได้ทันที)"""
    out = path("output", filename)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    schema = open(path("sql", "01_schema.sql"), encoding="utf-8").read()
    plan_sql_path = path("sql", "02_overview_plan.sql")
    if os.path.exists(plan_sql_path):
        schema += "\n\n" + open(plan_sql_path, encoding="utf-8").read()
    inv_sql_path = path("sql", "30_inv_schema.sql")          # ตารางเมนู Inventory Class
    if os.path.exists(inv_sql_path):
        schema += "\n\n" + open(inv_sql_path, encoding="utf-8").read()
    n = 0
    with open(out, "w", encoding="utf-8") as f:
        f.write("-- dump ฐานข้อมูลระบบวิเคราะห์สุขภาพสินค้า\n")
        f.write(f"-- สร้างเมื่อ {datetime.now():%Y-%m-%d %H:%M}\n")
        f.write("SET NAMES utf8mb4;\nSET FOREIGN_KEY_CHECKS = 0;\n")
        from modules.db import TABLES_CHILD_FIRST
        for t in TABLES_CHILD_FIRST:
            f.write(f"DROP TABLE IF EXISTS {t};\n")
        f.write("\n" + schema + "\n")
        for t in DATA_TABLES:
            if not db.table_exists(t):
                continue
            rows = db.query(f"SELECT * FROM {t}")
            if not rows:
                continue
            cols = ", ".join(rows[0].keys())
            for i in range(0, len(rows), 500):
                chunk = rows[i:i + 500]
                vals = ",\n".join("(" + ", ".join(_sql_value(v) for v in r.values()) + ")" for r in chunk)
                f.write(f"INSERT INTO {t} ({cols}) VALUES\n{vals};\n")
            n += len(rows)
        f.write("SET FOREIGN_KEY_CHECKS = 1;\n")
    log("ส่งออก dump", f"{out} ({n} แถว)")
    return out, n
