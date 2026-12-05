"""整套图构建：设计工作簿 -> 图册（逐张 DXF）+ 材料表/电缆表/IO 表 + 校验报告。

输出目录结构：
  out/
    01_图纸/  *.dxf
    <图号>-材料表.xlsx
    校验报告.txt / manifest.json
    预览/*.png
"""
import json
import os
import re

from . import bom as bom_mod
from . import check as check_mod
from .catalog import get_catalog
from .design import load
from .resolve import resolve
from .sheet import Sheet
from .style import load_style
from .generators import ats as ats_gen, control, doc, layout, plc, system, terminal


def _safe(s):
    return re.sub(r"[\\/:*?\"<>|\s]+", "_", str(s)).strip("_")


def build(design_path, out_dir, style_name="gb-default", make_preview=True):
    design = load(design_path)
    errs, _ = design.validate()
    if errs:
        return {"ok": False, "stage": "design", "errors": errs}
    cat = get_catalog()
    res = resolve(design, cat)
    rows = bom_mod.collect(design, res)
    style = load_style(style_name)
    prefix = design.project.get("drawing_prefix") or "DWG"
    paper = design.project.get("paper") or "A3"

    # ---- 出图计划（先定名单，再画） ----
    plan = []   # (短名, 图名, 绘制函数)
    plan.append(("封面", "封面", lambda s, pg, n=0: doc.draw_cover(s, design.project, pg)))
    plan.append(("图纸目录", "图纸目录", None))   # 后置填充
    plan.append(("设计说明", "设计说明", lambda s, pg: doc.draw_notes(s, design, pg)))

    for st in design.stations():
        plan.append((f"PLC配置_{st}", f"{st} PLC配置图",
                     lambda s, pg, st=st: plc.draw_plc(s, design, cat, st, pg)))
    for cab in design.cabinets:
        cn = cab.get("cabinet")
        cname = cab.get("name") or cn
        plan.append((f"系统图_{cn}", f"{cname} 低压配电系统图",
                     lambda s, pg, cn=cn: system.draw_system(s, res, cn, page=pg)))
        if (res["cabinets"][cn].get("ats") or {}).get("model"):
            plan.append((f"双电源切换_{cn}", f"{cname} 双电源自动切换原理图",
                         lambda s, pg, cn=cn: ats_gen.draw_ats(s, res, cn, pg)))
        groups = {}
        for r in res["cabinets"][cn]["circuits"]:
            if (r.get("kind") == "motor" or r.get("start") == "VALVE") and r.get("in_a"):
                groups.setdefault(r.get("start") or "DOL", []).append(r)
        for kind, rs in groups.items():
            plan.append((f"控制原理_{cn}_{kind}", f"{cname} {control.TYPES.get(kind, '控制原理图')}",
                         lambda s, pg, cn=cn, kind=kind, rs=rs: control.draw_controls(s, res, cn, kind, rs, pg, cat=cat)))
        if any(str(p.get("cabinet") or cn) in ("", str(cn)) for p in design.io):
            plan.append((f"端子排_{cn}", f"{cname} 端子排图",
                         lambda s, pg, cab=cab: terminal.draw_terminals(s, design, cab, pg)))
        plan.append((f"柜内布置_{cn}", f"{cname} 柜内布置图",
                     lambda s, pg, cab=cab: layout.draw_layout(s, rows, cab, pg)))
    plan.append(("材料表", "主要设备材料表", lambda s, pg: doc.draw_bom(s, rows, design.project, pg)))

    total = len(plan)
    entries = []
    for i, (short, title, fn) in enumerate(plan, 1):
        entries.append((f"{prefix}-{i:02d}", title, paper, f"第{i}张 共{total}张"))
    plan[1] = ("图纸目录", "图纸目录",
               lambda s, pg: doc.draw_index(s, entries[2:], design.project, pg))

    out_dxf = os.path.join(out_dir, "01_图纸")
    os.makedirs(out_dxf, exist_ok=True)
    manifest, drew = [], []
    pj = design.project
    for i, (short, title, fn) in enumerate(plan, 1):
        s = Sheet(style, paper=paper)
        s.frame_fields = {
            "company": pj.get("company") or "",
            "project": pj.get("project") or "",
            "subproject": pj.get("subproject") or "",
            "drawing_set": pj.get("drawing_set") or "",
            "stage": pj.get("stage") or "",
            "date": pj.get("date") or "",
            "rev": pj.get("rev") or "",
            "title": title,
            "drawing_no": f"{prefix}-{i:02d}",
            "scale": pj.get("scale") or f"1:{int(style.k)}",
            "page": i, "pages": total,
        }
        fn(s, (i, total))
        fnm = f"{prefix}-{i:02d}-{_safe(short)}.dxf"
        s.save(os.path.join(out_dxf, fnm))
        manifest.append({"page": i, "no": f"{prefix}-{i:02d}", "title": title, "file": f"01_图纸/{fnm}"})
        drew.append((i, short, s))

    # ---- 校验 ----
    report = check_mod.check_design(design, res, cat, rows)
    for i, short, s in drew:
        report += check_mod.check_sheet(s, short)

    xlsx = os.path.join(out_dir, f"{prefix}-材料表.xlsx")
    if rows:
        bom_mod.write_xlsx(xlsx, rows, design, report)

    e, w, n = check_mod.summarize(report)
    with open(os.path.join(out_dir, "校验报告.txt"), "w", encoding="utf-8") as f:
        f.write(f"项目：{design.project.get('project')}\n")
        f.write(f"错误 {e} 条，警告 {w} 条，提示 {n} 条\n\n")
        for x in report:
            f.write(f"[{x['level'].upper():5}] {x['check']:8} {x['msg']}\n")
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"project": dict(design.project), "pages": manifest,
                   "report": {"error": e, "warn": w, "info": n}}, f, ensure_ascii=False, indent=1)

    problems = []
    if make_preview:
        try:
            from .preview import render, render_pdf
            pdir = os.path.join(out_dir, "预览")
            fdir = os.path.join(out_dir, "PDF")
            os.makedirs(pdir, exist_ok=True)
            os.makedirs(fdir, exist_ok=True)
            for i, short, s in drew:
                dxf = os.path.join(out_dxf, f"{prefix}-{i:02d}-{_safe(short)}.dxf")
                render(dxf, os.path.join(pdir, f"{i:02d}-{_safe(short)}.png"), width_in=16)
                render_pdf(dxf, os.path.join(fdir, f"{prefix}-{i:02d}-{_safe(short)}.pdf"),
                           paper=(s.W, s.H))
        except Exception as ex:  # noqa: BLE001
            problems.append(f"预览生成失败：{ex}")

    return {"ok": e == 0, "out": out_dir, "pages": len(drew), "bom": len(rows),
            "error": e, "warn": w, "info": n, "problems": problems,
            "xlsx": xlsx if rows else None, "report": report, "bom_rows": rows}
