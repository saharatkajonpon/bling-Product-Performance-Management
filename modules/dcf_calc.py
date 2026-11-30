"""
คำนวณ Demand / BLF Class / สถานะสต็อก แบบเดียวกับหน้า DC Forecast ในระบบ MKT (dcf.js)
ทำใหม่ทุกครั้งที่โหลดข้อมูล แล้วเก็บผลลงตาราง calc_dcf (1 แถวต่อสินค้า)

ขั้นตอน (ตาม dcf.js)
1) Demand  : อายุสินค้า (วัน) <= 360 -> New
             ไม่งั้นนับเดือนที่มียอดขายใน 12 เดือน แล้วเทียบเกณฑ์
             หมวด Fast: Healthy >= 10, Regular >= 7, Risky >= 4 · หมวด Slow: 7 / 5 / 3 · ขาย 1 เดือนขึ้นไป = Coma · ไม่ขายเลย = Dead
2) Class   : จัดกลุ่ม MCH2 x MCH1 x ระดับราคา (High/Low) เรียงยอดขายเฉลี่ยจากน้อยไปมาก
             สะสมยอดจากตัวที่ขายดีลงมา (M) · M >= 51% = A · M >= 21% = B · ที่เหลือ = C
             อายุ <= 180 วัน = BLF New · Demand = Dead -> BLF Dead
3) สต็อก   : พอขาย (เดือน) = (สต็อก + Repeat ที่รอเข้า) / ยอดขายปกติ (Trim AVG)
             เทียบกับ Lead Time + Safety Stock (A ที่ Healthy/Regular = 1.5 ด., B = 1 ด.)
             น้อยกว่า = Stock Out · เกินไม่เกิน 2 ด. = Balanced · มากกว่านั้น = Over Stock
             ไม่มียอด ไม่มีของ และเลิกขาย/ล้างสต็อก = Inactive
หมายเหตุ: วันที่รับเข้าครั้งแรกในฐานข้อมูลเก็บเป็นเดือน จึงนับอายุจากวันที่ 1 ของเดือนนั้น
"""
import datetime as dt
import math


FS0 = {"bed": "Slow", "chair": "Fast", "children furniture": "Slow", "decoration": "Fast", "dining table": "Slow",
       "lounge chair": "Slow", "bar table": "Fast", "coffee table": "Fast", "console table": "Fast", "desk": "Fast",
       "dressing table": "Slow", "drink trolley": "Fast", "nesting table": "Fast", "nightstand": "Fast",
       "side table": "Fast", "office furniture": "Fast", "outdoor furniture": "Fast", "part": "Slow",
       "recliner": "Slow", "rug": "Slow", "sofa": "Slow", "storage": "Slow", "mattress": "Slow", "bedding": "Slow",
       "j": "Slow"}
PR0 = {"2 seater sofa": 30000, "3 seater sofa": 40000, "bar table": 10500, "barstool": 8200, "coffee table": 20000,
       "console table": 21000, "desk": 22000, "dining chair": 9000, "dining table": 25000, "king-sized bed": 40000,
       "lounge chair": 16000, "nesting table": 15500, "nightstand": 10000, "outdoor chair": 5200,
       "outdoor lounge chair": 6400, "outdoor table": 0, "queen-sized bed": 26000, "recliner": 0,
       "reclining sofa": 24990, "sectional sofa component": 21000, "sectional sofa set": 41500, "shelves": 40000,
       "side table": 9000, "sideboard": 41000, "sofa bed": 40000, "stool & ottoman": 10000, "tv stand": 30000,
       "twin-sized bed": 15000, "wardrobe": 20000}
C = dict(a=51, b=21, new_cls=180, new_dem=360, fast=(10, 7, 4), slow=(7, 5, 3), ss_a=1.5, ss_b=1.0, band=2.0, lead=2.5)

DEM_TH = {"New": "สินค้าใหม่", "Healthy": "ขายดีสม่ำเสมอ", "Regular": "ขายได้ปกติ", "Risky": "เริ่มน่าห่วง",
          "Coma": "แทบไม่ขาย", "Dead": "ไม่มียอดขาย"}
INV_TH = {"Stock Out": "สต็อกขาด", "Balanced": "สต็อกพอดี", "Over Stock": "สต็อกเกิน", "Inactive": "ไม่เคลื่อนไหว"}

DDL = """CREATE TABLE IF NOT EXISTS calc_dcf (
    product_id   VARCHAR(20) NOT NULL PRIMARY KEY,
    as_of_month_no INT NOT NULL,
    age_day      INT,
    fs           VARCHAR(5),
    price_band   VARCHAR(5),
    sold_months  INT NOT NULL,
    avg_qty      DOUBLE NOT NULL,
    trim_qty     DOUBLE NOT NULL,
    demand_calc  VARCHAR(10) NOT NULL,
    class_calc   VARCHAR(15) NOT NULL,
    class_share  DOUBLE,
    rising_star  VARCHAR(1),
    avail_qty    INT NOT NULL,
    cover_calc   DOUBLE,
    need_month   DOUBLE NOT NULL,
    inv_calc     VARCHAR(12) NOT NULL
)"""


def _lc(s):
    return str(s or "").strip().lower()


def fs_of(mch2, mch1, pid):
    return FS0.get(_lc(mch2)) or FS0.get(_lc(mch1)) or FS0.get(_lc(str(pid)[:1])) or "Slow"


def pr_of(mch1, price):
    k = _lc(mch1)
    if k not in PR0:
        return "n"
    return "High" if float(price or 0) >= PR0[k] else "Low"


def dem_of(F, cnt, fs):
    if F <= C["new_dem"]:
        return "New"
    t = C["fast"] if fs == "Fast" else C["slow"]
    return "Healthy" if cnt >= t[0] else "Regular" if cnt >= t[1] else "Risky" if cnt >= t[2] else "Coma" if cnt >= 1 else "Dead"


def trim_mean(a, p=0.2):
    n = len(a)
    if not n:
        return 0.0
    k = math.floor(n * p)
    k -= k % 2
    s = sorted(a)[k // 2: n - k // 2]
    return sum(s) / len(s)


def classify(items, new_cls):
    """items: dict ที่มี pid, mch2, mch1, pr, avg, F, dem -> {pid: (class, M)}"""
    groups = {}
    for o in items:
        groups.setdefault((o["mch2"], o["mch1"], o["pr"]), []).append(o)
    out = {}
    for L in groups.values():
        L.sort(key=lambda o: (o["avg"], o["pid"]))
        I = [o["avg"] for o in L]
        tot, mx, n = sum(I), max(I), len(L)
        K = [0.0] * n
        for i in range(n - 1, -1, -1):
            K[i] = 0 if I[i] == 0 else tot if I[i] == mx else K[i + 1] - I[i]
        for i, o in enumerate(L):
            M = K[i] / tot if tot else 0
            cls = ("BLF New" if o["F"] <= new_cls else "BLF Dead" if o["dem"] == "Dead" else
                   "BLF Class A" if M >= C["a"] / 100 else "BLF Class B" if M >= C["b"] / 100 else "BLF Class C")
            out[o["pid"]] = (cls, M)
    return out


def compute(db, as_of):
    cal = {r["month_no"]: r["ym"] for r in db.query("SELECT month_no, ym FROM calendar")}
    win = list(range(as_of - 11, as_of + 1))
    y, m = map(int, cal[as_of].split("-"))
    end = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1))  # วันสุดท้ายของเดือนข้อมูลล่าสุด
    sales = {}
    for r in db.query("SELECT product_id, month_no, qty FROM sales_month WHERE month_no BETWEEN ? AND ?", (win[0], win[-1])):
        sales.setdefault(r["product_id"], [0.0] * 12)[r["month_no"] - win[0]] += float(r["qty"] or 0)
    prods = db.query(
        "SELECT p.product_id, p.status, p.price, p.lead_time_month, p.first_in_month_no, c.mch1_name, c.mch2_name, "
        "COALESCE(sn.stock_qty, 0) AS stk, COALESCE(sn.repeat_qty, 0) AS rep "
        "FROM product p JOIN category c ON c.mch_code = p.mch_code LEFT JOIN stock_now sn ON sn.product_id = p.product_id")
    items = []
    for p in prods:
        pid = p["product_id"]
        mon = sales.get(pid, [0.0] * 12)
        fi = p["first_in_month_no"]
        fy, fm = map(int, cal[fi].split("-")) if fi in cal else (None, None)
        age = (end - dt.date(fy, fm, 1)).days if fy else None
        F = 0 if age is None or age < 0 else age
        fs = fs_of(p["mch2_name"], p["mch1_name"], pid)
        cnt = sum(1 for v in mon if v > 0)
        dem = dem_of(F, cnt, fs)
        # ยอดเฉลี่ย: นับตั้งแต่เดือนที่รับเข้าครั้งแรก (ถ้าเดือนแรกยังไม่มียอด ข้ามเดือนนั้น)
        idx = [i for i, k in enumerate(win) if fi is None or k >= fi]
        if fi is not None and idx and win[idx[0]] == fi and not mon[idx[0]] > 0:
            idx = idx[1:]
        n = len(idx)
        avg = sum(mon[i] for i in idx) / n if n else 0.0
        trim = trim_mean([mon[i] for i in idx]) if n >= 12 else avg
        items.append(dict(pid=pid, mch2=p["mch2_name"], mch1=p["mch1_name"], pr=pr_of(p["mch1_name"], p["price"]),
                          fs=fs, age=age, F=F, dem=dem, cnt=cnt, avg=avg, trim=trim, st=str(p["status"] or ""),
                          al=int(p["stk"] or 0) + int(p["rep"] or 0), lead=p["lead_time_month"]))
    cl = classify(items, C["new_cls"])
    star_cl = classify([dict(o) for o in items], -1)  # ดาวรุ่ง: สินค้าใหม่ที่ถ้าจัดเทียบตอนนี้จะได้ A หรือ B
    rows = []
    for o in items:
        cls, M = cl[o["pid"]]
        star = {"BLF Class A": "A", "BLF Class B": "B"}.get(star_cl[o["pid"]][0], "") if cls == "BLF New" and o["avg"] > 0 else ""
        X, AL, st = o["trim"], o["al"], o["st"].upper()
        if X == 0 and AL == 0 and st in ("DISCONTINUED", "CLEARANCE"):
            cover = "Inactive"
        elif X > 0:
            cover = AL / X
        elif st == "ACTIVE" and AL == 0:
            cover = "Stock Out"
        else:
            cover = None  # มีของ แต่ไม่มียอดขาย -> พอขายไม่จำกัด
        ss = (C["ss_a"] if (cls == "BLF New" and star == "A") or (cls == "BLF Class A" and o["dem"] in ("Healthy", "Regular")) else
              C["ss_b"] if (cls == "BLF New" and star == "B") or (cls == "BLF Class B" and o["dem"] in ("Healthy", "Regular")) else 0)
        lead = float(o["lead"]) if o["lead"] not in (None, "") and float(o["lead"]) > 0 else C["lead"]
        need = lead + ss
        num = isinstance(cover, float)
        inv = ("Inactive" if cover == "Inactive" else "Stock Out" if cover == "Stock Out" or (num and cover < need) else
               "Balanced" if num and cover <= need + C["band"] else "Over Stock")
        rows.append((o["pid"], as_of, o["age"], o["fs"], o["pr"], o["cnt"], round(o["avg"], 6), round(X, 6), o["dem"], cls,
                     round(M, 6), star, AL, round(cover, 4) if num else None, need, inv))
    return rows


# ---------------- Class ที่ระบบใช้จริง (แทนค่าจากชีต) ----------------
# คำนวณจากยอดขายถึงเดือน as-of ทุกรอบ แล้วเก็บลง calc_class ให้ SQL ขั้น 2 (11_calc_base) ใช้คิดของเผื่อ
# สินค้าที่บริษัทไม่เก็บสต็อกเอง (JYSK, ORDER = สั่งผลิตตามออเดอร์, สถานะที่ไม่รู้จัก) = X ไม่มีคลาส
CLASS_CODE = {"BLF Class A": "A", "BLF Class B": "B", "BLF Class C": "C", "BLF New": "N", "BLF Dead": "D"}
NO_CLASS_STATUS = ("JYSK", "ORDER", "OTHER")
CLASS_DDL = """CREATE TABLE IF NOT EXISTS calc_class (
    product_id     VARCHAR(20) NOT NULL PRIMARY KEY,
    as_of_month_no INT NOT NULL,
    class_calc     VARCHAR(5)  NOT NULL,
    class_sheet    VARCHAR(5)
)"""


def save_class(db, as_of, rows):
    """rows = ผลจาก compute() · เก็บ Class ที่คำนวณได้ (ถ้ารหัสไม่มีในตาราง blf_class ใช้ค่าจากชีตแทน)"""
    db.execute(CLASS_DDL)
    known = {r["blf_class"] for r in db.query("SELECT blf_class FROM blf_class")}
    prod = {r["product_id"]: r for r in db.query("SELECT product_id, status, blf_class FROM product")}
    out = []
    for r in rows:
        p = prod.get(r[0])
        if not p:
            continue
        st = str(p["status"] or "").upper()
        code = "X" if st in NO_CLASS_STATUS else CLASS_CODE.get(r[9], "C")
        if code not in known:
            code = p["blf_class"]
        out.append((r[0], as_of, code, p["blf_class"]))
    db.execute("DELETE FROM calc_class")
    db.executemany("INSERT INTO calc_class (product_id, as_of_month_no, class_calc, class_sheet) VALUES (?,?,?,?)", out)
    return len(out)


def run(db, as_of, rows=None):
    db.execute(DDL)
    rows = rows if rows is not None else compute(db, as_of)
    db.execute("DELETE FROM calc_dcf")
    db.executemany("INSERT INTO calc_dcf VALUES (" + ",".join(["?"] * 16) + ")", rows)
    return len(rows)


def get(db, pid):
    try:
        return db.one("SELECT * FROM calc_dcf WHERE product_id = ?", (pid,))
    except Exception:
        return None
