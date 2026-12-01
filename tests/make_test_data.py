"""
make_test_data.py : สร้างข้อมูลจำลองไว้ "ทดสอบโค้ด" เท่านั้น

⚠️ ห้ามใช้ข้อมูลนี้ส่งอาจารย์หรือหา insight
   โจทย์ห้ามข้อมูล fake/synthesis ข้อมูลที่ใช้ส่งต้องเป็นยอดจริงของบริษัทที่ปิดชื่อแล้ว (mask_data.py)

เขียนไฟล์ CSV ลง tests/test_import/ ในรูปแบบเดียวกับ data_templates/
"""
import csv
import math
import os
import random

random.seed(42)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_import")
os.makedirs(OUT, exist_ok=True)

START = 2023 * 12 + 10      # 2023-11
LAST = 2026 * 12 + 9        # 2026-10 (เดือนล่าสุดที่จบแล้ว)


def ym(n):
    return f"{n // 12}-{n % 12 + 1:02d}"


def write(name, header, rows):
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


# หมวด: (mch_code, mch_name, mch1, mch2, ราคากลาง, ยอดกลาง/เดือน)
CATS = [
    ("DTC", "Dining Table Ceramic", "Dining Table", "Dining", 32000, 3),
    ("DTW", "Dining Table Wood", "Dining Table", "Dining", 24000, 4),
    ("DTG", "Dining Table Glass", "Dining Table", "Dining", 18000, 3),
    ("DCF", "Dining Chair Fabric", "Dining Chair", "Dining", 4500, 18),
    ("DCL", "Dining Chair Leather", "Dining Chair", "Dining", 6500, 12),
    ("SF3", "Sofa 3 Seater", "Sofa", "Living", 45000, 3),
    ("SFL", "Sofa L-Shape", "Sofa", "Living", 69000, 2),
    ("SFB", "Sofa Bed", "Sofa", "Living", 28000, 3),
    ("CTB", "Coffee Table", "Living Table", "Living", 9000, 6),
    ("STB", "Side Table", "Living Table", "Living", 4500, 8),
    ("TVC", "TV Cabinet", "Living Storage", "Living", 15000, 4),
    ("BED", "Bed Frame", "Bed", "Bedroom", 30000, 3),
    ("MAT", "Mattress", "Bed", "Bedroom", 22000, 5),
    ("WRD", "Wardrobe", "Bedroom Storage", "Bedroom", 26000, 2),
    ("ODS", "Outdoor Set", "Outdoor", "Outdoor", 35000, 2),
    ("ODC", "Outdoor Chair", "Outdoor", "Outdoor", 5500, 7),
]
BRANCHES = [("B01", "สาขา A", 0, 0, 1.6), ("B02", "สาขา B", 0, 0, 1.3), ("B03", "สาขา C", 0, 0, 1.1),
            ("B04", "สาขา D", 0, 0, 1.0), ("B05", "สาขา E", 0, 0, 0.9), ("B06", "สาขา F", 0, 0, 0.8),
            ("B07", "สาขา G", 0, 0, 0.7), ("B08", "สาขา H", 0, 0, 0.6), ("B09", "สาขา I", 0, 0, 0.5),
            ("B10", "สาขา J", 0, 0, 0.5), ("ECM", "E-COM", 1, 1, 0.6), ("OUT", "OUTLET", 0, 1, 0.3)]

write("category.csv", ["mch_code", "mch_name", "mch1_name", "mch2_name"], [c[:4] for c in CATS])
write("blf_class.csv", ["blf_class", "buffer_month", "note"],
      [("A", 1.5, "ขายดี สต็อกเผื่อ 1.5 ด."), ("B", 1, "ขายกลาง"), ("C", 0, "ขายน้อย/สั่งตามออเดอร์")])
write("branch.csv", ["branch_code", "branch_name", "is_ecom", "no_display"], [b[:4] for b in BRANCHES])

products, sales, sbm, stockm, stocknow, disp, rep = [], [], [], [], [], [], []
pid = 0
for code, name, m1, m2, base_price, base_qty in CATS:
    for k in range(random.randint(14, 34)):
        pid += 1
        p = f"T{pid:04d}"
        price = round(base_price * math.exp(random.gauss(0, 0.45)) / 100) * 100
        demand = base_qty * math.exp(random.gauss(0, 0.8)) * (base_price / price) ** 0.6
        first_in = random.choice(range(START - 20, LAST - 1))
        trend = random.gauss(0, 0.025)                      # โต/ลดต่อเดือน
        crash_at = LAST - 2 if random.random() < 0.05 else None
        status = random.choices(["ACTIVE", "JYSK", "ORDER", "Clearance", "Discontinued"],
                                [65, 10, 10, 8, 7])[0]
        lead = random.choice([2, 3, 4, 5])
        blf = "A" if demand > base_qty * 1.3 else ("B" if demand > base_qty * 0.6 else "C")
        products.append((p, f"{name} รุ่นทดสอบ {k + 1}", code, status, price, lead, blf,
                         random.choice(["Normal", "High", "Low"]), ym(max(first_in, START))))
        aff = {b[0]: b[4] * math.exp(random.gauss(0, 0.5)) for b in BRANCHES}
        stock = int(demand * random.uniform(3, 10)) + 2
        dead_from = LAST - random.randint(6, 12) if random.random() < 0.06 else None
        for n in range(max(first_in, START), LAST + 1):
            age = n - first_in
            season = 1 + 0.25 * math.sin((n % 12) / 12 * 2 * math.pi)
            lam = demand * season * math.exp(trend * age)
            if crash_at and n >= crash_at:
                lam *= 0.25
            if dead_from and n >= dead_from:
                lam = 0
            if status in ("Clearance", "Discontinued") and n > LAST - 8:
                lam *= 0.5
            disc = random.choices([0, 0.1, 0.25, 0.4, 0.55], [55, 20, 13, 8, 4])[0]
            lam *= 1 + 1.6 * disc if disc <= 0.35 else 1 + 0.9 * disc
            stockm.append((p, ym(n), stock))
            q = min(stock, int(random.gammavariate(1.5, lam / 1.5))) if lam > 0 else 0
            proj = 0
            if random.random() < 0.03 and stock > 10:
                proj = min(stock - q, random.randint(5, 20))
            q += proj
            stock -= q
            if stock < demand * (lead + 1) and status in ("ACTIVE", "JYSK") and not dead_from:
                eta = n + lead
                qty_in = int(demand * (lead + 4)) + 1
                late = random.choice([0, 0, 15, 30, 45, 75])
                if eta + 1 <= LAST:
                    stock += qty_in
                    rep.append((p, qty_in, f"{ym(n)}-15", f"{ym(n + 1)}-{min(28, 5 + late % 23):02d}"))
                else:
                    rep.append((p, qty_in, f"{ym(eta)}-15", ""))
            if q > 0:
                unit = price * (1 - disc) * random.uniform(0.97, 1.0)
                sales.append((p, ym(n), q, round(q * unit, 2), proj, round(q * price, 2),
                              q if disc > 0 else 0, max(1, q - random.randint(0, q // 3))))
                tot = sum(aff[b] for b in aff)
                left = q - proj
                split = {}
                for b in BRANCHES:
                    bq = int(round(left * aff[b[0]] / tot + random.uniform(-0.4, 0.4)))
                    bq = max(0, min(bq, left))
                    if bq:
                        split[b[0]] = bq
                        left -= bq
                if left > 0:
                    best = max(aff, key=aff.get)
                    split[best] = split.get(best, 0) + left
                for bc, bq in split.items():
                    sbm.append((p, bc, ym(n), bq, round(bq * unit, 2)))
        # ตัวโชว์: ส่วนใหญ่วางสาขาที่ขายดี แต่บางตัววางผิดที่
        nd = random.randint(1, 4)
        ranked = sorted([b for b in BRANCHES if not b[3]], key=lambda b: -aff[b[0]])
        chosen = ranked[:nd] if random.random() < 0.7 else random.sample(ranked, nd)
        for b in chosen:
            disp.append((p, b[0], 1))
        pending = sum(r[1] for r in rep if r[0] == p and r[3] == "")
        stocknow.append((p, max(stock, 0), nd, pending, random.randint(0, 2), "2026-11-28"))

write("product.csv", ["product_id", "product_name", "mch_code", "status", "price", "lead_time_month",
                      "blf_class", "demand_status", "first_in"], products)
write("sales_month.csv", ["product_id", "ym", "qty", "sales_baht", "project_qty", "normal_price_baht",
                          "promo_qty", "bills"], sales)
write("sales_branch_month.csv", ["product_id", "branch_code", "ym", "qty", "sales_baht"], sbm)
write("stock_month.csv", ["product_id", "ym", "stock_begin"], stockm)
write("stock_now.csv", ["product_id", "stock_qty", "display_qty", "repeat_qty", "reserved_qty", "updated_at"],
      stocknow)
write("display_branch.csv", ["product_id", "branch_code", "display_qty"], disp)
write("repeat_order.csv", ["product_id", "order_qty", "first_eta", "received_date"], rep)
print(f"ข้อมูลทดสอบ: {len(products)} สินค้า, {len(sales)} แถวยอดขาย -> {OUT}")
