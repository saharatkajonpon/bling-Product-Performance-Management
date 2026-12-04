"""
db.py : เชื่อมต่อฐานข้อมูล + รันไฟล์ SQL

- ใช้งานจริง: MySQL 8 (ต้อง pip install mysql-connector-python)
- โหมดทดสอบ: SQLite ที่มากับ Python (ใช้ตรวจโค้ดโดยไม่ต้องมี MySQL)
SQL ทุกไฟล์เขียนแบบ MySQL; โหมดทดสอบเพิ่มฟังก์ชันที่ SQLite ไม่มีให้เหมือน MySQL
"""
import os
import re
import getpass
from datetime import date

from modules.settings import CFG, ROOT

# ลำดับตาราง: ลูกก่อนแม่ (ใช้ตอนลบ/ล้าง) · กลับลำดับ = แม่ก่อนลูก (ใช้ตอนนำเข้า / backup / dump)
TABLES_CHILD_FIRST = [
    "calc_inv_class", "calc_inv_base", "calc_inv_month",
    "inv_action_log", "inv_result", "inv_action_rule", "inv_kpi_target", "inv_stock_month", "inv_group_rule", "inv_setting",
    "calc_price_now", "calc_class", "calc_dcf", "calc_margin",
    "calc_fit", "calc_score", "calc_peer", "calc_base", "calc_life", "calc_month", "calc_param",
    "purchase_budget", "group_product_action", "overview_action_plan", "team_feedback", "promo_price", "product_cost",
    "product_action", "product_health",
    "repeat_order", "display_branch", "stock_now", "stock_month",
    "sales_branch_month", "sales_month", "product",
    "branch", "blf_class", "category", "calendar",
]
DATA_TABLES = [t for t in reversed(TABLES_CHILD_FIRST) if not t.startswith("calc_")]


class DB:
    def __init__(self, engine=None):
        self.engine = (engine or CFG.get("DB_ENGINE", "mysql")).lower()
        self.conn = None
        self._trace = None      # (thread id, [(sql, params)]) ตอนเปิดจดคำสั่งเขียน ไว้โชว์ว่า "บันทึกลง SQL จริง"

    # ---------------- จดคำสั่งที่เขียนลงฐาน (ใช้โชว์หลักฐานตอนบันทึก) ----------------
    def start_trace(self):
        import threading
        self._trace = (threading.get_ident(), [])

    def stop_trace(self):
        t, self._trace = self._trace, None
        return t[1] if t else []

    def _note(self, sql, params):
        if self._trace:
            import threading
            if threading.get_ident() == self._trace[0]:
                self._trace[1].append((sql, tuple(params)))

    # ---------------- เชื่อมต่อ ----------------
    def connect(self, create_db=False):
        if self.engine == "sqlite":
            import sqlite3
            path = os.path.join(ROOT, CFG.get("SQLITE_PATH", "tests/test_db.sqlite"))
            self.conn = sqlite3.connect(path, timeout=60)  # รอได้ถ้า Insight กำลังเขียนอยู่เบื้องหลัง
            self.conn.execute("PRAGMA foreign_keys = ON")
            _add_mysql_functions(self.conn)
            return self
        try:
            import mysql.connector
        except ImportError:
            raise SystemExit("ยังไม่มีตัวเชื่อม MySQL: เปิด Terminal แล้วพิมพ์  pip install mysql-connector-python")
        pw = os.environ.get("PH_DB_PASSWORD")
        if pw is None:
            pw = getpass.getpass(f"รหัสผ่าน MySQL ของ {CFG['DB_USER']}: ")
            os.environ["PH_DB_PASSWORD"] = pw   # จำไว้เฉพาะรอบที่เปิดโปรแกรม ไม่บันทึกลงไฟล์
        args = dict(host=CFG["DB_HOST"], port=int(CFG["DB_PORT"]), user=CFG["DB_USER"],
                    password=pw, charset="utf8mb4", collation="utf8mb4_0900_ai_ci")
        if create_db:
            c = mysql.connector.connect(**args)
            cur = c.cursor()
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{CFG['DB_NAME']}` "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
            c.close()
        self.conn = mysql.connector.connect(database=CFG["DB_NAME"], **args)
        return self

    def close(self):
        if self.conn:
            self.conn.close()

    # ---------------- คำสั่งพื้นฐาน ----------------
    def _p(self, sql):
        # โค้ด Python ใช้ ? เป็นช่องใส่ค่า · MySQL ใช้ %s
        return sql.replace("?", "%s") if self.engine == "mysql" else sql

    def query(self, sql, params=()):
        cur = self.conn.cursor()
        cur.execute(self._p(sql), params)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        cur.close()
        return rows

    def one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql, params=()):
        cur = self.conn.cursor()
        cur.execute(self._p(sql), params)
        self._note(sql, params)
        n = cur.rowcount
        cur.close()
        self.conn.commit()
        return n

    def executemany(self, sql, rows):
        if not rows:
            return 0
        cur = self.conn.cursor()
        cur.executemany(self._p(sql), rows)
        for r in rows:
            self._note(sql, r)
        cur.close()
        self.conn.commit()
        return len(rows)

    def upsert(self, table, cols, rows, keys):
        """เพิ่มแถวใหม่ ถ้า Primary Key ซ้ำให้แก้เป็นค่าใหม่ (ใช้ตอนเพิ่มข้อมูลเดือนใหม่)"""
        if not rows:
            return 0
        ph = ", ".join("?" for _ in cols)
        upd = [c for c in cols if c not in keys] or keys[:1]
        if self.engine == "mysql":
            tail = "ON DUPLICATE KEY UPDATE " + ", ".join(f"{c} = VALUES({c})" for c in upd)
        else:
            tail = (f"ON CONFLICT ({', '.join(keys)}) DO UPDATE SET "
                    + ", ".join(f"{c} = excluded.{c}" for c in upd))
        return self.executemany(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({ph}) {tail}", rows)

    def run_file(self, path, return_last=False):
        """รันไฟล์ .sql ทีละคำสั่ง · return_last=True คืนผลของ SELECT สุดท้าย"""
        sql = open(path, encoding="utf-8").read()
        last = None
        for stmt in split_sql(sql):
            if self.engine == "sqlite":
                stmt = _to_sqlite(stmt)
            cur = self.conn.cursor()
            cur.execute(stmt)
            if cur.description:
                cols = [d[0] for d in cur.description]
                last = [dict(zip(cols, r)) for r in cur.fetchall()]
            cur.close()
        self.conn.commit()
        return last if return_last else None

    def table_exists(self, name):
        if self.engine == "sqlite":
            r = self.one("SELECT COUNT(*) AS n FROM sqlite_master WHERE type='table' AND name=?", (name,))
        else:
            r = self.one("SELECT COUNT(*) AS n FROM information_schema.tables "
                         "WHERE table_schema = DATABASE() AND table_name = ?", (name,))
        return r["n"] > 0

    def drop_all(self):
        for t in TABLES_CHILD_FIRST:
            self.execute(f"DROP TABLE IF EXISTS {t}")


def split_sql(text):
    """แยกไฟล์ SQL เป็นคำสั่ง (ตัดคอมเมนต์ -- ออก, แยกที่ ; ท้ายบรรทัด)"""
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("--") or not s:
            continue
        lines.append(line)
    out, buf = [], []
    for line in lines:
        buf.append(line)
        if line.rstrip().endswith(";"):
            out.append("\n".join(buf).rstrip().rstrip(";"))
            buf = []
    if "".join(buf).strip():
        out.append("\n".join(buf))
    return out


# ---------------- โหมดทดสอบ SQLite: ทำให้เหมือน MySQL ----------------
def _to_sqlite(stmt):
    stmt = re.sub(r"INT NOT NULL AUTO_INCREMENT PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT", stmt)
    stmt = re.sub(r"\s*ENGINE\s*=\s*\w+", "", stmt)
    stmt = stmt.replace("AS SIGNED)", "AS INTEGER)")
    return stmt


def _add_mysql_functions(conn):
    import math

    def greatest(*a):
        return None if any(x is None for x in a) else max(a)

    def least(*a):
        return None if any(x is None for x in a) else min(a)

    def ceil_(x):
        return None if x is None else math.ceil(x)

    def floor_(x):
        return None if x is None else math.floor(x)

    def datediff(a, b):
        if a is None or b is None:
            return None
        return (date.fromisoformat(str(a)[:10]) - date.fromisoformat(str(b)[:10])).days

    class StdSamp:
        def __init__(self):
            self.v = []

        def step(self, x):
            if x is not None:
                self.v.append(float(x))

        def finalize(self):
            n = len(self.v)
            if n < 2:
                return None
            mu = sum(self.v) / n
            return math.sqrt(sum((x - mu) ** 2 for x in self.v) / (n - 1))

    conn.create_aggregate("STDDEV_SAMP", 1, StdSamp)
    conn.create_function("SQRT", 1, lambda x: None if x is None or x < 0 else math.sqrt(x), deterministic=True)
    conn.create_function("GREATEST", -1, greatest, deterministic=True)
    conn.create_function("LEAST", -1, least, deterministic=True)
    conn.create_function("CEIL", 1, ceil_, deterministic=True)
    conn.create_function("FLOOR", 1, floor_, deterministic=True)
    conn.create_function("DATEDIFF", 2, datediff, deterministic=True)

    # เมนู Inventory Class ใช้ 2 ฟังก์ชันนี้คิดอายุสินค้า (MySQL มีอยู่แล้ว)
    def last_day(d):
        if d is None:
            return None
        y, m = int(str(d)[:4]), int(str(d)[5:7])
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        return date.fromordinal(nxt.toordinal() - 1).isoformat()

    def concat(*a):
        return None if any(x is None for x in a) else "".join(str(x) for x in a)

    conn.create_function("LAST_DAY", 1, last_day, deterministic=True)
    conn.create_function("CONCAT", -1, concat, deterministic=True)
