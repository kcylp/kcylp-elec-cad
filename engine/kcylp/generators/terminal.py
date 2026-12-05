"""端子排图 —— 按设计院习惯：

  * 按信号类别分段：数字量输入、数字量输出、模拟量、通信、备用；
    每段一个端子号区间，段首注明段名与端子型号；
  * 每行：端子号（-X1:n）、位号、信号说明、内侧去向（至 PLC 地址）、外侧电缆号；
  * PE 与屏蔽接地端子单独一节；
  * 备注注明端子型号、跨接片、标记条与导线截面。
"""

SEG = {"DI": "数字量输入", "DO": "数字量输出", "AI": "模拟量输入", "AO": "模拟量输出",
       "AQ": "模拟量输出", "RTD": "热电阻输入", "TC": "热电偶输入", "COM": "通信"}
ORDER = ["DI", "DO", "AI", "AO", "AQ", "RTD", "TC", "COM"]


def _rows_for(design, cab=None):
    rows = []
    for p in design.io:
        if cab and str(p.get("cabinet") or cab) not in ("", str(cab)):
            continue
        rows.append(dict(term=str(p.get("term") or ""), tag=p.get("tag") or "", desc=p.get("desc") or "",
                         cable=p.get("cable") or "", sig=str(p.get("sig") or "").upper(),
                         addr=p.get("addr") or "", rng=p.get("range") or ""))
    return rows


def draw_terminals(s, design, cab, page=(1, 1)):
    rows = _rows_for(design, cab.get("cabinet"))
    if not rows:
        return None
    s.draw_frame({"company": "", "project": "", "subproject": "", "drawing_set": "",
                  "title": f"{cab.get('name') or ''} 端子排图", "drawing_no": "", "stage": "",
                  "scale": "—", "date": "", "page": page[0], "pages": page[1]})
    x0, y0, x1, y1 = s.area
    s.text_fit(f"{cab.get('name') or ''} 端子排图", (x0 + 6, y1 - 9), x1 - x0 - 18, "title", "ML", bold=True)
    s.text(f"柜号 {cab.get('cabinet')}    端子型号 UK-2.5B/UK-6N    标记条 白色", (x0 + 6, y1 - 15), "small", "ML")

    # ---- 按信号类型分段，段内按端子号排序 ----
    def tno(r):
        try:
            return int(str(r["term"]).split(":")[-1])
        except (ValueError, IndexError):
            return 10 ** 6
    segs = []
    for k in ORDER:
        rs = [r for r in rows if r["sig"] == k]
        if rs:
            segs.append((SEG.get(k, k), sorted(rs, key=tno)))
    other = [r for r in rows if r["sig"] not in ORDER]
    if other:
        segs.append(("其他", sorted(other, key=tno)))
    # 端子号缺失时按顺序补
    n = 1
    for _, rs in segs:
        for r in rs:
            if not r["term"]:
                r["term"] = f"-X1:{n}"
            n += 1

    cols = [("端子号", 24), ("位号", 26), ("信号说明", 74), ("规格/量程", 34), ("内侧去向", 32), ("外侧电缆", 22)]
    tot_w = sum(w for _, w in cols)
    x = x0 + 6
    y = y1 - 24
    rh = 6.2
    for name, rs in segs:
        if y - rh * (len(rs) + 3) < y0 + 40:
            s.text("（端子较多，其余见分册）", (x, y - 4), "small", "ML")
            break
        s.text(f"{name}（{len(rs)} 个端子）", (x, y - 1.0), "heading", "BL")
        y -= 4.0
        tab = []
        for r in rs:
            tab.append([r["term"], r["tag"], r["desc"], r["rng"], r["addr"], r["cable"]])
        y = s.table(x, y, cols, tab, rh=rh) - 7.5

    # ---- PE / 屏蔽 ----
    yy = y - 4.0
    if yy > y0 + 22:
        s.text("PE 与屏蔽接地", (x, yy), "heading", "ML")
        yy -= 5.6
        notes = [
            "1. 柜内设 PE 保护铜排（不小于 16mm2），端子排 PE 端子单独成段，与柜体、门、安装板可靠连接。",
            "2. 模拟量屏蔽层在柜内经屏蔽接地端子单端接地，现场端悬空；屏蔽层不得兼作信号回路。",
        ]
        for t2 in notes:
            yy = s.mtext(t2, (x + 1, yy), x1 - 14 - x, "note", h=2.2, pitch=1.45) - 0.6
    return s
