"""图纸画布：纸面毫米坐标 -> 风格比例；按语义角色落图层/线宽/字体；记录连接与文字框供质量门校验。"""
import os
import ezdxf
from ezdxf.enums import TextEntityAlignment as TA

_ALIGN = {
    "LEFT": TA.BOTTOM_LEFT, "CENTER": TA.BOTTOM_CENTER, "RIGHT": TA.BOTTOM_RIGHT,
    "ML": TA.MIDDLE_LEFT, "MC": TA.MIDDLE_CENTER, "MR": TA.MIDDLE_RIGHT,
    "TL": TA.TOP_LEFT, "TC": TA.TOP_CENTER, "TR": TA.TOP_RIGHT,
    "BL": TA.BOTTOM_LEFT, "BC": TA.BOTTOM_CENTER, "BR": TA.BOTTOM_RIGHT,
}
_FX = {"BL": 0, "BC": .5, "BR": 1, "LEFT": 0, "ML": 0, "TL": 0, "CENTER": .5, "MC": .5, "TC": .5, "RIGHT": 1, "MR": 1, "TR": 1}
_FY = {"BL": 0, "BC": 0, "BR": 0, "LEFT": 0, "CENTER": 0, "RIGHT": 0, "ML": .5, "MC": .5, "MR": .5, "TL": 1, "TC": 1, "TR": 1}
def fit_attrib_in_cell(att, cell, k=1.0, pad=4.0, em_cjk=1.15, em_ascii=0.62):
    """把属性文字压进图框单元格，保证不出框、不压下面的设计单位行。

    cell 用纸面 mm；属性 height 用模型单位（×k 换算成纸面）。字宽按保守值估算
    （中文 1.15 em、西文 0.62 em，比 CAD 略宽），只降字高、不收字宽——预览渲染器
    对中文字宽的处理比 CAD 宽，留这点余量后两边都不出框。
    """
    if not cell:
        return
    h = float(att.dxf.height or 0)          # 模型单位
    txt = str(att.dxf.text or "")
    if h <= 0 or not txt:
        return
    cw = (float(cell[2]) - float(cell[0])) * float(k)
    ch = (float(cell[3]) - float(cell[1])) * float(k)
    units = sum(em_cjk if ord(ch) > 0x2E80 else em_ascii for ch in txt)
    avail_w = max(1.0, cw - pad * float(k))
    avail_h = max(1.0, ch - 1.2 * float(k))
    nh = h
    if units > 0:
        nh = min(nh, avail_w / units)
    nh = min(nh, avail_h)
    att.dxf.height = round(nh, 2)
    att.dxf.width = 1.0


WIRE_ROLES = {"bus", "incoming", "feeder", "power", "control", "dc", "pe", "comm", "fiber"}
_WIDE = set("，。；：、（）【】《》“”‘’"
            "×Ω℃±≥≤→←…—～Φφ²³")


def char_w(ch, h, wf=0.8):
    """字符步进宽度估算（偏保守，用于压字/超框检查）。"""
    if ord(ch) > 0x2E80 or ch in _WIDE:
        return h * max(wf, 0.75) * 1.02
    if ch in "ilI.,:;|!'`":
        return h * 0.35 * wf / 0.8
    if ch in "mwMW@%":
        return h * 0.95 * wf / 0.8
    return h * 0.72 * wf / 0.8


def text_w(s, h, wf=0.8):
    return sum(char_w(c, h, wf) for c in str(s))


_WORD = set("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.-/~×_%+()")
_NO_LEAD = set("，。；：、）》」』！？,.;:)%")


def wrap_text(s, h, width, wf=0.8):
    """按宽度折行：不把数字/型号（如 0.58、NXM-125H/3200）拆成两行，不让标点落在行首。"""
    out, cur, w = [], "", 0.0
    for ch in str(s):
        cw = char_w(ch, h, wf)
        if w + cw > width and cur:
            carry = ""
            if ch in _WORD:
                k = len(cur)
                while k > 0 and cur[k - 1] in _WORD:
                    k -= 1
                if 0 < k < len(cur):
                    carry = cur[k:]
            elif ch in _NO_LEAD and len(cur) > 1:
                carry = cur[-1]
            if carry:
                cur = cur[:-len(carry)]
            out.append(cur)
            cur = carry
            w = sum(char_w(c, h, wf) for c in cur)
            if ch == " " and not cur:
                continue
        cur += ch
        w += cw
    if cur or not out:
        out.append(cur)
    return out


def new_document(style):
    """按风格档案建立 DXF 文档：图层、字体、标注样式、线型。"""
    doc = ezdxf.new(style.data["output"].get("dxf_version", "R2018"), setup=["linetypes"])
    doc.units = ezdxf.units.MM
    doc.header["$INSUNITS"] = 4
    doc.header["$LWDISPLAY"] = 1
    doc.header["$MEASUREMENT"] = 1
    doc.header["$LTSCALE"] = style.k
    fonts = [style.data["font"], style.data["font_bold"]] + list(style.data.get("extra_text_styles", []))
    for f in fonts:
        if f["name"] in doc.styles:
            continue
        attrs = {"font": f.get("font") or "", "width": float(f.get("width", 1.0))}
        if f.get("bigfont"):
            attrs["bigfont"] = f["bigfont"]
        doc.styles.new(f["name"], dxfattribs=attrs)
    for role, L in style.data["layers"].items():
        name = L["name"]
        if name in doc.layers:
            continue
        lt = L.get("linetype", "Continuous")
        if lt.upper() != "CONTINUOUS" and lt not in doc.linetypes:
            lt = "Continuous"
        layer = doc.layers.add(name, color=int(L.get("color", 7)), linetype=lt)
        lw = int(L.get("lineweight", -3))
        if lw >= 0:
            layer.dxf.lineweight = lw
    ds = doc.dimstyles.new("KC_DIM")
    _, dh, _ = style.text("dim")
    ds.dxf.dimtxsty = style.data["font"]["name"]
    ds.dxf.dimtxt = dh
    ds.dxf.dimasz = 2.0
    ds.dxf.dimexe = 1.0
    ds.dxf.dimexo = 1.0
    ds.dxf.dimgap = 0.8
    ds.dxf.dimdec = 0
    ds.dxf.dimtad = 1
    ds.dxf.dimscale = style.k
    return doc


class Sheet:
    """一张图。几何全部以纸面毫米给出，原点为图幅左下角。"""

    def __init__(self, style, doc=None, origin=(0.0, 0.0), paper=None, info=None):
        self.style = style
        self.doc = doc or new_document(style)
        self.msp = self.doc.modelspace()
        self.ox, self.oy = origin
        self.k = style.k
        self.paper = paper or style.data["paper"]
        self.W, self.H = style.paper(self.paper)
        self.info = dict(info or {})
        self.wires = []      # (p1, p2, role, is_bus)
        self.ports = []      # (x, y, tol)
        self.tboxes = []     # (x0, y0, x1, y1, text, role)
        self.rects = []      # 器件外框，导线可端接
        self.tags = []       # (tag, part_key)
        self.area = (0.0, 0.0, self.W, self.H)
        self.keepout = []

    # ---------- 坐标 ----------
    def P(self, p):
        return ((self.ox + p[0]) * self.k, (self.oy + p[1]) * self.k)

    # ---------- 基本图元 ----------
    def line(self, p1, p2, role="control", bus=False, record=True):
        layer, width = self.style.line(role)
        if record and role in WIRE_ROLES:
            self.wires.append(((float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1])), role,
                               bus or role == "bus"))
        if width > 0:
            return self.msp.add_lwpolyline([self.P(p1), self.P(p2)],
                                           dxfattribs={"layer": layer, "const_width": width * self.k})
        return self.msp.add_line(self.P(p1), self.P(p2), dxfattribs={"layer": layer})

    def pline(self, pts, role="control", close=False, record=True):
        layer, width = self.style.line(role)
        if record and role in WIRE_ROLES:
            seq = list(pts) + ([pts[0]] if close else [])
            for a, b in zip(seq, seq[1:]):
                self.wires.append(((float(a[0]), float(a[1])), (float(b[0]), float(b[1])), role, role == "bus"))
        attrs = {"layer": layer}
        if width > 0:
            attrs["const_width"] = width * self.k
        return self.msp.add_lwpolyline([self.P(p) for p in pts], close=close, dxfattribs=attrs)

    def rect(self, x, y, w, h, role="device", terminable=True):
        if terminable and role in ("device", "part", "cabinet", "box"):
            self.rects.append((min(x, x + w), min(y, y + h), max(x, x + w), max(y, y + h)))
        return self.pline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], role, close=True, record=False)

    def circle(self, c, r, role="device"):
        layer, _ = self.style.line(role)
        return self.msp.add_circle(self.P(c), r * self.k, dxfattribs={"layer": layer})

    def arc(self, c, r, a0, a1, role="device"):
        layer, _ = self.style.line(role)
        return self.msp.add_arc(self.P(c), r * self.k, a0, a1, dxfattribs={"layer": layer})

    def dot(self, p, r=0.6, role="control"):
        layer, _ = self.style.line(role)
        h = self.msp.add_hatch(color=256, dxfattribs={"layer": layer})
        h.paths.add_edge_path().add_arc(self.P(p), r * self.k, 0, 360)
        return h

    def port(self, p, tol=0.35):
        self.ports.append((float(p[0]), float(p[1]), tol))

    # ---------- 文字 ----------
    def text(self, s, p, role="note", align="LEFT", h=None, rot=0.0, bold=False, record=True, wf=None):
        s = "" if s is None else str(s)
        if not s:
            return None
        layer, h0, w0 = self.style.text(role)
        h = h or h0
        wf = wf or w0
        fstyle = self.style.data["font_bold" if bold else "font"]["name"]
        t = self.msp.add_text(s, height=h * self.k, rotation=rot,
                              dxfattribs={"layer": layer, "style": fstyle, "width": wf})
        t.set_placement(self.P(p), align=_ALIGN[align])
        if record:
            w = text_w(s, h, wf)
            fx, fy = _FX[align], _FY[align]
            if round(rot) % 360 == 90:
                box = (p[0] - h * (1 - fy), p[1] - w * fx, p[0] + h * fy, p[1] + w * (1 - fx))
            else:
                box = (p[0] - w * fx, p[1] - h * fy, p[0] + w * (1 - fx), p[1] + h * (1 - fy))
            self.tboxes.append(box + (s, role))
        return t

    def text_fit(self, s, p, width, role="note", align="LEFT", h=None, min_h=1.5, **kw):
        """单行文字，超宽时等比缩小字高（不低于 min_h）。返回是否完全放下。"""
        s = "" if s is None else str(s)
        _, h0, wf = self.style.text(role)
        h = h or h0
        w = text_w(s, h, wf)
        if w > width > 0:
            h = max(min_h, h * width / w)
        self.text(s, p, role, align, h=h, **kw)
        return text_w(s, h, wf) <= width + 0.01

    def mtext(self, s, p, width, role="note", h=None, pitch=1.6):
        """多行文字（拆成单行 TEXT）。返回最后一行下沿 y。"""
        _, h0, wf = self.style.text(role)
        h = h or h0
        x, y = p
        lines = []
        for para in str(s).split("\n"):
            lines += wrap_text(para, h, width, wf)
        for i, ln in enumerate(lines):
            self.text(ln, (x, y - i * h * pitch), role, "TL", h=h)
        return y - len(lines) * h * pitch

    # ---------- 表格 ----------
    def table(self, x, y, cols, rows, rh=6.0, header_h=None, role="table"):
        """cols=[(标题, 宽)], rows=[[...]]；自上而下绘制，返回底边 y。"""
        header_h = header_h or rh
        tot = sum(w for _, w in cols)
        self.line((x, y), (x + tot, y), "table")
        cx = x
        for title, w in cols:
            self.cell(title, cx, y, w, header_h, "table_head", bold=True)
            cx += w
        yy = y - header_h
        self.line((x, yy), (x + tot, yy), "table")
        for row in rows:
            cx = x
            for (_, w), v in zip(cols, row):
                self.cell("" if v is None else v, cx, yy, w, rh, role)
                cx += w
            yy -= rh
            self.line((x, yy), (x + tot, yy), "table")
        cx = x
        for _, w in cols:
            self.line((cx, y), (cx, yy), "table")
            cx += w
        self.line((cx, y), (cx, yy), "table")
        return yy

    def cell(self, s, cx, ytop, w, rh, role="table", bold=False):
        s = str(s)
        if not s:
            return
        _, h, wf = self.style.text(role)
        h = min(h, rh * 0.62)
        avail = w - 1.4
        xc, yc = cx + w / 2, ytop - rh / 2
        if text_w(s, h, wf) <= avail:
            self.text(s, (xc, yc), role, "MC", h=h, bold=bold)
            return
        hs = h * avail / text_w(s, h, wf)
        if hs >= 1.6:
            self.text(s, (xc, yc), role, "MC", h=hs, bold=bold)
            return
        h2 = min(h, (rh - 0.8) / 2 / 1.2)
        for _ in range(20):
            if len(wrap_text(s, h2, avail, wf)) <= 2:
                break
            h2 *= 0.93
        lines = wrap_text(s, h2, avail, wf)[:2]
        gap = h2 * 1.2
        if len(lines) == 1:
            self.text(lines[0], (xc, yc), role, "MC", h=h2, bold=bold)
        else:
            self.text(lines[0], (xc, yc + gap / 2), role, "MC", h=h2, bold=bold)
            self.text(lines[1], (xc, yc - gap / 2), role, "MC", h=h2, bold=bold)

    # ---------- 标注（真实尺寸） ----------
    def dim_h(self, p1, p2, y, true_len=None):
        lf = 1.0 if true_len is None else true_len / max(1e-9, abs(p2[0] - p1[0]))
        d = self.msp.add_linear_dim(base=self.P((p1[0], y)), p1=self.P(p1), p2=self.P(p2), dimstyle="KC_DIM",
                                    override={"dimlfac": lf / self.k}, dxfattribs={"layer": self.style.layer("dim")})
        d.render()

    def dim_v(self, p1, p2, x, true_len=None):
        lf = 1.0 if true_len is None else true_len / max(1e-9, abs(p2[1] - p1[1]))
        d = self.msp.add_linear_dim(base=self.P((x, p1[1])), p1=self.P(p1), p2=self.P(p2), angle=90,
                                    dimstyle="KC_DIM", override={"dimlfac": lf / self.k},
                                    dxfattribs={"layer": self.style.layer("dim")})
        d.render()

    # ---------- 图框 ----------
    def draw_frame(self, fields):
        # 项目级字段（项目名称/图号/日期…）由 build 注入，单张图只覆盖非空值
        merged = dict(getattr(self, "frame_fields", {}) or {})
        for k, v in (fields or {}).items():
            if v not in (None, ""):
                merged[k] = v
        fields = merged
        fr = self.style.frame
        if fr.get("type") == "block":
            self._frame_block(fr, fields)
        else:
            self._frame_builtin(fr, fields)

    def fill_fields(self, fields):
        tpl = self.style.data.get("titleblock_fields", {})
        out = {}
        for key, t in tpl.items():
            try:
                out[key] = str(t).format(**fields)
            except (KeyError, IndexError, ValueError):
                out[key] = ""
        return out

    def _frame_block(self, fr, fields):
        from ezdxf.addons import Importer
        name = fr["block"]
        for L in self.style.data.get("block_layers", []):
            ln = L.get("name")
            if not ln or ln in self.doc.layers:
                continue
            lt = L.get("linetype", "Continuous")
            if lt not in self.doc.linetypes:
                lt = "Continuous"
            lay = self.doc.layers.add(ln, color=int(L.get("color", 7)), linetype=lt)
            if int(L.get("lineweight", -3)) >= 0:
                lay.dxf.lineweight = int(L["lineweight"])
        if name not in self.doc.blocks:
            src = ezdxf.readfile(self.style.file(fr["file"]))
            imp = Importer(src, self.doc)
            imp.import_block(name)
            imp.finalize()
        bu = float(fr.get("block_scale", 1.0))      # 1 块单位 = bu 纸面mm 的倒数关系：纸面mm = 块单位 / bu
        ins = fr.get("insert", [0.0, 0.0])
        ref = self.msp.add_blockref(name, self.P(ins),
                                    dxfattribs={"xscale": self.k / bu, "yscale": self.k / bu,
                                                "layer": self.style.layer("frame")})
        vals = self.fill_fields(fields)
        ref.add_auto_attribs({tag: vals.get(tag, "") for tag in fr.get("attribs", [])})
        cells = fr.get("attr_cells") or {}
        places = fr.get("attr_place") or {}
        for at in ref.attribs:
            tag = at.dxf.tag
            fit_attrib_in_cell(at, cells.get(tag), k=self.k)
            place = places.get(tag)
            if place:
                px, py = float(place[0]), float(place[1])
                gw = float(place[2]) if len(place) > 2 else 0.0
                at.dxf.insert = (px * self.k, py * self.k, 0.0)
                at.dxf.align_point = (px * self.k, py * self.k, 0.0)
                if gw > 0:
                    # 数字要落在标签空隙里，宽度超了就降字高
                    units = sum(1.15 if ord(ch) > 0x2E80 else 0.62 for ch in str(at.dxf.text or ""))
                    avail = max(1.0, (gw - 0.4) * self.k)
                    if units > 0 and float(at.dxf.height) * units > avail:
                        at.dxf.height = round(avail / units, 2)
                    at.dxf.width = 1.0
        self.frame_values = vals
        if fr.get("draw_area"):
            self.area = tuple(fr["draw_area"])
        for ko in fr.get("keepout", []):
            self.keepout.append(tuple(ko))

    def _frame_builtin(self, fr, fields):
        W, H = self.W, self.H
        b, m = float(fr.get("binding", 25.0)), float(fr.get("margin", 5.0))
        self.rect(0, 0, W, H, "frame_thin", terminable=False)
        x0, y0, x1, y1 = b, m, W - m, H - m
        self.rect(x0, y0, x1 - x0, y1 - y0, "frame", terminable=False)
        band = 0.0
        if fr.get("zones", True):
            band = 4.0
            ncol = max(4, int(round((x1 - x0) / 50.0)))
            nrow = max(3, int(round((y1 - y0) / 50.0)))
            self.rect(x0 + band, y0 + band, x1 - x0 - 2 * band, y1 - y0 - 2 * band, "frame_thin", terminable=False)
            cw, rh = (x1 - x0) / ncol, (y1 - y0) / nrow
            for i in range(ncol):
                if i:
                    xx = x0 + i * cw
                    self.line((xx, y1), (xx, y1 - band), "frame_thin")
                    self.line((xx, y0), (xx, y0 + band), "frame_thin")
                for yy in (y1 - band / 2, y0 + band / 2):
                    self.text(i + 1, (x0 + (i + .5) * cw, yy), "zone", "MC", record=False)
            for j in range(nrow):
                if j:
                    yy = y1 - j * rh
                    self.line((x0, yy), (x0 + band, yy), "frame_thin")
                    self.line((x1, yy), (x1 - band, yy), "frame_thin")
                ch = "ABCDEFGHJKLMNP"[j]
                for xx in (x0 + band / 2, x1 - band / 2):
                    self.text(ch, (xx, y1 - (j + .5) * rh), "zone", "MC", record=False)
            self.zones = (x0, y0, x1, y1, ncol, nrow)
        ix0, iy0, ix1, iy1 = x0 + band, y0 + band, x1 - band, y1 - band
        self.area = (ix0 + 2, iy0 + 2, ix1 - 2, iy1 - 2)
        self.frame_values = self.fill_fields(fields)
        self._title_builtin(ix1, iy0, fr, self.frame_values)

    def _title_builtin(self, xr, yb, fr, v):
        tw, th = float(fr.get("title_w", 180.0)), float(fr.get("title_h", 40.0))
        x, y = xr - tw, yb
        self.keepout.append((x - 1, y - 1, x + tw + 1, y + th + 1))
        self.rect(x, y, tw, th, "frame", terminable=False)
        T = "title"
        roles = ["批准", "审定", "审核", "校对", "设计"]
        rh = th / (len(roles) + 1)
        for i in range(1, len(roles) + 1):
            self.line((x, y + i * rh), (x + 50, y + i * rh), T)
        for cx in (x + 14, x + 34):
            self.line((cx, y), (cx, y + th), T)
        self.line((x + 50, y), (x + 50, y + th), "frame")
        self.text("职责", (x + 7, y + th - rh / 2), "small", "MC", record=False)
        self.text("签字", (x + 24, y + th - rh / 2), "small", "MC", record=False)
        self.text("日期", (x + 42, y + th - rh / 2), "small", "MC", record=False)
        for i, r in enumerate(roles):
            self.text(r, (x + 7, y + th - (i + 1.5) * rh), "small", "MC", record=False)
        mx, mw = x + 50, 80.0
        self.line((mx, y + th * 0.72), (x + tw, y + th * 0.72), T)
        self.line((mx, y + th * 0.40), (mx + mw, y + th * 0.40), T)
        self.text_fit(v.get("company", ""), (mx + (tw - 50) / 2, y + th * 0.86), tw - 54, "heading", "MC",
                      bold=True, record=False)
        self.text_fit(v.get("project", ""), (mx + mw / 2, y + th * 0.62), mw - 3, "small", "MC", record=False)
        self.text_fit(v.get("drawing_set", ""), (mx + mw / 2, y + th * 0.48), mw - 3, "small", "MC",
                      record=False)
        self.text_fit(v.get("title", ""), (mx + mw / 2, y + th * 0.20), mw - 3, "title", "MC", bold=True,
                      record=False)
        rx = mx + mw
        self.line((rx, y), (rx, y + th * 0.72), T)
        self.line((rx + 14, y), (rx + 14, y + th * 0.72), T)
        rows = [("图号", v.get("drawing_no", "")), ("阶段", v.get("stage", "")), ("比例", v.get("scale", "")),
                ("日期", v.get("date", "")), ("张次", v.get("sheet", ""))]
        rr = th * 0.72 / len(rows)
        for i, (lab, val) in enumerate(rows):
            yy = y + th * 0.72 - (i + 0.5) * rr
            if i:
                self.line((rx, y + th * 0.72 - i * rr), (x + tw, y + th * 0.72 - i * rr), T)
            self.text(lab, (rx + 7, yy), "small", "MC", record=False)
            self.text_fit(val, (rx + 14 + (x + tw - rx - 14) / 2, yy), x + tw - rx - 16, "small", "MC",
                          record=False)

    # ---------- 记录 ----------
    def add_tag(self, tag, part_key=None):
        self.tags.append((tag, part_key))

    def save(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.doc.saveas(path)
