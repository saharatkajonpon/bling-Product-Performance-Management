-- =====================================================================
-- ขั้น 7: ตรวจข้อความขัดกัน (เอกสารสูตร ข้อ 6) ตรวจทุกสินค้า ไม่ใช่แค่สุ่ม 400 ตัว
-- ผลที่ถูกต้อง = ไม่มีแถว
-- =====================================================================
WITH h AS (
    SELECT ph.* FROM product_health ph JOIN calc_param p ON p.m = ph.as_of_month_no
),
a AS (
    SELECT pa.* FROM product_action pa JOIN calc_param p ON p.m = pa.as_of_month_no
)
SELECT 'ดาว >= 4 แต่ พิจารณาเลิก' AS check_name, product_id, headline AS detail
FROM h WHERE stars >= 4 AND keep_selling = 'พิจารณาเลิก'
UNION ALL
SELECT 'เลิกขายแล้วแต่แนะนำสั่งเพิ่ม', a.product_id, a.action_text
FROM a JOIN product pr ON pr.product_id = a.product_id
WHERE pr.status IN ('Clearance', 'Discontinued') AND a.action_text LIKE 'สั่งเพิ่ม%'
UNION ALL
SELECT 'พิจารณาเลิกแต่แนะนำสั่งเพิ่ม', a.product_id, a.action_text
FROM a JOIN h ON h.product_id = a.product_id
WHERE h.keep_selling = 'พิจารณาเลิก' AND a.action_text LIKE 'สั่งเพิ่ม%'
UNION ALL
SELECT 'ของค้างแต่แนะนำสั่งเพิ่ม', a.product_id, a.action_text
FROM a JOIN h ON h.product_id = a.product_id
WHERE h.cover_month > 12 AND a.action_text LIKE 'สั่งเพิ่ม%'
UNION ALL
SELECT 'หัวข้อ ของหมด แต่ยังมีสต็อก', product_id, headline
FROM h WHERE headline LIKE 'ของหมด%' AND stock_qty > 0
UNION ALL
SELECT 'ขายดี ของพอดี แต่ของค้าง', product_id, headline
FROM h WHERE headline = 'ขายดี ของพอดี' AND cover_month > 12
UNION ALL
SELECT 'วงจร โต แต่หัวข้อบอกยอดลดลง', product_id, headline
FROM h WHERE lifecycle LIKE 'โต%' AND headline = 'ยอดลดลงมากกว่ารุ่นที่คล้ายกัน'
UNION ALL
SELECT 'ดาวหรือคะแนนอยู่นอกช่วง', product_id, CONCAT('stars=', stars)
FROM h WHERE stars NOT BETWEEN 1 AND 5
   OR score_total < 0 OR score_total > 100
   OR score_money < 0 OR score_money > 100
UNION ALL
SELECT 'จำนวนที่แนะนำติดลบ', product_id, action_text
FROM a WHERE action_qty < 0
UNION ALL
SELECT 'ระบายมากกว่าสต็อกที่มี', a.product_id, a.action_text
FROM a JOIN h ON h.product_id = a.product_id
WHERE a.action_text LIKE 'ระบาย%' AND a.action_qty > h.stock_qty
UNION ALL
SELECT 'คำตัดสิน ดัน/หยุด ไม่ตรงกับ ควรขายต่อไหม', product_id, CONCAT(decision, ' / ', keep_selling)
FROM h WHERE (decision = 'ดัน' AND keep_selling <> 'ไปต่อ')
          OR (decision = 'หยุด' AND keep_selling <> 'พิจารณาเลิก')
UNION ALL
SELECT 'เคลียร์ แต่ไม่มีงานระบาย', h.product_id, h.headline
FROM h WHERE h.decision = 'เคลียร์'
  AND NOT EXISTS (SELECT 1 FROM a WHERE a.product_id = h.product_id AND a.action_text LIKE 'ระบาย%')
UNION ALL
SELECT 'อันดับเกินจำนวนในกลุ่ม', product_id, CONCAT('rank=', rank_money, ' / ', peer_n + 1)
FROM h WHERE rank_money > peer_n + 1;
