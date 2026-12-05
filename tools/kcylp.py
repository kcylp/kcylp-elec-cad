"""kcylp 电气施工图 命令行。

  python kcylp.py template  <设计工作簿.xlsx>
  python kcylp.py build     <设计工作簿.xlsx> -o <输出目录> [--style gb-default] [--no-preview]
  python kcylp.py preview   <图.dxf> <预览.png>
  python kcylp.py styles
  python kcylp.py catalog   <型号> [--brand 正泰]
  python kcylp.py doctor    [--full] [--refresh-fonts]      # 环境自检（新机器装好后先跑这个）
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "engine"))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="kcylp")
    sub = ap.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("template", help="生成设计工作簿模板")
    t.add_argument("out")
    t.add_argument("--blank", action="store_true", help="不填示例行")

    b = sub.add_parser("build", help="生成整套图纸")
    b.add_argument("design")
    b.add_argument("-o", "--out", required=True)
    b.add_argument("--style", default="gb-default")
    b.add_argument("--no-preview", action="store_true")

    p = sub.add_parser("preview")
    p.add_argument("dxf")
    p.add_argument("png")

    sub.add_parser("styles")

    c = sub.add_parser("catalog")
    c.add_argument("model")
    c.add_argument("--brand", default="")

    d = sub.add_parser("doctor", help="环境自检：Python、依赖、中文字体、型号库、DWG 转换器")
    d.add_argument("--full", action="store_true", help="另外用示例工作簿完整出一次图")
    d.add_argument("--refresh-fonts", action="store_true", help="重建 ezdxf 字体缓存（新装字体后用）")

    a = ap.parse_args()
    if a.cmd == "doctor":
        return doctor(a.full, a.refresh_fonts)
    if a.cmd == "template":
        from kcylp.design import Design
        Design.template(a.out, with_example=not a.blank)
        print(f"已生成 {a.out}")
        return 0
    if a.cmd == "build":
        from kcylp.build import build
        r = build(a.design, a.out, a.style, not a.no_preview)
        if not r.get("ok") and r.get("stage") == "design":
            print("设计数据有误，未出图：")
            for e in r.get("errors", []):
                print("  -", e)
            return 2
        print(f"图册 {r['pages']} 张，材料 {r['bom']} 项 -> {r['out']}")
        print(f"校验：错误 {r['error']}，警告 {r['warn']}，提示 {r['info']}")
        print(f"材料表：{r.get('xlsx')}")
        if r["error"]:
            print("存在错误，不允许交付。详见 校验报告.txt")
            for x in r["report"]:
                if x["level"] == "error":
                    print("  [ERROR]", x["msg"])
            return 1
        return 0
    if a.cmd == "preview":
        from kcylp.preview import render
        render(a.dxf, a.png)
        print(a.png)
        return 0
    if a.cmd == "styles":
        from kcylp.style import list_styles
        for n, d in list_styles():
            print(f"{n:20} {d}")
        return 0
    if a.cmd == "catalog":
        from kcylp.catalog import get_catalog
        ok, v, why = get_catalog().validate(a.model, a.brand or None)
        print("通过" if ok else "不通过", why)
        if v:
            print("规格：", v.get("spec"))
        return 0 if ok else 1
    return 0


def _dwg_converters():
    """DWG 导出可用的转换器：AutoCAD accoreconsole 或 ODA File Converter（免费）。"""
    import glob
    found = []
    if os.name == "nt":
        pf = [os.environ.get("ProgramFiles", ""), os.environ.get("ProgramW6432", "")]
        pats = []
        for base in filter(None, dict.fromkeys(pf)):
            pats += [os.path.join(base, "Autodesk", "AutoCAD *", "accoreconsole.exe"),
                     os.path.join(base, "ODA", "ODAFileConverter*", "ODAFileConverter.exe")]
        for p in pats:
            found += sorted(glob.glob(p), reverse=True)
    else:
        import shutil
        for n in ("ODAFileConverter", "ODAFileConverter.AppImage"):
            if shutil.which(n):
                found.append(shutil.which(n))
        found += glob.glob("/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter")
    return found


def doctor(full=False, refresh_fonts=False):
    import importlib
    ok = True

    def line(flag, msg):
        print(f"[{flag:4}] {msg}")

    v = sys.version_info
    if v < (3, 10):
        ok = False
        line("FAIL", f"Python {v.major}.{v.minor} 太旧，需要 3.10+（{sys.executable}）")
    else:
        line("OK", f"Python {v.major}.{v.minor}.{v.micro}（{sys.executable}）")
    for mod, need, why in (("ezdxf", True, "出 DXF"), ("openpyxl", True, "读写工作簿/材料表"),
                           ("matplotlib", True, "PNG/PDF 预览"),
                           ("pymupdf", False, "型号库维护：从厂家样本 PDF 抽型号"),
                           ("pypdf", False, "型号库维护：样本 PDF 抽文本")):
        try:
            m = importlib.import_module(mod)
            line("OK", f"{mod} {getattr(m, '__version__', getattr(m, 'VersionBind', ''))}  —— {why}")
        except Exception:      # noqa: BLE001
            if need:
                ok = False
                line("FAIL", f"缺少 {mod}（{why}）：python -m pip install -r requirements.txt")
            else:
                line("--", f"未装 {mod}（可选，{why}）：python -m pip install -r requirements-catalog.txt")
    if not ok:
        print()
        print("核心依赖不全，先装依赖再自检。")
        return 1
    from kcylp import preview
    if refresh_fonts:
        preview.refresh_font_cache()
        line("OK", "已重建字体缓存")
    f, msg = preview.cjk_font_status()
    line("OK" if f else "WARN", msg)
    from kcylp.catalog import get_catalog
    cat = get_catalog()
    n = len(cat.items) + sum(len(s.variants()) for s in cat.series.values())
    line("OK" if n else "FAIL", f"型号库：{len(cat.series)} 个系列、{n} 个可订货型号（{len(cat.items)} 条逐条录入），{len(cat.sources)} 份官方资料登记")
    ok = ok and bool(n)
    from kcylp.style import list_styles
    st = [s for s, _ in list_styles()]
    line("OK" if st else "FAIL", f"风格档案：{', '.join(st)}")
    conv = _dwg_converters()
    line("OK" if conv else "--", f"DWG 转换器：{conv[0]}" if conv else
         "未找到 AutoCAD/ODA File Converter（可选）：没有时交 DXF + PDF，DXF 任何 CAD 都能打开另存 DWG")
    import tempfile
    try:
        with tempfile.TemporaryDirectory() as td:
            open(os.path.join(td, "w.txt"), "w").close()
        line("OK", "临时目录可写")
    except OSError as e:
        ok = False
        line("FAIL", f"临时目录不可写：{e}")
    if full:
        import shutil
        import tempfile
        td = tempfile.mkdtemp(prefix="kcylp_doctor_")
        try:
            from kcylp.build import build
            ex = None
            for name in ("basic", "ats-switch", "all-types", "motor-types"):
                cand = os.path.join(ROOT, "examples", name, "design.xlsx")
                if os.path.isfile(cand):
                    ex = cand
                    break
            r = build(ex, td, "gb-default", True)
            good = r.get("ok", True) and not r.get("error")
            ok = ok and good
            line("OK" if good else "FAIL", f"示例出图：{r.get('pages')} 张，错误 {r.get('error')}，警告 {r.get('warn')}")
        finally:
            shutil.rmtree(td, ignore_errors=True)
    print()
    print("结论：" + ("环境就绪，可以出图。" if ok else "环境不完整，按上面 FAIL 项处理。"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
