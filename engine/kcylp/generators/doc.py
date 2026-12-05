"""封面、图纸目录、设计说明、材料表（图面）。"""
from .. import symbols as sym


def _frame(s, title, page):
    s.draw_frame({"company": "", "project": "", "subproject": "", "drawing_set": "",
                  "title": title, "drawing_no": "", "stage": "", "scale": "",
                  "date": "", "page": page[0], "pages": page[1]})
    return s.area


def draw_cover(s, project, page=(1, 1)):
    x0, y0, x1, y1 = _frame(s, "封面", page)
    cx = (x0 + x1) / 2
    s.text(project.get("project") or "", (cx, y1 - 70), "title", "MC", bold=True, h=7.0)
    if project.get("subproject"):
        s.text(project.get("subproject"), (cx, y1 - 82), "heading", "MC", h=5.0)
    s.text(project.get("drawing_set") or "电气施工图", (cx, y1 - 110), "title", "MC", bold=True, h=10.0)
    s.text(project.get("stage") or "施工图", (cx, y1 - 122), "heading", "MC", h=4.5)
    if project.get("drawing_prefix"):
        s.text(f"图号  {project['drawing_prefix']}", (cx, y1 - 150), "heading", "MC", h=4.0)
    s.text(project.get("date") or "", (cx, y1 - 165), "note", "MC", h=3.5)
    if project.get("company"):
        s.text(project.get("company"), (cx, y1 - 185), "heading", "MC", h=4.5, bold=True)
    s.text("（本图册由 kcylp 电气施工图工具生成；型号均有官方出处，签字栏留空由责任人签署）",
           (cx, y0 + 12), "small", "MC")
    return s


def draw_index(s, entries, project, page=(1, 1)):
    """entries: [(图号, 图名, 图幅, 张次)]"""
    x0, y0, x1, y1 = _frame(s, "图纸目录", page)
    s.text("图纸目录", (x0 + 6, y1 - 10), "title", "ML", bold=True)
    s.text(f"项目：{project.get('project') or ''}", (x0 + 6, y1 - 17), "small", "ML")
    cols = [("序号", 14), ("图号", 58), ("图名", 120), ("图幅", 16), ("张次", 24)]
    rows = [[str(i), e[0], e[1], e[2], e[3]] for i, e in enumerate(entries, 1)]
    s.table(x0 + 6, y1 - 26, cols, rows, rh=8)
    return s


def draw_notes(s, design, page=(1, 1)):
    x0, y0, x1, y1 = _frame(s, "设计说明", page)
    p = design.project
    s.text("设计说明", (x0 + 6, y1 - 10), "title", "ML", bold=True)
    mine = any(k in str(c.get("location") or "") for c in design.cabinets for k in ("井下", "瓦斯", "煤矿", "爆炸"))
    ex = any(str(c.get("ex") or "").strip() for c in design.cabinets)
    secs = []
    ref = [
        "GB 50054《低压配电设计规范》、GB 50055《通用用电设备配电设计规范》、GB 50217《电力工程电缆设计标准》、",
        "GB/T 4728《电气简图用图形符号》、GB/T 6988《电气技术用文件的编制》。",
    ]
    if mine:
        ref.append("《煤矿安全规程》（2025年版）及煤矿电气设备防爆、煤安标志（MA）相关规定。")
    if ex:
        ref.append("GB 3836《爆炸性环境》系列标准；防爆电气设备须持有效煤安标志（MA）。")
    secs.append(("设计依据", ref))
    sup = [f"{c.get('cabinet')} {c.get('name') or ''}：AC{c.get('u_in')}V/"
           f"{c.get('phases')}相，容量 {c.get('cap_kw') or '—'}kW，{c.get('ip') or ''}"
           f"{('，' + c['ex']) if c.get('ex') else ''}。" for c in design.cabinets]
    secs.append(("供电电源", sup))
    secs.append(("配电与保护", [
        "低压配电采用 TN-S 系统；断路器按长延时过载、瞬时短路两级保护配置，上下级按选择性配合。",
        "电动机回路设短路保护与过载保护，过载保护由热继电器（或电动机保护断路器）实现。",
    ]))
    secs.append(("电缆与敷设", [
        "动力电缆采用铜芯交联聚乙烯绝缘电缆，控制电缆采用屏蔽控制电缆；桥架内与穿管敷设分别按载流量校正。",
        "动力电缆与控制电缆分槽敷设，间距不小于 200mm；交叉处垂直交叉。",
    ]))
    secs.append(("接地", [
        "柜内设 PE 保护铜排，截面不小于相线的 1/2 且不小于 16mm2；柜体、门、安装板可靠连接。",
        "仪表与 PLC 系统单独设置信号地，接地电阻不大于 4Ω；模拟量屏蔽层单端接地。",
    ]))
    if ex:
        secs.append(("防爆", [
            "防爆场所电气设备选用与场所等级相符的防爆型式，安装、接线严格按 GB 3836 及产品说明书执行；",
            "隔爆面不得损伤，紧固螺栓齐全，进线口采用防爆密封接头。",
        ]))
    secs.append(("施工要求", [
        "图中型号均为厂家完整订货型号，采购时不得以相似型号替代；代用须经设计确认。",
        "柜体制造、元件安装、导线连接及标识按本图及柜厂工艺标准执行，竣工前逐回路核对。",
    ]))
    lines = []
    for i, (title, body) in enumerate(secs, 1):
        lines.append((f"{i}  {title}", "note"))
        for b in body:
            lines.append(("    " + b, "small"))
    yy = y1 - 22
    for t, role in lines:
        s.text(t, (x0 + 8, yy), role, "ML")
        yy -= 6.0
        if yy < y0 + 6:
            break
    return s


def draw_bom(s, bom, project, page=(1, 1)):
    x0, y0, x1, y1 = _frame(s, "材料表", page)
    s.text("主要设备材料表", (x0 + 6, y1 - 9), "title", "ML", bold=True)
    cols = [("序号", 10), ("柜号", 14), ("位号", 34), ("名称", 34), ("型号", 74), ("品牌", 18), ("单位", 10), ("数量", 10)]
    rows = [[b["no"], b["cabinet"], b["tag_text"], b["name"], b["model"], b["brand"], b["unit"], b["qty"]]
            for b in bom]
    s.table(x0 + 6, y1 - 22, cols, rows, rh=6.2)
    return s
