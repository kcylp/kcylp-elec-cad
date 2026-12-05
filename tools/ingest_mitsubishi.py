r"""三菱电机 PLC 样本末尾的 “Products List” -> catalog/items/mitsubishi.csv（逐字转录，不推测）

样本的产品一览表是规则表格：第一列 Model，中间若干规格列，最后一列为说明页码。
  * 同一分组内空白格 = 与上一行相同（样本的合并单元格），按列向下沿用；遇到分组标题（“u Input module”）清空。
  * “—”（文本层里常是乱码 ��）表示没有，不沿用。
  * 停产（Production will be discontinued / discontinued）的行一律不入库。

  python tools/ingest_mitsubishi.py MITSUBISHI-IQF-CAT --pages 277-283 --pattern "FX\d[A-Z0-9]*-[A-Z0-9/\-]+"
"""
import argparse
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "catalog", "sources")
OUT = os.path.join(ROOT, "catalog", "items", "mitsubishi.csv")
FIELDS = ["brand", "maker", "type", "order_no", "name", "spec", "di", "dq", "ai", "aq",
          "w", "h", "d", "source_id", "page"]
DASH = {"—", "-", "–", "−", "��", "��", "�"}

# 分组标题/规格文字 -> 类型（依次匹配，先中先得）
TYPE_RULES = [
    (r"CPU modules?$", "plc_cpu"),
    (r"safety", "plc_safety"),
    (r"Extension module \(extension connector type\), for|CPU module, for 24 V DC power supply", "plc_acc"),
    (r"power supply|PSU", "plc_ps"),
    (r"\bbase\b|base unit|extension cable|bus conversion|connector conversion|memory card|battery", "plc_acc"),
    (r"input/output module|I/O module", "plc_dio"),
    (r"\binput module", "plc_di"),
    (r"\boutput module", "plc_dq"),
    (r"thermocouple|resistance temperature|temperature sensor|temperature input", "plc_tc"),
    (r"temperature control", "plc_tm"),
    (r"analog input.*analog output|analog I/O", "plc_aio"),
    (r"analog input|multi input", "plc_ai"),
    (r"analog output", "plc_aq"),
    (r"high-speed counter|positioning|motion|pulse|SSC", "plc_tm"),
    (r"RS-?232|RS-?485|RS-?422|serial|communication|CC-Link|Ethernet|EtherNet/IP|PROFIBUS|PROFINET|"
     r"CANopen|AnyWireASLINK|DeviceNet|Modbus|network|master|slave|OPC", "plc_cm"),
]


# Product name / Type 列里的短名称 -> 类型（iQ-R / Q / L 样本的写法）
HEAD_RULES = [
    (r"CPU packages?|CPU options", "plc_acc"),
    (r"\bbase\b|blank cover|space module|extension cable|battery|memory card|display unit|connector|"
     r"terminal block", "plc_acc"),
    (r"CPU\b", "plc_cpu"),
    (r"safety", "plc_safety"),
    (r"power supply", "plc_ps"),
    (r"adapter", "plc_acc"),
    (r"Ethernet|CC-Link|MELSECNET|PROFIBUS|PROFINET|DeviceNet|CANopen|FL-net|BACnet|serial communication|"
     r"intelligent communication|network|AnyWire|AS-i|MES interface|OPC", "plc_cm"),
    (r"high-speed counter|positioning|motion|pulse|flexible high-speed|loop control|temperature control", "plc_tm"),
    (r"thermocouple|temperature input|RTD|resistance temperature", "plc_tc"),
    (r"analog input|A/D convert|analog-digital", "plc_ai"),
    (r"analog output|D/A convert|digital-analog", "plc_aq"),
    (r"I/O combined|input/output", "plc_dio"),
    (r"\binput\b", "plc_di"),
    (r"\boutput\b", "plc_dq"),
]


def classify(text, strong):
    rules = HEAD_RULES if strong else TYPE_RULES[1:]
    for rx, ty in rules:
        if re.search(rx, text, re.I):
            return ty
    return None


def clean(c):
    c = re.sub(r"\s+", " ", (c or "")).strip()
    return c.replace(" ", " ")


def is_dash(c):
    return c in DASH or (c and all(ch in "�—-–−" for ch in c))


def points(c):
    m = re.match(r"^(\d{1,3})\s*points?$", c or "")
    return int(m.group(1)) if m else None


def io_from_spec(spec):
    got = {}
    m = re.search(r"(\d+)\s*ch\s+analog input\s*/\s*(\d+)\s*ch\s+analog output", spec, re.I)
    if m:
        return {"ai": int(m.group(1)), "aq": int(m.group(2))}
    for k, rx in (("ai", r"(\d+)\s*ch(?:annels?)?\s+(?:analog input|multi input|temperature sensor|"
                         r"thermocouple|resistance temperature|temperature input)"),
                  ("aq", r"(\d+)\s*ch(?:annels?)?\s+analog output"),
                  ("di", r"(\d+)\s*points?\s+input"), ("dq", r"(\d+)\s*points?\s+output")):
        m = re.search(rx, spec, re.I)
        if m:
            got[k] = int(m.group(1))
    return got


def ingest(sid, pages, pattern):
    import pymupdf
    doc = pymupdf.open(os.path.join(SRC, sid + ".pdf"))
    mrx = re.compile(r"^(" + pattern + r")\b(.*)$")
    out = {}
    skipped = []
    last_hdr = None
    for pno in pages:
        for t in doc[pno - 1].find_tables().tables:
            rows = [[clean(c) for c in r] for r in t.extract()]
            if not rows:
                continue
            if not any(c.lower().startswith("model") for c in rows[0]):
                # 表格被版面拆开时，后半截没有表头：列数相同且型号列命中型号，就沿用上一张表的表头
                if last_hdr and len(rows[0]) == len(last_hdr):
                    mc = next(i for i, c in enumerate(last_hdr) if c.lower().startswith("model"))
                    if any(mrx.match(r[mc] or "") for r in rows):
                        rows = [last_hdr] + rows
                if not any(c.lower().startswith("model") for c in rows[0]):
                    # 表头只是分组标题（如 “Network modules”）：某列 ≥3 格命中型号即视为型号列，左边是名称、右边是说明
                    hits = [sum(1 for r in rows if i < len(r) and mrx.match(r[i] or "")) for i in range(len(rows[0]))]
                    if hits and max(hits) >= 3:
                        mc = hits.index(max(hits))
                        rows = [["Product name" if i < mc else ("Model" if i == mc else "Outline")
                                 for i in range(len(rows[0]))]] + rows[1:]
                if not any(c.lower().startswith("model") for c in rows[0]):
                    continue
            if rows[0] and rows[0][0].lower().startswith("item"):
                continue        # 对照表（Item 列是机型简称，不是订货型号）
            last_hdr = rows[0]
            hdr = rows[0]
            mcol = next(i for i, c in enumerate(hdr) if c.lower().startswith("model"))
            pcol = len(hdr) - 1 if "page" in hdr[-1].lower() else None
            sub = rows[1] if len(rows) > 1 and not mrx.match(rows[1][mcol] or "") and any(rows[1]) else None
            names = []
            for i in range(len(hdr)):
                a = hdr[i] or (names[-1].split("/")[0] if names else "")
                b = (sub[i] if sub else "") or ""
                names.append((a + ("/" + b if b else "")).strip("/"))
            carry = {}
            section = ""
            disc_next = False
            for ri, r in enumerate(rows[1:], 1):
                cell = r[mcol]
                m = mrx.match(cell) if cell else None
                if not m:
                    others = [c for i, c in enumerate(r) if i != mcol and c]
                    head = cell or (others[0] if len(others) == 1 else "")
                    if head and re.search(r"discontinu", head, re.I):
                        continue        # 停产说明是上一行型号格的续行，不是分组标题
                    if head and not others[1:] and re.search(r"[a-z]\s|\s[a-z]", head):   # 像型号的格子不当分组标题
                        section = re.sub(r"^[un\s]+|\s*n+$", "", head).strip()
                        carry = {}
                    continue
                model = m.group(1)
                if disc_next:
                    disc_next = False
                    skipped.append(model)
                    continue
                rowtxt = " ".join(r) + " " + " ".join(rows[ri + 1]) if ri + 1 < len(rows) else " ".join(r)
                if re.search(r"discontinu", m.group(2) + " " + " ".join(r), re.I) or \
                        (ri + 1 < len(rows) and not any(rows[ri + 1][mcol:mcol + 1]) and
                         re.search(r"discontinu", " ".join(rows[ri + 1]), re.I)):
                    skipped.append(model)
                    continue
                vals = {}
                for i, c in enumerate(r):
                    if i in (mcol, pcol):
                        continue
                    if c:
                        carry[i] = c
                        vals[i] = c
                    elif i in carry:
                        vals[i] = carry[i]
                parts = []
                di = dq = None
                for i in sorted(vals):
                    v = vals[i]
                    if is_dash(v):
                        continue
                    nm = names[i] if i < len(names) else ""
                    if "Input" in nm and points(v) is not None and di is None:
                        di = points(v)
                    if "Output" in nm and points(v) is not None and dq is None:
                        dq = points(v)
                    parts.append(v if not nm or nm.lower().startswith("spec") else f"{nm}: {v}")
                spec = " | ".join(parts)
                key = section + " " + spec
                # 分类优先看“分组标题 + Product name/Type/Item 列”，再看规格描述
                head = " ".join([section] + [vals[i] for i in sorted(vals) if i < len(names) and
                                             re.match(r"(product name|type|item)", names[i], re.I)])
                typ = classify(head, strong=True) or classify(spec, strong=False) or "plc_acc"
                if typ == "plc_tc" and re.search(r"resistance|RTD|Pt100", key, re.I):
                    typ = "plc_rtd"
                outline = " ".join(vals[i] for i in sorted(vals) if i < len(names) and
                                   re.match(r"(outline|spec)", names[i], re.I))
                n = re.search(r"\b(\d{1,3})\s*points?\b", outline)
                if n and typ in ("plc_di", "plc_dq") and di is None and dq is None:
                    if typ == "plc_di":
                        di = int(n.group(1))
                    else:
                        dq = int(n.group(1))
                ch = re.search(r"\b(\d{1,2})\s*(?:channels?|ch)\b", outline, re.I)
                if ch and typ in ("plc_ai", "plc_tc", "plc_rtd") and "ai" not in io_from_spec(spec):
                    rr_ai = int(ch.group(1))
                else:
                    rr_ai = None
                if ch and typ == "plc_aq" and "aq" not in io_from_spec(spec):
                    rr_aq = int(ch.group(1))
                else:
                    rr_aq = None
                rr = {k: "" for k in FIELDS}
                rr.update(brand="三菱", maker="三菱电机自动化（中国）有限公司", type=typ, order_no=model,
                          name=(section + " " + model).strip(), spec=spec, source_id=sid, page=f"p{pno}")
                io = io_from_spec(spec)
                if di is not None:
                    io["di"] = di
                if dq is not None:
                    io["dq"] = dq
                if rr_ai is not None:
                    io["ai"] = rr_ai
                if rr_aq is not None:
                    io["aq"] = rr_aq
                for k, v in io.items():
                    rr[k] = str(v)
                if model not in out or len(spec) > len(out[model]["spec"]):
                    out[model] = rr
    return out, skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source_id")
    ap.add_argument("--pages", required=True, help="如 277-283")
    ap.add_argument("--pattern", required=True)
    a = ap.parse_args()
    lo, _, hi = a.pages.partition("-")
    pages = range(int(lo), int(hi or lo) + 1)
    rows, skipped = ingest(a.source_id, pages, a.pattern)
    old = {}
    if os.path.isfile(OUT):
        with open(OUT, encoding="utf-8-sig", newline="") as f:
            old = {r["order_no"]: r for r in csv.DictReader(f)}
    old.update(rows)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for k in sorted(old):
            w.writerow(old[k])
    print(f"{a.source_id}: {len(rows)} 条（停产跳过 {len(skipped)}）-> {OUT}（合计 {len(old)}）")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
