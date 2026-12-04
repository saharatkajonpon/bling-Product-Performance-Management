-- =====================================================================
-- 32_inv_calc.sql : จัดสินค้า 3 ชั้น ด้วย SQL ล้วน (สูตรเดียวกับ MKT dcf.js + กฎรวมกลุ่มเล็ก)
-- อ่านเกณฑ์ทุกตัวจาก inv_setting (แก้ในแอปได้) · ผลเก็บใน inv_result 1 แถว/สินค้า/เดือน
-- ขั้น A ยอดขาย 12 เดือน -> B ยอดปกติ + Demand -> C Class (สะสมยอด) -> D สต็อก + เงิน + action
-- =====================================================================

-- ---------- ขั้น A: ยอดขายรายเดือน 12 เดือนล่าสุด (เดือนที่ไม่มีขาย = 0) ----------
DELETE FROM calc_inv_month;
INSERT INTO calc_inv_month (product_id, month_no, qty, in_avg)
WITH s AS (
    SELECT MAX(CASE WHEN setting_key = 'as_of_month_no' THEN setting_value END) AS as_of FROM inv_setting
)
SELECT p.product_id, c.month_no, COALESCE(sm.qty, 0),
       -- นับในค่าเฉลี่ยตั้งแต่เดือนที่รับเข้า (เดือนแรกนับเฉพาะเมื่อขายได้)
       CASE WHEN c.month_no > p.first_in_month_no THEN 1
            WHEN c.month_no = p.first_in_month_no AND COALESCE(sm.qty, 0) > 0 THEN 1
            ELSE 0 END
FROM product p
JOIN category ct ON ct.mch_code = p.mch_code
CROSS JOIN s
JOIN calendar c ON c.month_no BETWEEN s.as_of - 11 AND s.as_of
LEFT JOIN sales_month sm ON sm.product_id = p.product_id AND sm.month_no = c.month_no
WHERE UPPER(p.status) IN ('ACTIVE', 'DISCONTINUED', 'CLEARANCE');

-- ---------- ขั้น B: อายุสินค้า จำนวนเดือนที่ขายได้ ยอดเฉลี่ย ยอดปกติ (ตัดเดือนผิดปกติ) และความถี่การขาย (demand) ----------
DELETE FROM calc_inv_base;
INSERT INTO calc_inv_base (product_id, mch2, mch1, price_band, speed, age_day, sold_months, avg_qty, trim_qty, demand)
WITH s AS (
    SELECT MAX(CASE WHEN setting_key = 'as_of_month_no' THEN setting_value END) AS as_of,
           MAX(CASE WHEN setting_key = 'trim_pct'       THEN setting_value END) AS trim_pct,
           MAX(CASE WHEN setting_key = 'new_demand_day' THEN setting_value END) AS new_dem,
           MAX(CASE WHEN setting_key = 'fast_healthy'   THEN setting_value END) AS fh,
           MAX(CASE WHEN setting_key = 'fast_regular'   THEN setting_value END) AS fr,
           MAX(CASE WHEN setting_key = 'fast_risky'     THEN setting_value END) AS fk,
           MAX(CASE WHEN setting_key = 'slow_healthy'   THEN setting_value END) AS sh,
           MAX(CASE WHEN setting_key = 'slow_regular'   THEN setting_value END) AS sr,
           MAX(CASE WHEN setting_key = 'slow_risky'     THEN setting_value END) AS sk
    FROM inv_setting
),
m AS (   -- นับเดือนที่ขายได้ใน 12 เดือน + ยอดเฉลี่ยตั้งแต่รับเข้า
    SELECT product_id,
           SUM(CASE WHEN qty > 0 THEN 1 ELSE 0 END) AS sold_months,
           SUM(in_avg) AS n_avg,
           COALESCE(SUM(CASE WHEN in_avg = 1 THEN qty END) / NULLIF(SUM(in_avg), 0), 0) AS avg_qty
    FROM calc_inv_month GROUP BY product_id
),
r AS (   -- เรียงยอดแต่ละเดือนจากน้อยไปมาก เพื่อตัดหัวท้ายออก
    SELECT product_id, qty,
           ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY qty) AS rn,
           COUNT(*)     OVER (PARTITION BY product_id)              AS n
    FROM calc_inv_month WHERE in_avg = 1
),
t AS (   -- Trim AVG: ตัดออกข้างละ FLOOR(n x 20% / 2) เดือน (12 เดือน = ตัดข้างละ 1)
    SELECT r.product_id, AVG(r.qty) AS trim_qty
    FROM r CROSS JOIN s
    WHERE r.rn > FLOOR(r.n * s.trim_pct / 2) AND r.rn <= r.n - FLOOR(r.n * s.trim_pct / 2)
    GROUP BY r.product_id
),
b AS (
    SELECT p.product_id, ct.mch2_name AS mch2, ct.mch1_name AS mch1,
           CASE WHEN g.split_price IS NULL THEN 'n' WHEN p.price >= g.split_price THEN 'High' ELSE 'Low' END AS price_band,
           COALESCE(g.speed, 'Slow') AS speed,
           GREATEST(0, COALESCE(DATEDIFF(LAST_DAY(CONCAT(ca.ym, '-01')), CONCAT(fc.ym, '-01')), 0)) AS age_day,
           m.sold_months, m.avg_qty,
           CASE WHEN m.n_avg >= 12 THEN COALESCE(t.trim_qty, m.avg_qty) ELSE m.avg_qty END AS trim_qty
    FROM product p
    JOIN category ct ON ct.mch_code = p.mch_code
    JOIN m ON m.product_id = p.product_id
    LEFT JOIN t ON t.product_id = p.product_id
    LEFT JOIN inv_group_rule g ON g.mch_code = p.mch_code
    LEFT JOIN calendar fc ON fc.month_no = p.first_in_month_no
    CROSS JOIN s
    JOIN calendar ca ON ca.month_no = s.as_of
)
SELECT b.product_id, b.mch2, b.mch1, b.price_band, b.speed, b.age_day, b.sold_months, b.avg_qty, b.trim_qty,
       CASE WHEN b.age_day <= s.new_dem THEN 'New'
            WHEN b.speed = 'Fast' THEN
                 CASE WHEN b.sold_months >= s.fh THEN 'Healthy' WHEN b.sold_months >= s.fr THEN 'Regular'
                      WHEN b.sold_months >= s.fk THEN 'Risky'   WHEN b.sold_months >= 1    THEN 'Coma' ELSE 'Dead' END
            ELSE CASE WHEN b.sold_months >= s.sh THEN 'Healthy' WHEN b.sold_months >= s.sr THEN 'Regular'
                      WHEN b.sold_months >= s.sk THEN 'Risky'   WHEN b.sold_months >= 1    THEN 'Coma' ELSE 'Dead' END
       END
FROM b CROSS JOIN s;

-- ---------- ขั้น C: Class A/B/C จากยอดสะสมแบบ Pareto เทียบกับสินค้าในกลุ่มเดียวกัน ----------
-- M = ส่วนแบ่งยอดสะสม นับจากตัวขายดีสุดลงมา · M >= 51% = A · >= 21% = B · ที่เหลือ = C
-- กลุ่มเล็ก (สินค้าที่จัดได้ < 10 ตัว) เทียบกับทั้ง MCH1 · ถ้ายังเล็ก เทียบกับทั้ง MCH2
DELETE FROM calc_inv_class;
INSERT INTO calc_inv_class (product_id, m1, m2, m3, n1, n2, ns1, ns2, group_level, class_code, star_code)
WITH s AS (
    SELECT MAX(CASE WHEN setting_key = 'class_a_pct'   THEN setting_value END) / 100 AS a,
           MAX(CASE WHEN setting_key = 'class_b_pct'   THEN setting_value END) / 100 AS b,
           MAX(CASE WHEN setting_key = 'new_class_day' THEN setting_value END)       AS new_cls,
           MAX(CASE WHEN setting_key = 'min_peer'      THEN setting_value END)       AS min_peer
    FROM inv_setting
),
w1 AS (   -- ยอดรวม · ยอดสูงสุด · ยอดสะสมจากตัวนี้ขึ้นไป (3 แบบกลุ่ม)
    SELECT x.*,
           SUM(avg_qty) OVER (PARTITION BY mch2, mch1, price_band) AS tot1,
           MAX(avg_qty) OVER (PARTITION BY mch2, mch1, price_band) AS mx1,
           SUM(avg_qty) OVER (PARTITION BY mch2, mch1, price_band ORDER BY avg_qty, product_id
                              ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING) AS suf1,
           SUM(avg_qty) OVER (PARTITION BY mch2, mch1) AS tot2,
           MAX(avg_qty) OVER (PARTITION BY mch2, mch1) AS mx2,
           SUM(avg_qty) OVER (PARTITION BY mch2, mch1 ORDER BY avg_qty, product_id
                              ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING) AS suf2,
           SUM(avg_qty) OVER (PARTITION BY mch2) AS tot3,
           MAX(avg_qty) OVER (PARTITION BY mch2) AS mx3,
           SUM(avg_qty) OVER (PARTITION BY mch2 ORDER BY avg_qty, product_id
                              ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING) AS suf3,
           CASE WHEN avg_qty > 0 AND age_day > s.new_cls AND demand <> 'Dead' THEN 1 ELSE 0 END AS elig,
           CASE WHEN avg_qty > 0 AND demand <> 'Dead' THEN 1 ELSE 0 END AS elig_star
    FROM calc_inv_base x CROSS JOIN s
),
w2 AS (   -- จำนวนตัวที่ขายเท่ายอดสูงสุด + จำนวนสินค้าที่จัด Class ได้ในแต่ละกลุ่ม
    SELECT w1.*,
           SUM(CASE WHEN avg_qty = mx1 THEN 1 ELSE 0 END) OVER (PARTITION BY mch2, mch1, price_band) AS c1,
           SUM(CASE WHEN avg_qty = mx2 THEN 1 ELSE 0 END) OVER (PARTITION BY mch2, mch1) AS c2,
           SUM(CASE WHEN avg_qty = mx3 THEN 1 ELSE 0 END) OVER (PARTITION BY mch2) AS c3,
           SUM(elig)      OVER (PARTITION BY mch2, mch1, price_band) AS n1,
           SUM(elig)      OVER (PARTITION BY mch2, mch1) AS n2,
           SUM(elig_star) OVER (PARTITION BY mch2, mch1, price_band) AS ns1,
           SUM(elig_star) OVER (PARTITION BY mch2, mch1) AS ns2
    FROM w1
),
w3 AS (   -- M ของแต่ละแบบกลุ่ม (ตัวขายดีสุด = 100% · ไม่มียอด = 0)
    SELECT w2.*,
           CASE WHEN avg_qty = 0 OR tot1 = 0 THEN 0 WHEN avg_qty = mx1 THEN 1
                ELSE (tot1 - suf1 + c1 * mx1) / NULLIF(tot1, 0) END AS m1,
           CASE WHEN avg_qty = 0 OR tot2 = 0 THEN 0 WHEN avg_qty = mx2 THEN 1
                ELSE (tot2 - suf2 + c2 * mx2) / NULLIF(tot2, 0) END AS m2,
           CASE WHEN avg_qty = 0 OR tot3 = 0 THEN 0 WHEN avg_qty = mx3 THEN 1
                ELSE (tot3 - suf3 + c3 * mx3) / NULLIF(tot3, 0) END AS m3
    FROM w2
),
w4 AS (   -- เลือกระดับกลุ่ม: ปกติ / รวมทั้ง MCH1 / รวมทั้ง MCH2
    SELECT w3.*,
           CASE WHEN n1 >= s.min_peer THEN 1 WHEN n2 >= s.min_peer THEN 2 ELSE 3 END AS lvl,
           CASE WHEN ns1 >= s.min_peer THEN 1 WHEN ns2 >= s.min_peer THEN 2 ELSE 3 END AS lvl_star
    FROM w3 CROSS JOIN s
),
w5 AS (
    SELECT w4.*,
           CASE lvl WHEN 1 THEN m1 WHEN 2 THEN m2 ELSE m3 END AS m_use,
           CASE lvl_star WHEN 1 THEN m1 WHEN 2 THEN m2 ELSE m3 END AS m_star
    FROM w4
)
SELECT w5.product_id, w5.m1, w5.m2, w5.m3, w5.n1, w5.n2, w5.ns1, w5.ns2, w5.lvl,
       CASE WHEN w5.age_day <= s.new_cls THEN 'New'
            WHEN w5.demand = 'Dead'      THEN 'Dead'
            WHEN w5.m_use >= s.a         THEN 'A'
            WHEN w5.m_use >= s.b         THEN 'B'
            ELSE 'C' END,
       -- ดาวรุ่ง: สินค้าใหม่ที่ถ้าจัดเทียบตอนนี้จะได้ A หรือ B (ใช้คิดของเผื่อ)
       CASE WHEN w5.age_day <= s.new_cls AND w5.avg_qty > 0 AND w5.demand <> 'Dead' AND w5.m_star >= s.a THEN 'A'
            WHEN w5.age_day <= s.new_cls AND w5.avg_qty > 0 AND w5.demand <> 'Dead' AND w5.m_star >= s.b THEN 'B'
            ELSE '' END
FROM w5 CROSS JOIN s;

-- ---------- ขั้น D: สต็อก ขายได้อีกกี่เดือน สถานะสต็อก เงิน และ action ----------
DELETE FROM inv_result WHERE month_no = (SELECT MAX(CASE WHEN setting_key = 'as_of_month_no' THEN setting_value END) FROM inv_setting);
INSERT INTO inv_result (month_no, product_id, product_status, class_code, inv_status, demand, group_level, sold_months, trim_qty,
                        stock_qty, repeat_qty, cover_month, need_month, lead_month, coi_unit, coi_stock, excess_qty, excess_coi,
                        unit_price_real, unit_profit, lost_baht_month, short_month, profit_lost_fixed, profit_restock, data_check, rule_no)
WITH s AS (
    SELECT MAX(CASE WHEN setting_key = 'as_of_month_no' THEN setting_value END) AS as_of,
           MAX(CASE WHEN setting_key = 'ss_a'           THEN setting_value END) AS ss_a,
           MAX(CASE WHEN setting_key = 'ss_b'           THEN setting_value END) AS ss_b,
           MAX(CASE WHEN setting_key = 'band_month'     THEN setting_value END) AS band,
           MAX(CASE WHEN setting_key = 'lead_default'   THEN setting_value END) AS lead_def
    FROM inv_setting
),
snap AS (   -- มีไฟล์สต็อกของเดือนนี้ไหม (มี = ใช้ไฟล์ · ไม่มี = ใช้สต็อกวันนี้)
    SELECT COUNT(*) AS n FROM inv_stock_month WHERE month_no = (SELECT as_of FROM s)
),
price12 AS (   -- ราคาที่ขายได้จริงเฉลี่ย 12 เดือน (ไม่ใช่ราคาป้าย)
    SELECT sm.product_id, SUM(sm.sales_baht) * 1.0 / NULLIF(SUM(sm.qty), 0) AS unit_price   -- * 1.0 กันหารปัดเศษทิ้ง
    FROM sales_month sm CROSS JOIN s
    WHERE sm.month_no BETWEEN s.as_of - 11 AND s.as_of
    GROUP BY sm.product_id HAVING SUM(sm.qty) > 0
),
x AS (
    SELECT b.product_id, b.demand, b.trim_qty, b.sold_months, k.class_code, k.star_code, k.group_level,
           CASE WHEN UPPER(p.status) = 'ACTIVE' THEN 'ACTIVE' ELSE 'Discontinued' END AS pstat,
           CASE WHEN snap.n > 0 THEN COALESCE(i.stock_qty, 0)  ELSE COALESCE(sn.stock_qty, 0)  END AS stk,
           CASE WHEN snap.n > 0 THEN COALESCE(i.repeat_qty, 0) ELSE COALESCE(sn.repeat_qty, 0) END AS rep,
           CASE WHEN p.lead_time_month > 0 THEN p.lead_time_month ELSE s.lead_def END AS lead_m,
           COALESCE(NULLIF(i.coi_unit, 0), pc.coi) AS coi,
           COALESCE(pr.unit_price, 0) AS price,
           -- ของเผื่อ: A ที่ขายดี/ปกติ (หรือดาวรุ่ง A) 1.5 ด. · B 1 ด. · อื่น ๆ 0
           CASE WHEN (k.class_code = 'New' AND k.star_code = 'A') OR (k.class_code = 'A' AND b.demand IN ('Healthy', 'Regular')) THEN s.ss_a
                WHEN (k.class_code = 'New' AND k.star_code = 'B') OR (k.class_code = 'B' AND b.demand IN ('Healthy', 'Regular')) THEN s.ss_b
                ELSE 0 END AS ss
    FROM calc_inv_base b
    JOIN calc_inv_class k ON k.product_id = b.product_id
    JOIN product p ON p.product_id = b.product_id
    CROSS JOIN s CROSS JOIN snap
    LEFT JOIN inv_stock_month i ON i.product_id = b.product_id AND i.month_no = s.as_of
    LEFT JOIN stock_now sn ON sn.product_id = b.product_id
    LEFT JOIN product_cost pc ON pc.product_id = b.product_id
    LEFT JOIN price12 pr ON pr.product_id = b.product_id
),
y AS (   -- ขายได้อีกกี่เดือน = (สต็อก + ของกำลังมา) / ยอดปกติ
    SELECT x.*, x.stk + x.rep AS avail, x.lead_m + x.ss AS need,
           CASE WHEN x.trim_qty = 0 AND x.stk + x.rep = 0 AND x.pstat = 'Discontinued' THEN 'Inactive'
                WHEN x.trim_qty > 0 THEN 'num'
                WHEN x.pstat = 'ACTIVE' AND x.stk + x.rep = 0 THEN 'Stock Out'
                ELSE 'none' END AS cover_kind,
           CASE WHEN x.trim_qty > 0 THEN (x.stk + x.rep) / NULLIF(x.trim_qty, 0) END AS cover
    FROM x
),
z AS (   -- สถานะสต็อก: ต่ำกว่าที่ต้องมี = ขาด · เกินไม่เกิน 2 ด. = พอดี · มากกว่านั้น = เกิน
    SELECT y.*,
           CASE WHEN cover_kind = 'Inactive' THEN 'Inactive'
                WHEN cover_kind = 'Stock Out' OR (cover_kind = 'num' AND cover < need) THEN 'Stock Out'
                WHEN cover_kind = 'num' AND cover <= need + s.band THEN 'Balanced'
                ELSE 'Over Stock' END AS inv,
           s.band
    FROM y CROSS JOIN s
),
q AS (
    SELECT z.*,
           CASE WHEN inv = 'Over Stock' THEN
                CASE WHEN trim_qty > 0 THEN GREATEST(0, avail - (need + band) * trim_qty) ELSE avail END
                ELSE 0 END AS excess,
           CASE WHEN inv = 'Stock Out' AND pstat = 'ACTIVE' THEN GREATEST(0, lead_m - COALESCE(cover, 0)) ELSE 0 END AS short_m,
           CASE WHEN coi <> 0 AND price <> 0 THEN price - coi END AS uprofit,
           -- action 16 แบบ (ข้อความ คนทำ คนอนุมัติ อยู่ในตาราง inv_action_rule)
           CASE WHEN inv = 'Inactive' THEN 15
                WHEN inv = 'Stock Out' AND pstat = 'Discontinued' THEN CASE WHEN class_code IN ('A', 'B') THEN 16 ELSE 5 END
                WHEN inv = 'Stock Out' THEN CASE class_code WHEN 'A' THEN 1 WHEN 'B' THEN 2 WHEN 'New' THEN 4 ELSE 3 END
                WHEN inv = 'Balanced' AND pstat = 'Discontinued' THEN 8
                WHEN inv = 'Balanced' THEN CASE WHEN class_code IN ('A', 'B') THEN 6 ELSE 7 END
                WHEN pstat = 'Discontinued' THEN CASE WHEN class_code IN ('A', 'B') THEN 14 ELSE 13 END
                ELSE CASE class_code WHEN 'A' THEN 9 WHEN 'B' THEN 9 WHEN 'C' THEN 10 WHEN 'Dead' THEN 11 WHEN 'New' THEN 12 ELSE 10 END
           END AS rule_no
    FROM z
)
SELECT s.as_of, q.product_id, q.pstat, q.class_code, q.inv, q.demand, q.group_level, q.sold_months, q.trim_qty,
       q.stk, q.rep, q.cover, q.need, q.lead_m, q.coi, q.coi * q.stk,
       q.excess, COALESCE(q.coi * q.excess, 0), q.price, q.uprofit,
       CASE WHEN q.inv = 'Stock Out' AND q.stk <= 0 AND q.pstat = 'ACTIVE' THEN q.trim_qty * q.price ELSE 0 END,
       q.short_m,
       COALESCE(q.short_m * q.trim_qty * q.uprofit, 0),
       CASE WHEN q.uprofit IS NOT NULL AND q.short_m > 0 THEN q.trim_qty * q.uprofit ELSE 0 END,
       CASE WHEN q.stk < 0 THEN 'สต็อกติดลบ ต้องตรวจข้อมูล' END,
       q.rule_no
FROM q CROSS JOIN s;
