"""质量门：出图前的硬检查。任何 error 都不许交付。

检查项：
  MODEL     型号是否在已核验库中（含 PLC / 电源 / 锁定件）
  TAG       位号是否唯一
  TEXT      禁词、文字出框、文字压线、文字互相压叠
  WIRE      导线悬空端
  MA        防爆柜器件的煤安证有效性
  CABLE     电缆载流量
  PLC       模块点数与 IO 表是否匹配
"""
import math

FORBIDDEN = ["待确认", "待定", "TBD", "tbd", "XXX", "？？", "?？", "待核实", "暂定", "待补充", "placeholder"]

IO_KEYS = {"DI": ("di", "a_di"), "DO": ("dq", "a_dq", "do"), "AI": ("ai", "a_ai"), "AQ": ("aq", "a_aq"),
           "RTD": ("ai", "a_ai"), "TC": ("ai", "a_ai")}


def _pt_seg_dist(p, a, b):
    px, py = p
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _near(p, q, tol=0.4):
    return abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol


def check_sheet(s, name):
    out = []

    def add(level, check, msg):
        out.append({"level": level, "check": check, "msg": f"[{name}] {msg}"})

    # 禁词
    for (x0, y0, x1, y1, txt, role) in s.tboxes:
        for w in FORBIDDEN:
            if w in txt:
                add("error", "TEXT", f"出现禁词“{w}”：{txt}")
    # 出框
    ax0, ay0, ax1, ay1 = s.area
    for (x0, y0, x1, y1, txt, role) in s.tboxes:
        if x0 < ax0 - 2 or y0 < ay0 - 2 or x1 > ax1 + 2 or y1 > ay1 + 2:
            add("error", "TEXT", f"文字出图框：{txt} @({x0:.0f},{y0:.0f})")
    # 压叠
    tb = s.tboxes
    for i in range(len(tb)):
        x0, y0, x1, y1, t1, _ = tb[i]
        for j in range(i + 1, len(tb)):
            a0, b0, a1, b1, t2, _ = tb[j]
            ix = min(x1, a1) - max(x0, a0)
            iy = min(y1, b1) - max(y0, b0)
            if ix > 0 and iy > 0:
                area = ix * iy
                small = min((x1 - x0) * (y1 - y0), (a1 - a0) * (b1 - b0))
                if small > 0 and area / small > 0.35:
                    add("warn", "TEXT", f"文字压叠：“{t1}” / “{t2}”")
    # 文字压线
    for (x0, y0, x1, y1, txt, _) in s.tboxes:
        for (p1, p2, role, is_bus) in s.wires:
            if _pt_seg_dist(((x0 + x1) / 2, (y0 + y1) / 2), p1, p2) < 0.8:
                add("warn", "TEXT", f"文字压线：“{txt}”")
                break
    # 悬空线端
    for (p1, p2, role, is_bus) in s.wires:
        if is_bus or role == "bus":
            continue
        for p in (p1, p2):
            ok = any(math.hypot(p[0] - px, p[1] - py) <= tol + 0.35 for px, py, tol in s.ports)
            if not ok:
                for (q1, q2, r2, b2) in s.wires:
                    if (q1, q2) == (p1, p2):
                        continue
                    if _pt_seg_dist(p, q1, q2) <= 0.45:
                        ok = True
                        break
            if not ok:
                for (rx0, ry0, rx1, ry1) in s.rects:
                    if rx0 - 0.5 <= p[0] <= rx1 + 0.5 and ry0 - 0.5 <= p[1] <= ry1 + 0.5:
                        ok = True
                        break
            if not ok:
                add("warn", "WIRE", f"导线悬空端 ({p[0]:.1f},{p[1]:.1f}) role={role}")
    return out


def check_design(design, res, cat, bom_rows=None):
    out = []

    def add(level, check, msg):
        out.append({"level": level, "check": check, "msg": msg})

    errs, _ = design.validate()
    for e in errs:
        add("error", "FIELDS", e)

    # 型号
    seen = {}
    for b in bom_rows or []:
        model = (b.get("model") or "").strip()
        if not model:
            add("error", "MODEL", f"{b.get('cabinet')} {b.get('tag_text')} 型号为空")
            continue
        ok, v, why = cat.validate(model, b.get("brand") or None)
        if not ok:
            add("error", "MODEL", f"{b.get('cabinet')} {b.get('tag_text')} {model}：{why}")
        key = (b.get("cabinet"), b.get("tag_text"))
        if key in seen:
            add("error", "TAG", f"位号重复：{key[0]} {key[1]}")
        seen[key] = model

    # 防爆 / 煤安
    for cab in design.cabinets:
        ex = str(cab.get("ex") or "").strip()
        loc = str(cab.get("location") or "")
        if not ex:
            # 非防爆柜不做煤安校核（开关柜内元件不属防爆电气设备）
            continue
        holder = None
        for b in bom_rows or []:
            if b.get("cabinet") != cab.get("cabinet"):
                continue
            certs = cat.ma_lookup(model=b.get("model"))
            valid = [c for c in certs if c["valid"]]
            if not valid:
                add("warn", "MA", f"{cab.get('cabinet')} {b.get('model')} 未查到有效煤安证（防爆柜按煤矿安全规程需持证）")
    # 电缆载流量
    from .select import CABLE_A
    for r in res["circuits"]:
        mm2 = r.get("cable_mm2")
        if not mm2 or not r.get("in_a"):
            continue
        try:
            amp = CABLE_A[float(mm2)][0]
        except KeyError:
            add("warn", "CABLE", f"{r['cabinet']}/{r['tag']} 截面 {mm2}mm2 不在载流量表内，需人工复核")
            continue
        if amp < r["in_a"]:
            add("error", "CABLE", f"{r['cabinet']}/{r['tag']} {mm2}mm2 载流量 {amp}A < 计算电流 {r['in_a']}A")
        elif r.get("cable_suggested"):
            add("info", "CABLE", f"{r['cabinet']}/{r['tag']} 截面 {mm2}mm2 为建议值，按敷设条件复核")
    # PLC 点数 vs IO 表
    for st in design.stations():
        cap = {"DI": 0, "DO": 0, "AI": 0, "AQ": 0}
        for p in design.plc_of(st):
            model = (p.get("model") or "").strip()
            ok, v, _ = cat.validate(model)
            if not ok:
                add("error", "MODEL", f"PLC {st} {model} 未核验")
                continue
            for k, keys in IO_KEYS.items():
                for kk in keys:
                    try:
                        cap["AI" if k == "RTD" or k == "TC" else k] += int(float(v.get(kk) or 0))
                        break
                    except (TypeError, ValueError):
                        continue
        used = {"DI": 0, "DO": 0, "AI": 0, "AQ": 0}
        for p in design.io_of(st):
            sig = str(p.get("sig") or "").upper()
            k = "AI" if sig in ("AI", "RTD", "TC") else sig
            if k in used:
                used[k] += 1
        for k in used:
            if used[k] > cap[k]:
                add("error", "PLC", f"{st} {k} 点数 {used[k]} 超过模块容量 {cap[k]}")

    # 选型 problem
    for p in res.get("problems") or []:
        add("error", "SELECT", p)
    return out


def summarize(report):
    e = sum(1 for x in report if x["level"] == "error")
    w = sum(1 for x in report if x["level"] == "warn")
    i = sum(1 for x in report if x["level"] == "info")
    return e, w, i
