"""风格档案：把语义角色映射到具体的 CAD 表达（图层/线宽/字体/字高/图框/符号块/比例）。

风格档案目录结构（styles/<name>/）：
  style.json        角色映射与参数（纸面毫米）
  titleblock.dxf    （可选）参考图纸中提取的图框块，原样复用
  symbols.dxf       （可选）参考图纸中提取的符号块
  preview.png       （可选）学习时生成的参考预览
"""
import json
import os
import copy

PAPER = {  # 横式图幅 宽×高 (mm)，GB/T 14689
    "A4": (297.0, 210.0), "A4V": (210.0, 297.0), "A3": (420.0, 297.0), "A3+": (525.0, 297.0),
    "A3+1/2": (630.0, 297.0), "A2": (594.0, 420.0), "A2+": (743.0, 420.0), "A1": (841.0, 594.0),
    "A1+": (1051.0, 594.0), "A0": (1189.0, 841.0),
}

# 语义角色 -> 默认图层定义 (颜色, 线宽1/100mm, 线型)
DEFAULT_LAYERS = {
    "frame": ("E-FRAME", 7, 50, "Continuous"),
    "frame_thin": ("E-FRAME-THIN", 7, 18, "Continuous"),
    "title": ("E-TITLE", 7, 25, "Continuous"),
    "text": ("E-TEXT", 7, 18, "Continuous"),
    "text_sig": ("E-TEXT-SIG", 7, 18, "Continuous"),
    "tag": ("E-TAG", 7, 18, "Continuous"),
    "bus": ("E-BUS", 7, 70, "Continuous"),
    "power": ("E-POWER", 7, 50, "Continuous"),
    "feeder": ("E-FEEDER", 7, 35, "Continuous"),
    "incoming": ("E-INCOMING", 7, 50, "Continuous"),
    "control": ("E-CTRL", 7, 25, "Continuous"),
    "dc": ("E-CTRL-DC", 5, 25, "Continuous"),
    "pe": ("E-PE", 3, 25, "DASHED"),
    "shield": ("E-SHIELD", 8, 18, "DASHED"),
    "comm": ("E-COMM", 4, 25, "DASHDOT"),
    "fiber": ("E-FIBER", 6, 35, "DIVIDE"),
    "device": ("E-DEVICE", 7, 25, "Continuous"),
    "box": ("E-BOX", 7, 18, "DASHED"),
    "cabinet": ("E-CABINET", 7, 35, "Continuous"),
    "part": ("E-PART", 7, 25, "Continuous"),
    "duct": ("E-DUCT", 8, 13, "Continuous"),
    "hidden": ("E-HIDDEN", 8, 13, "HIDDEN"),
    "dim": ("E-DIM", 7, 13, "Continuous"),
    "table": ("E-TABLE", 7, 18, "Continuous"),
    "hatch": ("E-HATCH", 8, 9, "Continuous"),
}

# 线角色 -> (图层角色, 多段线全局宽度 纸面mm；0=用图层线宽)
DEFAULT_LINES = {
    "bus": ("bus", 1.0), "incoming": ("incoming", 0.5), "feeder": ("feeder", 0.35), "power": ("power", 0.0),
    "control": ("control", 0.0), "dc": ("dc", 0.0), "pe": ("pe", 0.0), "comm": ("comm", 0.0),
    "fiber": ("fiber", 0.0), "shield": ("shield", 0.0), "device": ("device", 0.0), "box": ("box", 0.0),
    "cabinet": ("cabinet", 0.0), "part": ("part", 0.0), "duct": ("duct", 0.0), "hidden": ("hidden", 0.0),
    "table": ("table", 0.0), "frame": ("frame", 0.0), "frame_thin": ("frame_thin", 0.0), "title": ("title", 0.0),
    "dim": ("dim", 0.0),
}

# 文字角色 -> (图层角色, 字高 纸面mm, 宽度因子)
DEFAULT_TEXT = {
    "model": ("text_sig", 2.5, 0.8), "cable": ("text_sig", 2.5, 0.8), "phase": ("text_sig", 2.5, 0.8),
    "desc": ("text_sig", 2.5, 0.8), "tag": ("tag", 2.5, 0.8), "title": ("text", 3.5, 0.8),
    "heading": ("text", 3.0, 0.8), "note": ("text", 2.5, 0.8), "table_head": ("table", 2.5, 0.8),
    "table": ("table", 2.2, 0.8), "small": ("text", 1.8, 0.8), "terminal": ("tag", 1.8, 0.8),
    "wire_no": ("tag", 1.8, 0.8), "zone": ("frame_thin", 2.2, 0.8), "dim": ("dim", 2.5, 0.8),
}

DEFAULT_PROFILE = {
    "name": "gb-default",
    "display_name": "国标默认（GB/T 14689 图框 + GB/T 4728 符号）",
    "scale": 1.0,                      # 模型单位 / 纸面毫米（参考图按1:100绘制时为100）
    "paper": "A3",
    "frame": {"type": "builtin", "binding": 25.0, "margin": 5.0, "zones": True,
              "title_w": 180.0, "title_h": 40.0},
    "font": {"name": "KC_FS", "font": "gbenor.shx", "bigfont": "gbcbig.shx", "width": 0.8},
    "font_bold": {"name": "KC_HT", "font": "gbenor.shx", "bigfont": "gbcbig.shx", "width": 0.8},
    "layers": {k: {"name": v[0], "color": v[1], "lineweight": v[2], "linetype": v[3]} for k, v in DEFAULT_LAYERS.items()},
    "lines": {k: {"layer": v[0], "width": v[1]} for k, v in DEFAULT_LINES.items()},
    "text": {k: {"layer": v[0], "h": v[1], "w": v[2]} for k, v in DEFAULT_TEXT.items()},
    "symbols": {},                     # role -> {"type":"block", "name":..., "scale":..., "rot":..., "a":[x,y], "b":[x,y]}
    "layout": {"system": "hbus_vfeeder", "feeder_pitch": 8.0, "phase_rotation": ["L1", "L2", "L3"],
               "phase_labels": {"L1": "L1", "L2": "L2", "L3": "L3"}},
    "titleblock_fields": {             # 图框属性名 -> 取值模板（builtin图框也用这些键）
        "company": "{company}", "project": "{project}", "subproject": "{subproject}", "drawing_set": "{drawing_set}",
        "title": "{title}", "drawing_no": "{drawing_no}", "stage": "{stage}", "scale": "{scale}",
        "date": "{date}", "sheet": "第{page}张 共{pages}张", "paper": "{paper}", "rev": "{rev}",
    },
    "output": {"mode": "per_sheet", "dxf_version": "R2018"},
}


def deep_merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


class Style:
    """已加载的风格档案。"""

    def __init__(self, data, folder=None):
        self.data = deep_merge(DEFAULT_PROFILE, data)
        self.folder = folder
        self.name = self.data["name"]
        self.k = float(self.data.get("scale", 1.0))

    # --- 查询 ---
    def layer(self, role):
        L = self.data["layers"].get(role) or self.data["layers"]["device"]
        return L["name"]

    def line(self, role):
        d = self.data["lines"].get(role) or {"layer": role if role in self.data["layers"] else "device", "width": 0.0}
        return self.layer(d["layer"]), float(d.get("width", 0.0))

    def text(self, role):
        d = self.data["text"].get(role) or self.data["text"]["note"]
        return self.layer(d["layer"]), float(d["h"]), float(d.get("w", self.data["font"].get("width", 1.0)))

    def paper(self, name=None):
        name = name or self.data["paper"]
        if name not in PAPER:
            raise ValueError(f"未知图幅 {name}，可选 {list(PAPER)}")
        return PAPER[name]

    def symbol(self, role):
        return self.data["symbols"].get(role)

    def file(self, rel):
        return os.path.join(self.folder, rel) if self.folder and rel else None

    @property
    def frame(self):
        return self.data["frame"]

    @property
    def layout(self):
        return self.data["layout"]


def styles_root():
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(here, "..", "..", "styles"))


def list_styles():
    root = styles_root()
    out = []
    for n in sorted(os.listdir(root)):
        p = os.path.join(root, n, "style.json")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            out.append((n, d.get("display_name", n)))
    return out


def load_style(name_or_path):
    p = name_or_path
    if not os.path.isdir(p):
        p = os.path.join(styles_root(), name_or_path)
    sj = os.path.join(p, "style.json")
    if not os.path.isfile(sj):
        raise FileNotFoundError(f"找不到风格档案 {name_or_path}（可用：{[n for n, _ in list_styles()]}）")
    with open(sj, encoding="utf-8") as f:
        return Style(json.load(f), p)
