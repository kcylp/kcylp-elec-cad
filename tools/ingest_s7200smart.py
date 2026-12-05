"""S7-200 SMART 产品样本（西门子中国官方，2023.08）-> catalog/items/siemens_smart.csv

订货数据页（p39）逐行照抄：名称、官方描述、订货号；点数只从描述里的 “12 输入/8 输出”“8 x 24 V DC 输入” 读取。
尺寸来自各模块技术参数页的 “尺寸 W x H x D（mm）” 行，与同一表头 “订货号（MLFB）” 的订货号按列对应。
"""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SID = "SIEMENS-S7200SMART-CAT"
TXT = os.path.join(ROOT, "catalog", "sources", SID + ".txt")
OUT = os.path.join(ROOT, "catalog", "items", "siemens_smart.csv")
FIELDS = ["brand", "maker", "type", "order_no", "name", "spec", "di", "dq", "ai", "aq", "w", "h", "d",
          "supply", "out_type", "source_id", "page"]
ORD = r"6ES7\s?288-\w{5}-\w{4}|6GK7\s?277-\w{5}-\w{4}|6GK5\s?005-\w{5}-\w{4}|6ES7\s?901-\w{5}-\w{4}|6AV6\s?648-\w{5}-\w{4}"


def norm(o):
    return re.sub(r"^(6[A-Z]{2}\d)\s+", r"\1", o.strip())


def dims_map(lines):
    out = {}
    pending = []
    for ln in lines:
        if "订货号" in ln:
            pending = [norm(x) for x in re.findall(ORD, ln)]
            continue
        if pending and ln.startswith("尺寸"):
            ds = re.findall(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)", ln)
            if ds and len(pending) % len(ds) == 0:
                per = len(pending) // len(ds)
                for i, o in enumerate(pending):
                    out[o] = ds[i // per]
            pending = []
    return out


def classify(name, desc):
    if name.startswith("CPU"):
        return "plc_cpu"
    if "热电阻" in desc:
        return "plc_rtd"
    if "热电偶" in desc:
        return "plc_tc"
    if "模拟量输入/输出" in desc or "模拟量扩展信号板" in desc and "输入" in desc and "输出" in desc:
        return "plc_aio"
    if name.startswith("SB"):
        return "plc_sb"
    if "模拟量输入" in desc:
        return "plc_ai"
    if "模拟量输出" in desc:
        return "plc_aq"
    if "数字量输入/输出" in desc:
        return "plc_dio"
    if "数字量输入" in desc:
        return "plc_di"
    if "数字量输出" in desc:
        return "plc_dq"
    if "PROFIBUS" in desc:
        return "plc_cm"
    if name.startswith("PM"):
        return "psu"
    if "交换机" in desc:
        return "switch"
    if "触摸屏" in desc:
        return "hmi"
    return "plc_acc"


def counts(typ, desc):
    c = {}
    m = re.search(r"(\d+)\s*输入/(\d+)\s*输出", desc)
    if typ == "plc_cpu" and m:
        return {"di": m.group(1), "dq": m.group(2)}
    if typ in ("plc_di", "plc_dq", "plc_dio") or (typ == "plc_sb" and "数字量" in desc):
        for n, what in re.findall(r"(\d+)\s*[x×]\s*[^，/]*?(输入|输出)", desc):
            c["di" if what == "输入" else "dq"] = str(int(c.get("di" if what == "输入" else "dq", 0)) + int(n))
        return c
    if typ in ("plc_ai", "plc_aq", "plc_aio", "plc_rtd", "plc_tc") or (typ == "plc_sb" and "模拟量" in desc):
        for n, what in re.findall(r"(\d+)\s*(?:[x×]\s*12\s*位模拟量)?\s*(输入|输出|通道)", desc):
            k = "ai" if what in ("输入", "通道") else "aq"
            c[k] = str(int(c.get(k, 0)) + int(n))
        return c
    return c


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    lines = [ln.strip() for ln in open(TXT, encoding="utf-8")]
    dims = dims_map(lines)
    start = next(i for i, ln in enumerate(lines) if "SIMATIC S7-200 SMART 订货数据" in ln)
    rows = []
    for ln in lines[start:]:
        m = re.match(r"^(.*?)\s+(" + ORD + r")\s*$", ln)
        if not m:
            continue
        head, order = m.group(1).strip(), norm(m.group(2))
        parts = head.split(" ", 2)
        if head.startswith(("CPU", "EM", "SB", "SMART")):
            name, desc = " ".join(parts[:2]), (parts[2] if len(parts) > 2 else "")
            if head.startswith("SMART"):
                name, desc = " ".join(head.split(" ")[:4]), " ".join(head.split(" ")[4:])
        else:
            name, desc = parts[0], " ".join(parts[1:])
        typ = classify(name, desc)
        r = {k: "" for k in FIELDS}
        r.update(brand="西门子", maker="西门子(中国)有限公司", type=typ, order_no=order,
                 name=f"S7-200 SMART {name}", spec=desc, source_id=SID, page="p39 订货数据")
        r.update(counts(typ, desc))
        if typ == "plc_cpu":
            r["out_type"] = "RLY" if "继电器" in desc else "DC"
            r["supply"] = "85-264VAC" if "220 V AC" in desc else "24VDC"
        if order in dims:
            r["w"], r["h"], r["d"] = dims[order]
        rows.append(r)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r["type"], r["order_no"], r["name"], r["di"], r["dq"], r["ai"], r["aq"], r["w"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
