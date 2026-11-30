"""
mask_data.py : ปิดชื่อข้อมูลจริงก่อนใช้ในโครงงาน (ใช้หลังได้รับอนุญาตจากบริษัทแล้ว)

อ่าน CSV ข้อมูลจริงจาก data/raw_private/  ->  เขียนฉบับปิดชื่อไปที่ data/import/
- รหัสสินค้า -> P0001.. (สลับลำดับ ไม่เรียงตามรหัสจริง)
- ชื่อสินค้า -> "ชื่อหมวด #ลำดับ"
- รหัส/ชื่อสาขา -> B01 / สาขา 01 (E-COM และสาขาที่ไม่วางโชว์ คงประเภทไว้)
- เงินทุกช่อง (ราคา, ยอดขาย, ราคาเต็ม) × ตัวคูณลับ: สัดส่วน อันดับ ส่วนลด % ไม่เปลี่ยน
- ตัวคูณลับไม่ถูกบันทึกลงไฟล์ใด · ตารางเทียบรหัสเก็บใน data/raw_private/ (ห้ามส่ง)
- ถ้าเจอคอลัมน์ต้นทุน/กำไร/ลูกค้า จะตัดทิ้งและแจ้งเตือน
"""
import csv
import getpass
import os
import random

from modules.settings import path
from modules.textlog import log

FORBIDDEN = ["profit", "cost", "fob", "coi", "margin", "customer", "member", "phone", "tel",
             "address", "birth", "email", "so_no", "bill_no", "กำไร", "ต้นทุน", "ลูกค้า"]
MONEY = {"product.csv": ["price"], "sales_month.csv": ["sales_baht", "normal_price_baht"],
         "sales_branch_month.csv": ["sales_baht"]}


def _read(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _write(p, rows, cols):
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def mask(src=None, dst=None, factor=None):
    src = src or path("data", "raw_private")
    dst = dst or path("data", "import")
    os.makedirs(dst, exist_ok=True)
    if factor is None:
        s = os.environ.get("PH_MASK_FACTOR") or getpass.getpass("ตัวคูณลับสำหรับยอดเงิน (เช่น 0.73, ไม่แสดงบนจอ): ")
        factor = float(s)
    from modules.importer import FILES          # อ่านเฉพาะไฟล์ตามรูปแบบ data_templates/ (ไม่แตะไฟล์ดิบใน downloads/)
    known = {name for name, *_ in FILES}
    files = {f: _read(os.path.join(src, f)) for f in os.listdir(src) if f in known}
    if "product.csv" not in files:
        raise ValueError(f"ไม่พบ product.csv ใน {src}")

    warn = []
    for f, rows in files.items():
        if rows:
            bad = [c for c in rows[0] if any(k in c.lower() for k in FORBIDDEN)]
            if bad:
                warn.append(f"{f}: ตัดคอลัมน์ {', '.join(bad)}")
                for r in rows:
                    for c in bad:
                        r.pop(c, None)

    rng = random.Random(int(factor * 1e6) ^ 0x5EED)
    cat = {r["mch_code"]: r["mch_name"] for r in files.get("category.csv", [])}
    ids = [r["product_id"] for r in files["product.csv"]]
    rng.shuffle(ids)
    pmap = {old: f"P{i + 1:04d}" for i, old in enumerate(ids)}
    count_in_cat = {}
    bmap, bname = {}, {}
    for i, r in enumerate(files.get("branch.csv", [])):
        if r.get("is_ecom") == "1":
            bmap[r["branch_code"]], bname[r["branch_code"]] = "ECOM", "E-COM"
        else:
            bmap[r["branch_code"]], bname[r["branch_code"]] = f"B{i + 1:02d}", f"สาขา {i + 1:02d}"

    for f, rows in files.items():
        for r in rows:
            if "product_id" in r:
                r["product_id"] = pmap.get(r["product_id"], r["product_id"])
            if "branch_code" in r and r["branch_code"] in bmap:
                if f == "branch.csv":
                    r["branch_name"] = bname[r["branch_code"]]
                r["branch_code"] = bmap[r["branch_code"]]
            if f == "product.csv":
                c = r["mch_code"]
                count_in_cat[c] = count_in_cat.get(c, 0) + 1
                r["product_name"] = f"{cat.get(c, c)} #{count_in_cat[c]}"
            for col in MONEY.get(f, []):
                if r.get(col) not in (None, ""):
                    r[col] = f"{float(r[col]) * factor:.2f}"
        if rows:
            _write(os.path.join(dst, f), rows, list(rows[0].keys()))

    with open(os.path.join(src, "_mapping_private.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["type", "real", "masked"])
        w.writerows([("product", a, b) for a, b in pmap.items()])
        w.writerows([("branch", a, b) for a, b in bmap.items()])
    log("ปิดชื่อข้อมูล", f"{len(files)} ไฟล์, {len(pmap)} สินค้า, {len(bmap)} สาขา -> {dst}"
        + (f" | {'; '.join(warn)}" if warn else ""))
    return len(files), len(pmap), warn
