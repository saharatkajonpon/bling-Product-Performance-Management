-- =====================================================================
-- ขั้น 3: เลือกกลุ่มเทียบ (เอกสารสูตร ข้อ 3)
-- 1) นับเฉพาะรุ่นที่มียอดขาย (บาท > 0) ใน 12 ด.
-- 2) ใช้ MCH ถ้ามี >= 15 รุ่น ไม่ถึงใช้ MCH1 ไม่ถึงใช้ MCH2 ไม่ถึงเทียบทั้งหมด
-- 3) กลุ่มมี >= 45 รุ่น แบ่งราคา ต่ำ/กลาง/สูง อย่างละ 1 ใน 3
-- 4) มีรุ่นที่ขายมา >= 6 เดือน ตั้งแต่ 5 รุ่น ให้เทียบเฉพาะรุ่นเหล่านั้น
-- =====================================================================
DELETE FROM calc_peer;

INSERT INTO calc_peer (product_id, peer_level, peer_key, peer_name, price_tier, seasoned_only)
WITH
mem AS (
    SELECT b.product_id, b.price, b.age_month, b.is_member,
           c.mch_code, c.mch_name, c.mch1_name, c.mch2_name
    FROM calc_base b
    JOIN category c ON c.mch_code = b.mch_code
),
n_mch  AS (SELECT mch_code,  SUM(is_member) AS n FROM mem GROUP BY mch_code),
n_mch1 AS (SELECT mch1_name, SUM(is_member) AS n FROM mem GROUP BY mch1_name),
n_mch2 AS (SELECT mch2_name, SUM(is_member) AS n FROM mem GROUP BY mch2_name),
lvl AS (
    SELECT m.product_id, m.price, m.age_month, m.is_member,
           CASE WHEN a.n >= p.peer_min THEN 'MCH'
                WHEN b.n >= p.peer_min THEN 'MCH1'
                WHEN c.n >= p.peer_min THEN 'MCH2'
                ELSE 'ALL' END AS peer_level,
           CASE WHEN a.n >= p.peer_min THEN m.mch_code
                WHEN b.n >= p.peer_min THEN m.mch1_name
                WHEN c.n >= p.peer_min THEN m.mch2_name
                ELSE 'ALL' END AS peer_key,
           CASE WHEN a.n >= p.peer_min THEN m.mch_name
                WHEN b.n >= p.peer_min THEN m.mch1_name
                WHEN c.n >= p.peer_min THEN m.mch2_name
                ELSE 'สินค้าทั้งหมด' END AS peer_name
    FROM mem m
    JOIN calc_param p ON 1 = 1
    JOIN n_mch  a ON a.mch_code  = m.mch_code
    JOIN n_mch1 b ON b.mch1_name = m.mch1_name
    JOIN n_mch2 c ON c.mch2_name = m.mch2_name
),
gsize AS (
    SELECT peer_level, peer_key, SUM(is_member) AS n
    FROM lvl GROUP BY peer_level, peer_key
),
-- แบ่ง 3 ระดับราคาจากรุ่นที่มียอด
nt AS (
    SELECT l.product_id, l.peer_level, l.peer_key, l.price,
           NTILE(3) OVER (PARTITION BY l.peer_level, l.peer_key
                          ORDER BY l.price, l.product_id) AS t
    FROM lvl l
    JOIN gsize g ON g.peer_level = l.peer_level AND g.peer_key = l.peer_key
    JOIN calc_param p ON 1 = 1
    WHERE l.is_member = 1 AND g.n >= p.tier_min
),
bounds AS (
    SELECT peer_level, peer_key,
           MAX(CASE WHEN t = 1 THEN price END) AS b1,
           MAX(CASE WHEN t = 2 THEN price END) AS b2
    FROM nt GROUP BY peer_level, peer_key
),
-- รุ่นที่ไม่มียอด ใช้ราคาจัดเข้าระดับเดียวกับเส้นแบ่งของรุ่นที่มียอด
tiered AS (
    SELECT l.product_id, l.peer_level, l.peer_key, l.peer_name,
           l.age_month, l.is_member,
           CASE WHEN bd.peer_key IS NULL THEN 0
                WHEN nt.t IS NOT NULL THEN nt.t
                WHEN l.price <= bd.b1 THEN 1
                WHEN l.price <= bd.b2 THEN 2
                ELSE 3 END AS price_tier
    FROM lvl l
    LEFT JOIN bounds bd ON bd.peer_level = l.peer_level AND bd.peer_key = l.peer_key
    LEFT JOIN nt        ON nt.product_id = l.product_id
),
seas AS (
    SELECT peer_level, peer_key, price_tier,
           SUM(CASE WHEN is_member = 1 AND age_month >= 6 THEN 1 ELSE 0 END) AS n6
    FROM tiered
    GROUP BY peer_level, peer_key, price_tier
)
SELECT t.product_id, t.peer_level, t.peer_key, t.peer_name, t.price_tier,
       CASE WHEN s.n6 >= p.seasoned_min THEN 1 ELSE 0 END
FROM tiered t
JOIN calc_param p ON 1 = 1
JOIN seas s
  ON s.peer_level = t.peer_level AND s.peer_key = t.peer_key AND s.price_tier = t.price_tier;
