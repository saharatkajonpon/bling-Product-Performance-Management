# Responsibility · กลุ่ม 15-6 Bling (Product Performance Management)

> **วิธีใช้เอกสารนี้:** ใส่รูปถ่ายของสมาชิกทั้ง 3 คน และปรับรายละเอียดให้ตรงกับงานจริงที่แต่ละคนพรีเซนต์ จากนั้น Export เป็นไฟล์ **`15-6_Bling_responsibility.pdf`** เพื่อส่งอาจารย์ใน Microsoft Teams

---

## สมาชิกคนที่ 1: นางสาวสิริลักษณ์ ปัญญาใส
*(แนบรูปถ่ายสมาชิกคนที่ 1)*

### บทบาทหลัก
- **Database Schema, ER Diagram, Data Quality Audit, Text File Management & Insight 1 / Insight 6**

### ไฟล์และฟังก์ชันที่พัฒนาและรับผิดชอบหลัก
1. **โครงสร้างฐานข้อมูลและการนำเข้าข้อมูล**
   - `sql/01_schema.sql`, `sql/02_overview_plan.sql` — โครงสร้างตาราง 18 ตาราง พร้อม Primary Key (PK) และ Foreign Key (FK)
   - `sql/10_calc_month.sql`, `sql/11_calc_base.sql` — คำนวณยอดขายปกติ (Trimmed Mean 12 เดือน), จำนวนเดือนพอขาย (`cover_month`), แนวโน้ม และราคาขายจริงปกติ
   - `modules/importer.py` (`import_folder`, `keep_core_status`) และ `tools/load_team_data.py` — นำเข้าไฟล์ CSV แบบล้างใหม่และแบบเพิ่มเดือนต่อจากเดิม
   - `modules/er_diagram.py` (`parse_schema`, `draw`) — สร้างภาพ ER Diagram ครบทั้ง 18 ตารางอัตโนมัติ และส่งออกเป็น `output/15-6_Bling_database.png`
   - `modules/health.py` (`audit_database`) และ `modules/nb_ui.py` (`data_quality_audit`) — ตรวจเกณฑ์ฐานข้อมูล 5.c อัตโนมัติ (จำนวนตาราง, PK/FK, แถว ≥ 30, ความขัดกัน 0 จุด)
2. **Data Analytics (Insight 1 & Insight 6) + กราฟและสถิติ**
   - `sql/insights/i1_stock_groups.sql`, `sql/insights/i1_clear_list.sql` และ `modules/insights.py` (`insight1`) — วิเคราะห์สินค้าจมโดยไม่รู้ตัวและการจัดลำดับระบายตามกฎ Pareto (60% / 80% / 90%)
   - `sql/insights/i6_transition.sql`, `sql/insights/i6_dropped.sql` และ `modules/insights.py` (`insight6`) — วิเคราะห์ตารางย้ายกลุ่ม 3 เดือน (Transition Matrix) พร้อมทดสอบ **Chi-square test of independence** (`scipy.stats.chi2_contingency`)
   - `modules/charts.py` (`bar`, `pareto`, `paired_bars`, `heatmap`, `svg_heatmap`) — วาดกราฟ PNG และ SVG แบบ Interactive (รวม Transition Matrix Heatmap และกราฟ Top สินค้าหลุดจาก "ดัน")
   - `modules/nb_ui.py` (`insight`, `refresh_pareto_sim`) — แสดงตาราง HTML ของ Insight 1 & 6 ที่คลิกเปิดการ์ดสินค้าได้ + ตัวจำลองแผน Pareto แบบสดด้วย SQL
3. **Integrated System & Text File Panel**
   - `modules/db.py` (`TABLES_CHILD_FIRST`, `DATA_TABLES`) และ `modules/textlog.py` (`read_deleted_rows`, `backup_tables`, `export_dump`) — แก้บั๊กให้ Backup และ SQL Dump ครอบคลุมครบทุกตารางรวมตาราง CRUD ของทีม
   - `modules/nb_ui.py` (แท็บ **ไฟล์ & ระบบ** และแท็บ **AI & ตรวจระบบ**) — เชื่อมเมนูหลักครบทุกโมดูล ดู `activity_log.txt` / `deleted_rows.txt`, กด Backup CSV / Export `.sql` Dump / แก้ `config.txt` และรันตรวจ `16_checks.sql` บนหน้าแอปเดียว

### ไลบรารี / เครื่องมือที่ใช้
- `mysql-connector-python`, `sqlite3`, `scipy.stats` (Chi-square test), `matplotlib` (ER Diagram & Charts), `ipywidgets`

---

## สมาชิกคนที่ 2: นางสาวกมลพรรณ กันทะวงศ์
*(แนบรูปถ่ายสมาชิกคนที่ 2)*

### บทบาทหลัก
- **Main Menu Interface, CRUD Operations, Text File Logging/Backup & Insight 2 / Insight 5**

### ไฟล์และฟังก์ชันที่พัฒนาและรับผิดชอบหลัก
1. **เมนูหลักและระบบ CRUD**
   - `main.py` (`main`, `menu_insights`, `menu_backup`, `menu_setup`) — เมนูควบคุมหลักฝั่ง Terminal
   - `modules/crud.py` (`add_product`, `search_products`, `create_product`, `create_or_update_sales`, `update_product`, `update_stock`, `delete_sales_month`, `remove_product`, `manage_promo`, `manage_repeat`, `manage_feedback`)
   - `modules/promo.py` (`create`, `update`, `delete`, `list_`, `advice`, `import_rows`) — CRUD ราคาโปรโมชั่นพร้อมระบบเตือนเมื่อราคาไม่สมเหตุผล
   - `modules/repeat.py` (`list_`, `create`, `update`, `delete`, `sync_stock`) — CRUD รอบสั่งซื้อซ้ำและซิงก์สต็อกรอเข้า
   - `modules/textlog.py`, `modules/settings.py`, `modules/ui.py`, `modules/present.py`, `modules/sqlview.py`
2. **SQL Actions & Consistency Checks**
   - `sql/15_actions.sql` — สร้างคำแนะนำรายทีม (จัดซื้อ / การตลาด / VM / Project)
   - `sql/16_checks.sql` — กฎตรวจข้อความขัดกัน 13 ข้อทุกสินค้า
3. **Data Analytics (Insight 2 & Insight 5)**
   - `sql/insights/i2_discount.sql` และ `modules/insights.py` (`insight2`, `_welch`) — วิเคราะห์ช่วงส่วนลดที่ได้ผลด้วย 95% CI และ Welch t-test
   - `sql/insights/i5_lost_sales.sql` และ `modules/insights.py` (`insight5`) — ประมาณการยอดขายที่เสียเพราะของขาด

### ไลบรารี / เครื่องมือที่ใช้
- `mysql-connector-python`, `scipy.stats` (Welch t-test), `tabulate`, `openpyxl`

---

## สมาชิกคนที่ 3: นายสหรัฐ ขจรผล
*(แนบรูปถ่ายสมาชิกคนที่ 3)*

### บทบาทหลัก
- **Scoring & Peer-Group SQL Engine, Interactive App Architecture & Insight 3 / Insight 4 / Insight 7**

### ไฟล์และฟังก์ชันที่พัฒนาและรับผิดชอบหลัก
1. **SQL Scoring & Health Engine**
   - `sql/12_calc_peer.sql`, `sql/13_calc_score.sql`, `sql/13b_calc_margin.sql`, `sql/14_health.sql` — จับกลุ่มเทียบ (MCH → MCH1 → MCH2 + Price Tier), คำนวณดาว 1–5 และคำตัดสิน (ดัน / จับตา / หยุด / เคลียร์)
   - `modules/health.py` (`run_analysis`, `prepare_params`), `modules/dcf_calc.py`, `modules/views.py`
2. **Web App UI & Product Cards**
   - `modules/nb_ui.py` (`app`, `overview_visual`, `product_detail`), `modules/group_page.py`, `modules/product_view.py`, `modules/intake_assessment.py`, `modules/code_peek.py`, `modules/ui_i18n.py`
   - `15-6_Bling_demo.ipynb`, `Bling_app_DEV.ipynb`
3. **Data Analytics (Insight 3, Insight 4 & Insight 7) & Automated Verification**
   - `sql/insights/i3_*.sql`, `i4_*.sql`, `i7_*.sql` และ `modules/insights.py` (`insight3`, `insight4`, `run_backtest`, `insight7`) — วิเคราะห์ย้ายตัวโชว์ (paired t-test, Wilcoxon), ทดสอบย้อนหลังคำตัดสิน (Backtest + correlation r) และสินค้าใหม่ดาวรุ่ง
   - `tests/run_all_tests.py`, `tests/verify_formulas.py`, `tests/check_mysql.py` — ชุดตรวจอัตโนมัติเทียบ SQL กับ pandas

### ไลบรารี / เครื่องมือที่ใช้
- `mysql-connector-python`, `pandas`, `numpy`, `scipy.stats` (paired t-test, Wilcoxon), `ipywidgets`, `notebook`
