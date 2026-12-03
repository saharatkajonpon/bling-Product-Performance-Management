"""
insights.py : Data Analytics 4 เรื่อง + แผนทำต่อแบบเรียงลำดับ
ตัวเลขทั้งหมดคิดใน SQL (sql/insights/) · Python ทำแค่จัดหน้า วาดกราฟ และทดสอบทางสถิติที่ SQL ทำไม่ได้

  Insight 1 (สมาชิกคนที่ 1) : เงินจมในของที่ขายไม่ออก -> ระบายตัวไหนก่อน
  Insight 2 (สมาชิกคนที่ 2) : ลดราคาเท่าไหร่ถึงขายเพิ่มจริง -> ใช้ส่วนลดช่วงไหน
  Insight 3 (สมาชิกคนที่ 3) : ตัวโชว์วางถูกสาขาไหม -> ย้ายตัวไหนไปไหน
  Insight 4 (สมาชิกคนที่ 3) : คำแนะนำ ดัน/หยุด ทายถูกจริงไหม (ทดสอบย้อนหลัง) -> เชื่อกฎไหนได้
"""
import csv
import math
import os
import re

from modules import charts, sqlview
from modules.settings import CFG, path
from modules.textlog import log
from modules.importer import no_to_ym
from modules.ui import table, title, section, baht, num, pct


def mb(x):
    """เงินอ่านง่าย: 1 ล้านขึ้นไปแสดงเป็น 'xx.x ล้านบาท'"""
    if x is None:
        return "-"
    x = float(x)
    return f"{x / 1e6:,.1f} ล้านบาท" if abs(x) >= 1e6 else f"{x:,.0f} บาท"


def _sql(name):
    return path("sql", "insights", name)


def _asof(db):
    r = db.one("SELECT m, latest_m FROM calc_param")
    if not r:
        raise ValueError("ยังไม่ได้คำนวณ (เมนู 5)")
    return r["m"], no_to_ym(r["m"])


def save_plan(name, ym, lines, rows=None, headers=None):
    """บันทึกแผนทำต่อเป็นไฟล์ text (+ CSV ถ้ามีรายการ) ใน output/"""
    os.makedirs(path("output"), exist_ok=True)
    p = path("output", f"action_plan_{name}_{ym}.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
        if rows and headers:
            f.write("\n")
            for r in rows:
                f.write(" | ".join(str(r.get(k, "")) for k, _ in headers) + "\n")
    if rows and headers:
        with open(path("output", f"action_plan_{name}_{ym}.csv"), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow([h for _, h in headers])
            for r in rows:
                w.writerow([r.get(k) for k, _ in headers])
    log("บันทึกแผนทำต่อ", p)
    return p


def stock_label(db, ym):
    """ป้ายวันที่ของสต็อก: ใช้วันที่อัปเดตจริงในตาราง stock_now (เช่น สต็อกสิ้นเดือน 2026-09)"""
    r = db.one("SELECT MAX(updated_at) AS d FROM stock_now")
    d = str(r["d"])[:10] if r and r["d"] else ""
    return f"สต็อก ณ {d}" if d else f"สต็อก ณ {ym}"


# ---------------------------------------------------------------------------
def insight1(db, top=10, show_sql=False):
    m, ym = _asof(db)
    title(f"Insight 1 · สินค้าจมโดยไม่รู้ตัว → เคลียร์ตัวไหนก่อน  (ข้อมูลถึง {ym})  — {CFG['MEMBER_1']}")
    groups = db.run_file(_sql("i1_stock_groups.sql"), return_last=True) or []
    lst = db.run_file(_sql("i1_clear_list.sql"), return_last=True) or []
    has_cost = sum(int(g.get("coi_items") or 0) for g in groups) > 0
    fallback_n = sum(int(r.get("used_fallback") or 0) for r in lst) if has_cost else 0
    val_label = "เงินจม (ต้นทุน COI)" if has_cost else "มูลค่าของค้าง (ราคาขายจริง)"
    basis_note = (f"ต้นทุน COI · ไม่มีต้นทุนใช้ราคาขายจริงแทน {fallback_n:,} รายการ" if (has_cost and fallback_n)
                  else "ต้นทุน COI" if has_cost
                  else "ราคาขายจริง · ใช้เป็นตัวแทน (proxy) เนื่องจากต้นทุนเป็นความลับบริษัท")
    total = sum(float(g["stock_value"] or 0) for g in groups)
    stuck = [g for g in groups if g["grp_no"] in (1, 2, 3)]
    stuck_val = sum(float(g["stock_value"] or 0) for g in stuck)
    stuck_pct = 100 * stuck_val / total if total else 0
    n80 = next((int(r["priority_no"]) for r in lst if float(r["cum_pct"] or 0) >= 80), len(lst))
    val80 = sum(float(r["clear_value"] or 0) for r in lst[:n80])
    hidden_n = sum(int(g["hidden_items"] or 0) for g in groups)
    hidden_v = sum(float(g["hidden_value"] or 0) for g in groups)

    section("สรุป")
    print(f"  💰 {val_label} {mb(stuck_val)} = {pct(stuck_pct)} ของมูลค่าสต็อกทั้งหมด"
          f"  ({basis_note} · {stock_label(db, ym)})")
    print(f"  🫥 จมโดยไม่รู้ตัว {hidden_n} ตัว: ได้ 3-5 ดาว (ยอดขายดูดี) แต่ของค้าง มูลค่า {mb(hidden_v)}"
          f" = {pct(100 * hidden_v / stuck_val if stuck_val else 0)} ของ{val_label}")
    print(f"  🎯 ต้องระบาย {len(lst)} รายการ · แค่ {n80} รายการแรก = 80% ของมูลค่าที่ต้องระบาย")
    print(f"  💵 ผลที่คาด: ระบาย {n80} รายการแรก ปลด{val_label}ประมาณ {mb(val80)}")
    section(f"{val_label}แยกตามสถานะ ({basis_note})")
    table(groups, [("grp", "กลุ่ม"), ("items", "รายการ"), ("pcs", "ชิ้น"),
                   ("stock_value", "มูลค่า (บาท)"), ("pct_value", "% ของทั้งหมด")],
          {"pcs": lambda v: num(v, 0), "stock_value": baht, "pct_value": lambda v: pct(v, 1)})

    plan_rows = lst[:top]
    section(f"แผนทำต่อ: ระบาย {top} รายการแรก (เรียงตาม{val_label})")
    hdr = [("priority_no", "ลำดับ"), ("product_id", "รหัส"), ("peer_name", "หมวด"), ("stars", "ดาว"),
           ("hidden", "จมโดยไม่รู้ตัว"), ("clear_qty", "ระบาย (ชิ้น)"), ("cover_month", "พอขายอีก (ด.)"),
           ("method", "วิธี"), ("clear_value", "มูลค่า (บาท)"), ("cum_pct", "สะสม %")]
    short = lambda v: ("ลองลดราคา" if "ลองลดราคา" in str(v) else "ลดราคา" if "ลดราคา" in str(v) and "จัดชุด" not in str(v)
                       else "จัดชุด / ย้ายไปโชว์สาขาอื่น" if "จัดชุด" in str(v) else str(v or "-").replace(" (ชิ้น)", ""))
    table(plan_rows, hdr, {"method": short, "cover_month": lambda v: "ไม่มียอด" if v is None else num(v),
                           "hidden": lambda v: "🫥" if v else "",
                           "clear_value": baht, "cum_pct": lambda v: pct(v, 0),
                           "method": lambda v: (v or "").replace(" (ชิ้น)", "")})

    charts.bar([g["grp"] for g in groups], [float(g["stock_value"] or 0) / 1e6 for g in groups],
               f"{val_label}แยกตามสถานะ (ล้านบาท · ณ {ym})", "ล้านบาท", f"i1_stock_value_{ym}",
               value_fmt="{:,.2f}")
    if lst:
        charts.pareto([float(r["clear_value"] or 0) for r in lst],
                      f"ระบาย {n80} ตัวแรก = 80% ของมูลค่า (ณ {ym})", f"i1_pareto_{ym}")

    lines = [f"Insight 1 · {val_label}ในของที่ขายไม่ออก (ข้อมูลถึง {ym})",
             f"{val_label} {mb(stuck_val)} = {pct(stuck_pct)} ของมูลค่าสต็อก ({basis_note})",
             f"จมโดยไม่รู้ตัว (3-5 ดาว แต่ของค้าง) {hidden_n} ตัว มูลค่า {mb(hidden_v)}",
             "แผนทำต่อ (เรียงลำดับ):",
             f"1. ระบาย {n80} รายการแรกก่อน (= 80% ของมูลค่า) ปลด{val_label}ประมาณ {mb(val80)}",
             "2. สินค้าที่เคยลดราคาแล้วขายเพิ่ม: ใช้ช่วงส่วนลดที่ได้ผลจากแท็บ 'ส่วนลด'",
             "3. สินค้าที่ยังไม่เคยลดลึก: ลองลดราคาจากราคาที่ขายได้ปกติ แล้ววัดผลเดือนต่อไป",
             "   สินค้าที่เคยลดลึกแล้วยอดไม่เพิ่ม: จัดชุด หรือย้ายไปโชว์สาขาอื่น (ดูสาขาที่เหมาะจากแท็บ 'ย้ายตัวโชว์')",
             "4. ทุกตัวในรายการนี้: หยุดสั่งเพิ่ม จนกว่าของที่มีจะเหลือพอขายไม่ถึง 12 เดือน",
             "5. ตัวที่จมโดยไม่รู้ตัว: แจ้งจัดซื้อ เพราะดาวดีอาจทำให้ถูกสั่งซ้ำ ทั้งที่ของยังค้าง"]
    p = save_plan("i1_clear_stock", ym, lines, lst, hdr)
    print(f"\n  📄 บันทึกแผนไว้ที่ {p}")
    if show_sql:
        sqlview.ask_show(["i1_stock_groups.sql", "i1_clear_list.sql"])
    pareto_pts = {}
    for tgt in (60, 80, 90):
        nt = next((int(r["priority_no"]) for r in lst if float(r["cum_pct"] or 0) >= tgt), len(lst))
        vt = sum(float(r["clear_value"] or 0) for r in lst[:nt])
        pareto_pts[tgt] = (nt, vt)
    return dict(stuck_value=stuck_val, stuck_pct=stuck_pct, n_items=len(lst), n80=n80,
                n_groups=sum(int(g["items"]) for g in groups if g["grp_no"] in (1, 2, 3)),
                hidden_n=hidden_n, hidden_value=hidden_v, value80=val80,
                has_cost=has_cost, fallback_n=fallback_n,
                groups=groups, rows=lst, val_label=val_label, basis_note=basis_note,
                pareto_points=pareto_pts)


# ---------------------------------------------------------------------------
def _welch(a, b):
    """t-test แบบ Welch จากค่าเฉลี่ย/SD/n ที่ SQL คิดมาแล้ว (SQL ไม่มีฟังก์ชัน p-value)"""
    from scipy import stats
    (m1, s1, n1), (m2, s2, n2) = a, b
    if not (n1 > 1 and n2 > 1 and s1 and s2):
        return None
    se = math.sqrt(s1 ** 2 / n1 + s2 ** 2 / n2)
    t = (m1 - m2) / se
    df = se ** 4 / ((s1 ** 2 / n1) ** 2 / (n1 - 1) + (s2 ** 2 / n2) ** 2 / (n2 - 1))
    return t, 2 * stats.t.sf(abs(t), df)


def insight2(db, show_sql=False):
    m, ym = _asof(db)
    title(f"Insight 2 · เคลียร์ด้วยส่วนลดเท่าไหร่ถึงได้ผล  (24 ด. ถึง {ym})  — {CFG['MEMBER_2']}")
    rows = db.run_file(_sql("i2_discount.sql"), return_last=True) or []
    if not rows:
        print("  ยังไม่มีข้อมูลพอ")
        return {}
    base = next((r for r in rows if r["band_no"] == 1), None)
    for r in rows:
        r["test"] = None
        if base and r["band_no"] != 1:
            res = _welch((float(r["mean_up_qty"]), float(r["sd_up_qty"] or 0), int(r["months"])),
                         (float(base["mean_up_qty"]), float(base["sd_up_qty"] or 0), int(base["months"])))
            if res:
                r["test"] = "ต่างจริง" if res[1] < 0.05 else "ยังบอกไม่ได้"
                r["p"] = res[1]
    # ช่วงความเชื่อมั่น 95% ของค่าเฉลี่ย = ค่าเฉลี่ย ± 1.96 × SD ÷ √n  (SD และ n มาจาก SQL)
    for r in rows:
        n = int(r["months"] or 0)
        for k in ("qty", "baht"):
            sd = float(r[f"sd_up_{k}"] or 0)
            r[f"ci_{k}"] = 1.96 * sd / math.sqrt(n) if n > 1 else None
            r[f"show_{k}"] = (f"{float(r[f'mean_up_{k}']):.2f} ± {r[f'ci_{k}']:.2f}"
                              if r[f"ci_{k}"] is not None else num(r[f"mean_up_{k}"], 2))
    # เป้าหมายคือเคลียร์ของ: เลือกช่วงที่ขายออกเป็นชิ้นมากที่สุด โดยยอดเงิน "ไม่ลดลงอย่างมีนัยสำคัญ"
    #   ไม่ลดอย่างมีนัย = ขอบบนของช่วงความเชื่อมั่น 95% ของยอดเงิน >= 1.00
    #   ได้เงินน้อยลงจริง = ทั้งช่วงอยู่ต่ำกว่า 1.00
    def upper(r):
        return float(r["mean_up_baht"] or 0) + float(r["ci_baht"] or 0)
    ok = [r for r in rows if r["band_no"] != 1 and upper(r) >= 1]
    best = max(ok, key=lambda r: float(r["mean_up_qty"] or 0)) if ok else None
    bad = [r for r in rows if r["band_no"] != 1 and upper(r) < 1]

    section("สรุป")
    if best:
        print(f"  🏷️ {best['band']} ระบายของได้มากที่สุด: ขายได้ {num(best['mean_up_qty'], 1)} เท่า "
              f"และยอดเงินยังได้ {num(best['mean_up_baht'], 1)} เท่า ของเดือนที่ขายราคาปกติ (ไม่ได้เงินน้อยลง · เฉลี่ย 24 ด.)")
        top_b = max((r for r in rows if r["band_no"] != 1), key=lambda r: float(r["mean_up_baht"] or 0))
        if top_b is not best:
            print(f"  💡 ถ้าอยากได้ยอดเงินมากที่สุด: {top_b['band']} ได้เงิน {num(top_b['mean_up_baht'], 1)} เท่า "
                  f"(ขายได้ {num(top_b['mean_up_qty'], 1)} เท่า)")
    for r in bad:
        print(f"  ⚠️ {r['band']}: ขายได้ {num(r['mean_up_qty'], 2)} เท่า แต่ยอดเงินเหลือ "
              f"{r['show_baht']} เท่า (ได้เงินน้อยลงจริง · ทั้งช่วงต่ำกว่า 1.00 · เฉลี่ย 24 ด.)")
    section("ผลแยกตามช่วงส่วนลด (เทียบกับเดือนราคาปกติของสินค้าเดียวกัน)")
    table(rows, [("band", "ช่วงส่วนลด"), ("months", "เดือน"), ("items", "สินค้า"),
                 ("show_qty", "ขาย (เท่า) ±95%"), ("show_baht", "ยอดเงิน (เท่า) ±95%"),
                 ("median_up_qty", "ขาย ค่ากลาง"),
                 ("pct_up20", "% เดือนที่ขายเพิ่ม >= 20%"), ("test", "เทียบราคาปกติ (t-test)")],
          {"mean_up_qty": lambda v: num(v, 2), "mean_up_baht": lambda v: num(v, 2),
           "median_up_qty": lambda v: num(v, 2),
           "pct_up20": lambda v: pct(v, 0), "test": lambda v: v or "-"})
    print("  * t-test: 'ต่างจริง' = โอกาสที่ผลต่างเกิดจากความบังเอิญน้อยกว่า 5% (p < 0.05)")
    print("  * 1.00 เท่า = เท่ากับเดือนราคาปกติของสินค้าตัวเดียวกัน (ค่าเฉลี่ยของแถวแรกจึงเป็น 1.00 พอดี)")
    print("  * ± = ช่วงความเชื่อมั่น 95%: ค่าจริงน่าจะอยู่ในช่วงนี้ ถ้าช่วงไม่คร่อม 1.00 แปลว่าต่างจากราคาปกติจริง")
    print("  * นับเฉพาะเดือนที่ขายได้ เดือนที่ขายไม่ได้ไม่รู้ราคาขาย จึงไม่นับ")

    labels = [r["band"].replace(" (ราคาปกติ)", "") for r in rows]
    charts.paired_bars(labels, [float(r["mean_up_qty"] or 0) for r in rows],
                       [float(r["mean_up_baht"] or 0) for r in rows],
                       "ขายได้ (เท่า)", "ยอดเงิน (เท่า)",
                       f"ลดราคาแล้วขายเพิ่มกี่เท่า (เฉลี่ย · 24 ด. ถึง {ym})", "เท่าของเดือนราคาปกติ",
                       f"i2_discount_{ym}", value_fmt="{:.2f}")

    n_disc = db.one("SELECT COUNT(*) AS n FROM product_action a JOIN calc_param p ON p.m = a.as_of_month_no "
                    "WHERE a.action_text LIKE 'ระบายด้วยการลดราคา%'")["n"]
    n_bundle = db.one("SELECT COUNT(*) AS n FROM product_action a JOIN calc_param p ON p.m = a.as_of_month_no "
                      "WHERE a.action_text LIKE 'ระบายด้วยการจัดชุด%'")["n"]
    n_try = db.one("SELECT COUNT(*) AS n FROM product_action a JOIN calc_param p ON p.m = a.as_of_month_no "
                   "WHERE a.action_text LIKE 'ระบายด้วยการลองลดราคา%'")["n"]
    # ผลที่คาด: สินค้าที่ต้องระบายด้วยการลดราคา ถ้าใช้ช่วงที่ดีที่สุด แทนช่วงที่ได้เงินน้อยที่สุด
    disc_bands = [r for r in rows if r["band_no"] != 1]
    worst = min(disc_bands, key=lambda r: float(r["mean_up_baht"] or 0)) if disc_bands else None
    base_baht = float(db.one(
        "SELECT COALESCE(SUM(ph.normal_baht), 0) AS b FROM product_action a "
        "JOIN calc_param p ON p.m = a.as_of_month_no "
        "JOIN product_health ph ON ph.as_of_month_no = a.as_of_month_no AND ph.product_id = a.product_id "
        "WHERE a.action_text LIKE 'ระบายด้วยการลดราคา%'")["b"] or 0)
    gain = None
    if best and worst and best is not worst:
        gain = base_baht * (float(best["mean_up_baht"]) - float(worst["mean_up_baht"]))
        print(f"  💵 ผลที่คาด: ของที่ต้องระบายด้วยการลดราคา {n_disc} ตัว ถ้าใช้ {best['band']} แทน {worst['band']}"
              f" ได้ยอดเงินมากกว่าประมาณ {mb(gain)}/เดือน")
    lines = [f"Insight 2 · ลดราคาเท่าไหร่ถึงขายเพิ่มจริง (24 ด. ถึง {ym})"]
    if gain is not None:
        lines.append(f"ผลที่คาด: ใช้ {best['band']} แทน {worst['band']} ได้ยอดเงินมากกว่าประมาณ {mb(gain)}/เดือน")
    lines.append("แผนทำต่อ (เรียงลำดับ):")
    steps = []
    if best:
        steps.append(f"ของที่ต้องระบายและเคยลดแล้วขายเพิ่ม ({n_disc} รายการ): ใช้ส่วนลด "
                     f"{best['band'].replace('ลด ', '')} จากราคาปกติของตัวเอง")
    else:
        steps.append(f"ไม่มีช่วงส่วนลดไหนที่ได้ยอดเงินเท่าราคาปกติ: ลดราคาเฉพาะของที่ต้องระบาย ({n_disc} รายการ)"
                     " และใช้ช่วงที่เสียยอดเงินน้อยที่สุด")
    if bad:
        steps.append("ไม่ใช้ " + ", ".join(r["band"] for r in bad) + " กับสินค้าที่ขายได้ปกติ เพราะได้ยอดเงินน้อยกว่าขายราคาปกติ")
    if n_try:
        steps.append(f"ของที่ต้องระบายแต่ยังไม่เคยลดลึก ({n_try} รายการ): ลองลดราคาจากราคาที่ขายได้ปกติ แล้ววัดผลเดือนต่อไป")
    steps.append(f"ของที่เคยลดลึกแล้วยอดไม่เพิ่ม ({n_bundle} รายการ): ไม่ลดต่อ ให้จัดชุด หรือย้ายไปโชว์สาขาอื่น")
    steps.append("ทุกโปร: วัดผลเทียบราคาปกติของสินค้าตัวนั้นเอง ไม่ใช่ราคาป้าย")
    lines += [f"{i}. {t}" for i, t in enumerate(steps, 1)]
    section("แผนทำต่อ")
    print("  " + "\n  ".join(f"{i}. {t}" for i, t in enumerate(steps, 1)))
    p = save_plan("i2_discount", ym, lines, rows, [("band", "ช่วงส่วนลด"), ("months", "เดือน"),
                                                   ("mean_up_qty", "ขาย(เท่า)"),
                                                   ("mean_up_baht", "ยอดเงิน(เท่า)")])
    print(f"\n  📄 บันทึกแผนไว้ที่ {p}")
    if show_sql:
        sqlview.ask_show(["i2_discount.sql"])
    return dict(best=best["band"] if best else None, rows=rows, n_disc=n_disc, n_try=n_try, n_bundle=n_bundle)


# ---------------------------------------------------------------------------
def insight3(db, top=10, show_sql=False):
    m, ym = _asof(db)
    title(f"Insight 3 · ดันที่สาขาไหน: ตัวโชว์วางถูกสาขาไหม  (12 ด. ถึง {ym})  — {CFG['MEMBER_3']}")
    rows = db.run_file(_sql("i3_display.sql"), return_last=True) or []
    moves = db.run_file(_sql("i3_moves.sql"), return_last=True) or []
    paired = db.run_file(_sql("i3_paired.sql"), return_last=True) or []
    disp = rows[0] if rows else {}
    ratio = None

    # ทดสอบแบบจับคู่ (paired t-test) บน log ของความเหมาะกับสาขา: สินค้าเดียวกัน มีโชว์ vs ไม่มีโชว์
    #   SQL ไม่มีฟังก์ชัน p-value จึงใช้ scipy ส่วนนี้ · อัตราส่วนเฉลี่ย = exp(ค่าเฉลี่ย log)
    test = None
    pairs = [(float(r["fit_disp"]), float(r["fit_nodisp"])) for r in paired
             if r["fit_disp"] is not None and r["fit_nodisp"] is not None]
    if len(pairs) >= 5:
        from scipy import stats
        d = [math.log(a + 0.05) - math.log(b + 0.05) for a, b in pairs]
        t = stats.ttest_1samp(d, 0.0)
        w = stats.wilcoxon(d) if any(d) else None
        mean_d = sum(d) / len(d)
        sd = (sum((x - mean_d) ** 2 for x in d) / (len(d) - 1)) ** 0.5
        ci = 1.96 * sd / math.sqrt(len(d))
        test = dict(n=len(d), lift=math.exp(mean_d), lo=math.exp(mean_d - ci), hi=math.exp(mean_d + ci),
                    p=float(t.pvalue), p_w=float(w.pvalue) if w else None)
    lift = test["lift"] if test and test["p"] < 0.05 and test["lift"] > 1 else None
    # ผลที่คาดต่อการย้าย 1 ตัว (ชิ้น/เดือน) = ได้ที่ปลายทาง − เสียที่ต้นทาง
    #   ปลายทาง: ยอดเดิม × (lift − 1) · ต้นทาง: ยอดเดิม × (1 − 1/lift)
    total_pcs = total_baht = 0.0
    for mv in moves:
        if lift:
            g = float(mv["q_to"] or 0) * (lift - 1) - float(mv["q_from"] or 0) * (1 - 1 / lift)
            mv["gain_pcs"] = g
            mv["gain_baht"] = g * float(mv["unit_baht"] or 0)
            total_pcs += max(g, 0)
            total_baht += max(mv["gain_baht"], 0)
        else:
            mv["gain_pcs"] = mv["gain_baht"] = None

    section("สรุป")
    if test:
        verdict = ("ต่างจริง (p < 0.05)" if test["p"] < 0.05 else "ยังบอกไม่ได้ว่าต่างจริง (p >= 0.05)")
        print(f"  🏬 สินค้าเดียวกัน {test['n']} ตัว: สาขาที่มีตัวโชว์ขายได้ {num(test['lift'], 2)} เท่าของสาขาที่ไม่มี"
              f" (ช่วง 95%: {num(test['lo'], 2)}-{num(test['hi'], 2)} · หักผลขนาดสาขาแล้ว · 12 ด.) → {verdict}")
        fp = lambda x: "< 0.0001" if x < 0.0001 else f"= {x:.4f}"
        print(f"     (ทดสอบทางสถิติ: paired t-test p {fp(test['p'])}" + (f" · Wilcoxon p {fp(test['p_w'])}" if test["p_w"] is not None else "") + ")")
    print(f"  ⚠️ ตัวโชว์ {pct(disp.get('pct_fit_low'))} วางในสาขาที่ไม่เหมาะ (ขายต่ำกว่าค่าเฉลี่ย ×0.8)"
          f" · ย้ายได้ {len(moves)} รายการ")
    print("  * ความเหมาะกับสาขา ×1 = ขายที่สาขานั้นเท่าค่าเฉลี่ย · ×1.2 ขึ้นไป = เหมาะ · ต่ำกว่า ×0.8 = ไม่เหมาะ")
    if lift:
        print(f"  💵 ผลที่คาด: ย้ายตัวโชว์ตามแผน {len(moves)} รายการ ขายเพิ่มประมาณ {num(total_pcs, 0)} ชิ้น/เดือน"
              f" ≈ {mb(total_baht)}/เดือน (ค่าสูงสุดที่เป็นไปได้)")
    else:
        print("  💵 ยังประมาณผลเป็นตัวเลขไม่ได้ เพราะยังพิสูจน์ไม่ได้ว่าตัวโชว์ทำให้ขายเพิ่มจริง → ย้ายแบบทดลองก่อน")
    print("  * ข้อควรรู้: ตัวโชว์มักวางที่สาขาที่ขายดีอยู่แล้ว ผลต่างจึงอาจไม่ได้มาจากตัวโชว์ทั้งหมด"
          " ตัวเลขผลที่คาดจึงเป็นค่าสูงสุด ควรย้ายทดลอง 3 เดือนแล้ววัดผลจริง")
    table(rows[:2], [("grp", "กลุ่ม"), ("pairs", "สินค้า×สาขา"), ("avg_qty_month", "ขาย/เดือน (ชิ้น)"),
                     ("avg_fit", "ความเหมาะ (เฉลี่ย)"), ("pct_fit_low", "% ไม่เหมาะ"),
                     ("pct_fit_high", "% เหมาะ")],
          {"avg_qty_month": lambda v: num(v, 2), "avg_fit": lambda v: "×" + num(v, 2),
           "pct_fit_low": lambda v: pct(v), "pct_fit_high": lambda v: pct(v)})

    hdr = [("priority_no", "ลำดับ"), ("product_id", "รหัส"), ("peer_name", "หมวด"), ("stars", "ดาว"),
           ("action_text", "ย้าย"), ("normal_baht", "ยอดปกติ (บาท/ด.)"), ("gain_pcs", "คาดขายเพิ่ม (ชิ้น/ด.)")]
    section(f"แผนทำต่อ: ย้ายตัวโชว์ {min(top, len(moves))} รายการแรก")
    table(moves[:top], hdr, {"normal_baht": baht, "gain_pcs": lambda v: "-" if v is None else num(v, 1),
                             "action_text": lambda v: re.sub(r"\s*\(x[\d.]+\)", "", str(v or "")).replace("ย้ายตัวโชว์ ", "")})

    if len(rows) >= 2:
        charts.bar(["มีตัวโชว์", "ไม่มีตัวโชว์"],
                   [float(rows[0]["pct_fit_low"] or 0), float(rows[1]["pct_fit_low"] or 0)],
                   f"% สินค้า×สาขา ที่ขายต่ำกว่าค่าเฉลี่ย (×0.8) · 12 ด. ถึง {ym}", "%",
                   f"i3_display_fit_{ym}", value_fmt="{:.0f}%")
    lines = [f"Insight 3 · ดันที่สาขาไหน: ตัวโชว์วางถูกสาขาไหม (12 ด. ถึง {ym})",
             f"ตัวโชว์ {pct(disp.get('pct_fit_low'))} อยู่สาขาที่ไม่เหมาะ"]
    if test:
        lines.append(f"สินค้าเดียวกัน สาขาที่มีโชว์ขายได้ {num(test['lift'], 2)} เท่า (p = {test['p']:.4f})")
    if lift:
        lines.append(f"ผลที่คาด: ขายเพิ่มประมาณ {num(total_pcs, 0)} ชิ้น/เดือน ≈ {mb(total_baht)}/เดือน (ค่าสูงสุด)")
    lines += ["แผนทำต่อ (เรียงลำดับ):",
             f"1. ย้ายตัวโชว์ {len(moves)} รายการ ตามลำดับในตาราง (สินค้าทำเงินมากและต่างกันมากก่อน)",
             "2. เก็บตัวโชว์ของสินค้าที่ 'พิจารณาเลิก' คืนพื้นที่ให้สินค้าที่ดาวสูง",
             "3. ย้ายแล้ว 3 เดือน วัดผลด้วยเมนูนี้อีกครั้ง (ดูว่าสาขาปลายทางขายเพิ่มจริงไหม)"]
    p = save_plan("i3_display_move", ym, lines, moves, hdr)
    print(f"\n  📄 บันทึกแผนไว้ที่ {p}")
    if show_sql:
        sqlview.ask_show(["i3_display.sql", "i3_paired.sql", "i3_moves.sql"])
    return dict(test=test, gain_pcs=total_pcs, ratio=ratio, pct_low=disp.get("pct_fit_low"), moves=len(moves))


# ---------------------------------------------------------------------------
def run_backtest(db, back_from=12, back_to=6):
    """คำนวณย้อนหลังทุกเดือน t = ล่าสุด-12 .. ล่าสุด-6 แล้วกลับมาคำนวณเดือนล่าสุด"""
    from modules.health import run_analysis, latest_month
    latest = latest_month(db)
    first = db.one("SELECT MIN(month_no) AS m FROM sales_month")["m"]
    months = [t for t in range(latest - back_from, latest - back_to + 1) if t - first >= 12]
    for t in months:
        print(f"   ย้อนหลัง: คิดเหมือนอยู่เดือน {no_to_ym(t)} ...")
        run_analysis(db, as_of=t, verbose=False)
    run_analysis(db, verbose=False)
    log("ทดสอบย้อนหลัง", f"{len(months)} เดือน: {no_to_ym(months[0])} - {no_to_ym(months[-1])}" if months else "ข้อมูลไม่พอ")
    return months


def _push_split(rules):
    """บรรทัดแผน: ดันได้ผลเมื่อมีของ (เทียบกฎข้อ 8 กับ 9)"""
    r = {x["rule_no"]: x for x in rules}
    a, b = r.get(8), r.get(9)
    if not a or not b or a["hit_pct"] is None or b["hit_pct"] is None:
        return "2.1 -"
    return (f"2.1 'ดัน' ตอนมีของ ถูก {float(a['hit_pct']) / 10:.0f} ใน 10 แต่ตอนของหมด ถูก {float(b['hit_pct']) / 10:.0f} ใน 10"
            " → ก่อนดันต้องเติมของให้พอก่อน (จัดซื้อทำก่อน การตลาด/VM ทำตาม)")


def insight4(db, show_sql=False):
    m, ym = _asof(db)
    title(f"Insight 4 · คำแนะนำ ดัน/หยุด ทายถูกจริงไหม (ทดสอบย้อนหลัง)  — {CFG['MEMBER_3']}")
    tested = db.one("SELECT COUNT(DISTINCT as_of_month_no) AS n FROM product_health h "
                    "JOIN calc_param p ON h.as_of_month_no <= p.latest_m - 6")["n"]
    if not tested:
        print("  ยังไม่ได้ทดสอบย้อนหลัง: กำลังคำนวณย้อนหลัง 7 เดือน ...")
        run_backtest(db)
    rules = db.run_file(_sql("i4_backtest_rules.sql"), return_last=True) or []
    stars = db.run_file(_sql("i4_backtest_stars.sql"), return_last=True) or []
    months = stars[0]["months_tested"] if stars else 0
    r_val = stars[0]["r_score_vs_next"] if stars else None

    section("สรุป")
    print(f"  🧪 ย้อนไป {months} เดือน ให้กฎตัดสินจากข้อมูลตอนนั้น แล้วดูยอดจริง 6 ด. ถัดไป")
    for r in rules:
        r["in10"] = None if r["hit_pct"] is None else f"{float(r['hit_pct']) / 10:.0f} ใน 10"
        r["use"] = ("-" if r["hit_pct"] is None or not r["n"] else
                    "ใช้เป็นคำแนะนำได้" if float(r["hit_pct"]) >= 50 and float(r["hit_pct"]) > float(r["random_pct"] or 0)
                    else "ให้คนดูก่อน")
    table(rules, [("rule_name", "กฎ"), ("n", "ครั้ง"), ("hit_pct", "ถูก %"), ("in10", "ถูก"),
                  ("random_pct", "เดาสุ่ม %"), ("use", "ใช้อย่างไร")],
          {"hit_pct": lambda v: pct(v), "random_pct": lambda v: pct(v)})
    section("ดาว ณ ตอนนั้น เทียบยอดจริง 6 ด. ถัดไป")
    table(stars, [("stars", "ดาว"), ("n", "ครั้ง"), ("avg_next_qty", "ขาย/เดือน (ชิ้น)"),
                  ("avg_next_baht", "ขาย/เดือน (บาท)"), ("pct_top_half", "% ติดครึ่งบนของกลุ่ม")],
          {"avg_next_qty": lambda v: num(v, 2), "avg_next_baht": baht, "pct_top_half": lambda v: pct(v)})
    if r_val is not None:
        strength = "สูง" if float(r_val) >= 0.5 else "ปานกลาง" if float(r_val) >= 0.3 else "ต่ำ"
        print(f"\n  📈 ความสัมพันธ์ (r) คะแนนรวม กับ อันดับยอดขายจริงในกลุ่ม 6 ด. ถัดไป = {num(r_val, 2)} ({strength})")

    if stars:
        charts.bar([f"{s['stars']} ดาว" for s in stars], [float(s["pct_top_half"] or 0) for s in stars],
                   "% ที่ติดครึ่งบนของกลุ่มใน 6 ด. ถัดไป (ทดสอบย้อนหลัง)", "%", f"i4_stars_{ym}",
                   highlight=len(stars) - 1, value_fmt="{:.0f}%", ref_line=50)
    trust = [r["rule_name"] for r in rules if r["use"] == "ใช้เป็นคำแนะนำได้"]
    check = [r["rule_name"] for r in rules if r["use"] == "ให้คนดูก่อน"]
    lines = [f"Insight 4 · กฎและดาวทายถูกจริงไหม (ทดสอบย้อนหลัง {months} เดือน ถึงข้อมูล {ym})",
             "แผนทำต่อ (เรียงลำดับ):",
             "1. ใช้เป็นคำแนะนำได้: " + ("; ".join(trust) if trust else "-"),
             "2. ให้คนดูก่อน (ทายถูกน้อยกว่าครึ่ง หรือไม่ดีกว่าเดาสุ่ม): " + ("; ".join(check) if check else "-"),
             _push_split(rules),
             "3. ส่งรายการให้ทีมยืนยัน (เห็นด้วย/ไม่เห็นด้วย/เหตุผล) แล้วใช้คำตอบปรับเกณฑ์ใน config.txt",
             "4. ทดสอบซ้ำทุกเดือนเมื่อมีข้อมูลใหม่"]
    section("แผนทำต่อ")
    print("  " + "\n  ".join(lines[1:]))
    p = save_plan("i4_backtest", ym, lines, rules, [("rule_name", "กฎ"), ("n", "ครั้ง"),
                                                   ("hit_pct", "ถูก%"), ("random_pct", "เดาสุ่ม%")])
    print(f"\n  📄 บันทึกแผนไว้ที่ {p}")
    if show_sql:
        sqlview.ask_show(["i4_backtest_rules.sql", "i4_backtest_stars.sql"])
    return dict(rules=rules, stars=stars, r=r_val)


# ---------------------------------------------------------------------------
# Insight เสริม (เลือกโชว์ตอนพรีเซนต์ได้ถ้ามีเวลา)
# ---------------------------------------------------------------------------
def insight5(db, top=10, show_sql=False):
    """ดัน: ยอดที่เสียไปเพราะของขาด"""
    m, ym = _asof(db)
    title(f"Insight 5 · ดันด้วยการมีของ: ยอดที่เสียไปเพราะของขาด  (12 ด. ถึง {ym})  — {CFG['MEMBER_2']}")
    rows = db.run_file(_sql("i5_lost_sales.sql"), return_last=True) or []
    total = sum(float(r["lost_baht"] or 0) for r in rows)
    push = [r for r in rows if r["decision"] == "ดัน"]
    push_val = sum(float(r["lost_baht"] or 0) for r in push)
    still_low = [r for r in rows if r["cover_month"] is not None and r["should_have_month"] is not None
                 and float(r["cover_month"]) < float(r["should_have_month"])]
    section("สรุป")
    print(f"  💸 สินค้าที่ยังขายอยู่ {len(rows)} ตัว เคยของขาด · เสียยอดไปประมาณ {mb(total)} (12 ด.)")
    print(f"  🚀 ในนี้เป็นสินค้า 'ดัน' {len(push)} ตัว = {mb(push_val)}"
          f" ({pct(100 * push_val / total if total else 0)} ของยอดที่เสีย)")
    print(f"  ⚠️ ตอนนี้ยังมีของน้อยกว่าที่ควรมีอยู่ {len(still_low)} ตัว เสี่ยงขาดซ้ำ")
    print("  * ยอดที่เสีย = เดือนที่ต้นเดือนไม่มีของและขายไม่ได้ × ยอดเฉลี่ยตอนมีของ × ราคาปกติ (ประมาณการ)")
    hdr = [("priority_no", "ลำดับ"), ("product_id", "รหัส"), ("peer_name", "หมวด"), ("decision", "คำแนะนำ"),
           ("out_months", "เดือนที่ขาด"), ("lost_qty", "เสีย (ชิ้น)"), ("lost_baht", "เสีย (บาท)"),
           ("cover_month", "พอขายอีก (ด.)"), ("should_have_month", "ควรมี (ด.)")]
    section(f"แผนทำต่อ: {min(top, len(rows))} ตัวที่เสียยอดมากที่สุด")
    table(rows[:top], hdr, {"lost_qty": lambda v: num(v, 0), "lost_baht": baht,
                           "cover_month": lambda v: "ไม่มียอด" if v is None else num(v),
                           "should_have_month": lambda v: num(v)})
    if rows:
        charts.bar([r["product_id"] for r in rows[:top]], [float(r["lost_baht"] or 0) / 1e3 for r in rows[:top]],
                   f"ยอดที่เสียเพราะของขาด (พันบาท · 12 ด. ถึง {ym})", "พันบาท", f"i5_lost_{ym}",
                   highlight=0, value_fmt="{:,.0f}")
    lines = [f"Insight 5 · ยอดที่เสียไปเพราะของขาด (12 ด. ถึง {ym})",
             f"เสียยอดประมาณ {mb(total)} · เป็นสินค้า 'ดัน' {mb(push_val)}",
             "แผนทำต่อ (เรียงลำดับ):",
             f"1. จัดซื้อ: สั่งเพิ่ม {len(still_low)} ตัวที่ของน้อยกว่าควรมีตอนนี้ เริ่มจากตัวที่เสียยอดมากสุด",
             "2. ตั้งจุดสั่งซื้อ = ยอดปกติ × ควรมี (ดูในการ์ดสินค้า) ให้สินค้า 'ดัน' ทุกตัว",
             "3. ตัวที่ขาดบ่อยเพราะโรงงานส่งช้า: เพิ่มของเผื่อ (BLF Class) ใน config"]
    p = save_plan("i5_lost_sales", ym, lines, rows, hdr)
    print(f"\n  📄 บันทึกแผนไว้ที่ {p}")
    if show_sql:
        sqlview.ask_show(["i5_lost_sales.sql"])
    return dict(total=total, n=len(rows), push_val=push_val, rows=rows)


def _ensure_month(db, months_back):
    """มีผลคำนวณของ n เดือนก่อนหรือยัง ถ้ายังให้คำนวณ (แล้วคำนวณเดือนล่าสุดกลับคืน)"""
    from modules.health import run_analysis
    m = db.one("SELECT m FROM calc_param")["m"]
    have = db.one("SELECT COUNT(*) AS n FROM product_health WHERE as_of_month_no = ?", (m - months_back,))["n"]
    if not have:
        print(f"   กำลังคำนวณย้อนหลัง {no_to_ym(m - months_back)} เพื่อเทียบ ...")
        run_analysis(db, as_of=m - months_back, verbose=False)
        run_analysis(db, as_of=m, verbose=False)


def insight6(db, top=10, show_sql=False):
    """สัญญาณเตือน: สินค้าที่หลุดจาก ดัน"""
    m, ym = _asof(db)
    _ensure_month(db, 3)
    title(f"Insight 6 · สัญญาณเตือน: สินค้าที่หลุดจาก 'ดัน'  ({no_to_ym(m - 3)} → {ym})  — {CFG['MEMBER_1']}")
    trans = db.run_file(_sql("i6_transition.sql"), return_last=True) or []
    dropped = db.run_file(_sql("i6_dropped.sql"), return_last=True) or []
    order = ["ดัน", "จับตา", "หยุด", "เคลียร์", "เลิกขายแล้ว"]
    grid = {(r["from_decision"], r["to_decision"]): int(r["n"]) for r in trans}
    froms = [d for d in order if any(k[0] == d for k in grid)]
    tos = [d for d in order if any(k[1] == d for k in grid)]
    section(f"คำแนะนำเปลี่ยนไปอย่างไร (แถว = {no_to_ym(m - 3)} · คอลัมน์ = {ym})")
    table([dict({"from": f}, **{t: grid.get((f, t), 0) for t in tos}) for f in froms],
          [("from", "3 ด. ก่อน \\ ตอนนี้")] + [(t, t) for t in tos])
    was_push = sum(v for (f, _t), v in grid.items() if f == "ดัน")
    stay = grid.get(("ดัน", "ดัน"), 0)
    lost_baht = sum(float(r["baht_before"] or 0) for r in dropped)
    # ทดสอบทางสถิติ Chi-square of independence บนตารางย้ายกลุ่ม (SQL ไม่มีฟังก์ชัน p-value จึงใช้ scipy)
    mat = [[grid.get((f, t), 0) for t in tos] for f in froms]
    chi2_res = None
    if len(froms) >= 2 and len(tos) >= 2:
        nz_rows = [i for i, r in enumerate(mat) if sum(r) > 0]
        nz_cols = [j for j in range(len(tos)) if sum(mat[i][j] for i in nz_rows) > 0]
        if len(nz_rows) >= 2 and len(nz_cols) >= 2:
            from scipy import stats
            sub = [[mat[i][j] for j in nz_cols] for i in nz_rows]
            chi2_v, p_v, dof, _ = stats.chi2_contingency(sub)
            chi2_res = dict(chi2=float(chi2_v), p=float(p_v), dof=int(dof),
                            n=int(sum(sum(r) for r in sub)))
    section("สรุป")
    print(f"  📉 สินค้า 'ดัน' เมื่อ 3 ด. ก่อน {was_push} ตัว · ยังดันอยู่ {stay} ตัว"
          f" ({pct(100 * stay / was_push if was_push else 0)}) · หลุด {len(dropped)} ตัว")
    print(f"  💰 ตัวที่หลุดเคยทำเงินรวม {mb(lost_baht)}/เดือน (ยอดขายปกติ ณ 3 ด. ก่อน)")
    if chi2_res:
        fp = "< 0.0001" if chi2_res["p"] < 0.0001 else f"= {chi2_res['p']:.4f}"
        verdict = "สัมพันธ์กับกลุ่มเดิมอย่างมีนัยสำคัญ (p < 0.05)" if chi2_res["p"] < 0.05 else "ยังไม่พบความสัมพันธ์อย่างมีนัยสำคัญ"
        print(f"  🧪 ทดสอบ Chi-square (n={chi2_res['n']:,}, df={chi2_res['dof']}): χ² = {chi2_res['chi2']:.2f}, p {fp} → {verdict}")
    hdr = [("priority_no", "ลำดับ"), ("product_id", "รหัส"), ("peer_name", "หมวด"),
           ("stars_before", "ดาวเดิม"), ("stars_now", "ดาวตอนนี้"), ("now_decision", "ตอนนี้"),
           ("headline", "เหตุผล"), ("baht_before", "เคยทำเงิน (บาท/ด.)")]
    section(f"แผนทำต่อ: ตรวจ {min(top, len(dropped))} ตัวแรกที่หลุดจาก 'ดัน' (เรียงตามเงินที่เคยทำ)")
    table(dropped[:top], hdr, {"baht_before": baht})
    if froms and tos:
        charts.heatmap(froms, tos, mat,
                       f"ตารางย้ายกลุ่มคำแนะนำ ({no_to_ym(m - 3)} → {ym})",
                       f"i6_transition_{ym}",
                       xlabel=f"คำแนะนำปัจจุบัน ({ym})", ylabel=f"3 เดือนก่อน ({no_to_ym(m - 3)})")
    if dropped:
        charts.bar([r["product_id"] for r in dropped[:top]],
                   [float(r["baht_before"] or 0) / 1e3 for r in dropped[:top]],
                   f"สินค้าที่หลุดจาก 'ดัน' สูงสุด {min(top, len(dropped))} ตัวแรก (พันบาท/ด. · {no_to_ym(m - 3)} → {ym})",
                   "พันบาท/เดือน (ยอดปกติเดิม)", f"i6_dropped_{ym}", highlight=0, value_fmt="{:,.0f}")
    lines = [f"Insight 6 · สินค้าที่หลุดจาก 'ดัน' ({no_to_ym(m - 3)} → {ym})",
             f"หลุด {len(dropped)} จาก {was_push} ตัว · เคยทำเงิน {mb(lost_baht)}/เดือน"]
    if chi2_res:
        fp = "< 0.0001" if chi2_res["p"] < 0.0001 else f"= {chi2_res['p']:.4f}"
        lines.append(f"Chi-square test: chi2 = {chi2_res['chi2']:.2f}, df = {chi2_res['dof']}, p {fp}")
    lines += ["แผนทำต่อ (เรียงลำดับ):",
             "1. การตลาด: ตรวจสาเหตุตัวที่เคยทำเงินมากก่อน (ของขาด? คู่แข่ง? ราคา?) ภายใน 1 เดือน",
             "2. ตัวที่หลุดเพราะของขาด: ส่งให้จัดซื้อ (ดูแท็บ 'ของขาด')",
             "3. ดูตารางนี้ทุกเดือน เพื่อจับสินค้าที่เริ่มตกก่อนจะกลายเป็นของจม"]
    p = save_plan("i6_early_warning", ym, lines, dropped, hdr)
    print(f"\n  📄 บันทึกแผนไว้ที่ {p}")
    if show_sql:
        sqlview.ask_show(["i6_transition.sql", "i6_dropped.sql"])
    return dict(was_push=was_push, stay=stay, dropped=len(dropped),
                froms=froms, tos=tos, grid=grid, rows=dropped, lost_baht=lost_baht,
                chi2=chi2_res, from_ym=no_to_ym(m - 3), to_ym=ym)


def insight7(db, top=10, show_sql=False):
    """ดัน: สินค้าใหม่ดาวรุ่ง"""
    m, ym = _asof(db)
    title(f"Insight 7 · สินค้าใหม่ดาวรุ่ง: ตัวไหนควรดันต่อ  (ข้อมูลถึง {ym})  — {CFG['MEMBER_3']}")
    stars_ = db.run_file(_sql("i7_new_stars.sql"), return_last=True) or []
    tested = db.one("SELECT COUNT(DISTINCT as_of_month_no) AS n FROM product_health h "
                    "JOIN calc_param p ON h.as_of_month_no <= p.latest_m - 6")["n"]
    bt = db.run_file(_sql("i7_backtest.sql"), return_last=True) if tested else None
    bt = bt[0] if bt else None
    need = [r for r in stars_ if r["need_stock"]]
    section("สรุป")
    print(f"  🌱 สินค้าใหม่ (ขายไม่ถึง 6 ด.) ที่ยอดช่วงเปิดตัวอยู่กลุ่มบนของรุ่นที่คล้ายกัน: {len(stars_)} ตัว")
    print("     (เทียบยอดเฉลี่ยเดือนแรก ๆ กับเดือนแรก ๆ ของรุ่นอื่นในกลุ่ม · กลุ่มบน = คะแนน 60+ เส้นเดียวกับทั้งระบบ)")
    print(f"  📦 ในนี้ {len(need)} ตัวมีของน้อยกว่าที่ควรมี → เสี่ยงขาดตอนกำลังขายดี")
    if bt and bt["n_star"]:
        print(f"  🧪 ทดสอบย้อนหลัง: ดาวรุ่ง {bt['n_star']} ครั้ง ติดครึ่งบนของกลุ่มใน 6 ด. ถัดไป "
              f"{pct(bt['hit_pct'])} เทียบสินค้าใหม่ทั้งหมด {pct(bt['random_pct'])} (เดาสุ่ม)")
    else:
        print("  🧪 ยังไม่ได้ทดสอบย้อนหลัง (เมนู Insight › ทดสอบย้อนหลังใหม่)")
    hdr = [("priority_no", "ลำดับ"), ("product_id", "รหัส"), ("peer_name", "หมวด"), ("age_month", "ขายมา (ด.)"),
           ("launch_rank", "ยอดช่วงเปิดตัว"), ("normal_qty", "ขาย/ด. (ชิ้น)"), ("cover_month", "พอขายอีก (ด.)"),
           ("need_stock", "ต้องสั่งเพิ่ม")]
    section(f"แผนทำต่อ: ดันดาวรุ่ง {min(top, len(stars_))} ตัวแรก")
    for r in stars_:
        r["launch_rank"] = f"อันดับ {r['rank_launch']} จาก {int(r['launch_n'] or 0) + 1}"
    table(stars_[:top], hdr, {"normal_qty": lambda v: num(v, 1),
                             "cover_month": lambda v: "ไม่มียอด" if v is None else num(v),
                             "need_stock": lambda v: "📦 ใช่" if v else ""})
    lines = [f"Insight 7 · สินค้าใหม่ดาวรุ่ง (ข้อมูลถึง {ym})", f"ดาวรุ่ง {len(stars_)} ตัว · ของไม่พอ {len(need)} ตัว"]
    if bt and bt["n_star"]:
        lines.append(f"ทดสอบย้อนหลัง: ถูก {pct(bt['hit_pct'])} เทียบเดาสุ่ม {pct(bt['random_pct'])}")
    lines += ["แผนทำต่อ (เรียงลำดับ):",
              f"1. จัดซื้อ: สั่งเพิ่ม {len(need)} ตัวที่ของไม่พอ ก่อนของขาดช่วงขายดี",
              "2. VM: เพิ่มตัวโชว์ดาวรุ่งในสาขาที่เหมาะ (ดูแท็บ 'ย้ายตัวโชว์')",
              "3. การตลาด: ใส่ดาวรุ่งในสื่อ/โปรโมชั่นรอบถัดไป แทนการลดราคา"]
    p = save_plan("i7_new_stars", ym, lines, stars_, hdr)
    print(f"\n  📄 บันทึกแผนไว้ที่ {p}")
    if show_sql:
        sqlview.ask_show(["i7_new_stars.sql", "i7_backtest.sql"])
    return dict(n=len(stars_), need=len(need), bt=bt, rows=stars_)
