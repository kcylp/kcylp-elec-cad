"""其余控制方式（正反转 / 双速 / 电动阀）—— 与 control.py 同一套 GB/T 6988.1 展开图画法。

  正反转 REV   两个接触器交换两相，电气互锁 + 按钮互锁；远方两路 PLC DO 经继电器接入
  双速  2SPD   低速/高速两个接触器（双绕组，六出线），高速前延时，热继按低速整定
  电动阀 VALVE 开/关两个接触器 + 开/关到位行程开关 + 过力矩保护
"""
import math

from .. import symbols as sym
from ..ladder import El, Ladder
from .control import (COLOR, _add_cols, _aux_models, _circuit_table, _dry_contact, _fmt_mm2,
                      _kw_text, _main_label, _main_supply, _motor, _notes, _parts_table,
                      _phase_lines, _qf, _std_notes, _control_tap, len_one)

TYPES = {"REV": "电动机正反转控制原理图", "2SPD": "双速电动机控制原理图",
         "VALVE": "电动阀门控制原理图"}


def _three_col(g):
    return [g.left + 42.0, g.left + 48.0, g.left + 54.0]


def _rails(s, g, lad, x_fu, xn, xs, r0):
    yq = _qf(s, g, xs, r0)
    xN = _control_tap(s, g, xs, xn, x_fu, yq)
    x_end = lad.cx(len(lad.cols) - 1) + 2.0
    s.line((x_fu, g.yL), (x_end, g.yL), "control", bus=True)
    s.line((xN, g.yN), (x_end, g.yN), "control", bus=True)
    s.text("L", (x_fu - 1.5, g.yL + 1.8), "small", "MC")
    s.text("N", (xN - 1.5, g.yN + 1.8), "small", "MC")


def _second_km(s, g, xs, tag, note, lad, model, y_km, y_fr, swap=False):
    """第二台接触器：从 -KM1 上口并联引出，画在右侧一列，下口并回主回路。"""
    xr = [x + 24.0 for x in xs]
    y_tap = y_km + 6.0
    y_km2 = y_km - 4.0
    for i, (x, x2) in enumerate(zip(xs, xr)):
        s.dot((x, y_tap))
        if swap and i != 1:                     # 正反转：L1、L3 两相交叉
            j = 2 if i == 0 else 0
            s.line((x, y_tap), (xr[j], y_km2), "power")
        else:
            s.line((x, y_tap), (x2, y_tap), "power")
            s.line((x2, y_tap), (x2, y_km2), "power")
    sym.switch(s, (xr[0], y_km2), "v", 12.0, "contactor", "power", poles=3, pitch=6.0)
    # 标注放最右一相右侧、略高于触点中心，避免与左侧 -KM1 的型号叠字
    s.text(tag, (xr[2] + 3.0, y_km2 - 1.0), "tag", "ML")
    s.text_fit(note, (xr[2] + 3.0, y_km2 - 4.0), 22.0, "small", "ML", h=2.0)
    s.text_fit(model, (xr[2] + 3.0, y_km2 - 6.8), 22.0, "small", "ML", h=2.0, min_h=1.5)
    lad._ref(tag, "main", 1)
    for x2, x in zip(xr, xs):
        s.line((x2, y_km2 - 12.0), (x2, y_fr + 14.0), "power")
        s.line((x2, y_fr + 14.0), (x, y_fr + 14.0), "power")
    return xr


# ------------------------------------------------------------------ 正反转
def draw_rev(s, g, circuits, aux):
    single = len(circuits) == 1
    r0 = dict(circuits[0], _single=single)
    xs = _three_col(g)
    lad = Ladder(s, g.ctrl_x0, g.ctrl_x1, g.yL, g.yN, nrows=7, fb=g.fb, band=g.band)
    lad.add_col(g.ctrl_x0 + 12.0 - g.left, "主回路")
    lad.cols[0] = (g.left, g.ctrl_x0 + 12.0, "主回路")
    labels = ["停止\n急停", "正转\n启动", "反转\n启动", "正转\n接触器", "反转\n接触器",
              "正转\n指示", "反转\n指示", "故障\n指示", "正转信号\n至DCS", "反转信号\n至DCS"]
    weights = [1.2, 2.4, 2.4, 0.9, 0.9, 0.7, 0.7, 0.7, 0.85, 0.85]
    _add_cols(lad, g, labels, weights, mins=[13, 23, 23, 12, 12, 10, 10, 10, 12, 12])

    x_fu = g.ctrl_x0 + 4.0
    xn = _main_supply(s, g, xs)
    _rails(s, g, lad, x_fu, xn, xs, r0)

    y_km = g.yL - 6.0
    _phase_lines(s, xs, g.y_tap, y_km)
    sym.switch(s, (xs[0], y_km), "v", 12.0, "contactor", "power", poles=3, pitch=6.0)
    _main_label(s, xs[0], y_km - 6.0, "-KM1",
                [(r0.get("contactor") or {}).get("model", "") if single else "见适用回路表", "正转"])
    lad._ref("-KM1", "main", 1)
    y_fr = y_km - 28.0
    _phase_lines(s, xs, y_km - 12.0, y_fr)
    sym.thermal(s, (xs[0], y_fr), "v", 12.0, "power", poles=3, pitch=6.0)
    _main_label(s, xs[0], y_fr - 6.0, "-FR",
                [(r0.get("thermal") or {}).get("model", "") if single else "见适用回路表", "热过载继电器"])
    y_after = y_fr - 12.0
    km2 = (r0.get("contactor_rev") or r0.get("contactor") or {})
    _second_km(s, g, xs, "-KM2", "反转（换相）", lad,
               km2.get("model", "") if single else "见适用回路表", y_km, y_fr, swap=True)
    _motor(s, g, xs, y_after, r0)

    c = 1
    y_node = lad.mid(2)
    lad.branch(c, [El("fr_nc", "-FR", "过载"), El("estop", "-SS", "急停"),
                   El("pb_nc", "-SB1", "停止")], bottom=y_node)
    x0c, x1c, x2c = lad.cx(c), lad.cx(c + 1), lad.cx(c + 2)
    s.line((x0c, y_node), (x2c, y_node), "control")
    for xx in (x0c, x1c, x2c):
        s.dot((xx, y_node))
    lad.branch(c + 1, [El("pb_no", "-SB2", "正转", par=El("no", "-KM1", "自锁", dev="-KM1")),
                       El("nc", "-KM2", "互锁", dev="-KM2"), El("coil", "-KM1", "正转")], top=y_node)
    lad.branch(c + 2, [El("pb_no", "-SB3", "反转", par=El("no", "-KM2", "自锁", dev="-KM2")),
                       El("nc", "-KM1", "互锁", dev="-KM1"), El("coil", "-KM2", "反转")], top=y_node)
    ci = c + 5
    lad.branch(ci, [El("no", "-KM1", "", dev="-KM1", row=2), El("lamp", "-HR", "正转", color=COLOR["run"])])
    lad.branch(ci + 1, [El("no", "-KM2", "", dev="-KM2", row=2), El("lamp", "-HG", "反转", color=COLOR["stop"])])
    lad.branch(ci + 2, [El("fr_no", "-FR", "", row=2), El("lamp", "-HY", "故障", color=COLOR["fault"])])
    _dry_contact(s, lad, ci + 3, El("no", "-KM1", "正转", dev="-KM1"), "21", "22")
    _dry_contact(s, lad, ci + 4, El("no", "-KM2", "反转", dev="-KM2"), "23", "24")
    lad.xref_table(g.xref_top, extra={"-KM1": ["主"], "-KM2": ["主"]}, min_len=g.band[0] - g.xref_top - 2.6)

    rows = [["-QF", "断路器", "见适用回路表", "1", ""],
            ["-KM1", "交流接触器", "见适用回路表" if not single else
             (r0.get("contactor") or {}).get("model", ""), "1", "正转"],
            ["-KM2", "交流接触器", "见适用回路表" if not single else km2.get("model", ""), "1", "反转"],
            ["-FR", "热过载继电器", "见适用回路表" if not single else
             (r0.get("thermal") or {}).get("model", ""), "1", ""],
            ["-FU", "熔断器", (aux.get("FU") or {}).get("model", "圆筒帽 2A"), "1", ""],
            ["-SS", "急停按钮", "φ22 红色蘑菇头 1NC 自锁", "1", ""],
            ["-SB1", "按钮", "φ22 红色 1NC", "1", "停止"],
            ["-SB2", "按钮", "φ22 绿色 1NO+1NC", "1", "正转"],
            ["-SB3", "按钮", "φ22 绿色 1NO+1NC", "1", "反转"],
            ["-HR", "信号灯", "φ22 LED AC220V 红", "1", "正转"],
            ["-HG", "信号灯", "φ22 LED AC220V 绿", "1", "反转"],
            ["-HY", "信号灯", "φ22 LED AC220V 黄", "1", "故障"],
            ["-X1", "端子排", "螺钉式 2.5～6mm2", "1", ""]]
    _parts_table(s, g, rows)
    extra = [("-KM1 正转", 36, lambda r: (r.get("contactor") or {}).get("model", "")),
             ("-KM2 反转", 36, lambda r: (r.get("contactor_rev") or r.get("contactor") or {}).get("model", "")),
             ("-FR 热继", 32, lambda r: (r.get("thermal") or {}).get("model", ""))]
    yb = _circuit_table(s, g, circuits, extra)
    _notes(s, g, yb - 2.0, _std_notes("REV"))


# ------------------------------------------------------------------ 双速（双绕组）
def draw_2spd(s, g, circuits, aux):
    single = len(circuits) == 1
    r0 = dict(circuits[0], _single=single)
    xs = _three_col(g)
    lad = Ladder(s, g.ctrl_x0, g.ctrl_x1, g.yL, g.yN, nrows=7, fb=g.fb, band=g.band)
    lad.add_col(g.ctrl_x0 + 12.0 - g.left, "主回路")
    lad.cols[0] = (g.left, g.ctrl_x0 + 12.0, "主回路")
    labels = ["停止\n急停", "低速\n启动", "高速\n启动", "时间\n继电器", "高速\n接触器",
              "低速\n指示", "高速\n指示", "故障\n指示", "运行信号\n至DCS"]
    weights = [1.35, 1.85, 1.95, 0.9, 1.1, 0.7, 0.7, 0.7, 0.85]
    _add_cols(lad, g, labels, weights, mins=[13, 23, 23, 12, 13, 10, 10, 10, 12])

    x_fu = g.ctrl_x0 + 4.0
    xn = _main_supply(s, g, xs)
    _rails(s, g, lad, x_fu, xn, xs, r0)

    y_km = g.yL - 6.0
    _phase_lines(s, xs, g.y_tap, y_km)
    sym.switch(s, (xs[0], y_km), "v", 12.0, "contactor", "power", poles=3, pitch=6.0)
    _main_label(s, xs[0], y_km - 6.0, "-KM1",
                [(r0.get("contactor") or {}).get("model", "") if single else "见适用回路表", "低速"])
    lad._ref("-KM1", "main", 1)
    y_fr = y_km - 28.0
    _phase_lines(s, xs, y_km - 12.0, y_fr)
    sym.thermal(s, (xs[0], y_fr), "v", 12.0, "power", poles=3, pitch=6.0)
    _main_label(s, xs[0], y_fr - 6.0, "-FR",
                [(r0.get("thermal") or {}).get("model", "") if single else "见适用回路表", "热过载继电器（低速整定）"])
    y_after = y_fr - 12.0
    km2 = (r0.get("contactor_high") or r0.get("contactor") or {})
    _second_km(s, g, xs, "-KM2", "高速", lad, km2.get("model", "") if single else "见适用回路表", y_km, y_fr)
    _motor(s, g, xs, y_after, r0, six=True)

    c = 1
    y_node = lad.mid(2)
    lad.branch(c, [El("fr_nc", "-FR", "过载"), El("estop", "-SS", "急停"),
                   El("pb_nc", "-SB1", "停止")], bottom=y_node)
    x0c, x1c, x2c = lad.cx(c), lad.cx(c + 1), lad.cx(c + 2)
    s.line((x0c, y_node), (x2c, y_node), "control")
    for xx in (x0c, x1c, x2c):
        s.dot((xx, y_node))
    lad.branch(c + 1, [El("pb_no", "-SB2", "低速", par=El("no", "-KM1", "自锁", dev="-KM1")),
                       El("nc", "-KM2", "互锁", dev="-KM2"), El("coil", "-KM1", "低速")], top=y_node)
    # 高速：-SB3 ∥ -KT 延时自锁 → -KM1 常开（低速已运行）→ 公共节点；
    # 节点后 -KT 计时、-KT 延时闭合 + -KM1 常闭（切高速）→ -KM2
    y_h = lad.mid(3)
    lad.branch(c + 2, [El("pb_no", "-SB3", "高速", par=El("t_no", "-KT", "延时自锁", dev="-KT")),
                       El("no", "-KM1", "低速已运行", dev="-KM1")], bottom=y_h)
    xh = lad.cx(c + 2)
    xk, xm = lad.cx(c + 3), lad.cx(c + 4)
    s.line((xh, y_h), (xm, y_h), "control")
    for xx in (xh, xk, xm):
        s.dot((xx, y_h))
    lad.branch(c + 3, [El("coil_t", "-KT", "时间继电器")], top=y_h)
    lad.branch(c + 4, [El("t_no", "-KT", "延时闭合", dev="-KT"),
                       El("nc", "-KM1", "切高速", dev="-KM1"), El("coil", "-KM2", "高速")], top=y_h)
    ci = c + 5
    lad.branch(ci, [El("no", "-KM1", "", dev="-KM1", row=2), El("lamp", "-HR", "低速", color=COLOR["run"])])
    lad.branch(ci + 1, [El("no", "-KM2", "", dev="-KM2", row=2), El("lamp", "-HR2", "高速", color=COLOR["run"])])
    lad.branch(ci + 2, [El("fr_no", "-FR", "", row=2), El("lamp", "-HY", "故障", color=COLOR["fault"])])
    _dry_contact(s, lad, ci + 3, El("no", "-KM2", "高速运行", dev="-KM2"), "21", "22")
    lad.xref_table(g.xref_top, extra={"-KM1": ["主"], "-KM2": ["主"]}, min_len=g.band[0] - g.xref_top - 2.6)

    rows = [["-QF", "断路器", "见适用回路表", "1", ""],
            ["-KM1", "交流接触器（低速）", "见适用回路表" if not single else
             (r0.get("contactor") or {}).get("model", ""), "1", "低速"],
            ["-KM2", "交流接触器（高速）", "见适用回路表" if not single else km2.get("model", ""), "1", "高速"],
            ["-FR", "热过载继电器", "见适用回路表" if not single else
             (r0.get("thermal") or {}).get("model", ""), "1", "按低速整定"],
            ["-KT", "时间继电器", "通电延时 AC220V 1NO+1NC", "1", ""],
            ["-FU", "熔断器", (aux.get("FU") or {}).get("model", "圆筒帽 2A"), "1", ""],
            ["-SS", "急停按钮", "φ22 红色蘑菇头 1NC 自锁", "1", ""],
            ["-SB1", "按钮", "φ22 红色 1NC", "1", "停止"],
            ["-SB2", "按钮", "φ22 绿色 1NO+1NC", "1", "低速"],
            ["-SB3", "按钮", "φ22 绿色 1NO+1NC", "1", "高速"],
            ["-HR", "信号灯", "φ22 LED AC220V 红", "1", "低速"],
            ["-HR2", "信号灯", "φ22 LED AC220V 红", "1", "高速"],
            ["-HY", "信号灯", "φ22 LED AC220V 黄", "1", "故障"],
            ["-X1", "端子排", "螺钉式 2.5～6mm2", "1", ""]]
    _parts_table(s, g, rows)
    extra = [("-KM1 低速", 36, lambda r: (r.get("contactor") or {}).get("model", "")),
             ("-KM2 高速", 36, lambda r: (r.get("contactor_high") or r.get("contactor") or {}).get("model", "")),
             ("-FR 热继", 32, lambda r: (r.get("thermal") or {}).get("model", ""))]
    yb = _circuit_table(s, g, circuits, extra)
    _notes(s, g, yb - 2.0, _std_notes("2SPD"))


# ------------------------------------------------------------------ 电动阀
def draw_valve(s, g, circuits, aux):
    single = len(circuits) == 1
    r0 = dict(circuits[0], _single=single)
    xs = _three_col(g)
    lad = Ladder(s, g.ctrl_x0, g.ctrl_x1, g.yL, g.yN, nrows=7, fb=g.fb, band=g.band)
    lad.add_col(g.ctrl_x0 + 12.0 - g.left, "主回路")
    lad.cols[0] = (g.left, g.ctrl_x0 + 12.0, "主回路")
    labels = ["停止\n急停", "开阀\n启动", "关阀\n启动", "开阀\n接触器", "关阀\n接触器",
              "开到位\n指示", "关到位\n指示", "过力矩\n指示", "开阀信号\n至DCS", "关阀信号\n至DCS"]
    weights = [1.3, 1.7, 1.7, 0.9, 0.9, 0.9, 0.9, 0.85, 0.9, 0.9]
    _add_cols(lad, g, labels, weights, mins=[13, 23, 23, 12, 12, 12, 12, 11, 12, 12])

    x_fu = g.ctrl_x0 + 4.0
    xn = _main_supply(s, g, xs)
    _rails(s, g, lad, x_fu, xn, xs, r0)

    # 主回路：-QF → -KM1 开 / -KM2 关 → 电动执行机构
    y_km = g.yL - 6.0
    _phase_lines(s, xs, g.y_tap, y_km)
    sym.switch(s, (xs[0], y_km), "v", 12.0, "contactor", "power", poles=3, pitch=6.0)
    _main_label(s, xs[0], y_km - 6.0, "-KM1",
                [(r0.get("contactor") or {}).get("model", "") if single else "见适用回路表", "开阀"])
    lad._ref("-KM1", "main", 1)
    y_fr = y_km - 28.0
    _phase_lines(s, xs, y_km - 12.0, y_fr)
    sym.thermal(s, (xs[0], y_fr), "v", 12.0, "power", poles=3, pitch=6.0)
    _main_label(s, xs[0], y_fr - 6.0, "-FR",
                [(r0.get("thermal") or {}).get("model", "") if single else "见适用回路表", "热继电器（过力矩）"])
    y_after = y_fr - 12.0
    km2 = (r0.get("contactor_rev") or r0.get("contactor") or {})
    _second_km(s, g, xs, "-KM2", "关阀", lad, km2.get("model", "") if single else "见适用回路表", y_km, y_fr)

    # 电动执行机构
    y_act = y_after
    bx0, bx1 = xs[0] - 4.0, xs[2] + 4.0
    bh = 16.0
    s.rect(bx0, y_act - bh, bx1 - bx0, bh, "device")
    for x, lab in zip(xs, ("L1", "L2", "L3")):
        s.port((x, y_act))
        s.text(lab, (x, y_act - 2.0), "terminal", "MC", h=1.5)
    s.text("M", ((bx0 + bx1) / 2, y_act - bh / 2 + 0.8), "heading", "MC", h=3.0, record=False)
    s.text_fit("电动执行机构", ((bx0 + bx1) / 2, y_act - bh + 2.6), bx1 - bx0 - 2, "small", "MC", h=1.7)
    _main_label(s, bx0, y_act - bh / 2, "-M", ["电动执行机构", _kw_text(r0)])
    y_bot = y_act - bh
    for x in xs:
        s.line((x, y_bot), (x, y_bot - 5.0), "power")
        sym.terminal(s, (x, y_bot - 5.0), None)
        s.port((x, y_bot))

    # 控制：-FR → -SS → -SB1 → 开/关两路（互锁 + 到位断开）
    c = 1
    y_node = lad.mid(2)
    lad.branch(c, [El("fr_nc", "-FR", "过力矩"), El("estop", "-SS", "急停"),
                   El("pb_nc", "-SB1", "停止")], bottom=y_node)
    x0c, x1c, x2c = lad.cx(c), lad.cx(c + 1), lad.cx(c + 2)
    s.line((x0c, y_node), (x2c, y_node), "control")
    for xx in (x0c, x1c, x2c):
        s.dot((xx, y_node))
    lad.branch(c + 1, [El("pb_no", "-SB2", "开阀", par=El("no", "-KM1", "自锁", dev="-KM1")),
                       El("nc", "-SQ1", "开到位断开", dev="-SQ1", pins=("21", "22")),
                       El("nc", "-KM2", "互锁", dev="-KM2"), El("coil", "-KM1", "开阀")], top=y_node)
    lad.branch(c + 2, [El("pb_no", "-SB3", "关阀", par=El("no", "-KM2", "自锁", dev="-KM2")),
                       El("nc", "-SQ2", "关到位断开", dev="-SQ2", pins=("21", "22")),
                       El("nc", "-KM1", "互锁", dev="-KM1"), El("coil", "-KM2", "关阀")], top=y_node)
    ci = c + 5
    lad.branch(ci, [El("no", "-SQ1", "开到位", dev="-SQ1", pins=("13", "14"), row=2),
                    El("lamp", "-HGO", "开到位", color=COLOR["run"])])
    lad.branch(ci + 1, [El("no", "-SQ2", "关到位", dev="-SQ2", pins=("13", "14"), row=2),
                        El("lamp", "-HGC", "关到位", color=COLOR["stop"])])
    lad.branch(ci + 2, [El("fr_no", "-FR", "", row=2), El("lamp", "-HY", "过力矩", color=COLOR["fault"])])
    _dry_contact(s, lad, ci + 3, El("no", "-SQ1", "开到位", dev="-SQ1", pins=("15", "16")), "21", "22")
    _dry_contact(s, lad, ci + 4, El("no", "-SQ2", "关到位", dev="-SQ2", pins=("15", "16")), "23", "24")
    lad.xref_table(g.xref_top, extra={"-KM1": ["主"], "-KM2": ["主"]}, min_len=g.band[0] - g.xref_top - 2.6)

    rows = [["-QF", "断路器", "见适用回路表", "1", ""],
            ["-KM1", "交流接触器", "见适用回路表" if not single else
             (r0.get("contactor") or {}).get("model", ""), "1", "开阀"],
            ["-KM2", "交流接触器", "见适用回路表" if not single else km2.get("model", ""), "1", "关阀"],
            ["-FR", "热继电器", "见适用回路表" if not single else
             (r0.get("thermal") or {}).get("model", ""), "1", "过力矩"],
            ["-FU", "熔断器", (aux.get("FU") or {}).get("model", "圆筒帽 2A"), "1", ""],
            ["-SS", "急停按钮", "φ22 红色蘑菇头 1NC 自锁", "1", ""],
            ["-SB1", "按钮", "φ22 红色 1NC", "1", "停止"],
            ["-SB2", "按钮", "φ22 绿色 1NO+1NC", "1", "开阀"],
            ["-SB3", "按钮", "φ22 绿色 1NO+1NC", "1", "关阀"],
            ["-SQ1", "行程开关", "开到位 2NO+2NC", "1", ""],
            ["-SQ2", "行程开关", "关到位 2NO+2NC", "1", ""],
            ["-HGO", "信号灯", "φ22 LED AC220V 红", "1", "开到位"],
            ["-HGC", "信号灯", "φ22 LED AC220V 绿", "1", "关到位"],
            ["-HY", "信号灯", "φ22 LED AC220V 黄", "1", "过力矩"],
            ["-X1", "端子排", "螺钉式 2.5～6mm2", "1", ""]]
    _parts_table(s, g, rows)
    extra = [("-KM1 开阀", 34, lambda r: (r.get("contactor") or {}).get("model", "")),
             ("-KM2 关阀", 34, lambda r: (r.get("contactor_rev") or r.get("contactor") or {}).get("model", "")),
             ("-FR 热继", 32, lambda r: (r.get("thermal") or {}).get("model", ""))]
    yb = _circuit_table(s, g, circuits, extra)
    _notes(s, g, yb - 2.0, _std_notes("VALVE"))


# ------------------------------------------------------------------ 入口
def draw_controls_more(s, res, cab_no, kind, circuits, page=(1, 1), cat=None):
    from .control import Geo, TYPES as T0, _head
    cab = res["cabinets"][cab_no]["cab"]
    title = TYPES.get(kind, "控制原理图")
    _head(s, cab, title, page)
    g = Geo(s, main_w=92.0)
    s.text(title, (g.left, g.title_y), "title", "ML", bold=True)
    s.text(f"柜号 ={cab.get('cabinet')}   控制电压 AC220V 50Hz   信号回路 DC24V",
           (g.left + 92.0, g.title_y), "small", "ML")
    aux = _aux_models(cat)
    {"REV": draw_rev, "2SPD": draw_2spd, "VALVE": draw_valve}[kind](s, g, circuits, aux)
    return s
