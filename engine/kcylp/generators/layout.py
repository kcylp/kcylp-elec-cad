"""柜内布置图 —— 按设计院习惯：

  * 左：柜体立面（1:10）：外框、安装板（虚线）、门、进出线电缆穿板位置；
  * 柜内自上而下分区：进线/塑壳区、接触器/热继区、PLC/电源区、微断/继电器区、端子排区；
    每区一条导轨横线，元件按型号库外形尺寸 1:10 画出，元件内写编号（对应右侧元件表）；
  * 右：柜内元件表（序号 / 代号 / 名称 / 规格型号 / 数量 / 安装区）；
  * 下：柜体尺寸、防护等级、颜色、进出线方式与制造要求。
"""
from .. import symbols as sym

SCALE = 10.0          # 1:10

BANDS = [
    ("一、进线/塑壳区", {"MCCB", "ISOLATOR", "ATS"}, 0.94),
    ("二、接触器/热继区", {"CONTACTOR", "THERMAL", "MPCB"}, 0.70),
    ("三、PLC/电源区", {"PLC", "PSU", "AIO", "IO"}, 0.50),
    ("四、微断/继电器区", {"MCB", "RCBO", "FUSE", "RELAY"}, 0.32),
    ("五、端子排区", {"TERMINAL"}, 0.12),
]


def _dims(v, kind):
    w = h = None
    if v:
        try:
            w = float(v.get("w") or v.get("a_W_mm") or 0) or None
            h = float(v.get("h") or v.get("a_H_mm") or 0) or None
        except (TypeError, ValueError):
            pass
    if not w:
        w = {"MCCB": 105, "MCB": 18, "CONTACTOR": 45, "THERMAL": 45, "PLC": 110, "PSU": 70,
             "TERMINAL": 60, "RELAY": 22, "FUSE": 20}.get(kind, 40)
    if not h:
        h = {"MCCB": 165, "MCB": 85, "CONTACTOR": 75, "THERMAL": 75, "PLC": 100, "PSU": 125,
             "TERMINAL": 70, "RELAY": 75, "FUSE": 85}.get(kind, 80)
    return w, h


def draw_layout(s, bom_rows, cab, page=(1, 1)):
    s.draw_frame({"company": "", "project": "", "subproject": "", "drawing_set": "",
                  "title": f"{cab.get('name') or ''} 柜内布置图", "drawing_no": "", "stage": "",
                  "scale": "1:10", "date": "", "page": page[0], "pages": page[1]})
    x0, y0, x1, y1 = s.area
    s.text_fit(f"{cab.get('name') or ''} 柜内布置图", (x0 + 6, y1 - 9), x1 - x0 - 18, "title", "ML", bold=True)
    W = float(cab.get("w") or 800)
    H = float(cab.get("h") or 2200)
    D = float(cab.get("d") or 600)
    pw, ph = W / SCALE, H / SCALE
    px, py = x0 + 24, y0 + 34
    # 柜体、柜门（左开）、安装板
    s.rect(px, py, pw, ph, "cabinet", terminable=False)
    s.line((px + pw - 4.0 / SCALE * 10, py), (px + pw - 4.0, py + ph), "hidden")
    m = 40 / SCALE
    s.rect(px + m, py + m, pw - 2 * m, ph - 2 * m, "part", terminable=False)
    s.text("安装板", (px + m + 1.0, py + ph - m - 2.4), "small", "ML")
    s.text("柜门", (px + pw - 3.2, py + ph - 3.2), "small", "MR")
    s.dim_h((px, py), (px + pw, py), py - 9, W)
    s.dim_v((px, py), (px, py + ph), px - 9, H)
    # 进出线位置
    s.text("进线电缆", (px - 1.0, py + ph - 2.0), "small", "MR", rot=90)
    s.text("出线电缆", (px + pw + 1.0, py + 6.0), "small", "ML", rot=90)

    rows = [b for b in bom_rows if str(b.get("cabinet")) == str(cab.get("cabinet"))]
    numbered = []
    for band, kinds, _ in BANDS:
        for b in rows:
            if str(b.get("kind") or "").upper() in kinds:
                numbered.append((band, b))
    no_of = {id(b): i for i, (_, b) in enumerate(numbered, 1)}

    # ---- 分区排布 ----
    plate_y0, plate_y1 = py + m, py + ph - m
    plate_h = plate_y1 - plate_y0
    x_left, x_right = px + m + 3.0, px + pw - m - 3.0
    zone_y = {}
    for bi, (band, kinds, frac) in enumerate(BANDS):
        items = [b for b in rows if str(b.get("kind") or "").upper() in kinds]
        if not items:
            continue
        dims = [(_dims(b.get("variant"), str(b.get("kind") or "").upper())) for b in items]
        yb = plate_y0 + plate_h * frac
        zone_y[band] = yb
        s.text_fit(band, (x_right, yb + 2.0), x_right - x_left - 4, "small", "MR", h=2.0)
        s.line((x_left, yb + 1.2), (x_right, yb + 1.2), "device", record=False)   # 导轨
        x = x_left + 1.0
        ny = yb
        row_max = 0.0
        for b, (w, h) in zip(items, dims):
            ww, hh = w / SCALE, h / SCALE
            if x + ww > x_right:            # 换行：另起一条导轨
                x = x_left + 1.0
                ny -= (row_max + 5.0)
                s.line((x_left, ny + 1.2), (x_right, ny + 1.2), "device", record=False)
                row_max = 0.0
            s.rect(x, ny - hh, ww, hh, "device")
            s.text_fit(str(no_of[id(b)]), (x + ww / 2, ny - hh - 1.6), max(6.0, min(ww, 14.0)), "small", "MC", h=1.7)
            x += ww + 3.0
            row_max = max(row_max, hh)

    # ---- 元件表 ----
    tx = px + pw + 10
    ty = py + ph
    cols = [("序号", 11), ("代号", 30), ("名称", 30), ("规格型号", 78), ("数量", 10), ("安装区", 16)]
    rows_t = []
    for i, (band, b) in enumerate(numbered, 1):
        tag = str(b.get("tag_text") or "").split("、")[0]
        rows_t.append([i, tag, b.get("name") or "", b.get("model") or "", b.get("qty") or 1,
                       band.split("、")[0]])
    s.text("柜内元件表", (tx, ty + 5.5), "heading", "ML")
    s.table(tx, ty, cols, rows_t, rh=7)

    # ---- 制造要求 ----
    s.text(f"柜体 {W:.0f}×{H:.0f}×{D:.0f}（宽×高×深，mm），防护等级 {cab.get('ip') or ''}，"
           f"颜色 {cab.get('color') or 'RAL7035'}，柜型 {cab.get('kind') or ''}",
           (x0 + 6, y0 + 22), "note", "ML")
    notes = [
        "1. 元件按型号库外形尺寸 1:10 排布示意；柜厂制造前须按所选元件实际样本与母线走向复核，"
        "并保证电气间隙与爬电距离满足 GB/T 7251.1。",
        "2. 元件编号与右侧元件表一一对应；同一柜内编号唯一，跨柜以柜号前缀区分。",
        "3. 母线与 N、PE 排规格按进线容量配置，相间及对地净距按 380V 系统不小于 10mm；"
        "铜排表面镀锡，螺栓连接处加平垫、弹垫。",
        "4. 柜内导线采用阻燃铜芯线，主回路按载流量选截面，控制回路不小于 1.5mm2，"
        "导线端头压接冷压端头并套线号管。",
        "5. 柜底设进出线孔，配橡胶护圈；防爆柜进线采用防爆密封接头，隔爆面不得损伤。",
    ]
    yy = y0 + 16
    w = x1 - 14 - (x0 + 6)
    for t2 in notes:
        if yy < y0 + 2.0:
            break
        yy = s.mtext(t2, (x0 + 6, yy), w, "small", h=2.0, pitch=1.45) - 0.5
    return s
