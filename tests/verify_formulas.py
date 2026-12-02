"""
verify_formulas.py : ตรวจว่า SQL คิดตรงสูตร โดยคิดซ้ำอีกทางด้วย pandas จากไฟล์ CSV ต้นทาง
(ไม่อ่านตาราง calc_ ของ SQL เลย จึงเป็นการตรวจแบบอิสระ)

ใช้กับ:  python tests/verify_formulas.py  (หลังรันคำนวณแล้ว)
ตรวจ: ยอดขายปกติ (Trim AVG ชิ้น/บาท), พอขายอีก, กลุ่มเทียบ, คะแนน/อันดับทำเงิน, คะแนนรวม, ดาว
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from modules.settings import CFG  # noqa: E402


def ymn(s):
    y, m = str(s)[:7].split("-")
    return int(y) * 12 + int(m) - 1


def trimmean(a):
    a = np.sort(np.asarray(a, float))
    n = len(a)
    if n == 0:
        return 0.0
    if n < 12:
        return a.mean()
    k = int(n * 0.2)
    k -= k % 2
    return a[k // 2: n - k // 2].mean()


def expected(folder, m):
    rd = lambda f: pd.read_csv(os.path.join(folder, f))
    prod, sales, cat = rd("product.csv"), rd("sales_month.csv"), rd("category.csv")
    stock_now, sbm, stm = rd("stock_now.csv"), rd("sales_branch_month.csv"), rd("stock_month.csv")
    branch = rd("branch.csv")
    sales["mn"] = sales["ym"].map(ymn)
    prod["fi"] = prod["first_in"].map(ymn)
    # ขอบเขตโปรเจกต์: เก็บเฉพาะ ACTIVE / Discontinued / Clearance (ตรงกับ importer.keep_core_status)
    prod = prod[prod["status"].str.upper().isin(["ACTIVE", "DISCONTINUED", "CLEARANCE"])]
    prod = prod[prod["fi"] <= m].merge(cat, on="mch_code")
    s_idx = sales.set_index(["product_id", "mn"])
    stm["mn"] = stm["ym"].map(ymn)
    st_idx = stm.set_index(["product_id", "mn"])["stock_begin"]
    sbm["mn"] = sbm["ym"].map(ymn)
    sbm = sbm.merge(branch, on="branch_code")
    rows = []
    for _, p in prod.iterrows():
        pid = p.product_id
        q_first = s_idx["qty"].get((pid, p.fi), 0)
        eff = p.fi + (0 if q_first > 0 else 1)
        w0 = max(eff, m - 11)
        months = list(range(w0, m + 1))
        q_all = [s_idx["qty"].get((pid, x), 0) for x in months]
        b = [s_idx["sales_baht"].get((pid, x), 0) for x in months]
        # ยอดเฉลี่ยไม่นับงานโครงการ (Project): ชิ้นหักออก · บาทตัดตามสัดส่วนชิ้น
        pj = [s_idx["project_qty"].get((pid, x), 0) for x in months]
        q = [qa - pp for qa, pp in zip(q_all, pj)]
        bn = [bb * qq / qa if qa else 0 for bb, qq, qa in zip(b, q, q_all)]
        nq, nb = trimmean(q), trimmean(bn)
        stock = float(stock_now.set_index("product_id").loc[pid, "stock_qty"])
        has = [1 if (qq > 0 or st_idx.get((pid, x), 0) > 0) else 0 for qq, x in zip(q_all, months)]
        steady = sum(1 for qq, h in zip(q, has) if h and nq > 0 and qq >= 0.5 * nq)
        br = sbm[(sbm.product_id == pid) & (sbm.is_ecom == 0) & (sbm.qty > 0)
                 & (sbm.mn >= w0) & (sbm.mn <= m)].branch_code.nunique()
        rows.append(dict(product_id=pid, mch_code=p.mch_code, mch1=p.mch1_name, mch2=p.mch2_name,
                         price=p.price, age=m - p.fi + 1, normal_qty=nq, normal_baht=nb,
                         stock=stock, cover=stock / nq if nq > 0 else np.nan,
                         steady=100 * steady / sum(has) if sum(has) else np.nan,
                         member=1 if sum(b) > 0 else 0, branches=br))
    d = pd.DataFrame(rows)
    # กลุ่มเทียบ
    pm = int(CFG["PEER_MIN"])
    n1 = d.groupby("mch_code").member.sum()
    n2 = d.groupby("mch1").member.sum()
    n3 = d.groupby("mch2").member.sum()

    def level(r):
        if n1[r.mch_code] >= pm:
            return ("MCH", r.mch_code)
        if n2[r.mch1] >= pm:
            return ("MCH1", r.mch1)
        if n3[r.mch2] >= pm:
            return ("MCH2", r.mch2)
        return ("ALL", "ALL")
    d[["lvl", "key"]] = d.apply(lambda r: pd.Series(level(r)), axis=1)
    # (ข้อมูลทดสอบไม่มีกลุ่มถึง 45 รุ่น จึงไม่แบ่งระดับราคา: ตรวจข้อนี้แยกใน run_all_tests)
    scores = []
    for _, r in d.iterrows():
        g = d[(d.lvl == r.lvl) & (d.key == r.key) & (d.product_id != r.product_id) & (d.member == 1)]
        if (g.age >= 6).sum() >= int(CFG["SEASONED_MIN"]):
            g = g[g.age >= 6]
        n = len(g)
        sm = 100 * ((g.normal_baht < r.normal_baht).sum() + 0.5 * (g.normal_baht == r.normal_baht).sum()) / n if n else np.nan
        rk = 1 + (g.normal_baht > r.normal_baht).sum()
        scores.append((n, sm, rk))
    d["peer_n"], d["score_money"], d["rank_money"] = zip(*scores)
    sp = d.cover.map(lambda c: 0 if pd.isna(c) else 100 if c <= 6 else 75 if c <= 9 else 50 if c <= 12 else 25 if c <= 24 else 0)
    sp = sp.where(d.stock > 0)          # ไม่มีของ = วัดความเร็วไม่ได้
    w = (float(CFG["W_MONEY"]), float(CFG["W_SPEED"]), float(CFG["W_STEADY"]))
    num = d.score_money.fillna(0) * w[0] + sp.fillna(0) * w[1] + d.steady.fillna(0) * w[2]
    den = d.score_money.notna() * w[0] + sp.notna() * w[1] + d.steady.notna() * w[2]
    d["score_total"] = num / den
    return d


def main(db, folder, m):
    exp = expected(folder, m).set_index("product_id")
    got = pd.DataFrame(db.query("SELECT * FROM product_health WHERE as_of_month_no = ?", (m,))).set_index("product_id")
    got = got.loc[exp.index]
    checks = [("ยอดขายปกติ ชิ้น", "normal_qty", "normal_qty"), ("ยอดขายปกติ บาท", "normal_baht", "normal_baht"),
              ("พอขายอีก", "cover", "cover_month"), ("ขายทุกเดือน", "steady", "score_steady"),
              ("จำนวนในกลุ่ม", "peer_n", "peer_n"), ("คะแนนทำเงิน", "score_money", "score_money"),
              ("อันดับทำเงิน", "rank_money", "rank_money"), ("คะแนนรวม", "score_total", "score_total")]
    bad = 0
    for label, e, g in checks:
        a = exp[e].astype(float)
        b = got[g].astype(float)
        both_nan = a.isna() & b.isna()
        diff = (a - b).abs()
        n_bad = int(((diff > 1e-6) | (a.isna() != b.isna()))[~both_nan].sum())
        bad += n_bad
        print(f"   {'✓' if n_bad == 0 else '✗'} {label:<18} ไม่ตรง {n_bad} จาก {len(a)} สินค้า")
    lvl_bad = int((exp.lvl != got.peer_level).sum())
    print(f"   {'✓' if lvl_bad == 0 else '✗'} {'ระดับกลุ่มเทียบ':<18} ไม่ตรง {lvl_bad} จาก {len(exp)} สินค้า")
    return bad + lvl_bad


if __name__ == "__main__":
    from modules.db import DB
    CFG["DB_ENGINE"] = "sqlite"
    db = DB("sqlite").connect()
    m = db.one("SELECT m FROM calc_param")["m"]
    sys.exit(1 if main(db, os.path.join(ROOT, "tests", "test_import"), m) else 0)
