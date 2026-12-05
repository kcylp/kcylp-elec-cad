r"""官方样本的“文字行”订货表 -> catalog/items/<file>.csv（逐字转录，不推测）

适用于样本里不是表格、而是一行一个型号的排版（如 “AM600-CPU1608TN 01440064 Yes 16 x high-speed inputs …”）。
每一行用 --model 正则找型号；可选 --code 正则找物料号（写入 part_no）；整行去掉型号/物料号后即为 spec。

  python tools/ingest_lines.py INOVANCE-AM600-BR --brand 汇川 --maker 深圳市汇川技术股份有限公司 \
      --model "(?:AM\d{3}|GL10|GR10)-[A-Z0-9-]+" --code "\b0144\d{4}\b" --out inovance.csv \
      --type-rule "CPU=plc_cpu" --type-rule "-PS\d=plc_ps" ... [--io] [--skip REGEX]

规则：
  * type 由 --type-rule "正则=类型" 依次匹配“型号 + 描述”，第一个命中的生效；全不中则该行不入库并打印出来。
  * --io：从英文/中文描述读点数（16 x digital inputs / 8 x relay outputs / 4 x analog inputs / 16点输入）。
  * 同一个 --out 多次运行按 order_no 合并。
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
FIELDS = ["brand", "maker", "type", "order_no", "part_no", "name", "spec", "di", "dq", "ai", "aq", "ports",
          "fo_ports", "w", "h", "d", "source_id", "page"]

IO_RX = [
    ("di", r"(\d{1,3})\s*x\s*(?:channel\s+)?(?:(?!inputs?|outputs?|\d+\s*x\s)[\w()/\- ]){0,40}?(?:digital|high-speed)\s+inputs?"),
    ("dq", r"(\d{1,3})\s*x\s*(?:channel\s+)?(?:(?!inputs?|outputs?|\d+\s*x\s)[\w()/\- ]){0,40}?(?:relay|transistor|digital|high-speed)\s+outputs?"),
    ("ai", r"(\d{1,3})\s*x\s*(?:channel\s+)?(?:analog\s+inputs?|thermal resistance|thermocouple)"),
    ("aq", r"(\d{1,3})\s*x\s*(?:channel\s+)?analog\s+outputs?"),
    ("di", r"(\d{1,3})\s*(?:点|路)\s*(?:数字量|开关量)?\s*输入"),
    ("dq", r"(\d{1,3})\s*(?:点|路)\s*(?:数字量|开关量|继电器|晶体管)?\s*输出"),
    ("ai", r"(\d{1,3})\s*(?:点|路|通道)\s*模拟量\s*输入"),
    ("aq", r"(\d{1,3})\s*(?:点|路|通道)\s*模拟量\s*输出"),
    ("di", r"\b(\d{1,3})\s+inputs\b"),
    ("dq", r"\b(\d{1,3})\s+outputs\b"),
    ("di", r"\b(\d{1,3})\s*DI\b"),
    ("dq", r"\b(\d{1,3})\s*D[OQ]\b"),
]


def io_of(text):
    got = {}
    used = []
    for k, rx in IO_RX:
        for m in re.finditer(rx, text, re.I):
            if any(m.start() < e and s < m.end() for s, e in used):
                continue
            n = int(m.group(1))
            if 0 < n <= 256:
                got[k] = got.get(k, 0) + n
                used.append((m.start(), m.end()))
    return got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source_id")
    ap.add_argument("--brand", required=True)
    ap.add_argument("--maker", default="")
    ap.add_argument("--model", required=True, help="型号正则（整行内搜索）")
    ap.add_argument("--code", default="", help="物料号/订货号正则，写入 part_no")
    ap.add_argument("--out", required=True)
    ap.add_argument("--type-rule", action="append", default=[])
    ap.add_argument("--io", action="store_true")
    ap.add_argument("--skip", default="")
    ap.add_argument("--cn-name", default="")
    ap.add_argument("--pair-spec", default="", help="规格表表头配对出的型号统一写入的描述")
    ap.add_argument("--pair-extra", default="", help="配对型号所在页中匹配该正则的行（连同下一行）并入描述，如 \"^Built.in I/Os\"")
    ap.add_argument("--require-code", action="store_true", help="只收带物料号的行（排除示意图里的型号标注）")
    a = ap.parse_args()

    txt = os.path.join(SRC, a.source_id + ".txt")
    if not os.path.isfile(txt):
        sys.exit(f"缺少 {txt}，先用 tools/fetch_source.py 抓取")
    rules = []
    for r in a.type_rule:
        rx, _, t = r.rpartition("=")
        rules.append((re.compile(rx), t))
    mrx = re.compile(a.model)
    crx = re.compile(a.code) if a.code else None
    page = 0
    rows = {}
    miss = []
    lines = []
    with open(txt, encoding="utf-8") as f:
        for line in f:
            pm = re.match(r"^\s*=+\s*(?:page\s*|p)(\d+)", line, re.I)
            if pm:
                page = int(pm.group(1))
                continue
            line = re.sub(r"\s+", " ", line).strip()
            line = line.replace("ﬀ", "ff").replace("ﬁ", "fi").replace("ﬂ", "fl")
            if line:
                lines.append((page, line))

    def put(model, code, spec, pg):
        if a.require_code and not code:
            return
        if a.skip and re.search(a.skip, model + " " + spec):
            return
        typ = next((t for rx, t in rules if rx.search(model + " " + spec)), None)
        if not typ:
            miss.append(model)
            return
        r = {k: "" for k in FIELDS}
        r.update(brand=a.brand, maker=a.maker, type=typ, order_no=model, part_no=code,
                 name=(a.cn_name + " " + model).strip() if a.cn_name else model, spec=spec,
                 source_id=a.source_id, page=f"p{pg}" if pg else "")
        if a.io:
            for k, v in io_of(spec).items():
                r[k] = str(v)
        if model in rows and len(rows[model]["spec"]) >= len(spec):
            return             # 同一型号出现多次时保留描述最完整的一行
        rows[model] = r

    CODE_ROW = re.compile(r"^(Part number|Material code|Ordering code|Order(?:ing)? no\.?|订货号|物料编码|物料号)\b", re.I)
    for i, (pg, line) in enumerate(lines):
        ms = list(mrx.finditer(line))
        if not ms:
            continue
        # 规格表表头：一行多个型号，紧跟 “Part number 0144… 0144…” 一行，按列序一一对应
        if len(ms) >= 2 and crx:
            nxt = [l for p2, l in lines[i + 1:i + 3] if CODE_ROW.match(l)]
            if nxt:
                codes = crx.findall(nxt[0])
                if len(codes) == len(ms):
                    extra = ""
                    if a.pair_extra:
                        same = [j for j in range(i + 1, len(lines)) if lines[j][0] == pg]
                        hit = next((j for j in same if re.search(a.pair_extra, lines[j][1])), None)
                        if hit is not None:
                            extra = " ".join(l for _, l in lines[hit:hit + 2])
                    for m, c in zip(ms, codes):
                        put(m.group(0).strip().rstrip("/"), c, (a.pair_spec + " " + extra).strip(), pg)
                    continue
        m = ms[0]
        # 单型号规格页：“Model H5U-1614MTD” … 同页 “Ordering code 01440087”
        if crx and re.match(r"^(Model|型号)\s", line) and not crx.search(line):
            same = [l for p2, l in lines[i + 1:] if p2 == pg]
            crow = [l for l in same if CODE_ROW.match(l) and len(crx.findall(l)) == 1]
            if crow:
                extra = ""
                if a.pair_extra:
                    js = [j for j in range(len(lines)) if lines[j][0] == pg and re.search(a.pair_extra, lines[j][1])]
                    if js:
                        extra = " ".join(l for _, l in lines[js[0]:js[0] + 2])
                put(m.group(0).strip(), crx.findall(crow[0])[0], (a.pair_spec + " " + extra).strip(), pg)
                continue
        model = m.group(0).strip().rstrip("/")
        rest = line[:m.start()] + " " + line[m.end():]
        code = ""
        if crx:
            c = crx.search(rest)
            if c:
                code = c.group(0)
                rest = rest[:c.start()] + " " + rest[c.end():]
        spec = re.sub(r"^\s*(Yes|No)\b", "", re.sub(r"\s+", " ", rest).strip()).strip(" ,;|")
        # 描述折到下一行：本行只剩分类词/空，下一行又不含型号，则取下一行
        if code and i + 1 < len(lines) and not mrx.search(lines[i + 1][1]) and not re.search(r"\d+\s*x\s|\d", spec):
            spec = (spec + " " + lines[i + 1][1]).strip()
        put(model, code, spec, pg)

    os.makedirs(ITEMS, exist_ok=True)
    out = os.path.join(ITEMS, a.out)
    old = {}
    if os.path.isfile(out):
        with open(out, encoding="utf-8-sig", newline="") as f:
            old = {r["order_no"]: r for r in csv.DictReader(f)}
    old.update(rows)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for k in sorted(old):
            w.writerow({x: old[k].get(x, "") for x in FIELDS})
    print(f"{a.source_id}: 新增/更新 {len(rows)} 条 -> {out}（合计 {len(old)}）")
    if miss:
        print("未匹配类型（未入库）：", ", ".join(sorted(set(miss))))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
