-- =====================================================================
-- 01_schema.sql : โครงฐานข้อมูล "ระบบวิเคราะห์สุขภาพสินค้า" (MySQL 8)
-- ข้อมูลทุกตารางเป็นยอดรวมรายเดือน ไม่มีข้อมูลลูกค้า ไม่มีต้นทุน/กำไร
-- รันผ่านโปรแกรม: main.py > 9 ตั้งค่าระบบ > สร้างฐานข้อมูลใหม่
-- =====================================================================

-- ---------- ตารางอ้างอิง (lookup) ----------

-- เดือน: month_no = ปี*12 + (เดือน-1) ใช้บวกลบเดือนได้ง่าย เช่น 12 เดือนก่อน = month_no - 12
CREATE TABLE calendar (
    month_no   INT         NOT NULL PRIMARY KEY,
    ym         CHAR(7)     NOT NULL UNIQUE,       -- '2026-10'
    yr         SMALLINT    NOT NULL,
    mo         TINYINT     NOT NULL
);

-- หมวดสินค้า 3 ชั้น: MCH (ย่อยสุด) อยู่ใน MCH1 อยู่ใน MCH2
CREATE TABLE category (
    mch_code   VARCHAR(20)  NOT NULL PRIMARY KEY,
    mch_name   VARCHAR(100) NOT NULL,
    mch1_name  VARCHAR(100) NOT NULL,
    mch2_name  VARCHAR(100) NOT NULL
);

-- BLF Class: ของเผื่อ (เดือน) ที่บวกบน Lead Time
CREATE TABLE blf_class (
    blf_class     VARCHAR(5)   NOT NULL PRIMARY KEY,
    buffer_month  DECIMAL(4,1) NOT NULL,
    note          VARCHAR(100)
);

-- สาขา
CREATE TABLE branch (
    branch_code  VARCHAR(10)  NOT NULL PRIMARY KEY,
    branch_name  VARCHAR(100) NOT NULL,
    is_ecom      TINYINT      NOT NULL DEFAULT 0,   -- 1 = ออนไลน์ ไม่นับเป็นสาขาที่ขายได้
    no_display   TINYINT      NOT NULL DEFAULT 0    -- 1 = ไม่ย้ายตัวโชว์มาที่นี่ (OUT, E-COM, KUKA BTK)
);

-- ---------- ตารางหลัก ----------

CREATE TABLE product (
    product_id         VARCHAR(20)  NOT NULL PRIMARY KEY,
    product_name       VARCHAR(150) NOT NULL,
    mch_code           VARCHAR(20)  NOT NULL,
    status             VARCHAR(20)  NOT NULL,       -- ACTIVE, JYSK, ORDER, Clearance, Discontinued
    price              DECIMAL(12,2) NOT NULL,      -- ราคาป้าย (รวม VAT)
    lead_time_month    DECIMAL(4,1) NOT NULL DEFAULT 0,
    blf_class          VARCHAR(5)   NOT NULL,
    demand_status      VARCHAR(20),
    first_in_month_no  INT          NOT NULL,       -- เดือนที่รับเข้าครั้งแรก
    CONSTRAINT fk_product_cat   FOREIGN KEY (mch_code)          REFERENCES category(mch_code),
    CONSTRAINT fk_product_blf   FOREIGN KEY (blf_class)         REFERENCES blf_class(blf_class),
    CONSTRAINT fk_product_month FOREIGN KEY (first_in_month_no) REFERENCES calendar(month_no)
);

-- ยอดขายรวม สินค้า x เดือน (มาจากตาราง SO, หักคืน/ยกเลิกแล้ว)
CREATE TABLE sales_month (
    product_id         VARCHAR(20)   NOT NULL,
    month_no           INT           NOT NULL,
    qty                INT           NOT NULL DEFAULT 0,
    sales_baht         DECIMAL(14,2) NOT NULL DEFAULT 0,  -- ยอดขายจริง รวม VAT
    project_qty        INT           NOT NULL DEFAULT 0,  -- ส่วนที่เป็นงาน Project (ยอดก้อน)
    normal_price_baht  DECIMAL(14,2) NOT NULL DEFAULT 0,  -- ราคาเต็มในบิล x ชิ้น
    promo_qty          INT           NOT NULL DEFAULT 0,
    bills              INT           NOT NULL DEFAULT 0,  -- จำนวนบิล (นับอย่างเดียว ไม่มีเลขบิล)
    PRIMARY KEY (product_id, month_no),
    CONSTRAINT fk_sm_product FOREIGN KEY (product_id) REFERENCES product(product_id),
    CONSTRAINT fk_sm_month   FOREIGN KEY (month_no)   REFERENCES calendar(month_no)
);

-- ยอดขาย สินค้า x สาขา x เดือน
CREATE TABLE sales_branch_month (
    product_id   VARCHAR(20)   NOT NULL,
    branch_code  VARCHAR(10)   NOT NULL,
    month_no     INT           NOT NULL,
    qty          INT           NOT NULL DEFAULT 0,
    sales_baht   DECIMAL(14,2) NOT NULL DEFAULT 0,
    PRIMARY KEY (product_id, branch_code, month_no),
    CONSTRAINT fk_sbm_product FOREIGN KEY (product_id)  REFERENCES product(product_id),
    CONSTRAINT fk_sbm_branch  FOREIGN KEY (branch_code) REFERENCES branch(branch_code),
    CONSTRAINT fk_sbm_month   FOREIGN KEY (month_no)    REFERENCES calendar(month_no)
);

-- สต็อกต้นเดือนย้อนหลัง
CREATE TABLE stock_month (
    product_id   VARCHAR(20) NOT NULL,
    month_no     INT         NOT NULL,
    stock_begin  INT         NOT NULL DEFAULT 0,
    PRIMARY KEY (product_id, month_no),
    CONSTRAINT fk_stm_product FOREIGN KEY (product_id) REFERENCES product(product_id),
    CONSTRAINT fk_stm_month   FOREIGN KEY (month_no)   REFERENCES calendar(month_no)
);

-- สต็อกวันนี้ (1 แถวต่อสินค้า)
CREATE TABLE stock_now (
    product_id    VARCHAR(20) NOT NULL PRIMARY KEY,
    stock_qty     INT NOT NULL DEFAULT 0,   -- ในคลัง
    display_qty   INT NOT NULL DEFAULT 0,   -- ตัวโชว์ทุกสาขา
    repeat_qty    INT NOT NULL DEFAULT 0,   -- สั่งแล้วรอเข้า
    reserved_qty  INT NOT NULL DEFAULT 0,   -- จองแล้ว
    updated_at    DATE,
    CONSTRAINT fk_sn_product FOREIGN KEY (product_id) REFERENCES product(product_id)
);

-- ตัวโชว์รายสาขา
CREATE TABLE display_branch (
    product_id   VARCHAR(20) NOT NULL,
    branch_code  VARCHAR(10) NOT NULL,
    display_qty  INT NOT NULL DEFAULT 0,
    PRIMARY KEY (product_id, branch_code),
    CONSTRAINT fk_db_product FOREIGN KEY (product_id)  REFERENCES product(product_id),
    CONSTRAINT fk_db_branch  FOREIGN KEY (branch_code) REFERENCES branch(branch_code)
);

-- รอบสั่งซื้อ (Repeat) ใช้ดูว่าโรงงานส่งช้ากว่ากำหนดกี่เดือน
CREATE TABLE repeat_order (
    order_id       INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    product_id     VARCHAR(20) NOT NULL,
    order_qty      INT NOT NULL DEFAULT 0,
    first_eta      DATE NOT NULL,            -- วันที่โรงงานบอกว่าจะถึง
    received_date  DATE,                     -- วันที่รับจริง (ว่าง = ยังไม่เข้า)
    CONSTRAINT fk_ro_product FOREIGN KEY (product_id) REFERENCES product(product_id)
);

-- ---------- ตารางผลลัพธ์ ----------

-- ผลวิเคราะห์ 1 แถวต่อสินค้าต่อรอบ (เก็บย้อนหลังได้ ใช้ทดสอบย้อนหลัง)
CREATE TABLE product_health (
    as_of_month_no    INT          NOT NULL,
    product_id        VARCHAR(20)  NOT NULL,
    peer_level        VARCHAR(10),
    peer_key          VARCHAR(100),
    peer_name         VARCHAR(100),
    price_tier        TINYINT,
    peer_n            INT,               -- จำนวนรุ่นที่เทียบ (ไม่นับตัวเอง)
    age_month         INT,
    n_months          INT,               -- จำนวนเดือนที่ใช้คิดยอดปกติ (12 = ครบ)
    normal_qty        DOUBLE,            -- ยอดขายปกติ (Trim AVG) ชิ้น/เดือน · 12 ด.
    normal_baht       DOUBLE,            -- ยอดขายปกติ บาท/เดือน · 12 ด.
    qty3              DOUBLE,            -- ชิ้น/เดือน · 3 ด. ล่าสุด
    stock_qty         INT,
    repeat_qty        INT,
    cover_month       DOUBLE,            -- พอขายอีก (เดือน) = สต็อก ÷ ยอดปกติ
    should_have_month DOUBLE,            -- ควรมี (เดือน)
    reorder_point     DOUBLE,
    trend_pct         DOUBLE,            -- yoy หรือ 3 ด. เทียบ 3 ด. ก่อน (%)
    trend_basis       VARCHAR(10),       -- 'YOY6' หรือ 'M3'
    group_trend_pct   DOUBLE,
    drop3_pct         DOUBLE,            -- 1 - ยอด 3 ด. ÷ ยอดปกติ (%)
    score_money       DOUBLE,
    score_qty         DOUBLE,
    score_branch      DOUBLE,
    score_best3       DOUBLE,
    score_speed       DOUBLE,
    score_steady      DOUBLE,
    score_total       DOUBLE,
    score_launch      DOUBLE,            -- สินค้าใหม่: ยอดช่วงเปิดตัวเทียบรุ่นอื่น (0-100)
    rank_launch       INT,               -- อันดับยอดช่วงเปิดตัว (จาก launch_n + 1)
    launch_n          INT,
    rank_money        INT,
    rank_qty          INT,
    rank_branch       INT,
    stars             TINYINT,
    headline          VARCHAR(200),
    label             VARCHAR(50),
    keep_selling      VARCHAR(50),
    lifecycle         VARCHAR(50),
    decision          VARCHAR(20),       -- ดัน / จับตา / หยุด / เคลียร์ / เลิกขายแล้ว (คำถามหลักของกลุ่ม)
    score_margin      DOUBLE,            -- คะแนนกำไรในกลุ่ม (ว่าง = ไม่มีข้อมูลต้นทุน)
    rank_margin       INT,
    margin_pct        DOUBLE,            -- % กำไร 12 เดือน (ยอดขายไม่รวม VAT − ต้นทุน)
    PRIMARY KEY (as_of_month_no, product_id),
    CONSTRAINT fk_ph_product FOREIGN KEY (product_id)     REFERENCES product(product_id),
    CONSTRAINT fk_ph_month   FOREIGN KEY (as_of_month_no) REFERENCES calendar(month_no)
);

-- สิ่งที่แต่ละทีมต้องทำ (สูงสุด 3 ข้อต่อสินค้า)
CREATE TABLE product_action (
    as_of_month_no  INT          NOT NULL,
    product_id      VARCHAR(20)  NOT NULL,
    priority_no     TINYINT      NOT NULL,
    team            VARCHAR(20)  NOT NULL,
    action_text     VARCHAR(250) NOT NULL,
    action_qty      INT,
    PRIMARY KEY (as_of_month_no, product_id, priority_no),
    CONSTRAINT fk_pa_product FOREIGN KEY (product_id)     REFERENCES product(product_id),
    CONSTRAINT fk_pa_month   FOREIGN KEY (as_of_month_no) REFERENCES calendar(month_no)
);

-- ---------- ข้อมูลจากทีม (CRUD ในแอป): ความเห็นทีมต่อคำตัดสิน ----------
-- ทีมกด เห็นด้วย / ไม่เห็นด้วย กับคำตัดสินของสินค้า พร้อมเหตุผล แล้วใช้ปรับเกณฑ์ (เหมือนปุ่ม "ดาวไม่ตรงกับที่รู้สึก?" ในระบบ MKT)
CREATE TABLE team_feedback (
    feedback_id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    product_id       VARCHAR(20)  NOT NULL,
    as_of_month_no   INT          NOT NULL,      -- เดือนของคำตัดสินที่ทีมเห็น
    decision_shown   VARCHAR(20)  NOT NULL,      -- คำตัดสินตอนนั้น (ดัน / จับตา / หยุด / เคลียร์)
    agree            TINYINT      NOT NULL,      -- 1 = เห็นด้วย · 0 = ไม่เห็นด้วย
    suggest_decision VARCHAR(20),                -- ถ้าไม่เห็นด้วย ทีมคิดว่าควรเป็นอะไร
    team             VARCHAR(30)  NOT NULL,      -- การตลาด / จัดซื้อ / VM / สาขา
    reason           VARCHAR(500),
    created_at       DATETIME     DEFAULT CURRENT_TIMESTAMP,
    updated_at       DATETIME,
    CONSTRAINT fk_feedback_product FOREIGN KEY (product_id) REFERENCES product(product_id)
);

-- ราคาโปรโมชั่นแต่ละรอบ (เหมือนโมดูลราคาโปรในระบบ MKT) · ใช้แค่ราคาขาย ไม่มีต้นทุน
CREATE TABLE promo_price (
    promo_id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    product_id       VARCHAR(20)   NOT NULL,
    promo_name       VARCHAR(100)  NOT NULL,     -- ชื่อรอบโปร เช่น LIFESTYLE REWARDS M12
    start_date       DATE          NOT NULL,
    end_date         DATE          NOT NULL,
    normal_price     DECIMAL(12,2) NOT NULL,     -- ราคาปกติ (Normal Price) รวม VAT
    promo_price      DECIMAL(12,2) NOT NULL,     -- ราคาโปร รวม VAT
    note             VARCHAR(300),
    created_at       DATETIME      DEFAULT CURRENT_TIMESTAMP,
    updated_at       DATETIME,
    CONSTRAINT fk_promo_product FOREIGN KEY (product_id) REFERENCES product(product_id)
);

-- ต้นทุนต่อชิ้น (COI) · ข้อมูลลับ: โหลดเฉพาะฐานข้อมูลจริงในเครื่องที่มีสิทธิ์ (load_real_private) ไม่ขึ้น GitHub
-- ฐานข้อมูลทีม/งานส่งตารางนี้ว่าง ระบบจึงไม่นับเรื่องกำไร (เหมือนระบบ MKT ที่ซ่อนต้นทุนจากคนที่ไม่มีสิทธิ์)
CREATE TABLE product_cost (
    product_id   VARCHAR(20)   NOT NULL PRIMARY KEY,
    coi          DECIMAL(12,2) NOT NULL,       -- ต้นทุนต่อชิ้น (บาท)
    cost_month   CHAR(7),                      -- เดือนของต้นทุน (YYYY-MM)
    CONSTRAINT fk_cost_product FOREIGN KEY (product_id) REFERENCES product(product_id)
);

-- ---------- ตารางทำงานชั่วคราวของการคำนวณ (ล้างทุกครั้งที่รัน) ----------
-- ใช้ตารางจริงแทน TEMPORARY เพราะ MySQL ห้าม join ตาราง temporary กับตัวเอง

CREATE TABLE calc_param (
    m             INT    NOT NULL PRIMARY KEY,  -- เดือนสุดท้ายที่ใช้ (as of)
    latest_m      INT    NOT NULL,              -- เดือนล่าสุดที่มีข้อมูล
    w_money       DOUBLE NOT NULL,
    w_speed       DOUBLE NOT NULL,
    w_steady      DOUBLE NOT NULL,
    peer_min      INT    NOT NULL,              -- 15 รุ่น
    tier_min      INT    NOT NULL,              -- 45 รุ่น
    seasoned_min  INT    NOT NULL,              -- 5 รุ่น
    stuck_month   DOUBLE NOT NULL,              -- ของค้าง > 12 เดือน
    drop_pct      DOUBLE NOT NULL,              -- ยอดตกแรง 40%
    heavy_disc    DOUBLE NOT NULL,              -- ลดหนัก = ต่ำกว่าราคาปกติของตัวเองเกิน 20%
    w_margin      DOUBLE NOT NULL DEFAULT 0.3   -- น้ำหนักกำไร (ใช้เมื่อมีข้อมูลต้นทุนเท่านั้น)
);

CREATE TABLE calc_month (
    product_id   VARCHAR(20) NOT NULL,
    month_no     INT NOT NULL,
    qty          DOUBLE, baht DOUBLE, project_qty DOUBLE, normal_baht DOUBLE,
    stock_begin  DOUBLE, has_stock TINYINT, sold TINYINT,
    PRIMARY KEY (product_id, month_no)
);

CREATE TABLE calc_base (
    product_id      VARCHAR(20) NOT NULL PRIMARY KEY,
    mch_code        VARCHAR(20), status VARCHAR(20), price DOUBLE,
    age_month       INT, eff_start INT, n_months INT,
    normal_qty      DOUBLE, normal_baht DOUBLE, qty3 DOUBLE,
    sum_qty12       DOUBLE, sum_baht12 DOUBLE, sum_project12 DOUBLE, sum_normal_baht12 DOUBLE,
    qr6 DOUBLE, qr6_ly DOUBLE, has_yoy TINYINT, qr3 DOUBLE, qr3_prev DOUBLE,
    trend_pct DOUBLE, trend_basis VARCHAR(10),
    months_stock12 INT, steady_months INT, stock_months3 INT, stock_months6 INT, sales6 DOUBLE,
    stock_qty DOUBLE, repeat_qty DOUBLE,
    cover_month DOUBLE, should_have DOUBLE, reorder_point DOUBLE,
    own_price DOUBLE, disc_real12 DOUBLE, heavy_months12 INT,
    qty_disc DOUBLE, qty_nodisc DOUBLE, qty_when_stock DOUBLE,
    branches12 INT, best3 DOUBLE, factory_late DOUBLE,
    launch_qty DOUBLE, launch_k INT,
    is_member TINYINT, is_ended TINYINT, is_stocked TINYINT
);

CREATE TABLE calc_life (
    product_id  VARCHAR(20) NOT NULL,
    life_no     INT NOT NULL,            -- เดือนที่ 1..6 นับจากเริ่มขาย
    qty         DOUBLE,
    PRIMARY KEY (product_id, life_no)
);

CREATE TABLE calc_peer (
    product_id     VARCHAR(20) NOT NULL PRIMARY KEY,
    peer_level     VARCHAR(10), peer_key VARCHAR(100), peer_name VARCHAR(100),
    price_tier     TINYINT, seasoned_only TINYINT
);

CREATE TABLE calc_score (
    product_id     VARCHAR(20) NOT NULL PRIMARY KEY,
    peer_n INT,
    score_money DOUBLE, score_qty DOUBLE, score_branch DOUBLE, score_best3 DOUBLE,
    rank_money INT, rank_qty INT, rank_branch INT,
    group_trend_pct DOUBLE, score_launch DOUBLE, rank_launch INT, launch_n INT
);

-- ความเหมาะกับสาขา (สินค้า x สาขา) · 12 ด.  ใช้ร่วมกันทั้งงาน VM และ insight ตัวโชว์
CREATE TABLE calc_fit (
    product_id   VARCHAR(20) NOT NULL,
    branch_code  VARCHAR(10) NOT NULL,
    branch_name  VARCHAR(100),
    qty12        DOUBLE,
    fit          DOUBLE,
    display_qty  INT,
    PRIMARY KEY (product_id, branch_code)
);

CREATE TABLE calc_margin (
    product_id    VARCHAR(20) NOT NULL PRIMARY KEY,
    margin_pct    DOUBLE, score_margin DOUBLE, rank_margin INT
);

-- Demand / BLF Class / สถานะสต็อก คำนวณตามกติกา DC Forecast (เขียนโดย modules/dcf_calc.py)
CREATE TABLE calc_dcf (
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
);

-- Class ที่ระบบคำนวณเองทุกรอบ (เขียนโดย modules/dcf_calc.py) ขั้น 2 ใช้คิดของเผื่อแทนค่าจากชีต · class_sheet = ค่าเดิมจากชีตไว้เทียบ
CREATE TABLE calc_class (
    product_id     VARCHAR(20) NOT NULL PRIMARY KEY,
    as_of_month_no INT NOT NULL,
    class_calc     VARCHAR(5)  NOT NULL,
    class_sheet    VARCHAR(5)
);

-- ราคาขายจริงปกติของเดือนล่าสุด (เขียนโดย modules/health.py) หน้าจออ่านจากตารางนี้ ไม่โดนทับตอนทดสอบย้อนหลัง
CREATE TABLE calc_price_now (
    product_id  VARCHAR(20) NOT NULL PRIMARY KEY,
    own_price   DOUBLE,
    qty_disc    DOUBLE,
    qty_nodisc  DOUBLE
);
