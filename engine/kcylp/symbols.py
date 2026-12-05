"""GB/T 4728 图形符号（参数化绘制），全部为“两端子”模型：给出起点 p 与方向，返回 (a, b) 两个端子坐标。

方向 d:
  "v"  竖向，p 为上端子，b 在下方（电源在上，负载在下）
  "h"  横向，p 为左端子，b 在右方（电源在左，负载在右）
沿导线方向为 u 轴，垂直方向为 v 轴：竖向时 v>0 指向左侧（刀闸向左倾），横向时 v>0 指向上方。

若风格档案提供了同名符号块（参考图纸中的企业符号），则插入该块，保证与参考图一致。
"""
import math


class Axis:
    def __init__(self, p, d):
        self.p = (float(p[0]), float(p[1]))
        self.d = d

    def __call__(self, u, v=0.0):
        x, y = self.p
        if self.d == "v":
            return (x - v, y - u)
        return (x + u, y + v)


def _lead(s, ax, u0, u1, role):
    if abs(u1 - u0) > 1e-6:
        s.line(ax(u0), ax(u1), role)


def _block_symbol(s, spec, p, d, L):
    """插入参考图中的符号块：按锚点 a->b 对齐到导线方向。"""
    ax0, ay0 = spec["a"]
    bx0, by0 = spec["b"]
    sc = float(spec.get("scale", 1.0))          # 块单位 -> 纸面mm
    ang_b = math.atan2(by0 - ay0, bx0 - ax0)
    ang_d = -math.pi / 2 if d == "v" else 0.0
    rot = ang_d - ang_b
    c, si = math.cos(rot), math.sin(rot)
    ra = (sc * (ax0 * c - ay0 * si), sc * (ax0 * si + ay0 * c))
    ins = (p[0] - ra[0], p[1] - ra[1])
    length = sc * math.hypot(bx0 - ax0, by0 - ay0)
    s.msp.add_blockref(spec["name"], s.P(ins), dxfattribs={
        "xscale": sc * s.k, "yscale": sc * s.k, "rotation": math.degrees(rot),
        "layer": s.style.layer(spec.get("layer_role", "device"))})
    b = (p[0], p[1] - length) if d == "v" else (p[0] + length, p[1])
    if length < L:   # 补齐到要求长度
        s.line(b, (p[0], p[1] - L) if d == "v" else (p[0] + L, p[1]), spec.get("wire_role", "control"))
        b = (p[0], p[1] - L) if d == "v" else (p[0] + L, p[1])
    s.port(p)
    s.port(b)
    return p, b


def _ensure_block(s, spec):
    if spec["name"] in s.doc.blocks:
        return
    import ezdxf
    from ezdxf.addons import Importer
    src = ezdxf.readfile(s.style.file(spec["file"]))
    imp = Importer(src, s.doc)
    imp.import_block(spec["name"])
    imp.finalize()


def switch(s, p, d="v", L=12.0, kind="breaker", role="power", poles=1, pitch=6.0, label=None):
    """开关类：kind = breaker(断路器×) / contactor(接触器◡) / isolator(隔离开关—) / load(负荷开关○)
    / no(常开触点) / fuse_switch(熔断器式开关)。poles>1 时并列绘制并用虚线机械联动。"""
    spec = s.style.symbol(kind)
    if spec and poles == 1:
        _ensure_block(s, spec)
        return _block_symbol(s, spec, p, d, L)
    ends = []
    for i in range(poles):
        off = i * pitch
        pp = (p[0] + off, p[1]) if d == "v" else (p[0], p[1] - off)
        ax = Axis(pp, d)
        g1, g2 = L * 0.33, L * 0.70
        _lead(s, ax, 0, g1, role)
        _lead(s, ax, g2, L, role)
        s.line(ax(g2), ax(g1 - 0.6, 3.2), "device")
        m = 1.1
        if kind == "breaker":
            s.line(ax(g1 - m, -m), ax(g1 + m, m), "device")
            s.line(ax(g1 - m, m), ax(g1 + m, -m), "device")
        elif kind == "contactor":
            c = ax(g1 + 0.9)
            a0 = 0 if d == "v" else 90
            s.arc(c, 0.9, a0, a0 + 180, "device")
        elif kind == "isolator":
            s.line(ax(g1, -1.2), ax(g1, 1.2), "device")
        elif kind == "load":
            s.circle(ax(g1 + 0.7), 0.7, "device")
        elif kind == "fuse_switch":
            s.line(ax(g2, 0.0), ax(g1 - 0.6, 3.2), "device")
        ends.append((ax(0), ax(L)))
        for q in (ax(0), ax(g1), ax(g2), ax(L)):
            s.port(q)
    if poles > 1:
        mid = (L * 0.33 + L * 0.70) / 2
        a = Axis(p, d)(mid, 1.6)
        last = Axis((p[0] + (poles - 1) * pitch, p[1]) if d == "v" else (p[0], p[1] - (poles - 1) * pitch), d)(mid, 1.6)
        s.line(a, last, "hidden")
    if label:
        _label(s, p, d, L, label)
    return ends[0] if poles == 1 else ends


def nc(s, p, d="v", L=10.0, role="control", label=None):
    """常闭触点。"""
    ax = Axis(p, d)
    g1, g2 = L * 0.33, L * 0.70
    _lead(s, ax, 0, g1, role)
    _lead(s, ax, g2, L, role)
    s.line(ax(g1, 0), ax(g1, -1.6), "device")
    s.line(ax(g2), ax(g1 - 0.4, -1.9), "device")
    for q in (ax(0), ax(g1), ax(g2), ax(L)):
        s.port(q)
    if label:
        _label(s, p, d, L, label)
    return ax(0), ax(L)


def no(s, p, d="v", L=10.0, role="control", label=None):
    return switch(s, p, d, L, "no", role, label=label)


def pushbutton(s, p, d="v", L=10.0, nc_=False, estop=False, role="control", label=None):
    a, b = (nc(s, p, d, L, role) if nc_ else switch(s, p, d, L, "no", role))
    ax = Axis(p, d)
    mid = L * 0.5
    s.line(ax(mid, 1.6), ax(mid, 5.0), "hidden")
    if estop:
        c = ax(mid, 6.0)
        r = 1.2
        s.arc(c, r, 90 if d == "v" else 0, 270 if d == "v" else 180, "device")
    else:
        s.line(ax(mid - 1.2, 5.0), ax(mid + 1.2, 5.0), "device")
        s.line(ax(mid - 1.2, 5.0), ax(mid - 1.2, 4.2), "device")
        s.line(ax(mid + 1.2, 5.0), ax(mid + 1.2, 4.2), "device")
    if label:
        _label(s, p, d, L, label, off=7.0)
    return a, b


def selector(s, p, d="v", L=10.0, role="control", label=None):
    """旋钮/转换开关触点（GB/T 4728 07-07-03 旋转操作）：常开触点 + 机械联动虚线 + 旋转操作件。"""
    a, b = switch(s, p, d, L, "no", role)
    ax = Axis(p, d)
    mid = L * 0.5
    s.line(ax(mid, 1.6), ax(mid, 4.6), "hidden")
    # 旋转操作件：┘└ 形
    s.line(ax(mid - 1.2, 4.6), ax(mid + 1.2, 4.6), "device", record=False)
    s.line(ax(mid - 1.2, 4.6), ax(mid - 1.2, 5.6), "device", record=False)
    s.line(ax(mid + 1.2, 4.6), ax(mid + 1.2, 3.6), "device", record=False)
    if label:
        _label(s, p, d, L, label, off=7.0)
    return a, b


def thermal_contact(s, p, d="v", L=10.0, nc_=True, role="control", label=None):
    """热继电器触点（GB/T 4728 07-15-21 热效应操作）：触点 + 虚线 + 热元件操作标记。"""
    a, b = (nc(s, p, d, L, role) if nc_ else switch(s, p, d, L, "no", role))
    ax = Axis(p, d)
    mid = L * 0.5
    s.line(ax(mid, 1.6), ax(mid, 3.6), "hidden")
    pts = [ax(mid, 3.6), ax(mid - 1.0, 3.6), ax(mid - 1.0, 5.0), ax(mid + 1.0, 5.0), ax(mid + 1.0, 6.2)]
    for q1, q2 in zip(pts, pts[1:]):
        s.line(q1, q2, "device", record=False)
    if label:
        _label(s, p, d, L, label, off=7.0)
    return a, b


def timed_contact(s, p, d="v", L=10.0, nc_=False, role="control", label=None):
    """通电延时触点（GB/T 4728 07-05-01 延时闭合常开 / 07-05-03 延时断开常闭）：动触点上加半圆（降落伞）标记。"""
    a, b = (nc(s, p, d, L, role) if nc_ else switch(s, p, d, L, "no", role))
    ax = Axis(p, d)
    mid = L * 0.5
    s.line(ax(mid, 1.4), ax(mid, 3.4), "device", record=False)
    s.line(ax(mid - 0.5, 1.4), ax(mid - 0.5, 3.4), "device", record=False)
    c = ax(mid - 0.25, 4.4)
    a0 = 0 if d == "v" else 90
    s.arc(c, 1.2, a0 + 90, a0 + 270, "device")
    if label:
        _label(s, p, d, L, label, off=7.0)
    return a, b


def coil(s, p, d="v", L=12.0, role="control", label=None, w=6.0, h=3.6, timed=False):
    """继电器/接触器线圈（GB/T 4728 07-15-01）；timed=True 为缓吸（通电延时）线圈 07-15-08。"""
    ax = Axis(p, d)
    g1 = (L - h) / 2
    _lead(s, ax, 0, g1, role)
    _lead(s, ax, g1 + h, L, role)
    c1, c2 = ax(g1, w / 2), ax(g1 + h, -w / 2)
    x0, x1 = sorted((c1[0], c2[0]))
    y0, y1 = sorted((c1[1], c2[1]))
    s.rect(x0, y0, x1 - x0, y1 - y0, "device")
    if timed:
        # 左侧附加方框 + 斜叉
        bx0, bx1 = x0 - 2.2, x0
        s.rect(bx0, y0, bx1 - bx0, y1 - y0, "device", terminable=False)
        s.line((bx0, y0), (bx1, y1), "device", record=False)
        s.line((bx0, y1), (bx1, y0), "device", record=False)
    s.port(ax(0))
    s.port(ax(L))
    if label:
        _label(s, p, d, L, label, off=w / 2 + 1.0)
    return ax(0), ax(L)


def lamp(s, p, d="v", L=12.0, role="control", label=None, color=None):
    ax = Axis(p, d)
    r = 2.2
    g1 = L / 2 - r
    _lead(s, ax, 0, g1, role)
    _lead(s, ax, L / 2 + r, L, role)
    c = ax(L / 2)
    s.circle(c, r, "device")
    q = r * 0.707
    s.line((c[0] - q, c[1] - q), (c[0] + q, c[1] + q), "device")
    s.line((c[0] - q, c[1] + q), (c[0] + q, c[1] - q), "device")
    s.rects.append((c[0] - r, c[1] - r, c[0] + r, c[1] + r))
    s.port(ax(0))
    s.port(ax(L))
    if label:
        _label(s, p, d, L, label, off=r + 1.0)
    if color:
        s.text(color, ax(L / 2, -(r + 1.0)) if d == "v" else ax(L / 2, -(r + 3.0)), "small",
               "ML" if d == "v" else "MC")
    return ax(0), ax(L)


def fuse(s, p, d="v", L=10.0, role="control", label=None, poles=1, pitch=6.0):
    ends = []
    for i in range(poles):
        pp = (p[0] + i * pitch, p[1]) if d == "v" else (p[0], p[1] - i * pitch)
        ax = Axis(pp, d)
        g1, g2 = L * 0.25, L * 0.75
        _lead(s, ax, 0, L, role)
        c1, c2 = ax(g1, 1.1), ax(g2, -1.1)
        x0, x1 = sorted((c1[0], c2[0]))
        y0, y1 = sorted((c1[1], c2[1]))
        s.rect(x0, y0, x1 - x0, y1 - y0, "device", terminable=False)
        s.port(ax(0))
        s.port(ax(L))
        ends.append((ax(0), ax(L)))
    if label:
        _label(s, p, d, L, label)
    return ends[0] if poles == 1 else ends


def thermal(s, p, d="v", L=10.0, role="power", label=None, poles=3, pitch=6.0):
    """热继电器热元件（多极共用一个外框）。"""
    ends = []
    for i in range(poles):
        pp = (p[0] + i * pitch, p[1]) if d == "v" else (p[0], p[1] - i * pitch)
        ax = Axis(pp, d)
        g1, g2 = L * 0.3, L * 0.7
        _lead(s, ax, 0, g1, role)
        _lead(s, ax, g2, L, role)
        pts = [ax(g1), ax(g1 + 0.8), ax(g1 + 0.8, -1.0), ax(g2 - 0.8, -1.0), ax(g2 - 0.8), ax(g2)]
        for a, b in zip(pts, pts[1:]):
            s.line(a, b, "device", record=False)
        for q in (ax(0), ax(g1), ax(g2), ax(L)):
            s.port(q)
        ends.append((ax(0), ax(L)))
    a0 = Axis(p, d)
    an = Axis((p[0] + (poles - 1) * pitch, p[1]) if d == "v" else (p[0], p[1] - (poles - 1) * pitch), d)
    c1, c2 = a0(L * 0.3 - 0.6, 2.2), an(L * 0.7 + 0.6, -2.2)
    x0, x1 = sorted((c1[0], c2[0]))
    y0, y1 = sorted((c1[1], c2[1]))
    s.rect(x0, y0, x1 - x0, y1 - y0, "device", terminable=False)
    if label:
        _label(s, p, d, L, label, off=3.0)
    return ends


def motor(s, p, label="M", sub="3~", r=5.0, tag=None):
    """电动机：p 为上方接线点。"""
    c = (p[0], p[1] - r)
    s.circle(c, r, "device")
    s.text(label, (c[0], c[1] + 0.6), "heading", "CENTER", record=False)
    s.text(sub, (c[0], c[1] - 0.6), "small", "TC", record=False)
    s.rects.append((c[0] - r, c[1] - r, c[0] + r, c[1] + r))
    s.port(p)
    if tag:
        s.text(tag, (c[0] + r + 1.0, c[1]), "tag", "ML")
    return c


def meter(s, c, label="A", r=2.6):
    s.circle(c, r, "device")
    s.text(label, c, "small", "MC", record=False)
    s.rects.append((c[0] - r, c[1] - r, c[0] + r, c[1] + r))
    return c


def ct(s, p, d="v", L=8.0, role="power", label=None):
    """电流互感器（一次导线穿过的圆）。"""
    ax = Axis(p, d)
    _lead(s, ax, 0, L, role)
    c = ax(L / 2)
    s.circle(c, 1.8, "device")
    s.port(ax(0))
    s.port(ax(L))
    if label:
        _label(s, p, d, L, label, off=2.8)
    return ax(0), ax(L)


def spd(s, p, d="v", L=14.0, role="power", label=None):
    """浪涌保护器：一端接线路，一端接地。"""
    ax = Axis(p, d)
    _lead(s, ax, 0, L * 0.3, role)
    c1, c2 = ax(L * 0.3, 1.6), ax(L * 0.7, -1.6)
    x0, x1 = sorted((c1[0], c2[0]))
    y0, y1 = sorted((c1[1], c2[1]))
    s.rect(x0, y0, x1 - x0, y1 - y0, "device")
    s.line(ax(L * 0.36, 0.6), ax(L * 0.5, -0.6), "device", record=False)
    s.line(ax(L * 0.5, -0.6), ax(L * 0.5, 0.6), "device", record=False)
    s.line(ax(L * 0.5, 0.6), ax(L * 0.64, -0.6), "device", record=False)
    _lead(s, ax, L * 0.7, L, "pe")
    ground(s, ax(L), d)
    s.port(ax(0))
    if label:
        _label(s, p, d, L, label, off=2.6)
    return ax(0), ax(L)


def ground(s, p, d="v"):
    x, y = p
    if d == "v":
        for i, w in enumerate((3.0, 2.0, 1.0)):
            s.line((x - w / 2, y - i * 0.9), (x + w / 2, y - i * 0.9), "device", record=False)
    else:
        for i, w in enumerate((3.0, 2.0, 1.0)):
            s.line((x + i * 0.9, y - w / 2), (x + i * 0.9, y + w / 2), "device", record=False)
    s.port(p, tol=0.5)


def terminal(s, p, label=None, side="R", r=0.7):
    s.circle(p, r, "device")
    s.port(p, tol=r + 0.1)
    s.rects.append((p[0] - r, p[1] - r, p[0] + r, p[1] + r))
    if label:
        off = r + 0.6
        s.text(label, (p[0] + off, p[1]) if side == "R" else (p[0] - off, p[1]), "terminal",
               "ML" if side == "R" else "MR")


def box(s, x, y, w, h, title=None, role="device", sub=None):
    """功能框（变频器、软起、PLC模块、电源等）。"""
    s.rect(x, y, w, h, role)
    if title:
        s.text_fit(title, (x + w / 2, y + h / 2 + (1.6 if sub else 0)), w - 2, "desc", "MC")
    if sub:
        s.text_fit(sub, (x + w / 2, y + h / 2 - 2.0), w - 2, "small", "MC")


def _label(s, p, d, L, label, off=4.0):
    """器件标注：竖向放在左侧，横向放在上方；支持多行（list）。"""
    lines = label if isinstance(label, (list, tuple)) else [label]
    ax = Axis(p, d)
    if d == "v":
        x = ax(L / 2, off)[0]
        y = p[1] - L / 2 + (len(lines) - 1) * 1.6
        for i, t in enumerate(lines):
            s.text(t, (x, y - i * 3.2), "tag" if i == 0 else "small", "MR")
    else:
        x, y = ax(L / 2, off)
        for i, t in enumerate(reversed(lines)):
            s.text(t, (x, y + i * 3.0), "tag" if i == len(lines) - 1 else "small", "CENTER")
