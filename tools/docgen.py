"""Markdown -> Word(.docx)/PDF.

黑白正文、多级标题、页眉页脚带页码、表格跨页重复表头、代码块浅底细框。
用法（技能根目录）：python tools/docgen.py 文档1.md 文档2.md
"""
import os
import re
import sys

BODY_FONT = "宋体"
HEAD_FONT = "黑体"
CODE_FONT = "Consolas"
BODY_PT = 10.5
CODE_PT = 9.0
LINE = 1.35

PAGE_W, PAGE_H = 21.0, 29.7
M_T, M_B, M_L, M_R = 2.4, 2.2, 2.2, 2.0


def _set_font(run, name, size, bold=None):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    run.font.name = name
    run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    run.font.color.rgb = RGBColor(0, 0, 0)
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    rf.set(qn("w:eastAsia"), name)
    rf.set(qn("w:ascii"), name)
    rf.set(qn("w:hAnsi"), name)


def _cell_borders(cell, sz=4):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tcPr = cell._tc.get_or_add_tcPr()
    for shd in tcPr.findall(qn("w:shd")):
        tcPr.remove(shd)
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        el = OxmlElement("w:" + edge)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tcPr.append(borders)


def _add_field(paragraph, instr):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    run = paragraph.add_run()
    b = OxmlElement("w:fldChar"); b.set(qn("w:fldCharType"), "begin")
    ins = OxmlElement("w:instrText"); ins.set(qn("xml:space"), "preserve"); ins.text = instr
    sep = OxmlElement("w:fldChar"); sep.set(qn("w:fldCharType"), "separate")
    t = OxmlElement("w:t"); t.text = "1"
    e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), "end")
    for el in (b, ins, sep, t, e):
        run._r.append(el)
    _set_font(run, BODY_FONT, 9)


def convert(md_path, docx_path):
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    with open(md_path, encoding="utf-8-sig") as f:
        text = f.read()
    title = os.path.splitext(os.path.basename(md_path))[0]
    for ln in text.splitlines():
        if ln.startswith("# "):
            title = ln[2:].strip() or title
            break
    title = re.sub(r"^kcylp\s*v?[0-9.]*\s*", "", title).strip() or title
    doc = Document()

    st = doc.styles["Normal"]
    st.font.name = BODY_FONT
    st.font.size = Pt(BODY_PT)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
    pf = st.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = LINE
    pf.space_before = Pt(0)
    pf.space_after = Pt(3)
    for name, size in (("Heading 1", 15), ("Heading 2", 12.5), ("Heading 3", 11)):
        try:
            hs = doc.styles[name]
        except KeyError:
            continue
        hs.font.name = HEAD_FONT
        hs.font.size = Pt(size)
        hs.font.bold = True
        hs.font.color.rgb = RGBColor(0, 0, 0)
        rpr = hs.element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts")
            rpr.append(rf)
        rf.set(qn("w:eastAsia"), HEAD_FONT)
        hs.paragraph_format.space_before = Pt(14 if name == "Heading 1" else 10)
        hs.paragraph_format.space_after = Pt(5)
        hs.paragraph_format.keep_with_next = True

    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(PAGE_W), Cm(PAGE_H)
    sec.top_margin, sec.bottom_margin = Cm(M_T), Cm(M_B)
    sec.left_margin, sec.right_margin = Cm(M_L), Cm(M_R)
    sec.header_distance, sec.footer_distance = Cm(1.2), Cm(1.0)

    hp = sec.header.paragraphs[0]
    hp.text = ""
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _set_font(hp.add_run("kcylp 电气施工图技能 v2.0 · " + title), BODY_FONT, 8.5)
    pPr = hp._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    bo = OxmlElement("w:bottom")
    bo.set(qn("w:val"), "single")
    bo.set(qn("w:sz"), "4")
    bo.set(qn("w:space"), "1")
    bo.set(qn("w:color"), "000000")
    pbdr.append(bo)
    pPr.append(pbdr)

    fp = sec.footer.paragraphs[0]
    fp.text = ""
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_font(fp.add_run("第 "), BODY_FONT, 9)
    _add_field(fp, "PAGE")
    _set_font(fp.add_run(" 页   共 "), BODY_FONT, 9)
    _add_field(fp, "NUMPAGES")
    _set_font(fp.add_run(" 页"), BODY_FONT, 9)

    def inline(par, s, base_pt=BODY_PT):
        s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", s)
        for seg in re.split(r"(\*\*.+?\*\*|`[^`]+`)", s):
            if not seg:
                continue
            if seg.startswith("**") and seg.endswith("**"):
                _set_font(par.add_run(seg[2:-2]), BODY_FONT, base_pt, bold=True)
            elif seg.startswith("`") and seg.endswith("`"):
                _set_font(par.add_run(seg[1:-1]), CODE_FONT, base_pt - 0.5)
            else:
                _set_font(par.add_run(seg), BODY_FONT, base_pt)

    def add_table(rows):
        ncol = max(len(r) for r in rows)
        table = doc.add_table(rows=0, cols=ncol)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER

        def wlen(x):
            return sum(2 if ord(c) > 0x2E80 else 1 for c in x)

        avail = PAGE_W - M_L - M_R
        weights = [max(4, min(max(wlen(r[c]) if c < len(r) else 1 for r in rows), 40)) for c in range(ncol)]
        tot = sum(weights)
        widths = [avail * w / tot for w in weights]
        for ri, row in enumerate(rows):
            cells = table.add_row().cells
            if ri == 0:
                trPr = table.rows[0]._tr.get_or_add_trPr()
                el = OxmlElement("w:tblHeader")
                el.set(qn("w:val"), "true")
                trPr.append(el)
            for ci in range(ncol):
                cell = cells[ci]
                cell.width = Cm(widths[ci])
                _cell_borders(cell)
                p = cell.paragraphs[0]
                p.text = ""
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.05
                inline(p, row[ci] if ci < len(row) else "", 9)
                for r in p.runs:
                    r.font.bold = (ri == 0)
        doc.add_paragraph()

    def add_code(block):
        p = doc.add_paragraph()
        pf2 = p.paragraph_format
        pf2.left_indent = Cm(0.5)
        pf2.space_before = Pt(4)
        pf2.space_after = Pt(6)
        pf2.line_spacing = 1.0
        pPr2 = p._p.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "F2F2F2")
        pPr2.append(shd)
        pbdr2 = OxmlElement("w:pBdr")
        for edge in ("top", "bottom", "left", "right"):
            el = OxmlElement("w:" + edge)
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), "4")
            el.set(qn("w:space"), "2")
            el.set(qn("w:color"), "808080")
            pbdr2.append(el)
        pPr2.append(pbdr2)
        for i, ln in enumerate(block):
            if i:
                p.add_run().add_break()
            _set_font(p.add_run(ln), CODE_FONT, CODE_PT)

    lines = text.split(chr(10))
    i = 0
    first_h1 = False
    while i < len(lines):
        s = lines[i].rstrip()
        if not s.strip():
            i += 1
            continue
        strip = s.strip()
        if re.fullmatch(r"[-*_]{3,}", strip):
            i += 1
            continue
        if strip.startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            i += 1
            add_code(block)
            continue
        if (strip.startswith("|") and i + 1 < len(lines)
                and re.match(r"^\s*\|?[\s:\-|]+\|?\s*$", lines[i + 1]) and "-" in lines[i + 1]):
            rows = [[c.strip() for c in strip.strip("|").split("|")]]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            add_table(rows)
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", strip)
        if m:
            level = len(m.group(1))
            txt = m.group(2).strip()
            if level == 1 and not first_h1:
                first_h1 = True
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(6)
                p.paragraph_format.space_after = Pt(12)
                _set_font(p.add_run(txt), HEAD_FONT, 18, bold=True)
            else:
                hv = min(level, 3)
                p = doc.add_heading(level=hv)
                p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
                for r in list(p.runs):
                    r._r.getparent().remove(r._r)
                _set_font(p.add_run(txt), HEAD_FONT, {1: 15, 2: 12.5, 3: 11}[hv], bold=True)
            i += 1
            continue
        if strip.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip())
                i += 1
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.4)
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(4)
            inline(p, " ".join(x for x in buf if x), 9.5)
            continue
        mi = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$", strip)
        if mi:
            img = mi.group(2)
            cand = [img, os.path.join(os.path.dirname(md_path), img)]
            path = next((c for c in cand if os.path.isfile(c)), None)
            if path:
                try:
                    p = doc.add_paragraph()
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p.add_run().add_picture(path, width=Cm(5.2))
                    if mi.group(1):
                        cap = doc.add_paragraph()
                        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        _set_font(cap.add_run(mi.group(1)), BODY_FONT, 9)
                except Exception:   # noqa: BLE001
                    pass
            i += 1
            continue
        mo = re.match(r"^\s*(\d+)[.)]\s+(.*)$", s)
        mu = re.match(r"^\s*[-*]\s+(.*)$", s)
        if mo or mu:
            ordered = bool(mo)
            while i < len(lines):
                mo = re.match(r"^\s*(\d+)[.)]\s+(.*)$", lines[i])
                mu = re.match(r"^\s*[-*]\s+(.*)$", lines[i])
                if ordered and mo:
                    p = doc.add_paragraph()
                    p.paragraph_format.left_indent = Cm(0.75)
                    p.paragraph_format.first_line_indent = Cm(-0.55)
                    _set_font(p.add_run(mo.group(1) + ". "), BODY_FONT, BODY_PT)
                    inline(p, mo.group(2))
                elif (not ordered) and mu:
                    p = doc.add_paragraph()
                    p.paragraph_format.left_indent = Cm(0.75)
                    p.paragraph_format.first_line_indent = Cm(-0.55)
                    _set_font(p.add_run("· "), BODY_FONT, BODY_PT)
                    inline(p, mu.group(1))
                else:
                    break
                p.paragraph_format.space_after = Pt(1.5)
                p.paragraph_format.line_spacing = LINE
                i += 1
            continue
        buf = [strip]
        i += 1
        while i < len(lines):
            nxt = lines[i]
            if (not nxt.strip() or nxt.strip().startswith(("#", "|", ">", "```"))
                    or re.match(r"^\s*[-*]\s+", nxt) or re.match(r"^\s*\d+[.)]\s+", nxt)):
                break
            buf.append(nxt.strip())
            i += 1
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3)
        inline(p, " ".join(buf))
    doc.save(docx_path)
    return docx_path


def to_pdf(docx_path):
    out = os.path.splitext(docx_path)[0] + ".pdf"
    if os.path.exists(out):
        os.remove(out)
    try:
        import win32com.client as win32
        word = win32.gencache.EnsureDispatch("Word.Application")
        word.Visible = False
        try:
            d = word.Documents.Open(os.path.abspath(docx_path), ReadOnly=True)
            d.ExportAsFixedFormat(os.path.abspath(out), 17)
            d.Close(False)
        finally:
            word.Quit()
        if os.path.isfile(out):
            return out
    except Exception:   # noqa: BLE001
        pass
    try:
        import subprocess
        soff = r"C:\Program Files\LibreOffice\program\soffice.exe"
        if os.path.isfile(soff):
            subprocess.run([soff, "--headless", "--convert-to", "pdf", "--outdir",
                            os.path.dirname(os.path.abspath(docx_path)), os.path.abspath(docx_path)],
                           check=True, timeout=300)
            if os.path.isfile(out):
                return out
    except Exception:   # noqa: BLE001
        pass
    return None


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = argv[1:] or ["docs/使用手册.md", "docs/安装指南.md"]
    ok = 0
    for md in args:
        if not os.path.isfile(md):
            print("skip (missing): " + md)
            continue
        dx = os.path.splitext(md)[0] + ".docx"
        convert(md, dx)
        print("Word  -> " + dx)
        print("PDF   -> " + (to_pdf(dx) or "(not generated)"))
        ok += 1
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
