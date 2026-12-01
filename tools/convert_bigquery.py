"""
convert_bigquery.py : แปลงไฟล์ที่ดาวน์โหลดจาก BigQuery (sql/bigquery_export.sql) ให้เป็นรูปแบบ data_templates/
แล้ววางไว้ที่ data/import/ พร้อมให้เมนู 9 > 2 นำเข้า

ใช้: python tools/convert_bigquery.py [โฟลเดอร์ไฟล์ดาวน์โหลด · ค่าตั้งต้น data/raw_private/downloads/]
โปรแกรมดูหัวคอลัมน์เองว่าไฟล์ไหนคืออะไร (ชื่อไฟล์จาก BigQuery เป็น job_xxx.csv)

กติกาที่ใช้ (บอกตรง ๆ ว่าข้อไหนเป็นค่าตั้งต้น):
- ตัดสินค้าที่ไม่ใช่สินค้าขายหน้าร้าน: PROJECT (ขายเหมาโครงการ), FREE, PREMIUM GIFT, PAID SAMPLE, OTHER
- แปลงสถานะ: ACTIVE->ACTIVE, JYSK->JYSK, MTO/VENDOR/CUSTOMIZE->ORDER, DISCON->Discontinued
- MCH ที่เป็น 0 หรือ .Not Have MCH -> หมวด "(ไม่ระบุ MCH)"
- ราคา 0 -> ใช้ราคาขายจริงเฉลี่ยต่อชิ้น 12 ด. ล่าสุด
- lead time และ BLF class ไม่มีใน BigQuery -> ใช้ค่าตั้งต้น (2 ด., class B) แก้ทีหลังได้ในเมนู CRUD
- เดือนแรกที่รับเข้า = เดือนแรกที่มียอดขาย (ข้อมูลเริ่ม 2022-01)
- ไม่มีข้อมูลลูกค้า กำไร หรือต้นทุนในไฟล์ใดเลย
"""
import csv
import os
import sys
from collections import Counter, defaultdict

DROP_STATUS = {"PROJECT", "FREE", "PREMIUM GIFT", "PAID SAMPLE", "OTHER"}
STATUS_MAP = {"ACTIVE": "ACTIVE", "JYSK": "JYSK", "MTO": "ORDER", "VENDOR": "ORDER",
              "CUSTOMIZE": "ORDER", "DISCON": "Discontinued"}
NO_MCH = {"0", ".Not Have MCH", ""}
DEFAULT_LEAD, DEFAULT_CLASS = 2, "B"
KINDS = {
    "branch":  {"branch_code", "branch_name", "rows_n"},
    "product": {"product_id", "product_name", "mch", "product_status", "normal_price"},
    "sales":   {"product_id", "ym", "qty", "sales_baht", "project_qty", "bills"},
    "sbranch": {"product_id", "branch_code", "ym", "qty", "sales_baht"},
}


def read(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(folder, name, cols, rows):
    with open(os.path.join(folder, name), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    print(f"  {name:24s} {len(rows):>8,} แถว")


def find_files(src):
    found = {}
    for n in os.listdir(src):
        if not n.lower().endswith(".csv"):
            continue
        with open(os.path.join(src, n), encoding="utf-8-sig") as f:
            head = set(f.readline().strip().split(","))
        for kind, need in KINDS.items():
            if need <= head:
                if kind not in found or os.path.getmtime(os.path.join(src, n)) > os.path.getmtime(found[kind]):
                    found[kind] = os.path.join(src, n)
    miss = set(KINDS) - set(found)
    if miss:
        raise SystemExit(f"ไม่พบไฟล์: {', '.join(sorted(miss))}")
    return found


def main(src, out):
    os.makedirs(out, exist_ok=True)
    f = find_files(src)
    prod, sales, sbr, br = read(f["product"]), read(f["sales"]), read(f["sbranch"]), read(f["branch"])

    keep = {r["product_id"]: r for r in prod if r["product_status"] not in DROP_STATUS}
    dropped = Counter(r["product_status"] for r in prod if r["product_status"] in DROP_STATUS)

    # หมวด: MCH -> รหัส M001.. , MCH1/MCH2 ใช้ค่าที่พบบ่อยที่สุด
    def mch_of(r):
        return "(ไม่ระบุ MCH)" if (r["mch"] or "").strip() in NO_MCH else r["mch"].strip()
    m1, m2 = defaultdict(Counter), defaultdict(Counter)
    for r in keep.values():
        m = mch_of(r)
        m1[m][(r["mch1"] or "(ไม่ระบุ)").strip()] += 1
        m2[m][(r["mch2"] or "(ไม่ระบุ)").strip()] += 1
    code = {m: f"M{i:03d}" for i, m in enumerate(sorted(m1), 1)}
    write(out, "category.csv", ["mch_code", "mch_name", "mch1_name", "mch2_name"],
          [[code[m], m[:100], m1[m].most_common(1)[0][0][:100], m2[m].most_common(1)[0][0][:100]] for m in sorted(m1)])

    write(out, "blf_class.csv", ["blf_class", "buffer_month", "note"],
          [["A", 1.5, "ขายดี สต็อกเผื่อ 1.5 ด."], ["B", 1, "ค่าตั้งต้น (BigQuery ไม่มี BLF class)"], ["C", 0.5, "ขายช้า"]])

    rows = []
    for r in br:
        c, name = r["branch_code"].strip(), r["branch_name"].strip()
        ecom = 1 if "E-COM" in c.upper() else 0
        nodisp = 1 if ecom or c.upper().startswith("KUKA") or "OUT" in c.upper() else 0
        rows.append([c, name, ecom, nodisp])
    write(out, "branch.csv", ["branch_code", "branch_name", "is_ecom", "no_display"], rows)

    # ยอดขาย (เฉพาะสินค้าที่เก็บไว้)
    sales = [r for r in sales if r["product_id"] in keep]
    last = max(r["ym"] for r in sales)
    ly, lm = map(int, last.split("-"))
    cut = f"{ly - 1}-{lm:02d}"          # 12 ด. ล่าสุด
    unit = defaultdict(lambda: [0.0, 0.0])
    for r in sales:
        if r["ym"] > cut:
            unit[r["product_id"]][0] += float(r["sales_baht"] or 0)
            unit[r["product_id"]][1] += float(r["qty"] or 0)

    prow, fixed_price, no_price = [], 0, []
    for pid, r in sorted(keep.items()):
        price = float(r["normal_price"] or 0)
        if price <= 0:
            b, q = unit[pid]
            if q > 0 and b > 0:
                price, fixed_price = round(b / q, 2), fixed_price + 1
            else:
                no_price.append(pid)
                continue
        # สถานะที่ไม่รู้จัก = Other (เดิมปัดเป็น ORDER ทำให้หลุดจากการเตือนของขาดโดยไม่มีใครเห็น)
        prow.append([pid, r["product_name"].strip()[:150], code[mch_of(r)], STATUS_MAP.get(r["product_status"], "Other"),
                     price, DEFAULT_LEAD, DEFAULT_CLASS, "", r["first_ym"]])
    unknown = Counter(r["product_status"] for r in keep.values() if r["product_status"] not in STATUS_MAP)
    if unknown:
        print("  ⚠️ สถานะที่ไม่รู้จัก -> Other: " + ", ".join(f"{k} {n:,}" for k, n in unknown.items()))
    ok = {p[0] for p in prow}
    write(out, "product.csv", ["product_id", "product_name", "mch_code", "status", "price",
                               "lead_time_month", "blf_class", "demand_status", "first_in"], prow)
    write(out, "sales_month.csv", ["product_id", "ym", "qty", "sales_baht", "project_qty",
                                   "normal_price_baht", "promo_qty", "bills"],
          [[r[c] for c in ("product_id", "ym", "qty", "sales_baht", "project_qty",
                           "normal_price_baht", "promo_qty", "bills")] for r in sales if r["product_id"] in ok])
    write(out, "sales_branch_month.csv", ["product_id", "branch_code", "ym", "qty", "sales_baht"],
          [[r[c] for c in ("product_id", "branch_code", "ym", "qty", "sales_baht")]
           for r in sbr if r["product_id"] in ok])

    print(f"\nเดือนล่าสุดในข้อมูล: {last}")
    print(f"ตัดออก (ไม่ใช่สินค้าขายหน้าร้าน): {dict(dropped)}")
    print(f"ราคาป้าย 0 -> ใช้ราคาขายเฉลี่ย 12 ด.: {fixed_price} รายการ | ไม่มีราคาเลย ตัดออก: {len(no_price)} รายการ")
    return {"last": last, "dropped": dropped, "fixed_price": fixed_price, "no_price": len(no_price),
            "products": len(prow), "mch": len(code)}


def publish_private(here):
    """เก็บสำเนาข้อมูลจริง (รูปแบบ template) ไว้ที่ data/raw_private/ ด้วย ให้เมนู 9 > 3 ปิดชื่อได้ภายหลัง"""
    import shutil
    imp, priv = os.path.join(here, "data", "import"), os.path.join(here, "data", "raw_private")
    for n in os.listdir(imp):
        if n.endswith(".csv"):
            shutil.copy2(os.path.join(imp, n), os.path.join(priv, n))


if __name__ == "__main__":
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "data", "raw_private", "downloads")
    main(src, os.path.join(here, "data", "import"))
    publish_private(here)
