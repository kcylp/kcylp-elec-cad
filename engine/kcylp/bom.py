"""材料表（BOM）：按柜汇总，逐条带型号出处；同时出电缆表、IO 点表。

列：序号 柜号 位号 名称 型号 规格 品牌 单位 数量 出处
"""
import os
from collections import OrderedDict


def _src(v):
    s = v.get("source") if isinstance(v, dict) else None
    if isinstance(s, list):
        return "；".join(f"{x.get('id')} {x.get('page', '')}".strip() for x in s[:1])
    return ""


def collect(design, res):
    """返回 [(cabinet, 位号, 名称, 型号, 规格, 品牌, 单位, 数量, 出处, kind)]"""
    rows = []
    for cab_no, box in res["cabinets"].items():
        for f in box.get("feeders") or []:
            v = f.get("variant") or {}
            rows.append((cab_no, f["tag"], "进线总开关", f["model"], v.get("spec", ""), f.get("brand", ""),
                         "只", 1, _src(v), "MCCB"))
        for r in box["circuits"]:
            br = r.get("breaker") or {}
            if br:
                rows.append((cab_no, r.get("tag_qf", ""), "断路器", br["model"], br.get("spec", ""),
                             br.get("brand", ""), "只", 1, _src(br), "MCCB", br))
            km = r.get("contactor") or {}
            if km:
                rows.append((cab_no, r.get("tag_km", ""), "交流接触器", km["model"], km.get("spec", ""),
                             km.get("brand", ""), "只", 1, _src(km), "CONTACTOR", km))
            kms = r.get("contactor_star") or {}
            if kms:
                rows.append((cab_no, r.get("tag_km", "") + "Y", "星点接触器", kms["model"], kms.get("spec", ""),
                             kms.get("brand", ""), "只", 1, _src(kms), "CONTACTOR", kms))
            km2 = r.get("contactor_rev") or r.get("contactor_high") or {}
            if km2:
                rows.append((cab_no, r.get("tag_km", "") + "2", "交流接触器（第二台）", km2["model"],
                             km2.get("spec", ""), km2.get("brand", ""), "只", 1, _src(km2), "CONTACTOR", km2))
            fr = r.get("thermal") or {}
            if fr:
                rows.append((cab_no, r.get("tag_fr", ""), "热过载继电器", fr["model"], fr.get("spec", ""),
                             fr.get("brand", ""), "只", 1, _src(fr), "THERMAL", fr))
    # PLC
    for p in design.plc:
        rows.append((p.get("station") or "", f"{p.get('station')}-S{p.get('slot')}", p.get("kind") or "PLC模块",
                     p.get("model") or "", p.get("name") or "", p.get("brand") or "", "台",
                     int(p.get("qty") or 1), f"{p.get('source_id', '')}", "PLC"))
    # 电源 / 双电源切换
    for p in design.powers:
        cab_no = str(p.get("cabinet") or "")
        if str(p.get("role") or "").strip() in ("切换", "ATS", "双电源"):
            at = (res["cabinets"].get(cab_no) or {}).get("ats") or {}
            rows.append((cab_no, at.get("id") or p.get("id") or "-ATS1", "双电源自动转换开关",
                         at.get("model") or "", f"CB级 4P AC-33B In {at.get('ats_in') or at.get('in_a') or ''}A",
                         at.get("brand") or "", "台", 1, _src(at.get("variant") or {}), "ATS"))
            qm = at.get("qf_model") or ""
            if qm:
                rows.append((cab_no, "-QF1", "进线断路器（常用）", qm, "4P", "", "只", 1, "", "MCCB"))
                rows.append((cab_no, "-QF2", "进线断路器（备用）", at.get("qf2_model") or qm, "4P", "",
                             "只", 1, "", "MCCB"))
            continue
        rows.append((cab_no, p.get("id") or "", "电源装置", p.get("model") or "",
                     f"{p.get('kind', '')} {p.get('va', '')}VA {p.get('in', '')}/{p.get('out', '')}".strip(),
                     p.get("brand") or "", "台", 1, "", "PSU"))
    # 锁定器件（未在回路里自动生成的）
    for o in design.overrides:
        if o.get("model") and not o.get("circuit"):
            rows.append((o.get("cabinet") or "", o.get("tag") or "", o.get("kind") or "器件",
                         o["model"], "", o.get("brand") or "", "只", int(o.get("qty") or 1), "", o.get("kind") or ""))
    # 汇总
    agg = OrderedDict()
    for row in rows:
        cab, tag, name, model, spec, brand, unit, qty, src, kind = row[:10]
        var = row[10] if len(row) > 10 else None
        key = (cab, brand, model, spec)
        if key not in agg:
            agg[key] = dict(cabinet=cab, tags=[], name=name, model=model, spec=spec, brand=brand,
                            unit=unit, qty=0, source=src, kind=kind)
        a = agg[key]
        a["qty"] += qty
        if tag and tag not in a["tags"]:
            a["tags"].append(tag)
    out = []
    for a in agg.values():
        a["tag_text"] = "、".join(a["tags"][:6]) + ("…" if len(a["tags"]) > 6 else "")
        out.append(a)
    # 按柜号、位号排序，序号连续
    out.sort(key=lambda a: (str(a.get("cabinet") or ""), str((a.get("tags") or [""])[0])))
    for i, a in enumerate(out, 1):
        a["no"] = i
    return out


def cable_rows(design):
    out = []
    for c in design.cables:
        out.append(dict(id=c.get("id") or "", src=c.get("src") or "", dst=c.get("dst") or "",
                        model=c.get("model") or "", spec=c.get("spec") or "", len=c.get("len") or "",
                        lay=c.get("lay") or "", note=c.get("note") or ""))
    return out


def write_xlsx(path, bom, design, report=None):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    wb = Workbook()
    thin = Side(style="thin", color="999999")
    bd = Border(left=thin, right=thin, top=thin, bottom=thin)
    hf = PatternFill("solid", fgColor="DDEBF7")

    def sheet(ws, title, head, rows, widths):
        ws.title = title
        ws.append([title])
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(head))
        ws.cell(row=1, column=1).font = Font(bold=True, size=13)
        ws.append(head)
        for j in range(1, len(head) + 1):
            c = ws.cell(row=2, column=j)
            c.font = Font(bold=True)
            c.fill = hf
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = bd
        for r in rows:
            ws.append(r)
        for row in ws.iter_rows(min_row=3, max_row=ws.max_row, max_col=len(head)):
            for c in row:
                c.border = bd
                c.alignment = Alignment(vertical="center", wrap_text=True)
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[chr(64 + j)].width = w
        ws.freeze_panes = "A3"

    head = ["序号", "柜号", "位号", "名称", "型号", "规格", "品牌", "单位", "数量", "出处"]
    rows = [[a["no"], a["cabinet"], a["tag_text"], a["name"], a["model"], a["spec"], a["brand"], a["unit"],
             a["qty"], a["source"]] for a in bom]
    sheet(wb.active, "材料表", head, rows, [6, 8, 16, 16, 30, 34, 8, 6, 6, 26])

    if design.cables:
        sh = wb.create_sheet("电缆表")
        sheet(sh, "电缆表", ["编号", "起点", "终点", "型号", "芯数×截面", "长度m", "敷设方式", "备注"],
              [[c["id"], c["src"], c["dst"], c["model"], c["spec"], c["len"], c["lay"], c["note"]] for c in cable_rows(design)],
              [10, 18, 18, 14, 14, 8, 14, 20])
    if design.io:
        sh = wb.create_sheet("IO点表")
        sheet(sh, "IO点表", ["站号", "地址", "位号", "说明", "信号类型", "量程", "端子号", "电缆编号", "备注"],
              [[p.get("station", ""), p.get("addr", ""), p.get("tag", ""), p.get("desc", ""), p.get("sig", ""),
                p.get("range", ""), p.get("term", ""), p.get("cable", ""), p.get("note", "")] for p in design.io],
              [8, 10, 12, 26, 10, 14, 10, 10, 18])
    if design.cabinets:
        sh = wb.create_sheet("柜体表")
        sheet(sh, "柜体表", ["柜号", "柜名", "柜型", "宽", "高", "深", "防护等级", "防爆标志", "进线", "容量kW"],
              [[c.get("cabinet"), c.get("name"), c.get("kind"), c.get("w"), c.get("h"), c.get("d"),
                c.get("ip"), c.get("ex"), f"{c.get('u_in')}V/{c.get('phases')}P", c.get("cap_kw")]
               for c in design.cabinets], [8, 18, 10, 7, 7, 7, 10, 16, 12, 9])
    if report is not None:
        sh = wb.create_sheet("校验报告")
        rows = [[i, x["level"], x["check"], x["msg"]] for i, x in enumerate(report, 1)]
        sheet(sh, "校验报告", ["序号", "级别", "检查项", "说明"], rows, [6, 8, 18, 90])
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    wb.save(path)
    return path
