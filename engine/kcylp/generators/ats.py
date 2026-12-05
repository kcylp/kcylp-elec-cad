"""双电源自动切换原理图（CB 级 ATS）—— GB/T 6988.1 原理图画法 + 厂家样本接线习惯。

  * 左：常用、备用两路电源各经 4 极进线断路器 -QF1 / -QF2 引入双电源自动转换开关 -ATS1，
    内置两路断路器设机械联锁，出线接本柜进线断路器 -QF0（见低压配电系统图）；
  * 中：指示与信号接线 —— 合闸信号为有源输出（AC230V/1A，只接柜内指示灯），
    发电机启动、切换故障为无源干接点，经端子 -X1 引至发电机控制柜 / DCS；
  * 右：主要元件表、至控制室信号表、自动切换逻辑；
  * 下：切换参数整定表与说明。

数据依据正泰 NXZMN 系列样本（catalog/sources/CHINT-NXZMN-CAT）：CB 级、AC-33B、4P、
D 型智能控制器、转换动作时间、合闸信号有源、发电机控制干接点。
"""
from .. import symbols as sym

TITLE = "双电源自动切换原理图"


def draw_ats(s, res, cab_no, page=(1, 1)):
    box = res["cabinets"][cab_no]
    cab = box["cab"]
    at = box.get("ats") or {}
    s.draw_frame({"company": "", "project": "", "subproject": "", "drawing_set": "",
                  "title": f"{cab.get('name') or ''} {TITLE}", "drawing_no": "", "stage": "",
                  "scale": "—", "date": "", "page": page[0], "pages": page[1]})
    x0, y0, x1, y1 = s.area
    s.text_fit(f"{cab.get('name') or cab_no} {TITLE}", (x0 + 6, y1 - 9), x1 - x0 - 18, "title", "ML", bold=True)
    s.text_fit(f"柜号 {cab_no}    切换装置 {at.get('model') or ''}    常用电源（市电）/ 备用电源（第二路）"
               f"    AC{at.get('u') or 380}V 50Hz",
               (x0 + 6, y1 - 15), x1 - x0 - 18, "small", "ML")

    # ---------------- 主接线（左） ----------------
    y_src = y1 - 33.0                       # 电源引入
    y_qf_end = y_src - 12.0                 # 进线断路器下端
    y_box_top = y1 - 61.0                   # ATS 箱体上沿
    y_box_bot = y1 - 101.0                  # ATS 箱体下沿（母线以下留 6mm）
    gI = [x0 + 13.0 + 6.0 * i for i in range(4)]
    gII = [x0 + 55.0 + 6.0 * i for i in range(4)]
    xb0, xb1 = x0 + 7.0, x0 + 85.0

    s.text_fit("常用电源（市电）", (xb0 + 1.0, y_src + 4.5), 43.0, "desc", "ML")
    s.text_fit("备用电源（第二路/发电机）", (gII[0] - 2.0, y_src + 4.5), 42.0, "desc", "ML")
    for grp in (gI, gII):
        for x, ph in zip(grp, ("L1", "L2", "L3", "N")):
            s.text(ph, (x, y_src + 1.9), "small", "MC")
            s.port((x, y_src))
    for grp, tag in ((gI, "-QF1"), (gII, "-QF2")):
        sym.switch(s, (grp[0], y_src), "v", 12.0, "breaker", "power", poles=4, pitch=6.0)
        s.text(tag, (grp[0] - 2.0, y_src - 5.0), "tag", "MR")
        for x in grp:
            s.line((x, y_qf_end), (x, y_box_top), "power")
    # ATS 箱体
    s.rect(xb0, y_box_bot, xb1 - xb0, y_box_top - y_box_bot, "device")
    xg = (gI[3] + gII[0]) / 2.0                 # 两组主触点之间的空档
    s.text("-ATS1", (xg, y_box_top - 3.2), "tag", "MC", h=2.0)
    y_sw_top = y_box_top - 14.0
    y_sw_bot = y_sw_top - 12.0
    for grp in (gI, gII):
        sym.switch(s, (grp[0], y_sw_top), "v", 12.0, "breaker", "device", poles=4, pitch=6.0)
        for x in grp:
            s.line((x, y_box_top), (x, y_sw_top), "power")
    y_lock = y_sw_top - 4.0
    s.line((gI[3] + 1.0, y_lock), (gII[0] - 1.0, y_lock), "hidden")
    s.text("机械联锁", ((gI[3] + gII[0]) / 2, y_lock + 1.5), "small", "MC", h=1.8)
    s.text("电源 I", ((gI[0] + gI[3]) / 2, y_sw_bot - 2.2), "small", "MC", h=1.9)
    s.text("电源 II", ((gII[0] + gII[3]) / 2, y_sw_bot - 2.2), "small", "MC", h=1.9)
    y_bus = y_sw_bot - 8.0
    s.line((gI[0], y_bus), (gII[3], y_bus), "bus", bus=True)
    for x in gI + gII:
        s.line((x, y_sw_bot), (x, y_bus), "power")
        s.dot((x, y_bus))
    # 出线
    x_tr = (gI[0] + gII[3]) / 2
    y_out = y_box_bot - 10.0
    s.line((x_tr, y_bus), (x_tr, y_out), "power")
    gL = [x_tr - 10.0, x_tr, x_tr + 10.0]
    s.line((gL[0] - 4.0, y_out), (gL[2] + 4.0, y_out), "bus", bus=True)
    for x in gL:
        s.line((x, y_out), (x, y_out - 6.0), "power")
        s.dot((x, y_out))
        s.line((x - 1.3, y_out - 6.0 + 1.1), (x, y_out - 6.0), "device", record=False)
        s.line((x - 1.3, y_out - 6.0 - 1.1), (x, y_out - 6.0), "device", record=False)
        s.port((x, y_out - 6.0))
    s.text_fit("至本柜进线断路器 -QF0（见低压配电系统图）", (gL[2] + 6.0, y_out - 2.4), 60.0, "small", "ML")
    s.text("双电源自动转换开关（CB 级）", (x0 + 1.0, y_box_bot - 5.0), "desc", "ML", h=2.1)
    s.text_fit(f"{at.get('model') or ''}  4P  In {at.get('ats_in') or at.get('in_a') or ''}A", (x0 + 1.0, y_box_bot - 9.0),
               33.0, "model", "ML", h=2.0, min_h=1.4)
    s.text("AC-33B  D 型智能控制器", (x0 + 1.0, y_box_bot - 12.6), "small", "ML", h=1.9)

    # ---------------- 指示与信号（中） ----------------
    xi0 = xb1 + 12.0
    xi1 = xi0 + 116.0
    s.text("指示与信号接线（ATS 控制器端子经 -X1 转接）", (xi0, y_box_top + 3.0), "heading", "ML")
    y_t, y_b = y_box_top - 12.0, y_box_bot + 14.0
    y_mid = (y_t + y_b) / 2
    sig = [
        ("-HR", "常用合闸", "有源 AC230V", "lamp", "红", "1", "2"),
        ("-HX", "备用合闸", "有源 AC230V", "lamp", "红", "3", "4"),
        ("-ATS1", "发电机启动", "无源 干接点", "no", "", "5", "6"),
        ("-ATS1", "切换故障", "无源 干接点", "no", "", "7", "8"),
    ]
    step = (xi1 - xi0) / len(sig)
    for i, (tag, name, kind_txt, kind, color, ta, tb) in enumerate(sig):
        x = xi0 + step * (i + 0.5)
        s.text(tag, (x, y_box_top - 8.2), "tag", "MC")
        s.line((x, y_t), (x, y_mid + 6.0), "control")
        sym.terminal(s, (x, y_t), None)
        s.text(f"-X1:{ta}", (x + 1.6, y_t + 1.7), "terminal", "ML", h=1.6)
        if kind == "lamp":
            sym.lamp(s, (x, y_mid + 6.0), "v", 12.0, color=color)
        else:
            sym.no(s, (x, y_mid + 6.0), "v", 12.0)
            s.text(name, (x - 2.2, y_mid), "small", "MR", h=1.9)
        s.line((x, y_mid - 6.0), (x, y_b), "control")
        sym.terminal(s, (x, y_b), None)
        s.text(f"-X1:{tb}", (x + 1.6, y_b - 1.7), "terminal", "ML", h=1.6)
        s.text_fit(name, (x, y_b - 4.6), step - 3.0, "small", "MC", h=1.9)
        s.text_fit(kind_txt, (x, y_b - 7.6), step - 3.0, "small", "MC", h=1.7, min_h=1.3)

    # ---------------- 右上：元件表 / 信号表 / 逻辑 ----------------
    xt = xi1 + 10.0
    cot = xt + 134.0
    cols = [("代号", 14.0), ("名称", 30.0), ("型号及规格", 76.0), ("数量", 14.0)]
    rows = [["-QF1", "进线断路器（常用）", at.get("qf_model") or "", "1"],
            ["-QF2", "进线断路器（备用）", at.get("qf2_model") or at.get("qf_model") or "", "1"],
            ["-ATS1", "双电源自动转换开关", at.get("model") or "", "1"],
            ["-HR", "信号灯（常用）", "φ22 LED AC220V 红", "1"],
            ["-HX", "信号灯（备用）", "φ22 LED AC220V 红", "1"],
            ["-X1", "端子排", "螺钉式 2.5～4mm2", "1"]]
    s.text("主要元件表", (xt, y1 - 24.0), "heading", "BL")
    yb1 = s.table(xt, y1 - 27.0, cols, rows, rh=5.6)

    ys = yb1 - 6.0
    s.text("至控制室信号（端子 -X1）", (xt, ys), "heading", "BL")
    cols2 = [("端子", 22.0), ("信号", 60.0), ("类型", 52.0)]
    rows2 = [["1 / 2", "常用侧合闸", "有源 AC230V/1A（仅接灯）"],
             ["3 / 4", "备用侧合闸", "有源 AC230V/1A（仅接灯）"],
             ["5 / 6", "发电机启动 C-NO", "无源干接点"],
             ["7 / 8", "切换故障", "无源干接点至 DCS DI"],
             ["9 / 10", "通讯 RS485 A/B", "屏蔽双绞（选配）"]]
    yb2 = s.table(xt, ys - 3.0, cols2, rows2, rh=5.2)

    yl = yb2 - 6.0
    s.text("自动切换逻辑", (xt, yl), "heading", "BL")
    s.mtext("常用失电 → 延时 T1 → 转由备用供电；常用恢复 → 延时 T2 → 返回常用。"
            "备用为发电机时，常用失电先发启动信号，待备用有电再转换；常用恢复后延时发停机信号。"
            "两路同时失电时装置停在断电位，任一路恢复即自动投入。",
            (xt, yl - 4.0), cot - xt - 1.0, "small", h=2.0, pitch=1.42)

    # ---------------- 左下：整定表 + 说明 ----------------
    ytab = y_out - 10.0
    s.text("切换参数整定（出厂值，现场按工艺可调）", (x0 + 6.0, ytab), "heading", "BL")
    cols3 = [("项目", 44.0), ("整定值", 22.0), ("可调范围", 62.0)]
    rows3 = [["转换延时 T1", "5s", "0～180s（步长 1s）"],
             ["返回延时 T2", "5s", "0～180s（步长 1s）"],
             ["发电机启动延时", "5s", "0～180s（步长 1s）"],
             ["发电机关机延时", "5s", "0～180s（步长 1s）"],
             ["欠压转换（电源 I）", "184V", "150～200V，恢复值 +15V"]]
    yb3 = s.table(x0 + 6.0, ytab - 3.0, cols3, rows3, rh=5.0)

    xin = x0 + 144.0
    s.text("安装与接线要求", (xin, ytab), "heading", "BL")
    cols4 = [("要求", 34.0), ("内容", 178.0)]
    rows4 = [["安装方式", "上进下出，两路进线于同一侧；立式或卧式安装"],
             ["极数与相序", "4 极，N 极随相极同开同关；两路电源相序必须一致"],
             ["控制器", "D 型智能控制器，可分体安装（2M/4M），本体与控制器连线随附件供"],
             ["控制线", "端子剥皮不小于 8mm；端子容量按壳架：63 为 1.5～16mm2，125 为 16～50mm2"],
             ["分断能力", "F 型 Icn：63/125 为 25kA，250 为 36kA，400 及以上为 50kA，按安装点短路容量校核"]]
    yb4 = s.table(xin, ytab - 3.0, cols4, rows4, rh=5.0)

    notes = [
        "双电源自动转换开关按 GB/T 14048.11 选用 CB 级（正泰 NXZMN 系列，D 型智能控制器），使用类别 AC-33B，"
        "4 极（N 极随相极同开同关）；额定电流已按本柜计算电流选取并留 1.1 倍余量。",
        "两路电源相序必须一致；两路为独立电源时，控制器电源 I、II 端子之间严禁任何电气连接，否则将损坏控制器。"
        "接线方式为上进下出、两路进线同一侧安装。",
        "内置两路断路器设机械联锁，控制器另设电气联锁，严禁两路同时合闸并列运行；转换动作时间："
        "63/125/250 壳架 ≤2.9s，400/630 壳架 ≤4.4s，800 壳架 ≤3s。",
        "合闸信号为有源输出（AC230V/1A），严禁外接电源引入该端子，只接柜内指示灯；"
        "发电机控制为无源干接点（常用正常 C-NO 通、常用故障 C-NC 通），可直接接发电机启动回路。",
        "至 DCS 的位置与故障信号均为无源干接点；RS485 采用屏蔽双绞线，屏蔽层单端接地（柜内）。"
        "控制器端子编号与功能以厂家接线图为准，柜内一律经 -X1 转接。",
        "备用电源为发电机时，发电机容量须覆盖全部保证负荷及电动机启动冲击；-QF1、-QF2 与 -ATS1 按选择性配合校核。",
        "图形符号按 GB/T 4728，参照代号按 GB/T 5094 / GB/T 20939（IEC 81346），端子标记按 GB/T 4026，"
        "图样画法按 GB/T 6988.1。",
    ]
    yy = min(yb3, yb4) - 8.0
    s.text("说明", (x0 + 6.0, yy), "heading", "ML")
    yy -= 5.4
    w = cot - 6.0 - (x0 + 7.0)
    for i, t in enumerate(notes, 1):
        if yy < y0 + 3.0:
            break
        yy = s.mtext(f"{i}. {t}", (x0 + 7.0, yy), w, "note", h=2.2, pitch=1.45) - 0.5
    return s
