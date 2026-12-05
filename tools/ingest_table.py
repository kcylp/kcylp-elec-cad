r"""官方样本 PDF 中的订货表 -> catalog/items/<file>.csv（逐字转录，不推测）

用 PyMuPDF 识别 PDF 表格，凡是某一格完整匹配订货号正则的行即为一条：
  order_no  = 该格原文
  name      = 本行第一个非空、非订货号的格子（空则沿用上一行，即合并单元格）
  spec      = 本行其余非空格子按原顺序用 " | " 连接
  page      = 页码
可选从 spec 中读点数（--io）与端口数（--ports），读不出就留空。

用法:
  python tools/ingest_table.py SOURCE_ID --brand 西门子 --type switch --pattern "6GK5\d{3}-\w{5}-\w{4}" \
         --out siemens_net.csv [--io] [--ports] [--keep-name "XB|XC"] [--maker ...]
多次运行写同一个 --out 时按 order_no 合并（后写覆盖先写）。
"""
import argparse
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "catalog", "sources")
ITEMS = os.path.join(ROOT, "catalog", "items")
FIELDS = ["brand", "maker", "type", "order_no", "name", "spec", "di", "dq", "ai", "aq", "ports", "fo_ports",
          "w", "h", "d", "source_id", "page"]


def io_counts(text):
    sys.path.insert(0, HERE)
    from ingest_siemens_tst import io_counts as f
    got = f(text)
    # 中文样本写法：16 点输入 / 8路模拟量输入
    for m in re.finditer(r"(\d{1,3})\s*(?:点|路|通道)\s*(数字量|开关量)?\s*(输入|输出)", text):
        k = ("DI" if m.group(3) == "输入" else "DQ") if m.group(2) or "模拟" not in text[m.start():m.end() + 4] else None
        if k:
            got[k] = got.get(k, 0) + int(m.group(1))
    for m in re.finditer(r"(\d{1,3})\s*(?:点|路|通道)\s*模拟量\s*(输入|输出)", text):
        k = "AI" if m.group(2) == "输入" else "AQ"
        got[k] = got.get(k, 0) + int(m.group(1))
    return got


def rows_of(pdf, pattern):
    """逐表识别：名称列 = 命中行里“第一个非空格”最常出现的列；该列为空时沿用上一行名称（合并单元格）。
    以 “•” 开头的名称是上一个分组标题下的子项，名称前补上分组标题（如 “SITOP UPS1600 • with USB interface”）。"""
    import pymupdf
    from collections import Counter
    rx = re.compile(r"^\s*(" + pattern + r")\s*$")
    doc = pymupdf.open(pdf)
    out = []
    clean = lambda c: re.sub(r"[\x00-\x08\x0b-\x1f]", "", re.sub(r"\s+", " ", (c or ""))).replace("\xad ", "").strip()
    for pno in range(len(doc)):
        try:
            tabs = doc[pno].find_tables()
        except Exception:  # noqa: BLE001
            continue
        for t in tabs.tables:
            rows = [[clean(c) for c in row] for row in t.extract()]
            marks = [[i for i, c in enumerate(row) if rx.match(c)] for row in rows]
            hits = [(row, h) for row, h in zip(rows, marks) if h]
            if not hits:
                continue
            firsts = Counter(next((i for i, c in enumerate(row) if c and i not in h), -1) for row, h in hits)
            name_col = firsts.most_common(1)[0][0]
            last_name, group = "", ""
            for row, h in zip(rows, marks):
                cell = row[name_col] if 0 <= name_col < len(row) else ""
                if not h:
                    if cell and not cell.startswith("•"):
                        group = cell
                    continue
                name = cell if name_col not in h else ""
                if name and not name.startswith("•"):
                    group = name
                if name.startswith("•") and group:
                    name = f"{group} {name}"
                if name:
                    last_name = name
                else:
                    name = last_name
                for i in h:
                    order = rx.match(row[i]).group(1)
                    rest = [c for j, c in enumerate(row) if j not in h and j != name_col and c]
                    out.append({"order_no": order, "name": name, "spec": " | ".join(rest), "page": f"p{pno + 1}"})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source_id")
    ap.add_argument("--brand", required=True)
    ap.add_argument("--maker", default="")
    ap.add_argument("--type", required=True)
    ap.add_argument("--pattern", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--io", action="store_true")
    ap.add_argument("--ports", action="store_true")
    ap.add_argument("--cn-name", default="", help="中文类名，写入 name 前缀")
    ap.add_argument("--type-rule", action="append", default=[],
                    help="正则=类型，按 name+spec 匹配改写类型，如 '^SFP=sfp'（可多次）")
    ap.add_argument("--dims", action="store_true", help="从 spec 读 “W x H x D” 尺寸(mm)")
    ap.add_argument("--skip", default="", help="name+spec 匹配该正则的行不入库")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    pdf = os.path.join(SRC, a.source_id + ".pdf")
    rs = rows_of(pdf, a.pattern)
    path = os.path.join(ITEMS, a.out)
    old = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8-sig", newline="") as f:
            old = {r["order_no"]: r for r in csv.DictReader(f)}
    n = 0
    for r in rs:
        row = {k: "" for k in FIELDS}
        row.update(brand=a.brand, maker=a.maker, type=a.type, order_no=r["order_no"],
                   name=(f"{a.cn_name} {r['name']}".strip() if a.cn_name else r["name"]),
                   spec=r["spec"], source_id=a.source_id, page=r["page"])
        full = f"{r['name']} {r['spec']}"
        if a.skip and re.search(a.skip, full):
            continue
        for rule in a.type_rule:
            rx, _, t = rule.rpartition("=")
            if re.search(rx, r["name"]):
                row["type"] = t
                break
        if a.io:
            for k, v in io_counts(full).items():
                row[k.lower()] = v
        if a.dims:
            m = re.search(r"(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)", r["spec"])
            if m:
                row["w"], row["h"], row["d"] = (m.group(i).replace(",", ".") for i in (1, 2, 3))
        if a.ports:
            m = re.search(r"\|\s*(\d{1,2})\s*(?:\||$)", " | " + r["spec"] + " |")
            if m:
                row["ports"] = m.group(1)
            m = re.search(r"(\d)\s*[x×]\s*(?:SC|LC|ST|SFP|BFOC)", r["spec"])
            if m:
                row["fo_ports"] = m.group(1)
        old[row["order_no"]] = row
        n += 1
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(old.values())
    print(f"{a.source_id}: 识别 {n} 行 -> {a.out}（共 {len(old)} 条）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
