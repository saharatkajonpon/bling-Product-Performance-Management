-- =====================================================================
-- Insight 4 (ข): ดาวทายยอดขายอีก 6 เดือนข้างหน้าได้ไหม
-- ต่อดาวแต่ละระดับ: ยอดเฉลี่ย 6 ด. ถัดไป และ % ที่ติดครึ่งบนของกลุ่ม
-- พร้อมค่าสหสัมพันธ์ (correlation, r) ระหว่างคะแนนรวม กับ อันดับยอดขายจริงในกลุ่ม 6 ด. ถัดไป
--   r ใกล้ 1 = คะแนนสูง ขายดีจริง · r ใกล้ 0 = ไม่เกี่ยวกัน
-- =====================================================================
WITH
ph AS (
    SELECT h.*
    FROM product_health h
    JOIN calc_param p ON h.as_of_month_no <= p.latest_m - 6
    WHERE h.keep_selling <> 'เลิกขายแล้ว'
),
nx AS (
    SELECT ph.as_of_month_no AS t, ph.product_id,
           COALESCE(SUM(s.qty), 0) / 6.0 AS next_qty,
           COALESCE(SUM(s.sales_baht), 0) / 6.0 AS next_baht
    FROM ph
    LEFT JOIN sales_month s ON s.product_id = ph.product_id
                           AND s.month_no BETWEEN ph.as_of_month_no + 1 AND ph.as_of_month_no + 6
    GROUP BY ph.as_of_month_no, ph.product_id
),
r AS (
    SELECT ph.as_of_month_no AS t, ph.product_id, ph.stars, ph.score_total,
           nx.next_qty, nx.next_baht,
           RANK()   OVER (PARTITION BY ph.as_of_month_no, ph.peer_level, ph.peer_key, ph.price_tier
                          ORDER BY nx.next_baht) AS rk_low,
           RANK()   OVER (PARTITION BY ph.as_of_month_no, ph.peer_level, ph.peer_key, ph.price_tier
                          ORDER BY nx.next_baht DESC) AS rk,
           COUNT(*) OVER (PARTITION BY ph.as_of_month_no, ph.peer_level, ph.peer_key, ph.price_tier) AS cnt
    FROM ph
    JOIN nx ON nx.t = ph.as_of_month_no AND nx.product_id = ph.product_id
),
-- ครึ่งบน = อันดับยอดขาย 6 ด. ถัดไปอยู่ครึ่งบนของกลุ่ม และต้องขายได้จริง (ขาย 0 ที่เสมอกันไม่นับเป็นครึ่งบน)
e AS (
    SELECT r.*,
           100.0 * (rk_low - 1) / NULLIF(cnt - 1, 0) AS next_pos,   -- 0 = ต่ำสุดในกลุ่ม, 100 = สูงสุด
           CASE WHEN rk <= cnt / 2.0 AND next_baht > 0 THEN 1 ELSE 0 END AS top_half
    FROM r WHERE cnt > 1
),
cor AS (
    SELECT COUNT(*) AS n,
           SUM(score_total) AS sx, SUM(next_pos) AS sy,
           SUM(score_total * score_total) AS sxx, SUM(next_pos * next_pos) AS syy,
           SUM(score_total * next_pos) AS sxy
    FROM e WHERE score_total IS NOT NULL
)
SELECT e.stars,
       COUNT(*) AS n,
       COUNT(DISTINCT e.t) AS months_tested,
       AVG(e.next_qty) AS avg_next_qty,
       AVG(e.next_baht) AS avg_next_baht,
       100.0 * AVG(e.top_half) AS pct_top_half,
       MAX((cor.n * cor.sxy - cor.sx * cor.sy)
           / NULLIF(SQRT((cor.n * cor.sxx - cor.sx * cor.sx) * (cor.n * cor.syy - cor.sy * cor.sy)), 0)) AS r_score_vs_next
FROM e JOIN cor ON 1 = 1
GROUP BY e.stars
ORDER BY e.stars;
