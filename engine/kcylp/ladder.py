"""展开式电路图（梯形图式原理图）排版引擎 —— 按 GB/T 6988.1（IEC 61082-1）与国标图集 16D303 的习惯：

  * 图面上方为“功能说明栏”，逐支路写明作用（控制电源 / 启动 / 运行指示 …）；
  * 支路下方为“图区编号”（1、2、3 …），触点索引按图区号给出；
  * 控制电源两条母线：上 L（相线）、下 N（中性线）；元件自上而下串接，线圈/指示灯统一落在最下一行；
  * 每台继电器、接触器线圈下方给出触点索引（常开所在图区 | 常闭所在图区）；
  * 导线按节点编线号（相线侧奇数 1、3、5 …），与端子图、接线表一一对应；
  * 器件标注：左侧为参照代号（-KM、-SB1 …）及功能，右侧为端子号（13/14、95/96、A1/A2 …）。

所有元件都放在统一的行网格上，使同类元件在各支路上下对齐，版面整齐。
"""
from . import symbols as sym

# 接触器/继电器辅助触点端子号（EN 50012 / GB/T 14048.4 惯例）
AUX_NO = ["13-14", "43-44", "53-54", "83-84", "63-64", "73-74"]
AUX_NC = ["21-22", "31-32", "61-62", "71-72", "51-52", "81-82"]
# 中间继电器（插拔式 2/4 组转换触点，按 11-12-14 / 21-22-24 …）
RELAY_NO = ["11-14", "21-24", "31-34", "41-44"]
RELAY_NC = ["11-12", "21-22", "31-32", "41-42"]


class El:
    """支路上的一个元件。kind 见 Ladder.draw_el。"""

    def __init__(self, kind, tag="", text="", pins=None, row=None, color=None, L=None, par=None, dev=None):
        self.kind = kind
        self.tag = tag            # 参照代号，如 -KM
        self.text = text          # 功能文字，如 “停止”
        self.pins = pins          # (上端子号, 下端子号)；None 时按器件自动分配
        self.row = row            # 指定行；None 时由支路自动排
        self.color = color        # 指示灯颜色
        self.L = L
        self.par = par            # 并联元件（如自锁触点）
        self.dev = dev or tag     # 归属器件（触点索引用），默认同 tag


class Ladder:
    def __init__(self, s, x_left, x_right, y_L, y_N, nrows=7, fb=None, band=None, first_col=1):
        self.s = s
        self.xl, self.xr = x_left, x_right
        self.yL, self.yN = y_L, y_N
        self.nrows = nrows
        self.pitch = (y_L - y_N) / (nrows + 1)
        # 元件长度随行距自适应：图框/标题栏较高的风格里控制区变矮，元件相应缩短，保证不越过 N 母线
        self.L = max(6.0, min(10.0, self.pitch - 2.0))
        self.Lc = max(7.0, min(12.0, self.pitch - 1.0))
        self.fb = fb               # (y_top, y_bot) 功能说明栏
        self.band = band           # (y_top, y_bot) 图区编号栏
        self.cols = []             # [(x0, x1, label)]
        self.first_col = first_col
        self.wn = 1                # 下一个线号（奇数）
        self.xref = {}             # dev -> {"no": set(col), "nc": set(col), "main": set(col)}
        self.coils = []            # (dev, x, col, kind)
        self.pin_next = {}         # (dev, "no"/"nc") -> 已用数量

    # ---------- 版面 ----------
    def add_col(self, width, label):
        x0 = self.cols[-1][1] if self.cols else self.xl
        self.cols.append((x0, x0 + width, label))
        return len(self.cols) - 1

    def cx(self, i):
        x0, x1, _ = self.cols[i]
        return (x0 + x1) / 2

    def col_no(self, i):
        return self.first_col + i

    def row_y(self, r):
        """第 r 行（0 起）元件中心的 y。最后一行留给线圈/指示灯。"""
        return self.yL - (r + 1) * self.pitch

    def mid(self, r):
        """第 r 行与第 r+1 行之间的空档中线（放分支节点、横向连线）。"""
        return self.row_y(r) - self.pitch / 2

    def frame(self):
        """功能说明栏 + 图区编号栏 + 竖向分隔线。"""
        s = self.s
        x0, x1 = self.cols[0][0], self.cols[-1][1]
        if self.fb:
            yt, yb = self.fb
            s.line((x0, yt), (x1, yt), "table")
            s.line((x0, yb), (x1, yb), "table")
            # 相邻同名支路合并成一格
            groups = []
            for (a, b, lab) in self.cols:
                if groups and groups[-1][2] == lab and lab:
                    groups[-1][1] = b
                else:
                    groups.append([a, b, lab])
            for a, b, lab in groups:
                s.line((a, yt), (a, yb), "table")
                lines = lab.split("\n") if lab else []
                h = 2.5
                for k, ln in enumerate(lines):
                    yy = (yt + yb) / 2 + (len(lines) - 1) * 1.7 - k * 3.4
                    s.text_fit(ln, ((a + b) / 2, yy), b - a - 1.2, "small", "MC", h=h, min_h=1.6)
            s.line((x1, yt), (x1, yb), "table")
        if self.band:
            yt, yb = self.band
            s.line((x0, yt), (x1, yt), "table")
            s.line((x0, yb), (x1, yb), "table")
            for i, (a, b, _) in enumerate(self.cols):
                s.line((a, yt), (a, yb), "table")
                s.text(str(self.col_no(i)), ((a + b) / 2, (yt + yb) / 2), "small", "MC")
            s.line((x1, yt), (x1, yb), "table")

    def rails(self, x_from, x_to, name_L="L", name_N="N"):
        s = self.s
        s.line((x_from, self.yL), (x_to, self.yL), "control", bus=True)
        s.line((x_from, self.yN), (x_to, self.yN), "control", bus=True)
        s.text(name_L, (x_to + 1.5, self.yL), "small", "ML")
        s.text(name_N, (x_to + 1.5, self.yN), "small", "ML")

    # ---------- 触点端子号 ----------
    def _pins(self, el, kind):
        if el.pins:
            return el.pins
        dev = el.dev
        if kind in ("no", "nc"):
            n = self.pin_next.get((dev, kind), 0)
            self.pin_next[(dev, kind)] = n + 1
            relay = dev.startswith("-KA")
            table = (RELAY_NO if kind == "no" else RELAY_NC) if relay else (AUX_NO if kind == "no" else AUX_NC)
            a, b = table[n % len(table)].split("-")
            return a, b
        return None

    def _ref(self, dev, kind, col):
        d = self.xref.setdefault(dev, {"no": [], "nc": [], "main": []})
        d[kind].append(col)

    # ---------- 元件 ----------
    def draw_el(self, el, x, ytop, col, label_side="L"):
        """在 (x, ytop) 竖向绘制一个元件，返回下端 y。"""
        s = self.s
        L = el.L or 10.0
        k = el.kind
        pins = None
        if k in ("no", "pb_no", "sa", "t_no", "no_mech"):
            if k == "pb_no":
                sym.pushbutton(s, (x, ytop), "v", L)
                pins = el.pins or ("3", "4")
            elif k == "sa":
                sym.selector(s, (x, ytop), "v", L)
                pins = el.pins
            elif k == "t_no":
                sym.timed_contact(s, (x, ytop), "v", L, nc_=False)
                pins = el.pins or ("67", "68")
                self._ref(el.dev, "no", self.col_no(col))
            else:
                sym.no(s, (x, ytop), "v", L)
                pins = self._pins(el, "no")
                self._ref(el.dev, "no", self.col_no(col))
        elif k in ("nc", "pb_nc", "estop", "fr_nc", "t_nc"):
            if k == "pb_nc":
                sym.pushbutton(s, (x, ytop), "v", L, nc_=True)
                pins = el.pins or ("1", "2")
            elif k == "estop":
                sym.pushbutton(s, (x, ytop), "v", L, nc_=True, estop=True)
                pins = el.pins or ("1", "2")
            elif k == "fr_nc":
                sym.thermal_contact(s, (x, ytop), "v", L, nc_=True)
                pins = el.pins or ("95", "96")
                self._ref(el.dev, "nc", self.col_no(col))
            elif k == "t_nc":
                sym.timed_contact(s, (x, ytop), "v", L, nc_=True)
                pins = el.pins or ("55", "56")
                self._ref(el.dev, "nc", self.col_no(col))
            else:
                sym.nc(s, (x, ytop), "v", L)
                pins = self._pins(el, "nc")
                self._ref(el.dev, "nc", self.col_no(col))
        elif k == "fr_no":
            sym.thermal_contact(s, (x, ytop), "v", L, nc_=False)
            pins = el.pins or ("97", "98")
            self._ref(el.dev, "no", self.col_no(col))
        elif k in ("coil", "coil_t"):
            L = el.L or 12.0
            sym.coil(s, (x, ytop), "v", L, timed=(k == "coil_t"))
            pins = el.pins or ("A1", "A2")
            self.coils.append((el.dev, x, col, k))
        elif k == "lamp":
            L = el.L or 12.0
            sym.lamp(s, (x, ytop), "v", L)
            pins = el.pins or ("X1", "X2")
        elif k == "fuse":
            sym.fuse(s, (x, ytop), "v", L)
            pins = el.pins
        else:
            raise ValueError(k)
        # 标注：参照代号 + 功能（左侧）；端子号（右侧）
        # 带操作件（按钮/旋钮/热元件/延时标记）的触点，操作件画在左侧，标注要让开
        act = k in ("pb_no", "pb_nc", "estop", "sa", "fr_nc", "fr_no", "t_no", "t_nc")
        off = 6.2 if (act and label_side == "L") else (6.8 if k == "coil_t" and label_side == "L" else 3.2)
        tx = x - off if label_side == "L" else x + 3.6
        al = "MR" if label_side == "L" else "ML"
        cw = (self.cols[col][1] - self.cols[col][0]) if 0 <= col < len(self.cols) else 26.0
        maxw = max(6.0, min(13.0, cw / 2 - off + 1.0)) if label_side == "L" else 13.0
        ym = ytop - L / 2
        if el.tag:
            s.text(el.tag, (tx, ym + (1.6 if el.text or el.color else 0)), "tag", al)
        sub = el.text + (f"({el.color})" if el.color else "")
        if sub:
            s.text_fit(sub, (tx, ym - 1.9), maxw, "small", al, h=2.0, min_h=1.3)
        if pins:
            px = x + 1.0 if label_side == "L" else x - 1.0
            pal = "ML" if label_side == "L" else "MR"
            if pins[0]:
                s.text(pins[0], (px, ytop - 0.9), "terminal", pal, h=1.6)
            if pins[1]:
                s.text(pins[1], (px, ytop - L + 0.9), "terminal", pal, h=1.6)
        return ytop - L

    # ---------- 支路 ----------
    def branch(self, col, items, x=None, top=None, bottom=None, top_wn=None, bot_wn=None, number=True):
        """一条竖向支路。items: [El]（可带 row）。top/bottom 为起止 y（默认 L / N 母线），
        起止点若不在母线上，应由调用方画好横向连线。返回 [(y_top_of_el, y_bot_of_el)] 与各段线号。"""
        s = self.s
        x = self.cx(col) if x is None else x
        y0 = self.yL if top is None else top
        y1 = self.yN if bottom is None else bottom
        n = len(items)
        # 自动排行：线圈/灯放最后一行，其余从上往下依次
        rows = []
        auto = 0
        while auto < self.nrows - 1 and self.row_y(auto) + self.L / 2 > y0 - 1.0:   # 支路从节点起：从节点下方第一行排
            auto += 1
        for el in items:
            if el.row is not None:
                rows.append(el.row)
            elif el.kind in ("coil", "coil_t", "lamp") and bottom is None:
                rows.append(self.nrows - 1)
            else:
                rows.append(auto)
            auto = rows[-1] + 1
        spans = []
        ycur = y0
        segs = []
        for i, (el, r) in enumerate(zip(items, rows)):
            L = el.L or (self.Lc if el.kind in ("coil", "coil_t", "lamp") else self.L)
            el.L = L
            yt = self.row_y(r) + L / 2
            if yt > ycur - 0.5:       # 起点比行网格还低（支路起点不在母线上），顺移
                yt = ycur - 2.0
            s.line((x, ycur), (x, yt), "control")
            segs.append((ycur, yt))
            yb = self.draw_el(el, x, yt, col)
            if el.par is not None:
                self._parallel(el.par, x, yt, yb, col)
            spans.append((yt, yb))
            ycur = yb
        s.line((x, ycur), (x, y1), "control")
        segs.append((ycur, y1))
        # 线号：首段、末段接母线（或外部节点）不编号，中间各段编号
        wns = []
        for i, (ya, yb) in enumerate(segs):
            if i == 0:
                wn = top_wn
            elif i == len(segs) - 1:
                wn = bot_wn
            else:
                wn = None
                if number:
                    wn = str(self.wn)
                    self.wn += 2
            wns.append(wn)
            if wn and abs(ya - yb) >= 5.5:      # 线号写在导线左侧；太短的段不编号，免得压住器件标注
                yy = (ya + yb) / 2 if abs(ya - yb) < 9.0 else ya - 3.2
                s.text(wn, (x - 1.4, yy), "terminal", "MR", h=1.8)
        return spans, wns

    def _parallel(self, el, x, yt, yb, col, dx=11.0):
        """与主元件并联（如启动按钮并联自锁触点）：在右侧 dx 处画，标注放右侧。
        传入 list/tuple 时依次并排（如启动按钮并联自锁触点 + 远方继电器触点）。"""
        if isinstance(el, (list, tuple)):
            for i, e in enumerate(el):
                self._parallel(e, x, yt, yb, col, dx=dx * (i + 1))
                self.s.dot((x, yt))
                self.s.dot((x, yb))
            return
        s = self.s
        xp = x + dx
        L = yt - yb
        el.L = L
        s.line((x, yt), (xp, yt), "control")
        s.line((x, yb), (xp, yb), "control")
        s.dot((x, yt))
        s.dot((x, yb))
        # 并联触点的标注放在两只触点之间的空档（向左），避免向右伸进下一支路的标注区
        self.draw_el(el, xp, yt, col, label_side="L")

    def hjoin(self, xa, xb, y, dot_a=True, dot_b=True):
        self.s.line((xa, y), (xb, y), "control")
        if dot_a:
            self.s.dot((xa, y))
        if dot_b:
            self.s.dot((xb, y))

    # ---------- 触点索引 ----------
    def xref_table(self, y_top, extra=None, min_len=0):
        """线圈所在图区下方：器件代号 + 常开图区 | 常闭图区（主触点记 “主”）。
        min_len：索引竖线最少长度（mm），保证落在图区编号栏上方、不被横线压字。"""
        s = self.s
        extra = extra or {}
        for dev, x, col, kind in self.coils:
            d = self.xref.get(dev, {"no": [], "nc": [], "main": []})
            no = [str(c) for c in d["no"]]
            nc = [str(c) for c in d["nc"]]
            main = extra.get(dev, [])
            s.text(dev, (x, y_top - 1.8), "tag", "MC", h=2.2)
            yt = y_top - 3.6
            n = max(1, len(no) + len(main), len(nc))
            s.line((x, yt), (x, yt - max(3.0 * n, min_len)), "table")
            for i, t in enumerate(main + no):
                s.text(t, (x - 2.2, yt - 1.5 - i * 3.0), "terminal", "MR", h=1.8)
            for i, t in enumerate(nc):
                s.text(t, (x + 2.2, yt - 1.5 - i * 3.0), "terminal", "ML", h=1.8)
