r"""明纬（MEAN WELL）规格书 -> catalog/items/meanwell.csv（逐字转录，不推测）

明纬规格书的 SPECIFICATION 页是“左侧参数名 + 右侧每个型号一列”的版式，文本层里每个数值都有坐标。
做法：找到 MODEL 行，以该行每个型号的 x 坐标为列；再读同一 y 的 DC VOLTAGE / RATED CURRENT / RATED POWER 行，
按最近列归属；输入电压范围与外形尺寸是整行通用值。

  python tools/ingest_meanwell.py MEANWELL-NDR-120 MEANWELL-SDR-240 ...
  python tools/ingest_meanwell.py --all           # catalog/sources 下全部 MEANWELL-*.pdf

读不全（型号/电压/电流任一缺）的列不入库，并打印出来。
"""
import argparse
import csv
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "catalog", "sources")
OUT = os.path.join(ROOT, "catalog", "items", "meanwell.csv")
FIELDS = ["brand", "maker", "type", "order_no", "name", "spec", "u_out", "i_out", "p_w", "u_in",
          "w", "h", "d", "source_id", "page"]
MODEL_RX = re.compile(r"^[A-Z]{2,4}(?:-[A-Z]{3})?-\d{2,4}[A-Z]?(?:-\d{1,2}[A-Z]?)?$")


def rows_by_y(words, tol=3.0):
    rows = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        yc = (w[1] + w[3]) / 2
        if rows and abs(rows[-1][0] - yc) <= tol:
            rows[-1][1].append(w)
        else:
            rows.append([yc, [w]])
    return [(y, sorted(ws, key=lambda w: w[0])) for y, ws in rows]


def label_of(ws, xmax):
    return " ".join(w[4] for w in ws if w[0] < xmax).upper()


def parse_pdf(path, sid):
    import pymupdf
    doc = pymupdf.open(path)
    out = []
    miss = []
    for pno in range(len(doc)):
        words = doc[pno].get_text("words")
        rows = rows_by_y(words)
        # 型号行：左侧标签含 MODEL，右侧 ≥1 个形如 NDR-120-24 的词
        for idx, (y, ws) in enumerate(rows):
            lab = [w for w in ws if w[4] == "MODEL"]
            if not lab:
                continue
            xlab = lab[0][2]
            cols = [w for w in ws if w[0] > xlab + 5 and MODEL_RX.match(w[4])]
            if not cols:
                continue
            xs = [(w[0] + w[2]) / 2 for w in cols]
            x_left = min(w[0] for w in cols) - 12   # 数值列起点；更左边是参数名
            models = [w[4] for w in cols]
            vals = {m: {} for m in models}
            # 往下扫到下一个 MODEL 行为止
            u_in = dims = ""
            for y2, ws2 in rows[idx + 1:]:
                if any(w[4] == "MODEL" for w in ws2):
                    break
                lab2 = label_of(ws2, x_left)
                right = [w for w in ws2 if w[0] >= x_left]
                if not right:
                    continue
                key = None
                if re.search(r"\bDC VOLTAGE\b", lab2):
                    key = "u_out"
                elif re.search(r"\bRATED CURRENT\b", lab2):
                    key = "i_out"
                elif re.search(r"\bRATED POWER\b", lab2):
                    key = "p_w"
                if key:
                    groups = {m: [] for m in models}
                    for w in right:
                        cx = (w[0] + w[2]) / 2
                        m = models[min(range(len(xs)), key=lambda i: abs(xs[i] - cx))]
                        groups[m].append(w[4])
                    for m, g in groups.items():
                        if g and key not in vals[m]:
                            vals[m][key] = " ".join(g)
                    continue
                txt = " ".join(w[4] for w in right)
                if not u_in and re.search(r"VOLTAGE RANGE", lab2) and "VAC" in txt:
                    u_in = txt
                if not dims:
                    md = re.search(r"(\d+(?:\.\d+)?)\s*\*\s*(\d+(?:\.\d+)?)\s*\*\s*(\d+(?:\.\d+)?)\s*mm", txt)
                    if md and "W*H*D" in txt.replace(" ", ""):
                        dims = md.groups()
            for m in models:
                v = vals[m]
                uo = re.match(r"([\d.]+)\s*V$", v.get("u_out", ""))
                io = re.match(r"([\d.]+)\s*A$", v.get("i_out", ""))
                pw = re.match(r"([\d.]+)\s*W$", v.get("p_w", ""))
                if not (uo and io):
                    miss.append(f"{m}({v})")
                    continue
                typ = "dc_ups" if m.startswith("DRC-") else ("psu_acc" if "RDN" in m else "psu")
                r = {k: "" for k in FIELDS}
                spec = f"{uo.group(1)}V {io.group(1)}A" + (f" {pw.group(1)}W" if pw else "")
                if u_in:
                    spec += f" | 输入 {u_in}"
                if dims:
                    spec += f" | {dims[0]}×{dims[1]}×{dims[2]}mm (W×H×D)"
                r.update(brand="明纬", maker="明纬企业股份有限公司", type=typ, order_no=m,
                         name=f"DIN 导轨开关电源 {m}" if typ == "psu" else m, spec=spec,
                         u_out=uo.group(1), i_out=io.group(1), p_w=pw.group(1) if pw else "",
                         u_in=u_in, source_id=sid, page=f"p{pno + 1}")
                if dims:
                    r["w"], r["h"], r["d"] = dims
                out.append(r)
    return out, miss


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    ids = a.ids
    if a.all:
        ids = sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(SRC, "MEANWELL-*.pdf")))
    old = {}
    if os.path.isfile(OUT):
        with open(OUT, encoding="utf-8-sig", newline="") as f:
            old = {r["order_no"]: r for r in csv.DictReader(f)}
    for sid in ids:
        rows, miss = parse_pdf(os.path.join(SRC, sid + ".pdf"), sid)
        for r in rows:
            old.setdefault(r["order_no"], r)
            if len(r["spec"]) > len(old[r["order_no"]]["spec"]):
                old[r["order_no"]] = r
        print(f"{sid}: {len(rows)} 条" + (f"；读不全未入库：{', '.join(miss)}" if miss else ""))
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for k in sorted(old):
            w.writerow(old[k])
    print(f"合计 {len(old)} -> {OUT}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
