"""PLC 配置图 —— 按设计院习惯：

  * 上部：机架正视图（按模块真实宽度，1:1 纸面缩放，超宽时整体等比缩小并注明）；
    模块内写类别，模块下写订货号，导轨下写槽位号；
  * 中部：模块表（槽位 / 类别 / 订货号 / 名称 / DI / DO / AI / AQ / 备注）；
  * 下部：IO 点数汇总与余量、24V 电源容量核算、接地与屏蔽要求；
  * 右侧：电源与接地示意（PSU → L+/M，PE 排）。
"""
from .. import symbols as sym


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def draw_plc(s, design, cat, station, page=(1, 1)):
    items = design.plc_of(station)
    if not items:
        return None
    name = items[0].get("station_name") or station
    s.draw_frame({"company": "", "project": "", "subproject": "", "drawing_set": "",
                  "title": f"{name} PLC 配置图", "drawing_no": "", "stage": "",
                  "scale": "1:2", "date": "", "page": page[0], "pages": page[1]})
    x0, y0, x1, y1 = s.area
    s.text_fit(f"{name}（{station}）PLC 配置图", (x0 + 6, y1 - 9), x1 - x0 - 18, "title", "ML", bold=True)

    # ---- 模块尺寸（型号库外形；缺尺寸时按类别典型值）----
    mods = []
    for p in sorted(items, key=lambda q: (int(q.get("rack") or 0), int(q.get("slot") or 0))):
        ok, v, _ = cat.validate((p.get("model") or "").strip())
        v = v or {}
        w = _num(v.get("w") or v.get("a_W_mm"))
        hgt = _num(v.get("h") or v.get("a_H_mm"))
        kind = str(p.get("kind") or "").upper()
        if w <= 0:
            w = {"CPU": 120, "PSU": 60}.get(kind, 30)
        if hgt <= 0:
            hgt = 120.0
        mods.append((p, v, w, hgt))
    total = sum(m[2] for m in mods) or 1.0
    avail = (x1 - x0) - 40.0
    k = min(1.0, avail / total)
    ytop = y1 - 30.0
    H = min(64.0, max(m[3] for m in mods) * k)     # 高度收敛，给下方表格与核算留版面
    x = x0 + 12.0
    if k < 1:
        s.text(f"机架视图按 1:{1 / k:.1f} 示意（模块实宽合计 {total:.0f}mm）", (x0 + 6, y1 - 20), "small", "ML")
    else:
        s.text(f"机架正视图（模块实宽合计 {total:.0f}mm）", (x0 + 6, y1 - 20), "small", "ML")

    # 导轨顶/底
    s.line((x - 3, ytop), (x + total * k + 3, ytop), "device", record=False)
    s.line((x - 3, ytop - H - 3), (x + total * k + 3, ytop - H - 3), "device", record=False)
    kh = H / max(m[3] for m in mods) if max(m[3] for m in mods) else 1.0
    for p, v, w, hgt in mods:
        ww, hh = w * k, hgt * kh
        s.rect(x, ytop - hh, ww, hh, "device")
        kind = str(p.get("kind") or "")
        s.text_fit(kind, (x + ww / 2, ytop - hh / 2 + 2.0), ww - 1.6, "desc", "MC")
        s.text_fit((v or {}).get("name") or p.get("name") or "", (x + ww / 2, ytop - hh / 2 - 2.0),
                   ww - 1.6, "small", "MC", min_h=1.2)
        s.text(str(p.get("slot") or ""), (x + ww / 2, ytop + 2.4), "small", "MC")   # 槽位号（上方）
        s.text_fit(p.get("model") or "", (x + ww / 2, ytop - H - 6.4), max(ww, 16), "model", "MC", min_h=1.4)
        s.text(f"{p.get('station')}-S{p.get('slot')}", (x + ww / 2, ytop - H - 11.4), "tag", "MC")
        x += ww
    s.dim_h((x0 + 12.0, ytop + 6.0), (x0 + 12.0 + total * k, ytop + 6.0), ytop + 8.0, total)

    # ---- 模块表 ----
    yt = ytop - H - 20.0
    cols = [("槽位", 13), ("类别", 20), ("订货号", 54), ("名称", 62), ("DI", 11), ("DO", 11), ("AI", 11), ("AQ", 11)]
    rows, tot = [], {"di": 0, "dq": 0, "ai": 0, "aq": 0}
    for p, v, w, hgt in mods:
        v = v or {}
        for kk in tot:
            tot[kk] += int(_num(v.get(kk)))
        rows.append([p.get("slot"), p.get("kind"), p.get("model"), v.get("name") or p.get("name") or "",
                     v.get("di") or "", v.get("dq") or "", v.get("ai") or "", v.get("aq") or ""])
    rows.append(["合计", "", "", "", tot["di"], tot["dq"], tot["ai"], tot["aq"]])
    yb = s.table(x0 + 6, yt, cols, rows, rh=7)

    # ---- IO 余量 ----
    used = {"DI": 0, "DO": 0, "AI": 0, "AQ": 0}
    for p in design.io_of(station):
        sg = str(p.get("sig") or "").upper()
        key = "AI" if sg in ("AI", "RTD", "TC") else sg
        if key in used:
            used[key] += 1
    yy = yb - 6.0
    s.text("I/O 点数与余量", (x0 + 6, yy), "heading", "ML")
    yy -= 5.6
    cap_s = (f"模块容量  DI {tot['di']}  DO {tot['dq']}  AI {tot['ai']}  AQ {tot['aq']}；"
             f"已用  DI {used['DI']}  DO {used['DO']}  AI {used['AI']}  AQ {used['AQ']}。")
    yy = s.mtext(cap_s, (x0 + 8, yy), x1 - x0 - 20, "note", h=2.2, pitch=1.45)
    margin = []
    for kk, nm in (("di", "DI"), ("dq", "DO"), ("ai", "AI"), ("aq", "AQ")):
        if tot[kk]:
            margin.append(f"{nm} 余 {tot[kk] - used[nm]} 点（{(tot[kk] - used[nm]) / tot[kk] * 100:.0f}%）")
    if margin:
        yy = s.mtext("余量：" + "，".join(margin) + "；数字量余量宜不小于 20%，模拟量宜不小于 15%。",
                     (x0 + 8, yy - 0.8), x1 - x0 - 20, "note", h=2.2, pitch=1.45)

    # ---- 24V 电源容量核算 ----
    n_do = tot["dq"]
    i24 = 0.0
    for p, v, w, hgt in mods:
        v = v or {}
        i24 += _num(v.get("i24") or v.get("a_I24_mA")) / 1000.0
    est = i24 + n_do * 0.05 + 0.5      # 模块自身 + 每点 50mA 输出驱动 + 传感器 0.5A 估
    yy -= 3.4
    s.text("24V 电源核算", (x0 + 6, yy), "heading", "ML")
    yy -= 5.6
    txt = (f"PLC 模块自耗 {i24:.1f}A；数字量输出驱动按每点 50mA 估 {n_do * 0.05:.1f}A；"
           f"外部传感器预留 0.5A；合计 {est:.1f}A，配 24VDC 电源额定电流不小于 {est * 1.3:.1f}A（1.3 倍余量）。")
    yy = s.mtext(txt, (x0 + 8, yy), x1 - x0 - 20, "note", h=2.2, pitch=1.45)

    # ---- 电源与接地示意（右侧）----
    xs0 = x0 + 6
    yy -= 5.0
    s.text("电源与接地", (xs0, yy), "heading", "ML")
    yy -= 6.0
    notes = [
        "PLC 柜设 24VDC 开关电源（-G1），L+ 经微型断路器或熔断器后供 PLC 与 DI 公共端，M 接柜内 24V 负极。",
        "PLC 电源与现场仪表电源分路，模拟量 24V 与数字量 24V 分路，避免共用端子。",
        "柜内 PE 保护铜排不小于 16mm2，PLC 接地端子、屏蔽层、柜体可靠连接；模拟量屏蔽层单端接地（柜内）。",
        "变频器动力线与信号线分槽敷设，间距不小于 200mm，交叉处垂直；模拟量采用屏蔽双绞线。",
        "模块订货号均为厂家完整订货型号；替换或扩容须选用同系列模块并核对固件版本。",
    ]
    for i, t2 in enumerate(notes, 1):
        if yy < y0 + 3.0:
            break
        yy = s.mtext(f"{i}. {t2}", (xs0 + 2, yy), x1 - x0 - 16, "note", h=2.2, pitch=1.45) - 0.6
    return s
