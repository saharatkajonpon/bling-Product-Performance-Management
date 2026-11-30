-- =====================================================================
-- ขั้น 6: สิ่งที่แต่ละทีมต้องทำ (เอกสารสูตร ข้อ 5 ตารางท้าย) แสดงสูงสุด 3 ข้อ
-- สถานะมาก่อน: สินค้าเลิกขายแล้ว ไม่มีงานสั่งซื้อ
-- ไม่มีเรื่อง "ลดได้ถึง" เพราะต้องใช้กำไร
-- =====================================================================
-- ---------------------------------------------------------------------
-- ความเหมาะกับสาขา = (สัดส่วนยอดสินค้านี้ที่สาขา) ÷ (สัดส่วนยอดทุกสินค้าที่สาขา) · 12 ด.
-- x1 = เท่าค่าเฉลี่ย · >= 1.2 = เหมาะ · < 0.8 = ไม่เหมาะ  (ไม่นับ E-COM และสาขาที่ไม่วางโชว์)
-- ---------------------------------------------------------------------
DELETE FROM calc_fit;

INSERT INTO calc_fit (product_id, branch_code, branch_name, qty12, fit, display_qty)
WITH
win_sales AS (
    SELECT sb.product_id, sb.branch_code, SUM(sb.qty) AS q
    FROM sales_branch_month sb
    JOIN calc_param p ON 1 = 1
    JOIN branch br ON br.branch_code = sb.branch_code AND br.is_ecom = 0 AND br.no_display = 0
    WHERE sb.month_no BETWEEN p.m - 11 AND p.m
    GROUP BY sb.product_id, sb.branch_code
),
tot_b AS (SELECT branch_code, SUM(q) AS q FROM win_sales GROUP BY branch_code),
tot_p AS (SELECT product_id,  SUM(q) AS q FROM win_sales GROUP BY product_id),
tot_all AS (SELECT SUM(q) AS q FROM win_sales)
SELECT tp.product_id, br.branch_code, br.branch_name, COALESCE(ws.q, 0),
       (1.0 * COALESCE(ws.q, 0) / NULLIF(tp.q, 0)) / NULLIF(1.0 * tb.q / NULLIF(ta.q, 0), 0),
       COALESCE(d.display_qty, 0)
FROM tot_p tp
JOIN branch br  ON br.is_ecom = 0 AND br.no_display = 0
JOIN tot_b tb   ON tb.branch_code = br.branch_code
JOIN tot_all ta ON 1 = 1
LEFT JOIN win_sales ws     ON ws.product_id = tp.product_id AND ws.branch_code = br.branch_code
LEFT JOIN display_branch d ON d.product_id  = tp.product_id AND d.branch_code  = br.branch_code;

INSERT INTO product_action (as_of_month_no, product_id, priority_no, team, action_text, action_qty)
WITH
h AS (
    SELECT ph.product_id, ph.normal_qty, ph.stock_qty, ph.repeat_qty, ph.cover_month,
           ph.should_have_month, ph.keep_selling, ph.headline, ph.lifecycle, ph.decision,
           b.qty_when_stock, b.factory_late, b.qty_disc, b.qty_nodisc,
           b.sum_project12, b.sum_qty12, b.disc_real12, b.is_ended, b.is_stocked
    FROM product_health ph
    JOIN calc_param p ON p.m = ph.as_of_month_no
    JOIN calc_base b  ON b.product_id = ph.product_id
),
mv_from AS (
    SELECT product_id, branch_name, fit,
           ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY fit, branch_code) AS rn
    FROM calc_fit WHERE display_qty > 0 AND fit < 0.8
),
mv_to AS (
    SELECT product_id, branch_name, fit,
           ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY fit DESC, branch_code) AS rn
    FROM calc_fit WHERE display_qty = 0 AND fit >= 1.2
),
cand AS (
    -- 1 จัดซื้อ: พิจารณาเลิก -> หยุดสั่ง
    SELECT product_id, 1 AS pr, 'จัดซื้อ' AS team,
           'หยุดสั่ง + ทบทวน Repeat ที่ยังไม่เข้า' AS txt, repeat_qty AS qty
    FROM h WHERE keep_selling = 'พิจารณาเลิก' AND is_ended = 0
    UNION ALL
    -- 2 การตลาด: ยอดตกแรง
    SELECT product_id, 2, 'การตลาด',
           'หาสาเหตุก่อน · ถ้าอีก 1 เดือนยอดยังไม่ขึ้น ค่อยทำโปรระบาย', NULL
    FROM h WHERE keep_selling = 'ต้องจับตา'
    UNION ALL
    -- 3 จัดซื้อ: ของน้อยกว่าควรมี -> สั่ง = ceil(ยอดตอนมีของ x (ควรมี + โรงงานส่งช้า + 3) - ของที่มี)
    SELECT product_id, 3, 'จัดซื้อ', 'สั่งเพิ่ม (ชิ้น)',
           CEIL(qty_when_stock * (should_have_month + factory_late + 3) - (stock_qty + repeat_qty))
    FROM h
    WHERE is_ended = 0 AND is_stocked = 1
      AND keep_selling NOT IN ('พิจารณาเลิก', 'ต้องจับตา')
      AND cover_month < should_have_month
      AND qty_when_stock * (should_have_month + factory_late + 3) - (stock_qty + repeat_qty) > 0
    UNION ALL
    -- 4 การตลาด: คำตัดสิน เคลียร์ (ของค้าง > 12 ด. / หยุดขาย / เลิกขายแต่ยังมีของ) -> ระบาย
    --   หยุดขายหรือเลิกขาย = ระบายทั้งหมด · ของค้าง = ระบายส่วนที่เกิน 6 เดือนของยอดปกติ
    SELECT product_id, 4, 'การตลาด',
           -- ดูจากประวัติของตัวเอง: เดือนลดหนัก = ขายจริงต่ำกว่าราคาที่ขายได้ปกติของตัวเองเกิน 20%
           --   ไม่เคยมีเดือนลดหนัก (หรือไม่มีเดือนปกติให้เทียบ) = ยังไม่รู้ว่าลดแล้วได้ผลไหม -> ลองลดราคา
           --   เคยลดหนัก แล้วขายได้มากกว่าเดือนปกติ 20% ขึ้นไป -> ลดราคา
           --   เคยลดหนัก แต่ยอดไม่เพิ่ม -> ลดต่อไม่ช่วย ให้จัดชุด หรือย้ายไปโชว์สาขาอื่น
           CASE WHEN qty_disc IS NULL OR qty_nodisc IS NULL
                THEN 'ระบายด้วยการลองลดราคา (ยังไม่เคยลดต่ำกว่าราคาที่ขายได้ปกติเกิน 20%) (ชิ้น)'
                WHEN qty_disc >= 1.2 * qty_nodisc
                THEN 'ระบายด้วยการลดราคา (ตอนลดราคา เคยขายได้มากขึ้น 20% ขึ้นไป) (ชิ้น)'
                ELSE 'ระบายด้วยการจัดชุด หรือย้ายไปโชว์สาขาอื่น (เคยลดราคาเกิน 20% แล้ว ยอดไม่เพิ่ม) (ชิ้น)' END,
           CASE WHEN is_ended = 1 OR headline LIKE 'หยุดขาย%' THEN CEIL(stock_qty)
                ELSE CEIL(stock_qty - 6 * normal_qty) END
    FROM h
    WHERE stock_qty > 0 AND decision = 'เคลียร์'
    UNION ALL
    -- 5 จัดซื้อ: ในคลัง <= 12 เดือน แต่รวม Repeat > 12 -> ลด Repeat
    SELECT product_id, 5, 'จัดซื้อ', 'ลด Repeat (ชิ้น)',
           CEIL(repeat_qty - GREATEST(0, 12 * normal_qty - stock_qty))
    FROM h
    WHERE is_ended = 0 AND repeat_qty > 0 AND cover_month <= 12
      AND (stock_qty + repeat_qty) / NULLIF(normal_qty, 0) > 12
    UNION ALL
    -- 6 การตลาด: ยอดลดมากกว่ากลุ่ม -> เทียบส่วนลดจริง
    SELECT product_id, 6, 'การตลาด',
           CONCAT('เทียบส่วนลดจริงกับรุ่นที่คล้ายกัน (ของเรา 12 ด. = ',
                  CAST(ROUND(100 * COALESCE(disc_real12, 0), 0) AS SIGNED), '%)'), NULL
    FROM h WHERE headline = 'ยอดลดลงมากกว่ารุ่นที่คล้ายกัน' OR lifecycle = 'ลดลง'
    UNION ALL
    -- 7 VM: พิจารณาเลิก -> เก็บตัวโชว์
    SELECT h.product_id, 7, 'VM', 'เก็บตัวโชว์ (ตัว)', sn.display_qty
    FROM h JOIN stock_now sn ON sn.product_id = h.product_id
    WHERE h.keep_selling IN ('พิจารณาเลิก', 'เลิกขายแล้ว') AND sn.display_qty > 0
    UNION ALL
    -- 8 VM: ย้ายตัวโชว์จากสาขาที่ขายต่ำ ไปสาขาที่เหมาะ >= 1.2
    SELECT h.product_id, 8, 'VM',
           CONCAT('ย้ายตัวโชว์ จาก ', f.branch_name, ' (x', ROUND(f.fit, 1), ') ไป ',
                  t.branch_name, ' (x', ROUND(t.fit, 1), ')'), 1
    FROM h
    JOIN mv_from f ON f.product_id = h.product_id AND f.rn = 1
    JOIN mv_to   t ON t.product_id = h.product_id AND t.rn = 1
    WHERE h.keep_selling NOT IN ('พิจารณาเลิก', 'เลิกขายแล้ว')
    UNION ALL
    -- 9 ทีม Project: ยอด Project >= 30% ของ 12 ด.
    SELECT product_id, 9, 'Project',
           CONCAT('แจ้งจัดซื้อก่อนรับงานใหญ่ (Project = ',
                  CAST(ROUND(100 * sum_project12 / NULLIF(sum_qty12, 0), 0) AS SIGNED), '% ของ 12 ด.)'), NULL
    FROM h WHERE sum_project12 >= 0.3 * sum_qty12 AND sum_qty12 > 0
),
ranked AS (
    SELECT product_id, team, txt, qty,
           ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY pr) AS rn
    FROM cand
    WHERE qty IS NULL OR qty > 0
)
SELECT p.m, r.product_id, r.rn, r.team, r.txt, r.qty
FROM ranked r
JOIN calc_param p ON 1 = 1
WHERE r.rn <= 3;
