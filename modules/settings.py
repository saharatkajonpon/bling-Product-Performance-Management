"""
settings.py : อ่านค่าตั้งจากไฟล์ text (config.txt) และเขียนกลับเมื่อแก้ในเมนู
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "config.txt")


def load_config(path=CONFIG_PATH):
    cfg = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip()
    return cfg


def save_value(key, value, path=CONFIG_PATH):
    """แก้ค่า 1 บรรทัดในไฟล์ config.txt (คงคอมเมนต์เดิมไว้)"""
    lines = open(path, encoding="utf-8").read().splitlines()
    found = False
    for i, line in enumerate(lines):
        s = line.strip()
        if not s.startswith("#") and "=" in s and s.split("=", 1)[0].strip() == key:
            lines[i] = f"{key} = {value}"
            found = True
    if not found:
        lines.append(f"{key} = {value}")
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    CFG[key] = str(value)


CFG = load_config()
# ใช้ฐานข้อมูลอื่นชั่วคราวได้โดยไม่แก้ config.txt (เช่น load_real_private.bat ใช้ product_health_real)
if os.environ.get("PH_DB_NAME"):
    CFG["DB_NAME"] = os.environ["PH_DB_NAME"]


def path(*parts):
    return os.path.join(ROOT, *parts)
