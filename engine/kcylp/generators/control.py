"""电动机控制原理图（展开式电路图）—— 按 GB/T 6988.1、GB/T 4728、GB/T 5094（IEC 81346）及国标图集 16D303 的画法。

一张图 = 一个柜里同一种控制方式的“典型原理”；图中位号为通用位号（-QF、-KM …），
实际位号 = 回路号 + 位号（如 4-KM 即第 4 回路的接触器），各回路的主回路元件型号在下方“适用回路表”逐行列出。

版面（A3 横）：
  上   标题 + 功能说明栏
  左   主回路（三相竖排：-QF → -KM → -FR/-UF → -X1 → 电动机）
  中   控制回路（L/N 母线之间的展开图），每条支路一个图区
  下   图区编号、线圈触点索引、适用回路表、说明
  右   元件表（代号 / 名称 / 型号规格 / 数量）
"""
import math

from .. import symbols as sym
from ..ladder import El, Ladder

TYPES = {"DOL": "电动机直接启动控制原理图", "YD": "电动机星-三角降压启动控制原理图",
         "VFD": "电动机变频调速控制原理图", "SOFT": "电动机软启动控制原理图",
         "REV": "电动机正反转控制原理图", "2SPD": "双速电动机控制原理图",
         "VALVE": "电动阀门控制原理图"}
COLOR = {"run": "红", "stop": "绿", "fault": "黄", "power": "白"}   # 16D303：运行红、停止绿、故障黄、电源白


# ------------------------------------------------------------------ 通用
def _f(v, d=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def _aux_models(cat):
    """控制回路辅件：只取型号库里已核验的；库里没有的只写规格（不编型号）。"""
    out = {}
    if cat is None:
        return out
    fu = [v for v in cat.find("FUSE") if v["model"] == "RT28-32/2A"]
    if fu:
        out["FU"] = fu[0]
    ka = [v for v in cat.find("RELAY") if v["model"] == "NXJ/2Z 220VAC PLU"]
    if ka:
        out["KA"] = ka[0]
    return out


def _head(s, cab, title, page):
    s.draw_frame({"company": "", "project": "", "subproject": "", "drawing_set": "",
                  "title": f"{cab.get('name') or ''} {title}", "drawing_no": "", "stage": "",
                  "scale": "—", "date": "", "page": page[0], "pages": page[1]})
    return s.area


class Geo:
    """本图版面坐标（全部由图框内框推出，不写死）。"""

    def __init__(self, s, main_w=64.0):
        x0, y0, x1, y1 = s.area
        ko = [k for k in (getattr(s, "keepout", None) or []) if k[1] <= y0 + 1]
        tb_top = max([k[3] for k in ko], default=y0 + 56)
        tb_left = min([k[0] for k in ko], default=x1 - 168)
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        self.tb_top, self.tb_left = tb_top, tb_left
        self.title_y = y1 - 6.5
        self.fb = (y1 - 11.0, y1 - 21.0)               # 功能说明栏
        self.y_sup = y1 - 25.0                          # 三相电源引入
        self.y_qf = self.y_sup - 3.0                    # 断路器上口
        self.y_tap = self.y_qf - 16.0                   # 控制电源取电点
        self.yL = self.y_tap - 16.0                     # 控制母线 L
        self.yN = max(tb_top + 44.0, y0 + 96.0)         # 控制母线 N
        self.band = (self.yN - 4.0, self.yN - 9.0)      # 图区编号栏
        self.xref_top = self.band[1] - 0.8
        self.tab_w = 106.0                              # 右侧元件表
        self.tab_x = x1 - 2.0 - self.tab_w
        self.left = x0 + 4.0
        self.main_w = main_w                            # 主回路占宽（星三角/软起有并列主触点，需更宽）
        self.ctrl_x0 = self.left + self.main_w
        self.ctrl_x1 = self.tab_x - 6.0


# ------------------------------------------------------------------ 主回路
def _phase_lines(s, xs, y_from, y_to):
    for x in xs:
        s.line((x, y_from), (x, y_to), "power")


def _main_label(s, x, yc, tag, lines):
    """主回路器件标注：放在 L1 左侧，参照代号 + 型号 + 规格。"""
    s.text(tag, (x - 3.0, yc + 2.2), "tag", "MR")
    for i, t in enumerate(lines):
        if t:
            s.text_fit(t, (x - 3.0, yc - 1.4 - i * 2.9), 34.0, "small", "MR", h=2.0, min_h=1.5)


def _main_supply(s, g, xs):
    """顶部电源引入 L1 L2 L3 + N（N 仅供控制电源）。"""
    for x, ph in zip(xs, ("L1", "L2", "L3")):
        s.text(ph, (x, g.y_sup + 1.6), "small", "MC")
    xn = xs[2] + 8.0
    s.text("N", (xn, g.y_sup + 1.6), "small", "MC")
    s.text("电源引自低压母线", (xs[0] - 3.0, g.y_sup + 1.6), "small", "MR")
    _phase_lines(s, xs, g.y_sup, g.y_qf)
    for x in xs + [xn]:
        s.port((x, g.y_sup))        # 外部电源引入端（接低压母线），非悬空
    return xn


def _qf(s, g, xs, r):
    br = r.get("breaker") or {}
    sym.switch(s, (xs[0], g.y_qf), "v", 12.0, "breaker", "power", poles=3, pitch=xs[1] - xs[0])
    _main_label(s, xs[0], g.y_qf - 6.0, "-QF", [br.get("model", "见适用回路表") if len_one(r) else "见适用回路表",
                                                 "断路器"])
    return g.y_qf - 12.0


def len_one(r):
    return bool(r.get("_single"))


def _control_tap(s, g, xs, xn, x_fu, y_from):
    """控制电源：-QF 下口 L1 经 -FU 引至控制母线 L；N 直接引至母线 N。"""
    _phase_lines(s, xs, y_from, g.y_tap)
    s.dot((xs[0], g.y_tap))
    s.line((xs[0], g.y_tap), (x_fu, g.y_tap), "control")
    sym.fuse(s, (x_fu, g.y_tap), "v", 10.0)
    s.text("-FU", (x_fu - 3.0, g.y_tap - 4.0), "tag", "MR")
    s.text("2A", (x_fu - 3.0, g.y_tap - 6.8), "small", "MR", h=2.0)
    s.line((x_fu, g.y_tap - 10.0), (x_fu, g.yL), "control")
    # N：竖线下到控制区下母线
    xN = x_fu + 5.0
    yNt = g.y_tap + 5.0
    s.line((xn, g.y_sup), (xn, yNt), "control")
    s.line((xn, yNt), (xN, yNt), "control")
    s.line((xN, yNt), (xN, g.yN), "control")
    return xN


def _motor(s, g, xs, y_top, r, six=False):
    """端子排 -X1（U V W PE）→ 电缆 → 电动机。"""
    yx = g.yN + 30.0
    _phase_lines(s, xs, y_top, yx)
    labs = ("U1", "V1", "W1") if six else ("U", "V", "W")
    for x, lab in zip(xs, labs):
        sym.terminal(s, (x, yx), None)
        s.text(lab, (x + 1.2, yx + 1.8), "terminal", "ML", h=1.6)
    s.text("-X1", (xs[0] - 3.0, yx), "tag", "MR")
    cm = f"{r.get('cable_model') or ''}".strip()
    mm2 = r.get("cable_mm2")
    cable = f"{cm}-0.6/1kV 3×{_fmt_mm2(mm2)}" if (cm and mm2 and len_one(r)) else "电缆见适用回路表"
    xm = xs[1]
    yc = g.yN + 12.0
    rm = 6.0
    for x in xs:
        s.line((x, yx), (x, yx - 6.0), "power")
    # 三相汇入电动机：斜线收到圆上
    tops = [(xm - 3.5, yc + math.sqrt(rm * rm - 3.5 * 3.5)), (xm, yc + rm), (xm + 3.5, yc + math.sqrt(rm * rm - 3.5 * 3.5))]
    for x, tp in zip(xs, tops):
        s.line((x, yx - 6.0), tp, "power")
        s.port(tp)
    s.text_fit(cable, (xs[0] - 3.0, yx - 5.0), 40.0, "small", "MR", h=2.0, min_h=1.5)
    sym.motor(s, (xm, yc + rm), "M", "3~", rm)
    s.text("-M", (xm + rm + 1.5, yc + 1.8), "tag", "ML")
    s.text_fit(f"{_kw_text(r)}", (xm + rm + 1.5, yc - 1.6), 22.0, "small", "ML", h=2.0)
    # 外壳接地
    s.line((xm + rm * 0.7, yc - rm * 0.7), (xm + rm + 3.0, yc - rm - 1.0), "pe")
    sym.ground(s, (xm + rm + 3.0, yc - rm - 1.0))
    s.port((xm + rm * 0.7, yc - rm * 0.7))
    return yx


def _fmt_mm2(v):
    f = _f(v)
    if f is None:
        return str(v or "")
    return str(int(f)) if f.is_integer() else str(f)


def _kw_text(r):
    return f"{r.get('kw')}kW" if len_one(r) else "功率见下表"


# ------------------------------------------------------------------ 元件表 / 适用回路表 / 说明
def _parts_table(s, g, rows):
    s.text("主要元件表", (g.tab_x, g.fb[0] - 1.0 + 0.0), "heading", "BL")
    cols = [("代号", 13), ("名称", 21), ("型号及规格", 52), ("数量", 9), ("备注", 11)]
    bottom_lim = g.tb_top + 4.0
    rh = 5.6
    maxn = int((g.fb[0] - 3.0 - bottom_lim) / rh) - 1
    s.table(g.tab_x, g.fb[0] - 3.0, cols, rows[:maxn], rh=rh)


def _circuit_table(s, g, circuits, extra_cols):
    """适用回路表：每回路的主回路元件型号。"""
    x = g.left
    y = g.xref_top - 18.0
    cols = [("回路", 10), ("负载名称", 26), ("功率kW", 14), ("-QF 断路器", 48)] + \
           [(t, w) for t, w, _ in extra_cols] + [("电缆", 40)]
    tot = sum(w for _, w in cols)
    avail = g.tb_left - 4.0 - x
    if tot > avail:
        k = avail / tot
        cols = [(t, w * k) for t, w in cols]
    rows = []
    for r in circuits:
        row = [r.get("tag"), r.get("name") or "", f"{r.get('kw') or ''}",
               (r.get("breaker") or {}).get("model", "")]
        for _, _, fn in extra_cols:
            row.append(fn(r))
        cm, mm2 = r.get("cable_model") or "", r.get("cable_mm2")
        row.append(f"{cm} 3×{_fmt_mm2(mm2)}" if cm and mm2 else "")
        rows.append(row)
    s.text("适用回路表", (x, y + 1.2), "heading", "BL")
    room = int((y - 6.0 - (g.y0 + 30.0)) / 5.4)
    yb = s.table(x, y, cols, rows[:max(1, room)], rh=5.4)
    return yb


def _notes(s, g, y_top, lines):
    x = g.left
    s.text("说明", (x, y_top - 2.5), "heading", "ML")
    w = g.tb_left - 6.0 - x
    yy = y_top - 6.0
    for i, t in enumerate(lines):
        yy = s.mtext(f"{i + 1}. {t}", (x, yy), w, "note", h=2.2, pitch=1.45) - 0.6
        if yy < g.y0 + 2.0:
            break


def _std_notes(kind):
    base = [
        "图形符号按 GB/T 4728，参照代号按 GB/T 5094 / GB/T 20939（IEC 81346），端子与导线标记按 GB/T 4026，图样画法按 GB/T 6988.1。",
        "图中为典型原理，实际位号＝回路号＋位号（如第 4 回路接触器为 4-KM）；各回路主回路元件见适用回路表。",
        "控制电源 AC220V 取自本回路 -QF 下口 L1 与 N，-FU 为控制回路短路保护；N 线不得装设熔断器。",
        "指示灯颜色按 16D303：运行—红，停止—绿，故障—黄，电源—白；按钮颜色：启动—绿，停止—红，急停—红色蘑菇头。",
        "触点索引：线圈下方左列为常开触点所在图区，右列为常闭触点所在图区，“主”为主触点。",
        "导线线号：控制回路相线侧按奇数编号；至 DCS/PLC 的信号经端子 -X1 引出，均为无源干接点。",
    ]
    if kind == "REV":
        base.append("正反转：两台接触器对调 L1、L3 两相实现换向；两台接触器之间设电气互锁（并宜加机械互锁），"
                    "正、反转按钮设按钮互锁，反转前须先停稳；热继电器两方向共用。")
    if kind == "2SPD":
        base.append("双速（双绕组）：低速绕组与高速绕组为两套独立接法，由 -KM1、-KM2 分别接通；"
                    "高速启动前须经 -KT 延时确认低速运行，切换时先断低速再合高速；热继电器按低速整定。")
    if kind == "VALVE":
        base.append("电动阀门：-KM1 开阀、-KM2 关阀，开/关到位由阀门行程开关 -SQ1、-SQ2 断开相应接触器；"
                    "过力矩保护由热继电器或执行机构力矩开关实现，动作后报警并停机。")
    if kind == "YD":
        base.append("星-三角启动：-KM1 主接触器、-KM3 星接、-KM2 角接；-KM2/-KM3 须设电气互锁（并宜加机械互锁）；"
                    "-KT 整定为电动机升至约 0.9 倍额定转速所需时间。-FR 串在相绕组回路，整定值取 0.58 倍电动机额定电流。")
    if kind == "VFD":
        base.append("变频器控制端子为弱电回路（内部 24V），不得与 AC220V 回路混接；频率给定/反馈采用 4~20mA，"
                    "屏蔽层单端接地（柜内）。变频器输出至电动机电缆宜采用变频专用电缆。")
    if kind == "SOFT":
        base.append("软起动器启动完成后由其旁路输出接通 -KM 旁路接触器，停机时先断 -KM 再按设定软停；"
                    "软起动器过载、缺相等保护动作时经故障输出接点报警并停机。")
    return base


# ------------------------------------------------------------------ 各控制方式
def _add_cols(lad, g, labels, weights, mins=None):
    """控制回路各图区按内容分配宽度：带并联自锁触点的支路加宽，干接点/信号支路收窄。"""
    total = g.ctrl_x1 - (g.ctrl_x0 + 12.0)
    ws = (list(weights) + [1.0] * len(labels))[:len(labels)]
    k = total / sum(ws)
    widths = [w * k for w in ws]
    if mins:                      # 最小列宽（mm）：带按钮/互锁标注的支路不能比标注还窄
        mins = (list(mins) + [0.0] * len(labels))[:len(labels)]
        widths = [max(w, m) for w, m in zip(widths, mins)]
        extra = total - sum(widths)
        if extra > 0:             # 有余量按权重分配
            widths = [w + extra * ws[i] / sum(ws) for i, w in enumerate(widths)]
        else:                     # 不够则整体等比缩回（极小图幅下的兜底）
            f = total / sum(widths)
            widths = [w * f for w in widths]
    for lab, w in zip(labels, widths):
        lad.add_col(w, lab)
    lad.frame()


def _dol_or_yd(s, g, circuits, aux, yd=False):
    single = len(circuits) == 1
    r0 = dict(circuits[0], _single=single)
    xs = [g.left + 42.0, g.left + 48.0, g.left + 54.0]
    lad = Ladder(s, g.ctrl_x0, g.ctrl_x1, g.yL, g.yN, nrows=7 if yd else 6, fb=g.fb, band=g.band, first_col=1)
    # 图区：1 主回路（含控制电源）
    lad.add_col(g.ctrl_x0 + 12.0 - g.left, "主回路")
    lad.cols[0] = (g.left, g.ctrl_x0 + 12.0, "主回路")
    if yd:
        labels = ["启动\n停止", "主接触器\n-KM1", "星接\n-KM3", "时间\n继电器", "角接\n-KM2",
                  "运行\n指示", "停止\n指示", "故障\n指示", "运行信号\n至DCS", "故障信号\n至DCS", "远方信号\n至DCS"]
    else:
        labels = ["急停 停止\n就地启动", "远方\n启停", "接触器\n-KM", "运行\n指示", "停止\n指示", "故障\n指示",
                  "运行信号\n至DCS", "故障信号\n至DCS", "就地/远方\n至DCS"]
    weights = ([1.8, 0.95, 0.95, 1.1, 1.45, 0.85, 0.85, 0.95, 0.95, 0.95, 0.95] if yd else
               [1.5, 1.25, 1.0, 1.0, 1.0, 1.0, 0.85, 0.85, 0.85])
    _add_cols(lad, g, labels, weights)

    x_fu = g.ctrl_x0 + 4.0
    xn = _main_supply(s, g, xs)
    yq = _qf(s, g, xs, r0)
    xN = _control_tap(s, g, xs, xn, x_fu, yq)
    # 母线
    x_end = lad.cx(len(lad.cols) - 1 - (3 if yd else 3)) + 2.0
    s.line((x_fu, g.yL), (x_end, g.yL), "control", bus=True)
    s.line((xN, g.yN), (x_end, g.yN), "control", bus=True)
    s.text("L", (x_fu - 1.5, g.yL + 1.8), "small", "MC")
    s.text("N", (xN - 1.5, g.yN + 1.8), "small", "MC")

    # 主回路
    km_main = "-KM1" if yd else "-KM"
    y_km = g.yL - 6.0
    _phase_lines(s, xs, g.y_tap, y_km)
    sym.switch(s, (xs[0], y_km), "v", 12.0, "contactor", "power", poles=3, pitch=6.0)
    km_model = (r0.get("contactor") or {}).get("model", "") if single else "见适用回路表"
    _main_label(s, xs[0], y_km - 6.0, km_main, [km_model, "交流接触器"])
    lad._ref(km_main, "main", 1)
    # 星三角：-KM1 下口先分出 -KM2 角接回路，-FR 串在 U1/V1/W1 相绕组回路（流过相电流 0.58Ie）
    y_tap2 = y_km - 16.0
    y_fr = (y_tap2 - 7.0) if yd else (y_km - 26.0)
    _phase_lines(s, xs, y_km - 12.0, y_fr)
    sym.thermal(s, (xs[0], y_fr), "v", 12.0, "power", poles=3, pitch=6.0)
    fr_model = (r0.get("thermal") or {}).get("model", "") if single else "见适用回路表"
    _main_label(s, xs[0], y_fr - 6.0, "-FR", [fr_model, "热过载继电器"])
    y_after = y_fr - 12.0
    if yd:
        yx = g.yN + 30.0
        _phase_lines(s, xs, y_after, yx)
        for x, lab in zip(xs, ("U1", "V1", "W1")):
            sym.terminal(s, (x, yx), None)
            s.text(lab, (x + 1.2, yx + 1.8), "terminal", "ML", h=1.6)
        s.text("-X1", (xs[0] - 3.0, yx), "tag", "MR")
        xd = [x + 22.0 for x in xs]          # -KM2 角接主触点
        y_km2 = y_tap2 - 5.5
        for i, (x, x2) in enumerate(zip(xs, xd)):
            yt = y_tap2 - 3.0 + 2.5 * i      # L1 最低、L3 最高：横线只跨相线，不跨 -KM2 引线
            s.dot((x, yt))
            s.line((x, yt), (x2, yt), "power")
            s.line((x2, yt), (x2, y_km2), "power")
        sym.switch(s, (xd[0], y_km2), "v", 12.0, "contactor", "power", poles=3, pitch=6.0)
        s.text("-KM2", (xd[2] + 3.0, y_km2 - 4.0), "tag", "ML")
        s.text("角接", (xd[2] + 3.0, y_km2 - 7.0), "small", "ML", h=2.0)
        lad._ref("-KM2", "main", 1)
        # -KM2 下口按 W2 U2 V2 接回电动机尾端（相序错位形成三角形）
        for x2, lab in zip(xd, ("W2", "U2", "V2")):
            s.line((x2, y_km2 - 12.0), (x2, yx), "power")
            sym.terminal(s, (x2, yx), None)
            s.text(lab, (x2 + 1.2, yx + 1.8), "terminal", "ML", h=1.6)
        # -KM3 星接：W2 U2 V2 短接
        y_km3 = y_km2 - 30.0
        xs3 = [x + 13.0 for x in xd]
        for j, (x2, x3) in enumerate(zip(xd, xs3)):
            yt = y_km3 + 3.0 + 2.5 * j       # 各相单独引到 -KM3 一极，下口再短接成星点
            s.dot((x2, yt))
            s.line((x2, yt), (x3, yt), "power")
            s.line((x3, yt), (x3, y_km3), "power")
        sym.switch(s, (xs3[0], y_km3), "v", 12.0, "contactor", "power", poles=3, pitch=6.0)
        s.line((xs3[0], y_km3 - 12.0), (xs3[2], y_km3 - 12.0), "power")
        s.text("-KM3", (xs3[2] + 3.0, y_km3 - 4.0), "tag", "ML")
        s.text("星接", (xs3[2] + 3.0, y_km3 - 7.0), "small", "ML", h=2.0)
        lad._ref("-KM3", "main", 1)
        # 电动机（六出线）
        xm, yc, rm = xs[1] + 11.0, g.yN + 12.0, 6.5
        for x, x2 in zip(xs, xd):
            s.line((x, yx), (x, yx - 5.0), "power")
            s.line((x2, yx), (x2, yx - 5.0), "power")
        pts = [xm - 4.5, xm - 2.5, xm - 0.8, xm + 0.8, xm + 2.5, xm + 4.5]
        for xx, tx in zip(xs + xd, pts):
            ty = yc + math.sqrt(max(0.0, rm * rm - (tx - xm) ** 2))
            s.line((xx, yx - 5.0), (tx, ty), "power")
            s.port((tx, ty))
        sym.motor(s, (xm, yc + rm), "M", "3~", rm)
        s.text("-M", (xm + rm + 1.5, yc + 1.8), "tag", "ML")
        s.text_fit(_kw_text(r0), (xm + rm + 1.5, yc - 1.6), 22.0, "small", "ML", h=2.0)
        cm = r0.get("cable_model") or ""
        s.text_fit(f"{cm} 2×(3×{_fmt_mm2(r0.get('cable_mm2'))})" if (single and cm) else "电缆见适用回路表",
                   (xs[0] - 3.0, yx - 5.0), 40.0, "small", "MR", h=2.0, min_h=1.5)
    else:
        _motor(s, g, xs, y_after, r0)

    # ---------- 控制回路 ----------
    c = 1      # 控制回路第一个图区下标
    if yd:
        sp1, _ = lad.branch(c, [El("fr_nc", "-FR", "过载"), El("estop", "-SS", "急停"),
                                El("pb_nc", "-SB1", "停止"),
                                El("pb_no", "-SB2", "启动", par=El("no", "-KM1", "自锁", dev="-KM1")),
                                ], bottom=lad.mid(3))
        node = lad.mid(3)
        x_c = lad.cx(c)
        # 公共节点横线：从启动支路底部向右接各线圈支路
        x_last = lad.cx(c + 4)
        lad.s.line((x_c, node), (x_last, node), "control")
        lad.s.dot((x_c, node))
        for k in (c + 1, c + 2, c + 3):
            lad.s.dot((lad.cx(k), node))
        lad.branch(c + 1, [El("coil", "-KM1", "主接触器")], top=node, top_wn=None)
        lad.branch(c + 2, [El("t_nc", "-KT", "延时断开", dev="-KT"), El("nc", "-KM2", "互锁", dev="-KM2"),
                           El("coil", "-KM3", "星接")], top=node)
        lad.branch(c + 3, [El("nc", "-KM2", "", dev="-KM2"), El("coil_t", "-KT", "")], top=node)
        lad.branch(c + 4, [El("t_no", "-KT", "延时闭合", dev="-KT", par=El("no", "-KM2", "自锁", dev="-KM2")),
                           El("nc", "-KM3", "互锁", dev="-KM3"), El("coil", "-KM2", "角接")], top=node)
        ci = c + 5
        run_dev = "-KM2"
    else:
        # 就地支路：-FR → -SS → -SA(就地) → -SB1 → -SB2∥-KM → 节点；远方支路：-SA(远方) → PLC 干接点 → 节点
        y_node = lad.mid(4)
        lad.branch(c, [El("fr_nc", "-FR", "过载"), El("estop", "-SS", "急停"),
                       El("sa", "-SA", "就地", pins=("1", "2")), El("pb_nc", "-SB1", "停止"),
                       El("pb_no", "-SB2", "启动", par=El("no", "-KM", "自锁", dev="-KM"))],
                   bottom=y_node)
        # -SS 下口节点 → 远方支路
        y_ss = lad.row_y(1) - 5.0 - 0.0
        x1c, x2c = lad.cx(c), lad.cx(c + 1)
        y_split = lad.mid(1)     # -SA 上方
        s.dot((x1c, y_split))
        s.line((x1c, y_split), (x2c, y_split), "control")
        lad.branch(c + 1, [El("sa", "-SA", "远方", pins=("3", "4"), row=2),
                           El("no", "-KA", "远方启停", dev="-KA", pins=("11", "14"), row=3)],
                   top=y_split, bottom=y_node)
        s.line((x1c, y_node), (x2c, y_node), "control")
        s.dot((x1c, y_node))
        s.dot((x2c, y_node))
        s.line((x2c, y_node), (lad.cx(c + 2), y_node), "control")
        lad.branch(c + 2, [El("coil", "-KM", "接触器")], top=y_node)
        ci = c + 3
        run_dev = "-KM"
    # 指示灯
    lad.branch(ci, [El("no", run_dev, "", dev=run_dev, row=2), El("lamp", "-HR", "运行", color=COLOR["run"])])
    lad.branch(ci + 1, [El("nc", run_dev if not yd else "-KM1", "", dev=run_dev if not yd else "-KM1", row=2),
                        El("lamp", "-HG", "停止", color=COLOR["stop"])])
    lad.branch(ci + 2, [El("fr_no", "-FR", "", row=2), El("lamp", "-HY", "故障", color=COLOR["fault"])])
    # 至 DCS 干接点（不接母线）：端子 -X1 上、下
    sig = [(ci + 3, El("no", run_dev, "运行", dev=run_dev), ("21", "22")),
           (ci + 4, El("fr_no", "-FR", "故障"), ("23", "24"))]
    if not yd:
        sig.append((ci + 5, El("sa", "-SA", "远方", pins=("5", "6")), ("25", "26")))
    else:
        sig.append((ci + 5, El("no", "-KM1", "合闸", dev="-KM1"), ("25", "26")))
    for col, el, (ta, tb) in sig:
        _dry_contact(s, lad, col, el, ta, tb)
    lad.xref_table(g.xref_top, extra={km_main: ["主"], "-KM2": ["主"] if yd else [], "-KM3": ["主"] if yd else []},
                   min_len=g.band[0] - g.xref_top - 2.6)

    # 元件表
    rows = [["-QF", "断路器", "见适用回路表", "1", ""],
            [km_main, "交流接触器", "见适用回路表" if not single else km_model, "1", ""]]
    if yd:
        rows += [["-KM2", "交流接触器", _yd_km(r0, "contactor") if single else "见适用回路表", "1", "角接"],
                 ["-KM3", "交流接触器", _yd_km(r0, "contactor_star") if single else "见适用回路表", "1", "星接"],
                 ["-KT", "时间继电器", "通电延时 AC220V 1NO+1NC", "1", ""]]
    rows += [["-FR", "热过载继电器", "见适用回路表" if not single else fr_model, "1", ""],
             ["-FU", "熔断器", (aux.get("FU") or {}).get("model", "圆筒帽 2A"), "1", ""],
             ["-SS", "急停按钮", "φ22 红色蘑菇头 1NC 自锁", "1", ""],
             ["-SB1", "按钮", "φ22 红色 1NC", "1", "停止"],
             ["-SB2", "按钮", "φ22 绿色 1NO", "1", "启动"]]
    if not yd:
        rows += [["-SA", "转换开关", "φ22 二位 就地/远方 3NO", "1", ""],
                 ["-KA", "中间继电器", "DC24V 2Z（PLC DO 驱动）", "1", "远方"]]
    rows += [["-HR", "信号灯", "φ22 LED AC220V 红", "1", "运行"],
             ["-HG", "信号灯", "φ22 LED AC220V 绿", "1", "停止"],
             ["-HY", "信号灯", "φ22 LED AC220V 黄", "1", "故障"],
             ["-X1", "端子排", "螺钉式 2.5～6mm2", "1", ""]]
    _parts_table(s, g, rows)
    extra = [("-KM1 接触器" if yd else "-KM 接触器", 40, lambda r: (r.get("contactor") or {}).get("model", "")),
             ("-FR 热继", 34, lambda r: (r.get("thermal") or {}).get("model", ""))]
    if yd:
        extra.insert(1, ("-KM3 星接", 34, lambda r: (r.get("contactor_star") or {}).get("model", "")))
    yb = _circuit_table(s, g, circuits, extra)
    _notes(s, g, yb - 2.0, _std_notes("YD" if yd else "DOL"))


def _yd_km(r, key):
    return (r.get(key) or {}).get("model", "")


def _dry_contact(s, lad, col, el, ta, tb):
    """至 DCS 的无源干接点：端子 -X1:ta —— 触点 —— -X1:tb，两端各引出到“至DCS”。"""
    x = lad.cx(col)
    yt = lad.row_y(1) + lad.L / 2 + 1.0
    yb = lad.row_y(4) - lad.L / 2 - 1.0
    sym.terminal(s, (x, yt), None)
    s.text(f"-X1:{ta}", (x + 1.6, yt + 1.8), "terminal", "ML", h=1.6)
    s.text("至DCS", (x, yt + 5.0), "small", "MC", h=1.8)
    el.row = 2
    lad.branch(col, [el], x=x, top=yt, bottom=yb, number=False)
    sym.terminal(s, (x, yb), None)
    s.text(f"-X1:{tb}", (x + 1.6, yb - 1.8), "terminal", "ML", h=1.6)


def _vfd_or_soft(s, g, circuits, aux, soft=False):
    single = len(circuits) == 1
    r0 = dict(circuits[0], _single=single)
    xs = [g.left + 42.0, g.left + 48.0, g.left + 54.0]
    lad = Ladder(s, g.ctrl_x0, g.ctrl_x1, g.yL, g.yN, nrows=6, fb=g.fb, band=g.band, first_col=1)
    lad.add_col(1.0, "主回路")
    lad.cols[0] = (g.left, g.ctrl_x0 + 12.0, "主回路")
    if soft:
        labels = ["急停 停止\n就地启动", "远方\n启停", "启动指令\n-KA1", "旁路\n接触器", "运行\n指示", "故障\n继电器",
                  "故障\n指示", "软起动器\n启停端子", "运行信号\n至DCS", "故障信号\n至DCS"]
    else:
        labels = ["进线接触器\n上电/断电", "电源\n指示", "急停 停止\n就地启动", "远方\n启停", "运行\n指示",
                  "故障\n继电器", "故障\n指示", "变频器\n启停", "频率给定\n4~20mA", "频率反馈\n4~20mA",
                  "故障信号\n至DCS"]
    weights = ([1.5, 1.1, 1.0, 1.0, 0.9, 1.0, 0.9, 1.0, 0.85, 0.85] if soft else
               [1.5, 0.9, 1.5, 1.1, 0.9, 1.0, 0.9, 1.0, 0.9, 0.9, 0.85])
    _add_cols(lad, g, labels, weights)
    x_fu = g.ctrl_x0 + 4.0
    xn = _main_supply(s, g, xs)
    yq = _qf(s, g, xs, r0)
    xN = _control_tap(s, g, xs, xn, x_fu, yq)
    n_rail_cols = 7 if soft else 7
    x_end = lad.cx(n_rail_cols) + 2.0
    s.line((x_fu, g.yL), (x_end, g.yL), "control", bus=True)
    s.line((xN, g.yN), (x_end, g.yN), "control", bus=True)
    s.text("L", (x_fu - 1.5, g.yL + 1.8), "small", "MC")
    s.text("N", (xN - 1.5, g.yN + 1.8), "small", "MC")

    # 主回路
    tag_u = "-UR" if soft else "-UF"
    name_u = "软起动器" if soft else "变频器"
    y_km = g.yL - 6.0
    _phase_lines(s, xs, g.y_tap, y_km)
    y_box_top = y_km - 24.0 if not soft else y_km - 4.0
    if not soft:
        sym.switch(s, (xs[0], y_km), "v", 12.0, "contactor", "power", poles=3, pitch=6.0)
        _main_label(s, xs[0], y_km - 6.0, "-KM", [((r0.get("contactor") or {}).get("model", "") or "见适用回路表")
                                                  if single else "见适用回路表", "进线接触器"])
        lad._ref("-KM", "main", 1)
        _phase_lines(s, xs, y_km - 12.0, y_box_top)
    else:
        _phase_lines(s, xs, y_km, y_box_top)
    bh = 18.0
    bx0, bx1 = xs[0] - 4.0, xs[2] + 4.0
    s.rect(bx0, y_box_top - bh, bx1 - bx0, bh, "device")
    ins = ("1L1", "3L2", "5L3") if soft else ("R", "S", "T")
    outs = ("2T1", "4T2", "6T3") if soft else ("U", "V", "W")
    for x, a, b in zip(xs, ins, outs):
        s.port((x, y_box_top))
        s.port((x, y_box_top - bh))
        s.text(a, (x, y_box_top - 2.0), "terminal", "MC", h=1.5)
        s.text(b, (x, y_box_top - bh + 2.0), "terminal", "MC", h=1.5)
    # 变频器 / 软起 图形符号（方框内对角线 + ~ 标记）
    s.line((bx0 + 2.5, y_box_top - bh + 4.5), (bx1 - 2.5, y_box_top - 4.5), "device", record=False)
    s.text("~" if not soft else "M", ((bx0 + bx1) / 2 - 3.0, y_box_top - 6.5), "small", "MC", h=2.0, record=False)
    s.text("~" if not soft else "", ((bx0 + bx1) / 2 + 3.0, y_box_top - bh + 6.5), "small", "MC", h=2.0, record=False)
    _main_label(s, xs[0] - 4.0, y_box_top - bh / 2, tag_u,
                [name_u, f"{r0.get('kw')}kW" if single else "容量见适用回路表"])
    y_after = y_box_top - bh
    if soft:
        # 旁路接触器 -KM 跨接在软起动器进出线两端
        xb = [x + 22.0 for x in xs]
        yt_b, yb_b = y_box_top + 2.0, y_after - 2.0
        for x, x2 in zip(xs, xb):
            s.dot((x, yt_b))
            s.dot((x, yb_b))
            s.line((x, yt_b), (x2, yt_b), "power")
            s.line((x, yb_b), (x2, yb_b), "power")
        ykm = (yt_b + yb_b) / 2 + 6.0
        for x2 in xb:
            s.line((x2, yt_b), (x2, ykm), "power")
            s.line((x2, ykm - 12.0), (x2, yb_b), "power")
        sym.switch(s, (xb[0], ykm), "v", 12.0, "contactor", "power", poles=3, pitch=6.0)
        s.text("-KM", (xb[2] + 3.0, ykm - 4.0), "tag", "ML")
        s.text("旁路", (xb[2] + 3.0, ykm - 7.0), "small", "ML", h=2.0)
        lad._ref("-KM", "main", 1)
    _motor(s, g, xs, y_after, r0)

    c = 1
    if not soft:
        # 1 进线接触器：-SS 急停 → -SB1 断电 → -SB2 上电 ∥ -KM 自锁 → -KM
        lad.branch(c, [El("estop", "-SS", "急停"), El("pb_nc", "-SB1", "断电"),
                       El("pb_no", "-SB2", "上电", par=El("no", "-KM", "自锁", dev="-KM")),
                       El("coil", "-KM", "进线接触器")])
        lad.branch(c + 1, [El("no", "-KM", "", dev="-KM", row=2), El("lamp", "-HW", "电源", color=COLOR["power"])])
        cs = c + 2
    else:
        cs = c
    # 启动指令 -KA1：-KM(上电后) → -SA 就地 → -SB4 停 → -SB3 启 ∥ -KA1 → -KA1；远方：-SA 远方 → -KA(PLC)
    y_node = lad.mid(4)
    first = [El("no", "-KM", "已上电", dev="-KM")] if not soft else [El("estop", "-SS", "急停")]
    lad.branch(cs, first + [El("sa", "-SA", "就地", pins=("1", "2")), El("pb_nc", "-SB4" if not soft else "-SB1", "停止"),
                            El("pb_no", "-SB3" if not soft else "-SB2", "启动",
                               par=El("no", "-KA1", "自锁", dev="-KA1"))], bottom=y_node)
    x1c, x2c = lad.cx(cs), lad.cx(cs + 1)
    y_split = lad.mid(0)
    s.dot((x1c, y_split))
    s.line((x1c, y_split), (x2c, y_split), "control")
    lad.branch(cs + 1, [El("sa", "-SA", "远方", pins=("3", "4"), row=1),
                        El("no", "-KA", "远方启停", dev="-KA", pins=("11", "14"), row=2)],
               top=y_split, bottom=y_node)
    s.line((x1c, y_node), (x2c, y_node), "control")
    s.dot((x1c, y_node))
    ck = cs + 2
    if soft:
        s.line((x2c, y_node), (lad.cx(ck), y_node), "control")
        lad.branch(ck, [El("coil", "-KA1", "启动指令")], top=y_node)
        # 旁路接触器：软起动器旁路输出接点 → -KM
        lad.branch(ck + 1, [El("no", tag_u, "旁路输出", dev=tag_u, pins=("", ""), row=1),
                            El("coil", "-KM", "旁路接触器")])
        cr = ck + 2
    else:
        s.dot((x2c, y_node))
        lad.branch(cs + 1, [El("coil", "-KA1", "运行指令")], x=x2c, top=y_node)
        cr = cs + 2
    lad.branch(cr, [El("no", "-KA1", "", dev="-KA1", row=2), El("lamp", "-HR", "运行", color=COLOR["run"])])
    lad.branch(cr + 1, [El("no", tag_u, "故障输出", dev=tag_u, pins=("", ""), row=1),
                        El("coil", "-KA2", "故障")])
    lad.branch(cr + 2, [El("no", "-KA2", "", dev="-KA2", row=2), El("lamp", "-HY", "故障", color=COLOR["fault"])])
    # 弱电端子（不接 AC220V 母线）
    cw = cr + 3
    # 弱电端子按功能标注；具体端子号按所选产品说明书在端子接线图中给出（不同厂家命名不同，此处不臆写）
    _signal_pair(s, lad, cw, El("no", "-KA1", "运行", dev="-KA1"), f"{tag_u} 启动输入",
                 f"{tag_u} 公共端", "至" + name_u)
    if not soft:
        _wire_pair(s, lad, cw + 1, "-X1:31", "-X1:32", "模拟量输入+", "模拟量输入-", "自PLC AO")
        _wire_pair(s, lad, cw + 2, "模拟量输出+", "模拟量输出-", "-X1:33", "-X1:34", "至PLC AI", up=False)
        _dry_contact(s, lad, cw + 3, El("no", "-KA2", "故障", dev="-KA2"), "23", "24")
    else:
        _dry_contact(s, lad, cw + 1, El("no", "-KA1", "运行", dev="-KA1"), "21", "22")
        _dry_contact(s, lad, cw + 2, El("no", "-KA2", "故障", dev="-KA2"), "23", "24")
    lad.xref_table(g.xref_top, extra={"-KM": ["主"]}, min_len=g.band[0] - g.xref_top - 2.6)

    rows = [["-QF", "断路器", "见适用回路表", "1", ""]]
    if not soft:
        rows.append(["-KM", "交流接触器", "见适用回路表", "1", "进线"])
    rows += [[tag_u, name_u, "见适用回路表", "1", ""]]
    if soft:
        rows.append(["-KM", "交流接触器", "见适用回路表", "1", "旁路"])
    rows += [["-FU", "熔断器", (aux.get("FU") or {}).get("model", "圆筒帽 2A"), "1", ""],
             ["-KA1", "中间继电器", (aux.get("KA") or {}).get("model", "AC220V 2Z"), "1", "运行指令"],
             ["-KA2", "中间继电器", (aux.get("KA") or {}).get("model", "AC220V 2Z"), "1", "故障"],
             ["-KA", "中间继电器", "DC24V 2Z（PLC DO 驱动）", "1", "远方"],
             ["-SS", "急停按钮", "φ22 红色蘑菇头 1NC 自锁", "1", ""],
             ["-SA", "转换开关", "φ22 二位 就地/远方 2NO", "1", ""]]
    if not soft:
        rows += [["-SB1", "按钮", "φ22 红色 1NC", "1", "断电"], ["-SB2", "按钮", "φ22 白色 1NO", "1", "上电"],
                 ["-SB3", "按钮", "φ22 绿色 1NO", "1", "启动"], ["-SB4", "按钮", "φ22 红色 1NC", "1", "停止"],
                 ["-HW", "信号灯", "φ22 LED AC220V 白", "1", "电源"]]
    else:
        rows += [["-SB1", "按钮", "φ22 红色 1NC", "1", "停止"], ["-SB2", "按钮", "φ22 绿色 1NO", "1", "启动"]]
    rows += [["-HR", "信号灯", "φ22 LED AC220V 红", "1", "运行"],
             ["-HY", "信号灯", "φ22 LED AC220V 黄", "1", "故障"],
             ["-X1", "端子排", "螺钉式 2.5～6mm2", "1", ""]]
    _parts_table(s, g, rows)
    extra = [(f"{tag_u} {name_u}", 40, lambda r: r.get("vfd_model") or r.get("soft_model") or ""),
             ("-KM 接触器", 36, lambda r: (r.get("contactor") or {}).get("model", ""))]
    yb = _circuit_table(s, g, circuits, extra)
    _notes(s, g, yb - 2.0, _std_notes("SOFT" if soft else "VFD"))


def _signal_pair(s, lad, col, el, t_top, t_bot, to):
    """弱电回路：-KA1 常开触点接变频器/软起的启动端子与公共端（两端子成环）。"""
    x = lad.cx(col)
    yt = lad.row_y(1) + lad.L / 2 + 1.0
    yb = lad.row_y(4) - lad.L / 2 - 1.0
    sym.terminal(s, (x, yt), None)
    s.text(t_top, (x + 1.6, yt + 1.8), "terminal", "ML", h=1.6)
    s.text(to, (x, yt + 5.0), "small", "MC", h=1.8)
    el.row = 2
    lad.branch(col, [el], x=x, top=yt, bottom=yb, number=False)
    sym.terminal(s, (x, yb), None)
    s.text(t_bot, (x + 1.6, yb - 1.8), "terminal", "ML", h=1.6)


def _wire_pair(s, lad, col, a_top, b_top, a_bot, b_bot, to, up=True):
    """4~20mA 屏蔽双绞线：上两端子 ⇄ 下两端子，竖向两根线 + 屏蔽椭圆。"""
    x = lad.cx(col)
    xa, xb = x - 2.0, x + 2.0
    yt = lad.row_y(1) + lad.L / 2 + 1.0
    yb = lad.row_y(4) - lad.L / 2 - 1.0
    for xx, lt, lb in ((xa, a_top, a_bot), (xb, b_top, b_bot)):
        sym.terminal(s, (xx, yt), None)
        sym.terminal(s, (xx, yb), None)
        s.line((xx, yt), (xx, yb), "control")
    s.text(f"{a_top}/{b_top.split(':')[-1]}", (x, yt + 2.2), "terminal", "MC", h=1.5)
    s.text(f"{a_bot}/{b_bot.split(':')[-1]}", (x, yb - 2.2), "terminal", "MC", h=1.5)
    ym = (yt + yb) / 2
    s.arc((x, ym), 3.6, 0, 360, "device")
    s.text(to, (x, yt + 5.0), "small", "MC", h=1.8)
    s.text("屏蔽", (x + 4.0, ym), "small", "ML", h=1.6)


# ------------------------------------------------------------------ 入口
def draw_controls(s, res, cab_no, kind, circuits, page=(1, 1), cat=None):
    box = res["cabinets"][cab_no]
    cab = box["cab"]
    title = TYPES.get(kind, "控制原理图")
    if kind in ("REV", "2SPD", "VALVE"):
        from .control_more import draw_controls_more
        return draw_controls_more(s, res, cab_no, kind, circuits, page, cat)
    _head(s, cab, title, page)
    g = Geo(s, main_w={"YD": 92.0, "SOFT": 92.0}.get(kind, 64.0))
    s.text(title, (g.left, g.title_y), "title", "ML", bold=True)
    s.text(f"柜号 ={cab.get('cabinet')}   控制电压 AC220V 50Hz   信号回路 DC24V",
           (g.left + 92.0, g.title_y), "small", "ML")
    aux = _aux_models(cat)
    if kind == "YD":
        _dol_or_yd(s, g, circuits, aux, yd=True)
    elif kind == "VFD":
        _vfd_or_soft(s, g, circuits, aux, soft=False)
    elif kind == "SOFT":
        _vfd_or_soft(s, g, circuits, aux, soft=True)

    else:
        _dol_or_yd(s, g, circuits, aux, yd=False)
    return s
