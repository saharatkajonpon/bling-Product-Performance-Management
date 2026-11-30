-- =====================================================================
-- Insight 2: ลดราคาเท่าไหร่ถึงขายเพิ่มจริง · 24 ด. ล่าสุด
-- ส่วนลด = เทียบราคาปกติของตัวเอง (ไม่ใช่ราคาป้าย เพราะร้านมีโปรเกือบตลอด)
-- ขายเพิ่ม (เท่า) = ยอดเดือนนั้น ÷ ยอดเฉลี่ยของสินค้าเดียวกันในเดือนที่ลด < 10%
--   ค่าเฉลี่ยของกลุ่ม "ลด < 10%" จึงเท่ากับ 1.00 พอดี = เส้นฐานไว้เทียบ
--   นับเฉพาะเดือนที่ขายได้ทั้งสองฝั่ง และสินค้าที่มีเดือนราคาปกติ >= 3 เดือน
--   ไม่นับสินค้าเลิกขาย (ระบายด้วยราคาพิเศษ จะทำให้ผลเพี้ยน)
-- =====================================================================
WITH mm AS (
    SELECT cm.product_id, cm.month_no, cm.qty, cm.baht,
           1 - (cm.baht / NULLIF(cm.qty, 0)) / NULLIF(b.own_price, 0) AS disc
    FROM calc_month cm
    JOIN calc_base b ON b.product_id = cm.product_id
    WHERE cm.qty > 0 AND b.own_price IS NOT NULL AND b.is_ended = 0
),
base AS (
    SELECT product_id, AVG(qty) AS bq, AVG(baht) AS bb
    FROM mm WHERE disc < 0.10
    GROUP BY product_id
    HAVING COUNT(*) >= 3
),
x AS (
    SELECT mm.product_id,
           CASE WHEN disc < 0.10 THEN 1 WHEN disc < 0.20 THEN 2 WHEN disc < 0.35 THEN 3
                WHEN disc < 0.50 THEN 4 ELSE 5 END AS band_no,
           mm.qty / NULLIF(base.bq, 0)  AS up_q,
           mm.baht / NULLIF(base.bb, 0) AS up_b
    FROM mm JOIN base ON base.product_id = mm.product_id
),
rq AS (
    SELECT band_no, up_q, up_b,
           ROW_NUMBER() OVER (PARTITION BY band_no ORDER BY up_q) AS r1,
           ROW_NUMBER() OVER (PARTITION BY band_no ORDER BY up_b) AS r2,
           COUNT(*)     OVER (PARTITION BY band_no) AS c
    FROM x
),
med AS (
    SELECT band_no,
           AVG(CASE WHEN r1 = FLOOR((c + 1) / 2) OR r1 = FLOOR((c + 2) / 2) THEN up_q END) AS med_q,
           AVG(CASE WHEN r2 = FLOOR((c + 1) / 2) OR r2 = FLOOR((c + 2) / 2) THEN up_b END) AS med_b
    FROM rq GROUP BY band_no
)
SELECT x.band_no,
       CASE x.band_no WHEN 1 THEN 'ลด < 10% (ราคาปกติ)' WHEN 2 THEN 'ลด 10-20%'
                      WHEN 3 THEN 'ลด 20-35%' WHEN 4 THEN 'ลด 35-50%' ELSE 'ลด 50% ขึ้นไป' END AS band,
       COUNT(*) AS months,
       COUNT(DISTINCT x.product_id) AS items,
       MAX(med.med_q) AS median_up_qty,
       AVG(x.up_q) AS mean_up_qty,
       STDDEV_SAMP(x.up_q) AS sd_up_qty,
       MAX(med.med_b) AS median_up_baht,
       AVG(x.up_b) AS mean_up_baht,
       STDDEV_SAMP(x.up_b) AS sd_up_baht,
       100.0 * AVG(CASE WHEN x.up_q >= 1.2 THEN 1 ELSE 0 END) AS pct_up20
FROM x JOIN med ON med.band_no = x.band_no
GROUP BY x.band_no
ORDER BY x.band_no;
