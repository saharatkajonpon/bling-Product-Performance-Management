-- =====================================================================
-- Insight 3 (ข): รายการย้ายตัวโชว์ เรียงความสำคัญ
-- ความสำคัญ = ยอดขายปกติ (บาท/เดือน · 12 ด.) × (ความเหมาะสาขาปลายทาง − ต้นทาง)
-- เป็นตัวเลขไว้เรียงลำดับ ไม่ใช่ยอดขายที่จะได้เพิ่ม
-- =====================================================================
WITH mv AS (
    SELECT a.product_id, a.action_text, ph.normal_baht, ph.normal_qty, ph.stars, ph.peer_name,
           f.fit AS fit_from, t.fit AS fit_to, f.qty12 / 12.0 AS q_from, t.qty12 / 12.0 AS q_to
    FROM product_action a
    JOIN calc_param p      ON p.m = a.as_of_month_no
    JOIN product_health ph ON ph.as_of_month_no = a.as_of_month_no AND ph.product_id = a.product_id
    JOIN (SELECT product_id, fit, qty12,
                 ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY fit, branch_code) AS rn
          FROM calc_fit WHERE display_qty > 0 AND fit < 0.8) f
      ON f.product_id = a.product_id AND f.rn = 1
    JOIN (SELECT product_id, fit, qty12,
                 ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY fit DESC, branch_code) AS rn
          FROM calc_fit WHERE display_qty = 0 AND fit >= 1.2) t
      ON t.product_id = a.product_id AND t.rn = 1
    WHERE a.action_text LIKE 'ย้ายตัวโชว์%'
)
SELECT ROW_NUMBER() OVER (ORDER BY mv.normal_baht * (mv.fit_to - mv.fit_from) DESC, mv.product_id) AS priority_no,
       mv.product_id, pr.product_name, mv.peer_name, mv.stars, mv.action_text,
       mv.normal_baht, mv.normal_qty, mv.fit_from, mv.fit_to, mv.q_from, mv.q_to,
       COALESCE(b.own_price, pr.price) AS unit_baht,   -- ราคาปกติของตัวเอง (ฐานเดียวกับ Insight 1, 5)
       mv.normal_baht * (mv.fit_to - mv.fit_from) AS importance
FROM mv
JOIN product pr  ON pr.product_id = mv.product_id
JOIN calc_base b ON b.product_id = mv.product_id
ORDER BY priority_no;
