"""低压配电系统图（单线图）—— 按设计院制图习惯：

  * 左侧竖向母线（粗线，标注母线规格），进线自上方引入，串进线断路器、电流互感器、电流表；
  * 每条馈线自母线横向引出，串断路器符号，末端画出线箭头，与右侧表格逐行对齐；
  * 表格列：回路 / 容量 / 断路器 / 接触器 / 热继 / 电缆，行高与馈线一致，横线贯通到表格；
  * 母线下端接 N 排、PE 排，进线侧设浪涌保护器（SPD）；
  * 下方注明设计依据与配合要求，备用回路留空。

纸面毫米坐标；列宽按 A3 可用宽度分配。
"""
from .. import symbols as sym

# (表头, 宽度)
COLS = [("回路", 58.0), ("容量", 22.0), ("断路器", 74.0), ("接触器", 48.0), ("热继", 38.0), ("电缆", 56.0)]
X_TAB = 88.0          # 表格左边界（相对图框内线）
X_BRK = 46.0          # 馈线断路器位置
PITCH = 8.6


def _fmt_kw(v):
    if v in (None, ""):
        return ""
    try:
        return f"{float(v):g}kW"
    except (TypeError, ValueError):
        return str(v)


def _arrow(s, x, y):
    """出线箭头（GB/T 4728 导线去向端）。"""
    s.line((x - 1.3, y + 1.1), (x, y), "device", record=False)
    s.line((x - 1.3, y - 1.1), (x, y), "device", record=False)


def draw_system(s, res, cab_no, title="低压配电系统图", page=(1, 1)):
    box = res["cabinets"][cab_no]
    cab = box["cab"]
    field = {
        "company": "", "project": "", "subproject": "", "drawing_set": "",
        "title": f"{cab.get('name') or ''} {title}", "drawing_no": "", "stage": "",
        "scale": "—", "date": "", "page": page[0], "pages": page[1],
    }
    s.draw_frame(field)
    x0, y0, x1, y1 = s.area
    s.text_fit(f"{cab.get('name') or cab_no} {title}", (x0 + 6, y1 - 9), x1 - x0 - 18, "title", "ML", bold=True)
    s.text(f"柜号 {cab_no}    防护等级 {cab.get('ip') or ''}    {cab.get('location') or ''}"
           f"    柜体 {int(float(cab.get('w') or 800))}×{int(float(cab.get('h') or 2200))}"
           f"×{int(float(cab.get('d') or 600))}",
           (x0 + 6, y1 - 15), "small", "ML")

    u = cab.get("u_in") or 380
    ph = cab.get("phases") or 3
    x_bus = x0 + 30.0
    x_tab = x0 + X_TAB
    y_top = y1 - 34.0
    y_bot = y0 + 46.0                     # 母线终点（其下为 N/PE 排与说明）

    feeders = box.get("feeders") or []
    # ---- 进线：电源引入 -> 进线断路器 -> 电流互感器 -> 母线 ----
    y_in = y_top
    s.text(f"电源引自低压母线 AC{u}V {ph}相+N+PE", (x0 + 4, y_in + 8.4), "desc", "ML")
    s.line((x0 + 6, y_in), (x_bus, y_in), "incoming")
    s.port((x0 + 6, y_in))                # 外部电源引入端
    if feeders:
        f0 = feeders[0]
        sym.switch(s, (x0 + 16, y_in), "h", 12.0, "breaker", "power")
        s.text("-QF0", (x0 + 16, y_in + 3.4), "tag", "MC")
        s.text_fit(f"{f0['model']}（In {f0['in_a']:.0f}A）", (x0 + 22, y_in - 4.6), 52.0, "model", "ML")
        sym.ct(s, (x0 + 36, y_in), "h", 8.0, "power")
        s.text("-TA", (x0 + 41, y_in + 3.0), "tag", "ML")
        s.line((x0 + 40, y_in), (x0 + 40, y_in + 3.4), "control")
        sym.meter(s, (x0 + 40, y_in + 5.6), "A", 2.2)
        s.text("-PA", (x0 + 43.0, y_in + 5.6), "tag", "ML")
    bus_spec = cab.get("bus") or "TMY"


    # ---- 表头 ----
    yh = y_top - 10.0
    tab_w = sum(w for _, w in COLS)
    s.line((x_tab, yh + 3.4), (x_tab + tab_w, yh + 3.4), "table")
    s.line((x_tab, yh - 1.6), (x_tab + tab_w, yh - 1.6), "table")
    xx = x_tab
    for name, w in COLS:
        s.text(name, (xx + 2, yh + 0.9), "table_head", "ML")
        xx += w

    # ---- 馈线（每条一行，横线连到表格） ----
    y = yh - PITCH
    seps = [x_tab]
    xx = x_tab
    for _, w in COLS:
        xx += w
        seps.append(xx)
    x_right = seps[-1]
    for r in box["circuits"]:
        if y < y_bot + 8.0:
            s.text("（本柜回路较多，其余见分图）", (x_tab, y), "small", "ML")
            break
        s.line((x_bus, y), (x_tab - 2.0, y), "feeder")
        s.dot((x_bus, y))
        br = r.get("breaker") or {}
        sym.switch(s, (x0 + X_BRK, y), "h", 12.0, "breaker", "power")
        s.text(r.get("tag") or "", (x0 + X_BRK, y + 3.2), "tag", "MC", h=2.0)
        _arrow(s, x_tab - 2.0, y)
        s.port((x_tab - 2.0, y))
        xx = x_tab
        s.text_fit(f"{r['tag']} {r.get('name') or ''}", (xx + 2, y + 1.4), COLS[0][1] - 4, "desc", "ML")
        xx += COLS[0][1]
        cap = _fmt_kw(r.get("kw"))
        if r.get("in_a"):
            cap = f"{cap}/{r['in_a']:.0f}A" if cap else f"{r['in_a']:.0f}A"
        s.text_fit(cap, (xx + 2, y + 1.4), COLS[1][1] - 4, "small", "ML")
        xx += COLS[1][1]
        s.text_fit(br.get("model", ""), (xx + 2, y + 1.4), COLS[2][1] - 4, "model", "ML")
        xx += COLS[2][1]
        s.text_fit((r.get("contactor") or {}).get("model", ""), (xx + 2, y + 1.4), COLS[3][1] - 4, "small", "ML")
        xx += COLS[3][1]
        s.text_fit((r.get("thermal") or {}).get("model", ""), (xx + 2, y + 1.4), COLS[4][1] - 4, "small", "ML")
        xx += COLS[4][1]
        cm, mm2 = r.get("cable_model") or "", r.get("cable_mm2")
        s.text_fit(f"{cm} {r.get('phases') or 3}×{mm2}mm2" if (cm and mm2) else (cm or ""),
                   (xx + 2, y + 1.4), COLS[5][1] - 4, "cable", "ML")
        s.line((x_tab, y - PITCH / 2), (x_right, y - PITCH / 2), "table")
        y -= PITCH
    for _ in range(int(float(cab.get("spare") or 0))):
        if y < y_bot + 8.0:
            break
        s.line((x_bus, y), (x_tab - 2.0, y), "feeder")
        s.dot((x_bus, y))
        s.line((x0 + X_BRK - 6, y), (x0 + X_BRK + 6, y), "feeder")
        s.text("备用", (x0 + X_BRK, y + 3.0), "small", "MC")
        _arrow(s, x_tab - 2.0, y)
        s.port((x_tab - 2.0, y))
        s.text("备用", (x_tab + 2, y + 1.4), "desc", "ML")
        s.line((x_tab, y - PITCH / 2), (x_right, y - PITCH / 2), "table")
        y -= PITCH

    y_bot = y + PITCH - 16.0             # 母线终点：最后一行之下 16mm
    y_end = y + PITCH / 2                # 表格底边：最后一行底线
    s.line((x_bus, y_in), (x_bus, y_bot), "bus")
    for xs_ in seps:
        s.line((xs_, yh + 3.4), (xs_, y_end), "table")

    # ---- SPD：母线末端 → -QF9 → 浪涌保护器 → PE（纵向画在母线左侧）----
    ysp = y_bot + 8.0
    xsp = x_bus - 9.0
    s.dot((x_bus, ysp))
    s.line((xsp, ysp), (x_bus, ysp), "power")
    sym.switch(s, (xsp, ysp), "v", 7.0, "breaker", "power")
    s.text("-QF9", (xsp - 2.4, ysp - 1.4), "tag", "MR", h=1.8)
    s.text("SPD", (xsp - 2.4, ysp - 4.0), "small", "MR")
    s.line((xsp, ysp - 7.0), (xsp, ysp - 9.0), "power")
    s.rect(xsp - 3.0, ysp - 15.0, 6.0, 6.0, "device")
    s.text("-F9", (xsp - 4.2, ysp - 12.0), "tag", "MR")
    s.line((xsp, ysp - 15.0), (xsp, ysp - 18.0), "pe")
    sym.ground(s, (xsp, ysp - 18.0))

    # ---- 母线下端 N 排 / PE 排 ----
    xr = x_bus + 44.0
    s.line((x_bus, y_bot), (x_bus, y_bot - 5.0), "bus")
    s.line((x_bus, y_bot - 5.0), (xr, y_bot - 5.0), "bus", bus=True)
    s.text("N 排", (xr + 2.0, y_bot - 5.0), "small", "ML")
    s.line((x_bus, y_bot - 5.0), (x_bus, y_bot - 10.0), "pe")
    s.line((x_bus, y_bot - 10.0), (xr, y_bot - 10.0), "pe", bus=True)
    s.text("PE 排（≥16mm2）", (xr + 2.0, y_bot - 10.0), "small", "ML")

    s.text(f"{u}V 主母线 {bus_spec}", (x_bus - 2.4, (y_in + y_bot) / 2), "small", "MR", rot=90)

    # ---- 说明 ----
    notes = [
        "图中断路器 In 已按回路计算电流选取（电机回路按 1.3 倍，馈电回路按 1.25 倍），上下级按选择性配合校核。",
        "电动机回路过载保护由热继电器实现；变频、软起回路过载保护由装置内部电子保护实现。",
        "电缆截面为按穿管敷设（B1）选取的建议值，实际长度超过 50 m 或桥架敷设时须按电压降与载流量复核。",
        "柜内母线与 N 排、PE 排规格按进线容量配置；PE 排截面不小于相线截面的一半且不小于 16mm2。",
        "型号均为厂家完整订货型号（出处见材料表），采购不得以相似型号替代；代用须经设计确认。",
        "图形符号按 GB/T 4728，参照代号按 GB/T 5094 / GB/T 20939（IEC 81346），绘制规则按 GB/T 6988.1。",
    ]
    yy = y_bot - 20.0
    s.text("说明", (x0 + 4, yy), "heading", "ML")
    yy -= 5.4
    w = x1 - 16.0 - (x0 + 6)
    for i, t2 in enumerate(notes, 1):
        if yy < y0 + 3.0:
            break
        yy = s.mtext(f"{i}. {t2}", (x0 + 6, yy), w, "note", h=2.2, pitch=1.45) - 0.5
    return s
