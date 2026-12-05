"""DXF -> PNG 预览 / PDF 出图（供 AI 目检与交付）。只在内存中把文字样式映射为系统中文字体，不修改 DXF 文件。"""
import logging
import os

# 预览用中文字体：Windows / macOS / Linux 常见中文字体，按顺序取第一个装了的
PREVIEW_FONTS = [
    "simhei.ttf", "msyh.ttc", "simsun.ttc", "simfang.ttf", "msyh.ttf", "deng.ttf",           # Windows
    "PingFang.ttc", "Hiragino Sans GB.ttc", "STHeiti Medium.ttc", "STHeiti Light.ttc",      # macOS
    "Songti.ttc", "Arial Unicode.ttf",
    "NotoSansCJK-Regular.ttc", "NotoSansCJKsc-Regular.otf", "NotoSansSC-Regular.otf",       # Linux
    "NotoSansSC-Regular.ttf", "SourceHanSansSC-Regular.otf", "SourceHanSansCN-Regular.otf",
    "wqy-microhei.ttc", "wqy-zenhei.ttc", "DroidSansFallbackFull.ttf", "uming.ttc", "ukai.ttc",
]


def _cjk_font():
    from ezdxf.fonts import fonts
    for f in PREVIEW_FONTS:
        try:
            if fonts.font_manager.has_font(f):
                return f
        except Exception:      # noqa: BLE001  字体缓存损坏时不影响出图
            continue
    return None


def cjk_font_status():
    """供 doctor 自检：返回 (字体名 或 None, 提示)。DXF 本身不受影响，只影响 PNG/PDF 预览中文显示。"""
    f = _cjk_font()
    if f:
        return f, f"预览中文字体：{f}"
    return None, ("未找到中文字体，PNG/PDF 预览中的中文会显示成方框（DXF 不受影响）。"
                  "Windows 自带黑体即可；macOS 自带苹方；Linux 请安装 fonts-noto-cjk 或 fonts-wqy-microhei，"
                  "装完执行 python tools/kcylp.py doctor --refresh-fonts 刷新字体缓存。")


def refresh_font_cache():
    from ezdxf.fonts import fonts
    fonts.build_system_font_cache()


def _shrink_cjk_width(doc, factor=0.75):
    """预览专用：ezdxf 渲染按字形度量算中文字宽，比 CAD 约宽 1/3；按字宽因子收回，
    使预览中的文字占位与 AutoCAD 一致（不改 DXF 文件本身）。"""
    def tex_of(e):
        t = e.dxftype()
        if t == "MTEXT":
            return e.text
        return e.dxf.get("text", "")

    def one(e):
        txt = str(tex_of(e) or "")
        if not any(ord(c) > 0x2E80 for c in txt):
            return
        w = float(e.dxf.get("width", 0) or 0)
        if w <= 0:
            st = doc.styles.get(e.dxf.get("style", "Standard"))
            w = float(st.dxf.width) if st is not None else 1.0
        e.dxf.width = round(w * factor, 3)

    def apply(layout):
        for e in layout.query("TEXT MTEXT ATTDEF"):
            one(e)
        # 块参照上的 ATTRIB 不挂在模型空间，要单独取
        for ins in layout.query("INSERT"):
            for a in ins.attribs:
                one(a)

    apply(doc.modelspace())
    for blk in doc.blocks:
        if not blk.name.startswith("*"):
            apply(blk)


def _figure(dxf_path_or_doc, window=None, figsize=(16.5, 11.7), dpi=160, black=True):
    """把 DXF 画到 matplotlib Figure 上；调用方负责 savefig 与 close。"""
    logging.getLogger("ezdxf").setLevel(logging.ERROR)
    import ezdxf
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing import RenderContext, Frontend
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    from ezdxf.addons.drawing.config import Configuration, BackgroundPolicy, ColorPolicy, LineweightPolicy
    from ezdxf import bbox

    doc = ezdxf.readfile(dxf_path_or_doc) if isinstance(dxf_path_or_doc, str) else dxf_path_or_doc
    cjk = _cjk_font()
    if cjk:
        for st in doc.styles:
            st.dxf.font = cjk
            if st.dxf.hasattr("bigfont"):
                st.dxf.discard("bigfont")
    _shrink_cjk_width(doc)
    msp = doc.modelspace()
    if window is None:
        ext = bbox.extents(msp, fast=True)
        window = (ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y)
    x0, y0, x1, y1 = window
    W, H = x1 - x0, y1 - y0
    fig = plt.figure(figsize=figsize, dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE,
                        color_policy=ColorPolicy.BLACK if black else ColorPolicy.COLOR,
                        lineweight_policy=LineweightPolicy.RELATIVE)

    def flt(e):
        try:
            b = bbox.extents([e], fast=True)
            return (not b.has_data) or (b.extmax.x > x0 and b.extmin.x < x1 and b.extmax.y > y0 and b.extmin.y < y1)
        except Exception:
            return True

    Frontend(RenderContext(doc), MatplotlibBackend(ax), config=cfg).draw_layout(msp, filter_func=flt, finalize=False)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.axis("off")
    return fig, plt


def render(dxf_path_or_doc, png_path, window=None, dpi=160, width_in=16.5, black=True):
    """window=(x0, y0, x1, y1) 模型坐标；None 表示全图。"""
    fig, plt = _figure(dxf_path_or_doc, window=window, dpi=dpi, black=black)
    w, h = fig.get_size_inches()
    fig.set_size_inches(width_in, width_in * h / w)
    os.makedirs(os.path.dirname(os.path.abspath(png_path)), exist_ok=True)
    fig.savefig(png_path)
    plt.close(fig)
    return png_path


def render_pdf(dxf_path_or_doc, pdf_path, window=None, paper=(420.0, 297.0), black=True):
    """出单页 PDF：幅面严格按纸面尺寸（mm），矢量文字，可直接打印/交审。"""
    pw, ph = paper
    fig, plt = _figure(dxf_path_or_doc, window=window, figsize=(pw / 25.4, ph / 25.4), dpi=300, black=black)
    os.makedirs(os.path.dirname(os.path.abspath(pdf_path)), exist_ok=True)
    fig.savefig(pdf_path, format="pdf")
    plt.close(fig)
    return pdf_path
