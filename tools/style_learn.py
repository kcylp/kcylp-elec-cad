"""从参考图纸学习出图风格，生成 styles/<name>/（style.json + titleblock.dxf + symbols.dxf + preview.png）。

用法：
  python tools/style_learn.py 参考图纸.dxf --name guqiao-dayuan [--paper A3] [--scale 100]
  python tools/style_learn.py 参考图纸.dwg --name guqiao-dayuan        # 自动调 AutoCAD accoreconsole 转 DXF

学习内容（只取有把握的，取不到的留空并打印说明，不猜）：
  图幅与图框（优先认标题栏块，其次图纸界限，最后图形范围）、图层名与线宽/颜色、
  文字样式与常用字高、标题栏属性名与取值模板、可识别的符号块。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STYLES = os.path.join(ROOT, "styles")

sys.path.insert(0, os.path.join(ROOT, "engine"))
try:  # 复用引擎里的图幅表，保证两边口径一致
    from kcylp.style import PAPER as PAPER_TABLE
except Exception:  # noqa: BLE001
    PAPER_TABLE = {"A4": (297, 210), "A3": (420, 297), "A3+": (525, 297), "A2": (594, 420),
                   "A1": (841, 594), "A0": (1189, 841)}

ACCORECONSOLE = [
    r"C:\Program Files\Autodesk\AutoCAD 2022\accoreconsole.exe",
    r"C:\Program Files\Autodesk\AutoCAD 2021\accoreconsole.exe",
    r"C:\Program Files\Autodesk\AutoCAD 2023\accoreconsole.exe",
]

# 图层名关键词 -> 语义角色（按优先级，先到先得）
LAYER_HINTS = [
    ("母线", "bus"), ("bus", "bus"),
    ("SIG_TEXT", "text_sig"), ("信号文字", "text_sig"),
    ("接地", "pe"), ("pe", "pe"),
    ("控制", "control"), ("ctrl", "control"),
    ("照明", "feeder"),
    ("系统", "power"), ("动力", "power"), ("power", "power"),
    ("中心线", "dim"), ("标注", "dim"), ("dim", "dim"),
    ("图框", "frame"), ("frame", "frame"), ("border", "frame"),
    ("标题", "title"), ("title", "title"),
    ("表格", "table"), ("table", "table"),
    ("通讯", "comm"), ("通讯线", "comm"), ("通信", "comm"), ("comm", "comm"),
    ("文字", "text"), ("text", "text"),
    ("器件", "device"), ("元件", "device"), ("符号", "device"),
    ("ELEMENT", "device"), ("element", "device"), ("device", "device"),
    ("柜", "cabinet"), ("cabinet", "cabinet"),
    ("管", "duct"), ("duct", "duct"),
    ("隐藏", "hidden"), ("hidden", "hidden"),
]

# 块名关键词 -> 符号角色
SYMBOL_HINTS = [
    ("断路", "breaker"), ("BREAK", "breaker"), ("QF", "breaker"),
    ("接触", "contactor"), ("CONTACT", "contactor"), ("KM", "contactor"),
    ("热继", "thermal"), ("THERM", "thermal"), ("FR", "thermal"),
    ("电机", "motor"), ("MOTOR", "motor"),
    ("按钮", "pushbutton"), ("BUTTON", "pushbutton"),
    ("指示", "lamp"), ("LAMP", "lamp"),
    ("熔断", "fuse"), ("FUSE", "fuse"),
    ("端子", "terminal"), ("TERM", "terminal"),
    ("隔离", "isolator"), ("ISOL", "isolator"),
]

# 标题栏属性名关键词 -> 字段键（先精确匹配，再模糊匹配）
TAG_FIELD = {
    "项目名称": "project", "工程名称": "project",
    "子项名称": "subproject", "子项": "subproject", "单项": "subproject",
    "套图名称": "drawing_set", "图册名称": "drawing_set",
    "图纸名称": "title", "图名": "title",
    "图号": "drawing_no", "图纸编号": "drawing_no",
    "设计阶段": "stage", "阶段": "stage",
    "比例": "scale", "日期": "date", "版次": "rev", "版本": "rev",
    "第几页": "page", "共几页": "pages", "张次": "page",
}
FIELD_TPL = {
    "project": "{project}", "subproject": "{subproject}", "drawing_set": "{drawing_set}",
    "title": "{title}", "drawing_no": "{drawing_no}", "stage": "{stage}",
    "scale": "{scale}", "date": "{date}", "rev": "{rev}",
    "page": "{page}", "pages": "{pages}",
}
# 这些属性不填（保留图块默认值或留空给人签）
SKIP_TAG = re.compile(r"(签名|签章|签\s*字|图幅|重量|出图章|注册章|批准|审定|审核|校核|设计人|比例尺)")


def _log(msg):
    print(msg)


def dwg_to_dxf(dwg, out_dir, timeout=900):
    """用 AutoCAD accoreconsole 转 DXF（大图纸可能需数分钟）。失败返回 None。"""
    exe = next((p for p in ACCORECONSOLE if os.path.isfile(p)), None)
    if not exe:
        _log("未找到 accoreconsole.exe（AutoCAD 2020+），请先在 AutoCAD 里另存为 DXF 再学习。")
        return None
    out = os.path.join(out_dir, os.path.splitext(os.path.basename(dwg))[0] + ".dxf")
    scr = os.path.join(out_dir, "_export.scr")
    with open(scr, "w", encoding="gbk") as f:
        # AutoCAD 2022 的 DXFOUT 先问文件名，随后只问精度（版本默认 2018）；
        # 若多给一个版本号会被当成精度值而卡住。
        f.write("FILEDIA\n0\nDXFOUT\n")
        f.write(out.replace("\\", "/") + "\n")
        f.write("16\n")
    _log(f"调用 AutoCAD 转换（超时 {timeout}s）：{os.path.basename(dwg)}")
    try:
        subprocess.run([exe, "/i", dwg, "/s", scr], capture_output=True, timeout=timeout)
    except Exception as ex:  # noqa: BLE001
        _log(f"AutoCAD 转换失败：{ex}")
        if os.path.isfile(out):
            _log("检测到已生成 DXF，继续学习。")
        else:
            return None
    return out if os.path.isfile(out) else None


def _role_of_layer(name):
    low = str(name).lower()
    for key, role in LAYER_HINTS:
        if key in str(name) or key.lower() in low:
            return role
    return None


def _role_of_block(name):
    up = str(name).upper()
    for key, role in SYMBOL_HINTS:
        if key in str(name) or key.upper() in up:
            return role
    return None


def _field_of_attr(tag):
    tag = str(tag).strip()
    if tag in TAG_FIELD:
        return TAG_FIELD[tag]
    if SKIP_TAG.search(tag):
        return None
    # 形如 项目名称1 / 图纸名称2 的是同格换行，不重复填
    if re.search(r"\d$", tag):
        return None
    for key, field in TAG_FIELD.items():
        if key in tag:
            return field
    if "共" in tag and "页" in tag:
        return "pages"
    if "页" in tag:
        return "page"
    return None


def _xy(v):
    """兼容 ezdxf 的 Vec3 与普通 tuple。"""
    if v is None:
        return 0.0, 0.0
    if hasattr(v, "x"):
        return float(v.x), float(v.y)
    try:
        return float(v[0]), float(v[1])
    except Exception:  # noqa: BLE001
        return 0.0, 0.0


def _match_paper(w, h, tol=8.0):
    """按纸面宽高匹配标准图幅，返回 (名称, 宽, 高) 或 None。"""
    best = None
    for k, (pw, ph) in PAPER_TABLE.items():
        d = abs(pw - w) + abs(ph - h)
        if best is None or d < best[0]:
            best = (d, k, float(pw), float(ph))
    if best and best[0] <= tol:
        return best[1], best[2], best[3]
    return None


def _is_title_name(name):
    up = str(name).upper()
    return (any(k in str(name) for k in ("图框", "标题栏", "图签", "会签"))
            or any(k in up for k in ("TITLE", "FRAME", "BORDER")))


def _find_titleblock(doc, msp):
    """找标题栏块：块名带图框/标题栏关键词且属性多者优先；同分时取图幅贴近图纸界限者。"""
    from ezdxf import bbox

    ins_by_name = {}
    for i in msp.query("INSERT"):
        ins_by_name.setdefault(i.dxf.name, []).append(i)
    cands = []
    for name, ins in ins_by_name.items():
        blk = doc.blocks.get(name)
        if blk is None:
            continue
        natt = len(list(blk.attdefs()))
        if natt < 6:
            continue
        try:
            be = bbox.extents(blk, fast=True)
            bw = (be.extmax.x - be.extmin.x) if be.has_data else 0.0
            bh = (be.extmax.y - be.extmin.y) if be.has_data else 0.0
        except Exception:  # noqa: BLE001
            continue
        if bw <= 1 or bh <= 1:
            continue
        sc = abs(float(ins[0].dxf.xscale) or 1.0)
        cands.append({"name": name, "ins": ins[0], "n": len(ins), "natt": natt,
                      "sc": sc, "w": bw * sc, "h": bh * sc, "block": blk,
                      "kw": _is_title_name(name),
                      "tags": [a.dxf.tag for a in blk.attdefs()],
                      "attdefs": list(blk.attdefs())})
    if not cands:
        return None
    kw = [c for c in cands if c["kw"]]
    pool = kw or cands
    lx, ly = _xy(doc.header.get("$LIMMAX"))

    def rank(c):
        err = abs(c["w"] / c["sc"] - lx) + abs(c["h"] / c["sc"] - ly) if lx > 1 and ly > 1 else 0.0
        return (0 if c["kw"] else 1, err, -c["n"], -c["natt"])

    pool.sort(key=rank)
    return pool[0]


def _safe_font(fname):
    """参考图字体本机没装时退回 Windows 自带仿宋，避免看图/出图丢字。"""
    fn = os.path.basename(str(fname or "")).lower()
    if not fn:
        return ""
    fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    try:
        have = {x.lower() for x in os.listdir(fonts_dir)}
    except OSError:
        return fname
    return fname if fn in have else "simfang.ttf"


def _block_layers(doc, blk):
    """图框块里用到的图层定义（颜色/线宽/线型），出图时原样重建。"""
    names = {str(e.dxf.get("layer", "0")) for e in blk}
    names |= {str(at.dxf.get("layer", "0")) for at in blk.attdefs()}
    out = []
    for nm in names:
        if nm in doc.layers:
            ly = doc.layers.get(nm)
            col = int(ly.dxf.color)
            out.append({"name": nm, "color": col if col > 0 else 7,
                        "lineweight": int(ly.dxf.lineweight),
                        "linetype": str(ly.dxf.linetype)})
    return out


def _block_cells(blk):
    """标题栏网格：给每个属性求出所在单元格 (x0,y0,x1,y1)，出图时按格宽压字。"""
    vert, horz = [], []   # vert: (x, y0, y1)   horz: (y, x0, x1)
    for e in blk:
        pts = []
        if e.dxftype() == "LINE":
            a, b = e.dxf.start, e.dxf.end
            pts = [(float(a.x), float(a.y)), (float(b.x), float(b.y))]
        elif e.dxftype() == "LWPOLYLINE":
            raw = [(float(x), float(y)) for x, y in e.get_points("xy")]
            if e.closed and raw:
                raw.append(raw[0])
            pts = raw
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            if abs(x1 - x2) < 0.5 and abs(y1 - y2) > 1:
                vert.append(((x1 + x2) / 2, min(y1, y2), max(y1, y2)))
            elif abs(y1 - y2) < 0.5 and abs(x1 - x2) > 1:
                horz.append(((y1 + y2) / 2, min(x1, x2), max(x1, x2)))
    cells = {}
    for at in blk.attdefs():
        tag = str(at.dxf.tag)
        p = at.dxf.get("align_point", at.dxf.insert)
        px, py = float(p.x), float(p.y)
        lefts = [x for x, y0, y1 in vert if x < px - 0.2 and y0 - 0.2 <= py <= y1 + 0.2]
        rights = [x for x, y0, y1 in vert if x > px + 0.2 and y0 - 0.2 <= py <= y1 + 0.2]
        bots = [y for y, x0, x1 in horz if y < py - 0.2 and x0 - 0.2 <= px <= x1 + 0.2]
        tops = [y for y, x0, x1 in horz if y > py + 0.2 and x0 - 0.2 <= px <= x1 + 0.2]
        if lefts and rights and bots and tops:
            cells[tag] = [round(max(lefts), 1), round(max(bots), 1),
                          round(min(rights), 1), round(min(tops), 1)]
    return cells


def _block_places(blk, cells):
    """标签夹着填空位的属性（如“共  页”）：量出两个字之间的空隙，出图时把数字填在空隙正中。"""
    labels = []
    for e in blk:
        if e.dxftype() != "TEXT":
            continue
        t = str(e.dxf.text or "")
        if "页" not in t or " " not in t:
            continue
        h = float(e.dxf.height or 0)
        wf = float(e.dxf.get("width", 0) or 1.0)
        p = e.dxf.get("align_point", e.dxf.insert)
        hal = int(e.dxf.get("halign", 0))
        total = sum(1.0 if ord(c) > 0x2E80 else 0.55 for c in t) * h * wf
        x = float(p.x)
        x0 = x - total / 2 if hal in (1, 4) else (x - total if hal == 2 else x)
        pos, last, gaps = x0, None, []
        for ch in t:
            cw = (1.0 if ord(ch) > 0x2E80 else 0.55) * h * wf
            if ch.strip():
                if last is not None and pos - last >= 0.6:
                    gaps.append((last, pos))
                last = pos + cw
            pos += cw
        if gaps:
            a, b = max(gaps, key=lambda g: g[1] - g[0])
            labels.append((a, b, float(p.y)))
    out = {}
    for tag, cell in cells.items():
        if "页" not in str(tag):
            continue
        x0, y0, x1, y1 = cell
        for a, b, y in labels:
            if a >= x0 - 1 and b <= x1 + 1 and y0 - 1 <= y <= y1 + 1:
                out[str(tag)] = [round((a + b) / 2, 2), round(y, 2), round(b - a, 2)]
                break
    return out


def _block_text_styles(doc, blk):
    names = set()
    for e in blk:
        if e.dxftype() in ("TEXT", "MTEXT", "ATTDEF"):
            names.add(str(e.dxf.get("style", "Standard")))
    for at in blk.attdefs():
        names.add(str(at.dxf.get("style", "Standard")))
    out = []
    for nm in sorted(names):
        if nm in doc.styles:
            st = doc.styles.get(nm)
            out.append({"name": nm, "font": _safe_font(st.dxf.font),
                        "bigfont": st.dxf.get("bigfont", "") or "",
                        "width": float(st.dxf.width)})
        else:
            out.append({"name": nm, "font": "", "bigfont": "", "width": 1.0})
    return out


STAMP_RE = re.compile(r"(出图章|注册章)")


def _tidy_block(blk, cells):
    """删掉空白的盖章框（出图章/注册章）连同它围的矩形——这些框在施工图上是废框。"""
    rects = [tuple(c) for t, c in cells.items() if STAMP_RE.search(str(t))]
    if not rects:
        return
    from ezdxf import bbox as _bb
    doomed = []
    for e in blk:
        if e.dxftype() == "ATTDEF" and STAMP_RE.search(str(e.dxf.get("tag", ""))):
            doomed.append(e)
            continue
        try:
            bb = _bb.extents([e], fast=True)
        except Exception:  # noqa: BLE001
            continue
        if not bb.has_data:
            continue
        x0, y0, x1, y1 = bb.extmin.x, bb.extmin.y, bb.extmax.x, bb.extmax.y
        for cx0, cy0, cx1, cy1 in rects:
            if x0 >= cx0 - 1 and x1 <= cx1 + 1 and y0 >= cy0 - 1 and y1 <= cy1 + 1:
                doomed.append(e)
                break
    for e in doomed:
        try:
            blk.delete_entity(e)
        except Exception:  # noqa: BLE001
            pass


def _fit_block_texts(blk, cells, em_cjk=1.15, em_ascii=0.62, pad=3.0):
    """图框块里的固定文字（设计单位名等）也按保守字宽压进所在单元格，避免出框。"""
    for e in blk:
        if e.dxftype() != "TEXT":
            continue
        t = str(e.dxf.text or "")
        if not t.strip():
            continue
        p = e.dxf.get("align_point", e.dxf.insert)
        x, y = float(p.x), float(p.y)
        cell, area = None, None
        for c in cells.values():
            if c[0] <= x <= c[2] and c[1] <= y <= c[3]:
                a = (c[2] - c[0]) * (c[3] - c[1])
                if cell is None or a < area:
                    cell, area = c, a
        if not cell:
            continue
        h = float(e.dxf.height or 0)
        units = sum(em_cjk if ord(ch) > 0x2E80 else em_ascii for ch in t)
        if h <= 0 or units <= 0:
            continue
        cw = (cell[2] - cell[0]) - pad
        chh = (cell[3] - cell[1]) - 1.2
        nh = min(h, chh, cw / units if cw > 0 else h)
        if nh < h - 0.01:
            e.dxf.height = round(nh, 2)
            e.dxf.width = 1.0


def _inner_rect(blk, W, H):
    """找图框块里的最大内框（带装订边的那一圈）作为绘图区；找不到才退回四周留 6mm。

    参考图的装订边常在左侧 25mm，内容必须避开这条线，否则每页标题都会压出内框。
    """
    best = None
    for e in blk:
        if e.dxftype() == "LWPOLYLINE":
            if not e.closed:
                continue
            pts = [(p[0], p[1]) for p in e.get_points("xy")]
        elif e.dxftype() == "POLYLINE" and e.is_closed:
            pts = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
        else:
            continue
        if len(pts) < 4:
            continue
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if w < W * 0.5 or h < H * 0.5:
            continue
        if w >= W - 1 and h >= H - 1:      # 图幅外框，不要
            continue
        if best is None or w * h > best[4]:
            best = (min(xs), min(ys), max(xs), max(ys), w * h)
    if best:
        return [round(best[0] + 1.0, 1), round(best[1] + 1.0, 1),
                round(best[2] - 1.0, 1), round(best[3] - 1.0, 1)]
    return [6.0, 6.0, round(W - 6.0, 1), round(H - 6.0, 1)]


def _copy_block(src_doc, dst_doc, name, depth=0):
    """把块（含嵌套块）复制到目标文档；ATTDEF 随实体一起复制，不再重复添加。"""
    if name not in src_doc.blocks or name in dst_doc.blocks or depth > 4:
        return
    src = src_doc.blocks.get(name)
    # 基点归零：图框块坐标直接当纸面毫米用（参考块的基点可能是图幅右上角，不能照搬）
    dst = dst_doc.blocks.new(name=name)
    for e in src:
        try:
            dst.add_entity(e.copy())
        except Exception:  # noqa: BLE001
            continue
        if e.dxftype() == "INSERT":
            _copy_block(src_doc, dst_doc, e.dxf.name, depth + 1)


def learn(path, name, paper=None, scale=None):
    import ezdxf
    from ezdxf import bbox

    if path.lower().endswith(".dwg"):
        tmp = tempfile.mkdtemp(prefix="kcylp_")
        dxf = dwg_to_dxf(os.path.abspath(path), tmp)
        if not dxf:
            _log("提示：在 AutoCAD 中打开参考图，另存为 DXF（2018），再运行本工具。")
            return 1
        path = dxf
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()

    # ---- 图框 / 图幅 / 比例 ----
    tb = _find_titleblock(doc, msp)
    frame = None
    title_fields = {}
    extra_styles = []
    block_layers = []
    if tb:
        sc = float(scale or tb["sc"] or 1.0)
        pw, ph = tb["w"] / sc, tb["h"] / sc
        got = _match_paper(pw, ph)
        paper_name = paper or (got[0] if got else "A3")
        # 标题栏区域：取非签名属性的范围，作为禁画区
        xs, ys = [], []
        for at in tb["attdefs"]:
            tag = str(at.dxf.tag)
            if SKIP_TAG.search(tag) or any(k in tag for k in ("章", "签")):
                continue
            # 图框块的块单位按纸面 mm 绘制，属性插入点直接是纸面坐标
            xs.append(float(at.dxf.insert.x))
            ys.append(float(at.dxf.insert.y))
        W, H = (got[1], got[2]) if got else (pw, ph)
        if xs and ys:
            tx0, ty0 = min(xs) - 6, 0.0
            tx1, ty1 = W, max(ys) + 5.0
        else:
            tx0, ty0, tx1, ty1 = W - 180.0, 0.0, W, 40.0
        W, H = float(W), float(H)
        frame = {
            "type": "block",
            "block": tb["name"],
            "file": "titleblock.dxf",
            "block_scale": 1.0,              # 块单位即纸面 mm
            "insert": [0.0, 0.0],
            "attribs": [],
            # 绘图区取图框块的内框（装订边线以内）；标题栏在右下角，由 keepout 标注给生成器避让
            "draw_area": _inner_rect(tb["block"], W, H),
            "keepout": [[round(tx0, 1), ty0, round(W, 1), round(ty1, 1)]],
        }
        for at in tb["attdefs"]:
            tag = str(at.dxf.tag)
            field = _field_of_attr(tag)
            if field in FIELD_TPL and tag not in title_fields:
                title_fields[tag] = FIELD_TPL[field]
                frame["attribs"].append(tag)
        extra_styles = _block_text_styles(doc, tb["block"])
        block_layers = _block_layers(doc, tb["block"])
        attr_cells = _block_cells(tb["block"])
        frame["attr_cells"] = attr_cells
        frame["attr_place"] = _block_places(tb["block"], attr_cells)
        _log(f"图框块：{tb['name']}（{tb['w'] / sc:.0f}×{tb['h'] / sc:.0f} mm，"
             f"比例 1:{sc:g}，实例 {tb['n']} 个，属性 {tb['natt']} 个）")
        _log(f"图幅：{paper_name}；标题栏占位 x{tx0:.0f}–{tx1:.0f}、y{ty0:.0f}–{ty1:.0f} mm")
        _log(f"标题栏字段 {len(title_fields)} 个：" + "、".join(title_fields))
    else:
        sc = float(scale or 1.0)
        ext = bbox.extents(msp, fast=True)
        Wm = (ext.extmax.x - ext.extmin.x) if ext.has_data else 0.0
        Hm = (ext.extmax.y - ext.extmin.y) if ext.has_data else 0.0
        pw, ph = Wm / sc, Hm / sc
        got = None
        lx, ly = _xy(doc.header.get("$LIMMAX"))
        if lx > 1 and ly > 1:
            got = _match_paper(lx, ly)
        if not got:
            got = _match_paper(pw, ph)
        paper_name = paper or (got[0] if got else "A3")
        _log(f"未找到标题栏块；图幅推断 {paper_name}（图形范围 {pw:.1f}×{ph:.1f} mm，比例 1:{sc:g}）")
        frame = {"type": "builtin", "binding": 25.0, "margin": 5.0, "zones": True,
                 "title_w": 180.0, "title_h": 40.0}

    # ---- 图层 ----
    layers, used = {}, Counter()
    for e in msp:
        used[e.dxf.layer] += 1
    for ly in doc.layers:
        nm = ly.dxf.name
        if nm not in used or nm == "0" or re.fullmatch(r"\d+", nm):
            continue
        role = _role_of_layer(nm)
        if not role or role in layers:
            continue
        col = int(ly.dxf.color)
        layers[role] = {"name": nm, "color": col if col > 0 else 7,
                        "lineweight": int(ly.dxf.lineweight), "linetype": str(ly.dxf.linetype)}
    if frame.get("type") == "block":
        layers.setdefault("frame", {"name": "0", "color": 7, "lineweight": -3, "linetype": "Continuous"})

    # ---- 线宽：取各图层 LWPOLYLINE 的 const_width ----
    lines = {}
    widths = {}
    for e in msp.query("LWPOLYLINE"):
        cw = float(getattr(e.dxf, "const_width", 0) or 0)
        if cw > 0:
            widths.setdefault(e.dxf.layer, []).append(cw / sc)
    for role, d in layers.items():
        vals = widths.get(d["name"]) or []
        if vals:
            wmm = Counter(round(v, 2) for v in vals).most_common(1)[0][0]
            lines[role] = {"layer": role, "width": wmm}

    # ---- 文字：字体、字高 ----
    heights, styles = Counter(), {}
    for e in msp.query("TEXT MTEXT"):
        hs = float(getattr(e.dxf, "height", 0) or 0) / sc
        if 1.0 <= hs <= 12.0:
            heights[round(hs, 1)] += 1
        st = str(getattr(e.dxf, "style", ""))
        if st:
            styles[st] = styles.get(st, 0) + 1
    main_style = None
    for st in doc.styles:
        nm = st.dxf.name
        if nm in styles:
            _log(f"文字样式 {nm}: 字体 {st.dxf.font} 大字体 {getattr(st.dxf, 'bigfont', '') or '无'} "
                 f"字宽 {getattr(st.dxf, 'width', 1.0)}（{styles[nm]} 处使用）")
            if main_style is None or styles[nm] > styles[main_style]:
                main_style = nm
    if heights:
        _log("常用字高（纸面 mm）：" + "、".join(f"{k}（{v}处）" for k, v in heights.most_common(6)))

    text = {}
    if heights:
        body = heights.most_common(1)[0][0]
        total = sum(heights.values())
        common = [k for k, v in heights.items() if v >= max(3, total * 0.02)]
        big = max(common) if common else 3.5
        # 只调字号，不动物理图层；小字保持可读下限
        small = max(1.8, round(body * 0.8, 1))
        text = {
            "title": {"h": max(3.5, round(big, 1))},
            "heading": {"h": round(max(3.0, body * 1.1), 1)},
            "desc": {"h": body}, "note": {"h": body}, "model": {"h": body},
            "cable": {"h": body}, "phase": {"h": body}, "tag": {"h": body},
            "table_head": {"h": round(body * 0.9, 1)},
            "table": {"h": small}, "small": {"h": small},
        }

    # ---- 符号块 ----
    symbols = {}
    names = Counter(i.dxf.name for i in msp.query("INSERT"))
    tb_name = tb["name"] if tb else None
    for bname, cnt in names.most_common(40):
        if bname == tb_name or bname not in doc.blocks:
            continue
        role = _role_of_block(bname)
        if role and role not in symbols:
            blk = doc.blocks[bname]
            try:
                be = bbox.extents(blk, fast=True)
                hh = (be.extmax.y - be.extmin.y) if be.has_data else 0
            except Exception:  # noqa: BLE001
                hh = 0
            symbols[role] = {"type": "block", "name": bname, "file": "symbols.dxf",
                             "scale": 1.0 / sc, "a": [0, 0], "b": [0, round(-hh, 2)],
                             "note": f"参考图块，使用 {cnt} 次，锚点按估读，请在预览中核对"}

    out = os.path.join(STYLES, name)
    os.makedirs(out, exist_ok=True)

    # 拷贝标题栏与符号块
    if tb_name or symbols:
        part = ezdxf.new(dxfversion="R2018", setup=["linetypes"])
        # 图块引用到的图层/字体先在部件文件里建好，避免读文件时报缺表项
        for L in block_layers:
            ln = L.get("name")
            if not ln or ln in part.layers:
                continue
            lt = L.get("linetype", "Continuous")
            if lt not in part.linetypes:
                lt = "Continuous"
            lay = part.layers.add(ln, color=int(L.get("color", 7)), linetype=lt)
            if int(L.get("lineweight", -3)) >= 0:
                lay.dxf.lineweight = int(L["lineweight"])
        for f in extra_styles:
            if f["name"] in part.styles:
                continue
            attrs = {"font": f.get("font") or "", "width": float(f.get("width", 1.0))}
            if f.get("bigfont"):
                attrs["bigfont"] = f["bigfont"]
            part.styles.new(f["name"], dxfattribs=attrs)
        if tb_name:
            _copy_block(doc, part, tb_name)
            blk = part.blocks.get(tb_name)
            if blk is not None:
                _tidy_block(blk, attr_cells)
                _fit_block_texts(blk, attr_cells)
            part.saveas(os.path.join(out, "titleblock.dxf"))
        if symbols:
            part2 = ezdxf.new(dxfversion="R2018")
            for s in symbols.values():
                _copy_block(doc, part2, s["name"])
            part2.saveas(os.path.join(out, "symbols.dxf"))

    font = {"name": main_style or "长仿宋体", "font": "simfang.ttf", "bigfont": "", "width": 0.8}
    if main_style:
        st = doc.styles.get(main_style)
        fname = st.dxf.font or ""
        if fname and fname.lower().endswith(".ttf"):
            # 参考图字体本机没装时退回 Windows 自带的仿宋，避免出图丢字
            font["font"] = fname if os.path.basename(fname).lower() in {
                fn.lower() for fn in os.listdir(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))} else "simfang.ttf"

    profile = {
        "name": name,
        "display_name": f"参考风格：{os.path.basename(path)}",
        "scale": sc,
        "scale_label": f"1:{sc:g}",
        "paper": paper_name,
        "font": font,
        "extra_text_styles": extra_styles,
        "block_layers": block_layers,
        "frame": frame,
        "layers": layers,
        "lines": lines,
        "text": text,
        "symbols": symbols,
        "titleblock_fields": title_fields,
        "layout": {"system": "vbus_hfeeder"},
    }
    with open(os.path.join(out, "style.json"), "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=1)

    # 参考预览
    try:
        from kcylp.preview import render
        render(path, os.path.join(out, "preview.png"), width_in=16)
    except Exception as ex:  # noqa: BLE001
        _log(f"预览生成失败：{ex}")

    _log(f"已生成风格：{out}")
    _log(f"  图层 {len(layers)} 个、线宽 {len(lines)} 条、符号 {len(symbols)} 个、标题栏字段 {len(title_fields)} 个")
    if not symbols:
        _log("  提示：参考图的电气符号是线条绘制（非图块），出图时使用内置 GB/T 4728 符号。")
    _log("  下一步：打开 preview.png 与参考图对比，再跑一张成图核对风格。")
    return 0


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="style_learn")
    ap.add_argument("src", help="参考图纸 .dxf 或 .dwg")
    ap.add_argument("--name", required=True, help="风格名（目录名）")
    ap.add_argument("--paper", default=None, help="图幅，如 A3；缺省按标题栏/图纸界限推断")
    ap.add_argument("--scale", type=float, default=None, help="参考图绘制比例，如 100 表示 1:100")
    a = ap.parse_args()
    return learn(a.src, a.name, a.paper, a.scale)


if __name__ == "__main__":
    sys.exit(main())
