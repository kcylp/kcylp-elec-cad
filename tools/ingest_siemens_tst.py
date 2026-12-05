"""西门子 TIA Selection Tool 产品总览导出（官方 PDF）-> catalog/items/siemens_tst.csv

导出 PDF 由 mall.industry.siemens.com 生成，每行“订货号+官方短描述”，按章节分组。
本脚本只做确定性解析：订货号与描述逐字照抄，点数只从描述里的 “DI 16x / 14DI / 4 AI” 等字样读取，
宽度只取描述里写明的 “(35mm)”。读不出来的字段留空，不推测。

用法: python tools/ingest_siemens_tst.py            # 处理 catalog/sources/SIEMENS-*-TST.txt
"""
import csv
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "catalog", "sources")
OUT = os.path.join(ROOT, "catalog", "items", "siemens_tst.csv")
BASE = os.path.join(ROOT, "catalog", "items", "siemens.csv")

FIELDS = ["brand", "maker", "type", "order_no", "name", "spec", "family", "di", "dq", "ai", "aq",
          "w", "h", "d", "siplus", "source_id", "page"]
ART = re.compile(r"^((?:6E[SP]|6AG|6GK|6AV|6EP|7MH)\d{4}-[0-9A-Z]{5}-[0-9A-Z]{4})(.*)$")
OTHER_ART = re.compile(r"^\d[A-Z]{2}\d{4}-?[0-9A-Z]")     # 3RK/6XV/6DL/4NC 等其他产品线：不入库，也不当章节标题
FAMILY = {"S71500": "S7-1500", "S71200": "S7-1200", "S71200G2": "S7-1200 G2", "ET200SP": "ET 200SP",
          "ET200MP": "ET 200MP", "HMI-COMFORT": "HMI Comfort", "HMI-UCP": "HMI Unified Comfort",
          "HMI-UBP": "HMI Unified Basic"}
SKIP_HEAD = ("Article number", "Compare technical", "Product overview", "Page ", ": Safety", "* By clicking",
             "©", "=== p")


def io_counts(desc):
    """只认描述里明写的点数：DI 16x / 14DI / F-DI 4 / AI 2 X U/I。RQ（继电器输出）、DO 计入 DQ，AO 计入 AQ。"""
    d = re.sub(r"(?<=\d)DO\b", "DQ", desc)
    d = re.sub(r"\bDO\b", "DQ", d)
    d = re.sub(r"\bRQ\b", "DQ", d)
    d = re.sub(r"(?<=\d)AO\b", "AQ", d)
    d = re.sub(r"\bAO\b", "AQ", d)
    got = {}
    spans = []
    for m in re.finditer(r"\b(?:F-)?(DI|DQ|AI|AQ)\s*(\d{1,3})(?:/(\d{1,3}))?\s*[xX]", d):
        got[m.group(1)] = got.get(m.group(1), 0) + int(m.group(3) or m.group(2))
        spans.append(m.span())
    for m in re.finditer(r"(?<![\w.\-])(\d{1,3})\s*(?:[xX]\s*)?(?:F-)?(DI|DQ|AI|AQ)\b", d):
        if any(a <= m.start() < b for a, b in spans):
            continue
        got[m.group(2)] = got.get(m.group(2), 0) + int(m.group(1))
        spans.append(m.span())
    for m in re.finditer(r"\b(?:F-)?(DI|DQ|AI|AQ)\s+(\d{1,3})(?=\s*(?:/|,|$))", d):
        if any(a <= m.start() < b for a, b in spans):
            continue
        got[m.group(1)] = got.get(m.group(1), 0) + int(m.group(2))
    for m in re.finditer(r"\b(?:F-)?(DQ)\s+(?:NO-mA|NO|COni|CO)\s*(\d{1,2})\s*[xX]", d):
        if any(a <= m.start() < b for a, b in spans):
            continue
        got["DQ"] = got.get("DQ", 0) + int(m.group(2))
        spans.append(m.span())
    return {k: v for k, v in got.items() if 0 < v <= 256}


def order_is_psu(d):
    return bool(re.search(r"\bPS/\d?AC|\bPM\s?1[25]07|\bPSU\d|SITOP", d))


def classify(section, sub, desc):
    s, t, d = section.lower(), sub.lower(), desc
    dl = d.lower()
    if "cpu" in dl and ("central processing" in s or "cpu" in t or re.search(r"\bCPU\s?\d{4}", d)):
        return ("plc_cpu_f" if re.search(r"CPU\s?\d{4}[A-Z]*F", d) else "plc_cpu"), "PLC CPU"
    if "signal board" in dl or re.search(r"\bSB\s?12\d\d", d):
        return "plc_sb", "信号板"
    if "battery board" in dl:
        return "plc_bb", "电池板"
    if "interface" in s or re.search(r"\bIM\s?155", d):
        return "plc_im", "接口模块"
    if "system power" in s or re.search(r"\bPS\s?\d+W", d):
        return "plc_ps", "系统电源模块"
    if "load current" in s or "power suppl" in s or order_is_psu(d) or re.search(r"\bPM\s?\d{3,4}", d):
        return "psu", "负载电源模块"
    if re.search(r"F-PM-E|\bPM-E\b", d):
        return "plc_pm", "电源模块(ET 200SP)"
    if "energy meter" in dl or "emeter" in dl or re.search(r"\bAI EM\b", d) or "SM 1238" in d:
        return "plc_em", "电能计量模块"
    if "siwarex" in dl or re.search(r"\bWP3\d\d", d):
        return "plc_tm", "称重模块"
    if "communication" in s or "communication" in t or re.search(r"\b(CM|CP)\s?\d{4}|\bCM\b|\bcm DP\b", d):
        return "plc_cm", "通信模块"
    if "technology" in s or "technology" in t or "TM " in d:
        return "plc_tm", "工艺模块"
    if "panel" in s or "hmi" in dl:
        return "hmi", "触摸屏"
    acc_kw = ("memory card", "smc", "front connector", "connector block", "connector keyed", "bu-cover",
              "bu type", "baseunit", "base unit", "basecarrier", "io-socket", "identifier", "label",
              "mounting rail", "simulator", "potentiometer module", "servermodul", "server module", "potdis",
              "shield", "front door", "cover", "door kit", "bus adapter", "busadapter", "cable", "manual",
              "terminal block", "spare", "fan", "display", "coding element", "connector", "stecker",
              "legal for trade")
    if any(k in dl for k in acc_kw) or re.search(r"\bBU\d", d) or "accessor" in s or any(
            k in t for k in ("accessor", "label", "miscellaneous", "memory card", "front connector",
                             "terminal block", "baseunit", "base unit", "cover", "front door", "basecarrier")):
        return "plc_acc", "附件"
    io = io_counts(d)
    if io:
        ks = set(k for k, v in io.items() if v)
        if ks == {"DI"}:
            return "plc_di", "数字量输入模块"
        if ks == {"DQ"}:
            return "plc_dq", "数字量输出模块"
        if ks == {"AI"}:
            if "RTD" in d and "TC" not in d:
                return "plc_rtd", "热电阻输入模块"
            if re.search(r"\bTC\b", d) and "RTD" not in d:
                return "plc_tc", "热电偶输入模块"
            return "plc_ai", "模拟量输入模块"
        if ks == {"AQ"}:
            return "plc_aq", "模拟量输出模块"
        if ks <= {"DI", "DQ"}:
            return "plc_dio", "数字量输入输出模块"
        return "plc_aio", "模拟量输入输出模块"
    if re.search(r"\bDI\b", d) and "digital input" in t:
        return "plc_di", "数字量输入模块"
    if re.search(r"\bF-RQ\b|\bRQ\b", d) or "digital output" in t:
        return "plc_dq", "数字量输出模块"
    if re.search(r"\bRTD\b", d) and "analog" in s:
        return "plc_rtd", "热电阻输入模块"
    if "rs232" in dl or "rs485" in dl or "rs422" in dl:
        return "plc_cm", "通信模块"
    return "plc_other", "其他模块"


def parse(path):
    sid = os.path.basename(path)[:-4]
    fam = FAMILY.get(sid.replace("SIEMENS-", "").replace("-TST", ""), "")
    rows, section, sub, page = [], "", "", ""
    prev_heading = ""
    for raw in open(path, encoding="utf-8"):
        ln = raw.rstrip("\n").strip()
        if ln.startswith("=== p"):
            page = "p" + ln[5:]
            continue
        m = ART.match(ln)
        if not m:
            if not ln or any(ln.startswith(x) for x in SKIP_HEAD) or OTHER_ART.match(ln):
                continue
            if ln.endswith("Compare technical specifications online"):
                sub = ln.replace("Compare technical specifications online", "").strip()
                continue
            if len(ln) < 60 and not ln.startswith("•"):
                prev_heading = ln
                section = ln
                sub = ""
            continue
        order, desc = m.group(1), m.group(2).strip()
        typ, cn = classify(section, sub, desc)
        io = io_counts(desc)
        w = ""
        mw = re.search(r"\((\d{2,3})\s*mm\)?", desc)
        if mw:
            w = mw.group(1)
        rows.append({
            "brand": "西门子", "maker": "西门子(中国)有限公司", "type": typ, "order_no": order,
            "name": f"{cn}({fam})" if fam else cn, "spec": desc, "family": fam,
            "di": io.get("DI", "") if typ.startswith("plc_") and typ not in ("plc_acc",) else "",
            "dq": io.get("DQ", "") if typ.startswith("plc_") and typ not in ("plc_acc",) else "",
            "ai": io.get("AI", "") if typ.startswith("plc_") and typ not in ("plc_acc",) else "",
            "aq": io.get("AQ", "") if typ.startswith("plc_") and typ not in ("plc_acc",) else "",
            "w": w, "h": "", "d": "", "siplus": "1" if order.startswith("6AG") else "",
            "source_id": sid, "page": f"{page} {section}/{sub}".strip(),
        })
    return rows


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    have = set()
    if os.path.isfile(BASE):
        with open(BASE, encoding="utf-8-sig", newline="") as f:
            have = {r["order_no"] for r in csv.DictReader(f)}
    seen, out = set(), []
    for p in sorted(glob.glob(os.path.join(SRC, "SIEMENS-*-TST.txt"))):
        rs = parse(p)
        n = 0
        for r in rs:
            if r["order_no"] in have or r["order_no"] in seen:
                continue
            seen.add(r["order_no"])
            out.append(r)
            n += 1
        print(f"{os.path.basename(p)}: 条目 {len(rs)}，新增 {n}")
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(out)
    from collections import Counter
    print("合计", len(out), dict(Counter(r["type"] for r in out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
