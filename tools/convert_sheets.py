"""
convert_sheets.py : แปลงไฟล์ที่ดาวน์โหลดจาก Google Sheet 2 ไฟล์ ให้เป็นรูปแบบ data_templates/
  1) "Stock ใน Report Inventory Dashboard - ชีต1.csv"  -> stock_month, stock_now, display_branch
                                                         + อัปเดตสถานะ Clearance และ BLF class ใน product.csv
  2) "PRODUCTS REPEAT BLF - Repeat Pur.csv"            -> repeat_order, repeat_qty ใน stock_now

ต้องรัน tools/convert_bigquery.py ก่อน (ใช้ product.csv / branch.csv ที่ได้จากขั้นนั้น)
ใช้: python tools/convert_sheets.py [โฟลเดอร์ไฟล์ดาวน์โหลด · ค่าตั้งต้น data/raw_private/downloads/]

ความปลอดภัย: อ่านเฉพาะคอลัมน์ที่ใช้ ไม่แตะคอลัมน์ต้นทุน (COI, COI_TOTAL_STOCK, COI_STOCK, FOB/Unit)

กติกา:
- แถวในชีตสต็อก = สต็อกคงเหลือ (Remaining) ณ สิ้นเดือนในช่อง month -> เป็น "สต็อกต้นเดือน" ของเดือนถัดไป
- เดือนล่าสุดในชีต = สต็อกวันนี้ (stock_now) และตัวโชว์รายสาขา (ไม่นับคอลัมน์ HUB, "KU BTK" = KUKA BTK)
- สถานะในชีตเดือนล่าสุดเป็น Clearance / Discontinued -> ใช้สถานะนี้แทนของ BigQuery
- BLF Class A/B/C/Dead/New -> A/B/C/D/N, ที่ไม่มีคลาส (JYSK, MTO, VENDOR ฯลฯ) -> X
- Repeat: ยังไม่รับเข้าคลัง = รอเข้า (repeat_qty), ยกเลิก = ไม่นับ
  วัน ETA เขียนแบบ "ปลาย. กย.26" -> ต้น=5, กลาง=15, ปลาย=25 ของเดือนนั้น
"""
import csv
import os
import re
import sys
from collections import defaultdict
from datetime import date

EN = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
TH = {"มค": 1, "กพ": 2, "มีค": 3, "เมย": 4, "พค": 5, "มิย": 6, "กค": 7, "สค": 8, "กย": 9, "ตค": 10, "พย": 11, "ธค": 12}
PART = {"ต้น": 5, "กลาง": 15, "ปลาย": 25}
CLASS = {"BLF CLASS A": "A", "BLF CLASS B": "B", "BLF CLASS C": "C", "BLF DEAD": "D", "BLF NEW": "N"}
BLF_ROWS = [["A", 1.5, "ขายดี สต็อกเผื่อ 1.5 ด."], ["B", 1, "ขายกลาง สต็อกเผื่อ 1 ด."],
            ["C", 0.5, "ขายช้า สต็อกเผื่อ 0.5 ด."], ["D", 0, "BLF Dead ไม่เผื่อ"],
            ["N", 1, "BLF New สินค้าใหม่ เผื่อ 1 ด."], ["X", 1, "ไม่มีคลาส BLF (JYSK/MTO/VENDOR) ค่าตั้งต้น 1 ด."]]


def num(v):
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def month_key(v):
    m = re.match(r"\s*([A-Za-z]+)\.?\s*(\d{4})", str(v or ""))
    if m and m[1][:3].lower() in EN:
        return f"{m[2]}-{EN[m[1][:3].lower()]:02d}"
    return None


def next_ym(ym):
    y, m = map(int, ym.split("-"))
    return f"{y + (m == 12)}-{m % 12 + 1:02d}"


def th_date(v):
    """ '19/06/2026' หรือ 'ปลาย. กย.26' -> 'YYYY-MM-DD' (อ่านไม่ได้ = None) """
    s = str(v or "").strip()
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        y = int(m[3]) - (543 if int(m[3]) > 2400 else 0)
        try:
            return date(y, int(m[2]), int(m[1])).isoformat()
        except ValueError:
            return None
    t = s.replace(".", "").replace(" ", "")
    m = re.match(r"(ต้น|กลาง|ปลาย)?([ก-๙]+?)(\d{2,4})$", t)
    if m and m[2] in TH:
        y = int(m[3])
        if y < 100:                                   # ปี 2 หลัก: 26 = ค.ศ. 2026, 69 = พ.ศ. 2569
            y = 2000 + y if y <= 40 else 2500 + y - 543
        elif y > 2400:
            y -= 543
        return date(y, TH[m[2]], PART.get(m[1] or "กลาง", 15)).isoformat()
    return None


def read_csv(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def write(folder, name, cols, rows):
    with open(os.path.join(folder, name), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    print(f"  {name:24s} {len(rows):>8,} แถว")


def find(src, word):
    for n in sorted(os.listdir(src)):
        if word.lower() in n.lower() and n.lower().endswith(".csv"):
            return os.path.join(src, n)
    raise SystemExit(f"ไม่พบไฟล์ที่ชื่อมีคำว่า '{word}' ใน {src}")


def main(src, out):
    with open(os.path.join(out, "product.csv"), encoding="utf-8") as f:
        prod = list(csv.DictReader(f))
    with open(os.path.join(out, "branch.csv"), encoding="utf-8") as f:
        branches = {r["branch_code"] for r in csv.DictReader(f)}
    ids = {r["product_id"] for r in prod}

    # ---------- 1) สต็อก ----------
    rows = read_csv(find(src, "Inventory Dashboard"))
    head = [re.sub(r"\s+", " ", h).strip() for h in rows[0]]
    H = {h.upper(): i for i, h in reversed(list(enumerate(head)))}
    need = ["INTERNAL REF", "REMAINING", "RESERVED", "MONTH", "MONTH_RUN", "STATUS", "CLASS"]
    miss = [c for c in need if c not in H]
    if miss:
        raise SystemExit(f"ชีตสต็อกไม่มีคอลัมน์: {miss}")
    # คอลัมน์ตัวโชว์รายสาขา: ระหว่าง Sap Code กับ SHOW TOTAL ไม่เอา HUB (+ BTRY ที่อยู่ท้ายสุด)
    bcols = []
    for i, h in enumerate(head):
        code = h.upper().replace("KU BTK", "KUKA BTK")
        inside = H["SAP CODE"] < i < H["SHOW TOTAL"] or code == "BTRY"
        if inside and "HUB" not in code and code in branches:
            bcols.append((i, code))

    best = {}                                     # (id, ym) -> (month_run, row)
    for r in rows[1:]:
        pid = r[H["INTERNAL REF"]].strip().upper()
        ym = month_key(r[H["MONTH"]])
        if not pid or not ym or pid not in ids:
            continue
        run = r[H["MONTH_RUN"]].strip()
        if (pid, ym) not in best or run >= best[(pid, ym)][0]:
            best[(pid, ym)] = (run, r)
    last = max(ym for _p, ym in best)
    stock_month = [[pid, next_ym(ym), max(0, int(num(r[H["REMAINING"]])))]
                   for (pid, ym), (_run, r) in sorted(best.items())]

    now, disp, status, klass = {}, [], {}, {}
    for (pid, ym), (run, r) in best.items():
        if ym != last:
            continue
        per = defaultdict(int)
        for i, code in bcols:
            q = int(num(r[i]))
            if q > 0:
                per[code] += q
        disp += [[pid, b, q] for b, q in sorted(per.items())]
        upd = f"{run[:4]}-{run[4:6]}-{run[6:8]}" if len(run) >= 8 else ""
        now[pid] = [max(0, int(num(r[H["REMAINING"]]))), sum(per.values()), 0,
                    max(0, int(num(r[H["RESERVED"]]))), upd]
        status[pid] = r[H["STATUS"]].strip()
        klass[pid] = CLASS.get(r[H["CLASS"]].strip().upper(), "X")

    # ---------- 2) Repeat ----------
    rr = read_csv(find(src, "REPEAT"))
    hr = next(i for i in range(10) if any(c.strip().upper() == "ODOO CODE" for c in rr[i]))
    h2 = [re.sub(r"\s+", "", c) for c in rr[hr]]
    col = lambda f: next(i for i, c in enumerate(h2) if f(c))
    cRef = col(lambda c: c.upper() == "ODOOCODE")
    cOrd = col(lambda c: "ชิ้นที่สั่ง" in c)
    cIn = col(lambda c: "จำนวนรับเข้า" in c)
    cSt = col(lambda c: c == "สถานะ")
    cRv = col(lambda c: "วัน" in c and "รับเข้า" in c and "จำนวน" not in c)
    cEta = col(lambda c: "(ETA)" in c.upper())
    rep, waiting, no_eta = [], defaultdict(int), 0
    for r in rr[hr + 1:]:
        if len(r) <= max(cRef, cOrd, cIn, cSt, cRv, cEta):
            continue
        pid, st = r[cRef].strip().upper(), r[cSt].strip()
        if pid not in ids or st == "ยกเลิก" or not st:
            continue
        ordq, got = int(num(r[cOrd])), int(num(r[cIn]))
        if st == "ยังไม่รับเข้าคลัง":
            waiting[pid] += max(0, ordq - got)
        eta, rv = th_date(r[cEta]), th_date(r[cRv]) if st != "ยังไม่รับเข้าคลัง" else None
        if not eta:
            no_eta += 1
            continue
        rep.append([pid, ordq, eta, rv or ""])
    for pid, q in waiting.items():
        now.setdefault(pid, [0, 0, 0, 0, ""])[2] = q

    # ---------- เขียนไฟล์ ----------
    n_clear = n_disc = 0
    for p in prod:
        st = status.get(p["product_id"], "")
        if st == "Clearance" and p["status"] != "Clearance":
            p["status"], n_clear = "Clearance", n_clear + 1
        elif st == "Discontinued" and p["status"] != "Discontinued":
            p["status"], n_disc = "Discontinued", n_disc + 1
        p["blf_class"] = klass.get(p["product_id"], "X")
    write(out, "product.csv", list(prod[0].keys()), [list(p.values()) for p in prod])
    write(out, "blf_class.csv", ["blf_class", "buffer_month", "note"], BLF_ROWS)
    write(out, "stock_month.csv", ["product_id", "ym", "stock_begin"], stock_month)
    write(out, "stock_now.csv", ["product_id", "stock_qty", "display_qty", "repeat_qty", "reserved_qty", "updated_at"],
          [[k] + v for k, v in sorted(now.items())])
    write(out, "display_branch.csv", ["product_id", "branch_code", "display_qty"], disp)
    write(out, "repeat_order.csv", ["product_id", "order_qty", "first_eta", "received_date"], rep)
    print(f"\nสต็อกล่าสุดในชีต = สิ้นเดือน {last} (ใช้เป็นสต็อกวันนี้)")
    print(f"เปลี่ยนสถานะตามชีตสต็อก: Clearance {n_clear} · Discontinued {n_disc}")
    print(f"Repeat: {len(rep):,} รอบ · รอเข้า {len(waiting):,} รหัส · อ่านวัน ETA ไม่ได้ {no_eta} แถว")
    return {"last": last, "clear": n_clear, "disc": n_disc, "repeat": len(rep), "no_eta": no_eta}


def publish_private(here, src=None):
    """เก็บสำเนาข้อมูลจริง (รูปแบบ template) ไว้ที่ data/raw_private/ ด้วย ให้เมนู 9 > 3 ปิดชื่อได้ภายหลัง"""
    import shutil
    imp, priv = src or os.path.join(here, "data", "import"), os.path.join(here, "data", "raw_private")
    for n in os.listdir(imp):
        if n.endswith(".csv"):
            shutil.copy2(os.path.join(imp, n), os.path.join(priv, n))


if __name__ == "__main__":
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "data", "raw_private", "downloads")
    main(src, os.path.join(here, "data", "import"))
    publish_private(here)
