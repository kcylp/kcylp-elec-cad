"""官方资料 -> 型号条目：从厂家样本 PDF 里机械抽取订货号候选，人工确认后入库。

流程（不造假的关键）：
  1) tools/fetch_source.py 存档官方 PDF 到 catalog/sources/
  2) python tools/catalog_ingest.py extract <source_id> [--brand 品牌] --> catalog/_staging/<source_id>.csv
     每行：候选订货号、上下文原文、页码、accept(留空=待定)
  3) 人工把确认过的行 accept 改成 1，补 type/name/order_no
  4) python tools/catalog_ingest.py import <source_id>  --> catalog/items/<brand>.csv
"""
import argparse
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "catalog", "sources")
STAGE = os.path.join(ROOT, "catalog", "_staging")
ITEMS = os.path.join(ROOT, "catalog", "items")

PATTERNS = {
    "siemens": r"\b6[A-Z]{2}\d{4}\s?[-‑–]\s?[0-9A-Z]{3}\s?[-‑–]\s?[0-9A-Z]{3}\b",
    "generic": r"\b[A-Z]{1,4}[0-9]{1,4}[A-Z]?\s?[-‑/]\s?[0-9A-Z]{2,6}(?:\s?[-‑/]\s?[0-9A-Z]{2,6}){1,3}\b",
}
FIELDS = ["accept", "brand", "type", "order_no", "name", "spec", "page", "context", "source_id"]


def _norm(s):
    return re.sub(r"\s+", " ", s.replace("‑", "-").replace("–", "-").replace("—", "-")).strip()


def extract(source_id, brand="", pattern="generic", min_len=6):
    txt = os.path.join(SRC, source_id + ".txt")
    if not os.path.isfile(txt):
        print(f"缺少文本：{txt}（先运行 fetch_source.py）")
        return 2
    pat = PATTERNS.get(pattern, pattern)
    rx = re.compile(pat)
    pages = open(txt, encoding="utf-8").read().split("=== p")
    rows, seen = [], set()
    for chunk in pages:
        m = re.match(r"(\d+)\n", chunk)
        page = int(m.group(1)) if m else ""
        body = _norm(chunk[m.end():] if m else chunk)
        for hit in rx.finditer(body):
            on = hit.group(0).strip()
            if len(on) < min_len or on in seen:
                continue
            seen.add(on)
            ctx = body[max(0, hit.start() - 90): hit.end() + 90]
            rows.append(dict(accept="", brand=brand, type="", order_no=on, name="", spec="",
                             page=page, context=ctx, source_id=source_id))
    os.makedirs(STAGE, exist_ok=True)
    out = os.path.join(STAGE, source_id + ".csv")
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"抽出 {len(rows)} 条候选 -> {out}")
    return 0


def do_import(source_id):
    stg = os.path.join(STAGE, source_id + ".csv")
    if not os.path.isfile(stg):
        print(f"缺少暂存：{stg}")
        return 2
    rows = [r for r in csv.DictReader(open(stg, encoding="utf-8-sig")) if str(r.get("accept", "")).strip() in ("1", "y", "Y", "是")]
    if not rows:
        print("没有 accept=1 的行，未导入")
        return 1
    by_brand = {}
    for r in rows:
        by_brand.setdefault(r["brand"] or "未标品牌", []).append(r)
    for brand, rs in by_brand.items():
        p = os.path.join(ITEMS, re.sub(r"[^\w一-龥]+", "_", brand) + ".csv")
        exist = []
        if os.path.isfile(p):
            exist = list(csv.DictReader(open(p, encoding="utf-8-sig")))
        keys = {(e.get("order_no") or "").strip() for e in exist}
        add = [r for r in rs if r["order_no"].strip() not in keys]
        if not add:
            print(f"{brand}: 无新增")
            continue
        fields = ["brand", "maker", "type", "order_no", "name", "spec", "source_id", "page", "note"]
        with open(p, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fields)
            w.writeheader()
            for e in exist:
                w.writerow({k: e.get(k, "") for k in fields})
            for r in add:
                w.writerow(dict(brand=brand, maker="", type=r["type"], order_no=r["order_no"], name=r["name"],
                                spec=r["spec"], source_id=source_id, page=r["page"], note=""))
        print(f"{brand}: 新增 {len(add)} 条 -> {os.path.basename(p)}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["extract", "import"])
    ap.add_argument("source_id")
    ap.add_argument("--brand", default="")
    ap.add_argument("--pattern", default="generic")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    return extract(a.source_id, a.brand, a.pattern) if a.mode == "extract" else do_import(a.source_id)


if __name__ == "__main__":
    sys.exit(main())
