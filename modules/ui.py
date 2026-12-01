"""
ui.py : ตัวช่วยแสดงผลบนหน้าจอ (ตาราง, ตัวเลข, ถามผู้ใช้)
"""
from tabulate import tabulate


def baht(x):
    return "-" if x is None else f"{float(x):,.0f}"


def num(x, d=1):
    return "-" if x is None else f"{float(x):,.{d}f}"


def pct(x, d=0):
    return "-" if x is None else f"{float(x):,.{d}f}%"


def table(rows, headers, fmt=None):
    """rows: list ของ dict · headers: [(key, หัวตาราง)] · fmt: {key: ฟังก์ชันแปลงค่า}"""
    fmt = fmt or {}
    body = [[fmt.get(k, lambda v: "-" if v is None else v)(r.get(k)) for k, _ in headers] for r in rows]
    print(tabulate(body, headers=[h for _, h in headers], tablefmt="simple", disable_numparse=True))


def title(text):
    print("\n" + "═" * 70)
    print(f"  {text}")
    print("═" * 70)


def section(text):
    print(f"\n── {text} " + "─" * max(0, 60 - len(text)))


def ask(prompt, default=None):
    s = input(f"{prompt}{f' [{default}]' if default is not None else ''}: ").strip()
    return s if s else (default if default is not None else "")


def ask_float(prompt, default=None):
    while True:
        s = ask(prompt, default)
        try:
            return float(s)
        except (TypeError, ValueError):
            print("   กรุณาพิมพ์ตัวเลข")


def confirm(prompt):
    return ask(f"{prompt} (y/n)", "n").lower() in ("y", "yes", "ใช่")


def pause():
    input("\n(กด Enter เพื่อกลับเมนู)")


def stars_text(n):
    n = int(n or 0)
    return "★" * n + "☆" * (5 - n)
