"""设计数据工作簿：项目/柜体/回路/PLC/IO/电缆/电源/器件锁定。

工作簿是唯一的设计输入。图纸与 BOM 全部由它派生，人工不得再改 DXF。
读取 xlsx（推荐，带说明页）或同名 CSV 目录；列名支持中英文别名。

硬规矩：
  * 缺项的单元格留空，由 check 报"缺参"，绝不在图上打印"待确认/TBD"。
  * 型号必须走 catalog.validate；工作簿里写的型号只是"锁定请求"，校验不过即失败。
"""
import csv
import datetime
import os

SHEETS = {
    "项目": [
        ("项目名称", "project", "顾桥煤矿（中央区）低浓瓦斯发电站改造项目"),
        ("子项名称", "subproject", "热工控制系统"),
        ("套图名称", "drawing_set", "电气施工图"),
        ("图号前缀", "drawing_prefix", "S7567G-K0201"),
        ("设计单位", "company", ""),
        ("设计阶段", "stage", "施工图"),
        ("日期", "date", ""),
        ("比例", "scale", "1:100"),
        ("图幅", "paper", "A3"),
        ("版本", "rev", "A"),
    ],
    "柜体": [
        ("柜号", "cabinet", "K1"), ("柜名", "name", "低压配电柜"), ("柜型", "kind", "GGD"),
        ("宽mm", "w", 800), ("高mm", "h", 2200), ("深mm", "d", 600),
        ("防护等级", "ip", "IP30"), ("防爆标志", "ex", ""), ("安装地点", "location", ""),
        ("进线电压V", "u_in", 380), ("进线相数", "phases", 3), ("进线容量kW", "cap_kw", 100),
        ("备用回路数", "spare", 2),
    ],
    "回路": [
        ("柜号", "cabinet", "K1"), ("回路号", "no", "1"), ("回路名称", "name", "1#泵"),
        ("负荷类型", "kind", "motor"), ("功率kW", "kw", 7.5), ("电压V", "u", 380), ("相数", "phases", 3),
        ("启动方式", "start", "DOL"), ("调速", "speed", ""), ("控制电压V", "u_ctrl", 220),
        ("低速功率kW", "kw_low", ""), ("高速功率kW", "kw_high", ""),
        ("就地/远程", "mode", "remote"), ("电缆型号", "cable_model", ""), ("电缆截面mm2", "cable_mm2", ""),
        ("备注", "note", ""),
    ],
    "PLC配置": [
        ("站号", "station", "S1"), ("站名", "station_name", "主站"), ("机架", "rack", 0), ("槽位", "slot", 1),
        ("类别", "kind", "CPU"), ("品牌", "brand", ""), ("型号", "model", ""), ("数量", "qty", 1), ("备注", "note", ""),
    ],
    "IO点表": [
        ("站号", "station", "S1"), ("地址", "addr", "I0.0"), ("位号", "tag", ""), ("说明", "desc", ""),
        ("信号类型", "sig", "DI"), ("量程", "range", ""), ("端子号", "term", ""), ("电缆编号", "cable", ""),
        ("备注", "note", ""),
    ],
    "电缆": [
        ("编号", "id", "W1"), ("起点", "src", ""), ("终点", "dst", ""), ("型号", "model", "ZR-YJV"),
        ("芯数×截面", "spec", ""), ("长度m", "len", ""), ("敷设方式", "lay", ""), ("备注", "note", ""),
    ],
    "电源": [
        ("柜号", "cabinet", "K1"), ("电源编号", "id", "UPS1"), ("类型", "kind", "UPS"),
        ("品牌", "brand", ""), ("型号", "model", ""), ("容量VA", "va", ""), ("输入", "in", "220VAC"),
        ("输出", "out", "220VAC"), ("备用时间min", "backup_min", ""),
        ("计算电流A", "in_a", ""), ("电源角色", "role", ""), ("备注", "note", ""),
    ],
    "器件锁定": [
        ("柜号", "cabinet", ""), ("回路号", "circuit", ""), ("位号", "tag", ""), ("类别", "kind", ""),
        ("品牌", "brand", ""), ("型号", "model", ""), ("数量", "qty", 1), ("备注", "note", ""),
    ],
}

KIND_ALIAS = {
    "motor": "motor", "电机": "motor", "电动机": "motor", "泵": "motor", "风机": "motor",
    "feeder": "feeder", "馈电": "feeder", "配电": "feeder", "出线": "feeder",
    "lighting": "lighting", "照明": "lighting", "照明箱": "lighting",
    "spare": "spare", "备用": "spare",
    "instrument": "instrument", "仪表": "instrument", "仪表电源": "instrument",
    "ups": "ups", "UPS": "ups", "UPS出线": "ups",
    "heater": "heater", "加热": "heater", "伴热": "heater",
    "valve": "valve", "电动阀": "valve", "阀门": "valve",
    "fan": "motor",
}
START_ALIAS = {
    "DOL": "DOL", "dol": "DOL", "直接启动": "DOL", "直启": "DOL", "全压": "DOL",
    "Y-Δ": "YD", "YΔ": "YD", "星三角": "YD", "Y/Δ": "YD",
    "VFD": "VFD", "变频": "VFD", "变频器": "VFD",
    "SOFT": "SOFT", "软起": "SOFT", "软启动": "SOFT", "软起动": "SOFT",
    "REV": "REV", "正反转": "REV", "可逆": "REV", "正向/反向": "REV",
    "2SPD": "2SPD", "双速": "2SPD", "双速电机": "2SPD",
    "VALVE": "VALVE", "电动阀": "VALVE", "电动阀门": "VALVE", "阀门电动": "VALVE",
}


def _num(v, cast=float):
    if v is None or v == "":
        return None
    try:
        f = float(str(v).strip())
        return int(f) if cast is int and f.is_integer() else f
    except ValueError:
        return v


class Project(dict):
    pass


class Design:
    """整套图的设计输入。"""

    def __init__(self):
        self.project = Project()
        self.cabinets = []
        self.circuits = []
        self.plc = []
        self.io = []
        self.cables = []
        self.powers = []
        self.overrides = []
        self.brands = {}
        self.warnings = []

    # ---------- 便捷查询 ----------
    def cabinet(self, no):
        for c in self.cabinets:
            if str(c.get("cabinet")) == str(no):
                return c
        return None

    def circuits_of(self, cab):
        return [c for c in self.circuits if str(c.get("cabinet")) == str(cab)]

    def io_of(self, station):
        return [p for p in self.io if str(p.get("station")) == str(station)]

    def plc_of(self, station):
        return [p for p in self.plc if str(p.get("station")) == str(station)]

    def stations(self):
        out = []
        for p in self.plc:
            s = str(p.get("station"))
            if s and s not in out:
                out.append(s)
        return out

    # ---------- 校验 ----------
    def validate(self):
        errs, warns = [], []
        for k in ("project",):
            if not self.project.get("project"):
                errs.append("项目.项目名称 为空")
            if not self.project.get("drawing_prefix"):
                errs.append("项目.图号前缀 为空")
        if not self.cabinets:
            errs.append("柜体表为空")
        seen = set()
        for c in self.cabinets:
            no = str(c.get("cabinet") or "")
            if not no:
                errs.append("柜体表存在空柜号")
            elif no in seen:
                errs.append(f"柜号重复：{no}")
            seen.add(no)
            if not c.get("kind"):
                errs.append(f"{no} 未填柜型")
        cno = set()
        for c in self.circuits:
            cab = str(c.get("cabinet") or "")
            if cab not in seen:
                errs.append(f"回路 {c.get('no')} 指向不存在的柜号 {cab}")
            key = (cab, str(c.get("no")))
            if key in cno:
                errs.append(f"回路号重复：{cab}/{c.get('no')}")
            cno.add(key)
            k = str(c.get("kind") or "").strip()
            if k in KIND_ALIAS:
                c["kind"] = KIND_ALIAS[k]
            st = str(c.get("start") or "")
            if st:
                c["start"] = START_ALIAS.get(st, st)
                if c["start"] not in ("DOL", "YD", "VFD", "SOFT", "REV", "2SPD", "VALVE"):
                    errs.append(f"{cab}/{c.get('no')} 未知启动方式 {st}")
            if c.get("kind") == "motor" or c.get("start") == "VALVE":
                if not c.get("kw"):
                    errs.append(f"{cab}/{c.get('no')} 电机/阀门回路缺功率")
                if not st:
                    c["start"] = "DOL"
        for p in self.plc:
            if not p.get("model"):
                errs.append(f"PLC配置 {p.get('station')}/槽{p.get('slot')} 缺型号")
        # 电源表：切换行须有额定电流，才能选 ATS 与进线断路器
        seen_ats = set()
        for p in self.powers:
            cab = str(p.get("cabinet") or "")
            if cab and cab not in seen:
                warns.append(f"电源表柜号 {cab} 不在柜体表中")
            role = str(p.get("role") or "").strip()
            if role in ("切换", "ATS", "双电源"):
                key = (cab, str(p.get("id") or ""))
                if key in seen_ats:
                    errs.append(f"{cab} 电源表切换行重复：{p.get('id')}")
                seen_ats.add(key)
                if not _num(p.get("in_a")):
                    errs.append(f"{cab}/{p.get('id')} 切换装置缺计算电流（电源表“计算电流A”）")
        for cab in self.cabinets:
            no = str(cab.get("cabinet") or "")
            n_ats = sum(1 for p in self.powers
                        if str(p.get("cabinet") or "") == no
                        and str(p.get("role") or "").strip() in ("切换", "ATS", "双电源"))
            if n_ats > 1:
                errs.append(f"{no} 电源表切换行多于一行（每柜至多一台 ATS）")
        return errs, warns

    # ---------- 读 ----------
    @classmethod
    def from_xlsx(cls, path):
        from openpyxl import load_workbook
        wb = load_workbook(path, data_only=True)
        d = cls()
        for sheet, cols in SHEETS.items():
            if sheet not in wb.sheetnames:
                continue
            ws = wb[sheet]
            rows = list(ws.iter_rows(values_only=True))
            if sheet == "项目":
                keyed = {}
                for r in rows:
                    if not r or r[0] is None:
                        continue
                    k = str(r[0]).strip()
                    keyed[k] = r[1] if len(r) > 1 else None
                for cn, en, _ in cols:
                    if cn in keyed:
                        d.project[en] = keyed[cn]
                continue
            if not rows:
                continue
            head = [str(x).strip() if x is not None else "" for x in rows[0]]
            idx = {}
            for cn, en, _ in cols:
                if cn in head:
                    idx[en] = head.index(cn)
            for r in rows[1:]:
                if r is None or all(x in (None, "") for x in r):
                    continue
                rec = {}
                for en, i in idx.items():
                    v = r[i] if i < len(r) else None
                    rec[en] = v.strip() if isinstance(v, str) else v
                if sheet == "柜体":
                    d.cabinets.append(rec)
                elif sheet == "回路":
                    d.circuits.append(rec)
                elif sheet == "PLC配置":
                    d.plc.append(rec)
                elif sheet == "IO点表":
                    d.io.append(rec)
                elif sheet == "电缆":
                    d.cables.append(rec)
                elif sheet == "电源":
                    d.powers.append(rec)
                elif sheet == "器件锁定":
                    d.overrides.append(rec)
        d._fill_defaults()
        return d

    @classmethod
    def from_csv_dir(cls, folder):
        d = cls()
        for sheet, cols in SHEETS.items():
            p = os.path.join(folder, sheet + ".csv")
            if not os.path.isfile(p):
                continue
            with open(p, encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            if sheet == "项目":
                for r in rows:
                    for cn, en, _ in cols:
                        if cn in r:
                            d.project[en] = r[cn]
                continue
            for r in rows:
                clean = {k: (v.strip() if isinstance(v, str) else v) for k, v in r.items()}
                getattr(d, {"柜体": "cabinets", "回路": "circuits", "PLC配置": "plc", "IO点表": "io",
                            "电缆": "cables", "电源": "powers", "器件锁定": "overrides"}[sheet]).append(clean)
        d._fill_defaults()
        return d

    def _fill_defaults(self):
        today = datetime.date.today()
        self.project.setdefault("date", f"{today.year}年{today.month:02d}月")
        self.project.setdefault("paper", "A3")
        self.project.setdefault("scale", "1:100")
        self.project.setdefault("rev", "A")
        for c in self.cabinets:
            c["w"] = _num(c.get("w"), int) or 800
            c["h"] = _num(c.get("h"), int) or 2200
            c["d"] = _num(c.get("d"), int) or 600
            c["u_in"] = _num(c.get("u_in"), int) or 380
            c["phases"] = _num(c.get("phases"), int) or 3
        for c in self.circuits:
            c["kw"] = _num(c.get("kw"))
            for kk in ("kw_low", "kw_high"):
                if c.get(kk) not in (None, ""):
                    c[kk] = _num(c.get(kk))
            c["u"] = _num(c.get("u"), int) or 380
            c["u_ctrl"] = _num(c.get("u_ctrl"), int) or 220
            c["phases"] = _num(c.get("phases"), int) or (3 if c.get("kind") == "motor" else 3)
            if c.get("cable_mm2") not in (None, ""):
                c["cable_mm2"] = _num(c.get("cable_mm2"))
            if not c.get("kind"):
                c["kind"] = "motor" if c.get("kw") else "feeder"

    # ---------- 写模板 ----------
    @classmethod
    def template(cls, path, with_example=True):
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
        wb = Workbook()
        wb.remove(wb.active)
        hdr_fill = PatternFill("solid", fgColor="D9E2F3")
        for sheet, cols in SHEETS.items():
            ws = wb.create_sheet(sheet)
            if sheet == "项目":
                ws.append(["项", "值", "说明"])
                for cn, en, ex in cols:
                    ws.append([cn, (ex if with_example else ""), ex])
            else:
                ws.append([c[0] for c in cols])
                if with_example:
                    ws.append([c[2] for c in cols])
            for j, c in enumerate(cols, 1):
                ws.cell(row=1, column=j).font = Font(bold=True)
                ws.cell(row=1, column=j).fill = hdr_fill
                ws.cell(row=1, column=j).alignment = Alignment(horizontal="center", vertical="center")
                ws.column_dimensions[get_column_letter(j)].width = max(10, min(28, len(c[0]) * 2 + 6))
            if sheet != "项目":
                ws.freeze_panes = "A2"
        guide = wb.create_sheet("填写说明")
        lines = [
            ("kcylp 电气施工图 设计输入工作簿", ""),
            ("", ""),
            ("1. 一个工程一份工作簿；柜体、回路、PLC、IO、电缆、电源逐条填。", ""),
            ("2. 型号一律填厂家完整订货型号（如 CDM3S-250S/3300 250A）。", ""),
            ("3. 不确定的型号留空，由程序按品牌偏好从已核验型号库选型；选不到会报错，不会编造。", ""),
            ("4. 缺参数留空，图上不会出现“待确认”字样；不合格不入图。", ""),
            ("5. 回路号在同一柜内唯一；负荷类型：motor/feeder/lighting/spare/instrument/ups/heater/valve。", ""),
            ("6. 启动方式：DOL（直接）/ YD（星三角）/ VFD（变频）/ SOFT（软起）/ REV（正反转）/ 2SPD（双速）/ VALVE（电动阀）。", ""),
            ("6a. 双速回路另填低速/高速功率（回路表“低速功率kW/高速功率kW”两列，未填按功率kW）。", ""),
            ("7. 防爆场所必须填防爆标志（如 Ex d IIB T4 Gb）与安装地点，程序会校核煤安证。", ""),
            ("8. 双电源切换：在“电源”表增加一行，电源角色填“切换”、类型填 ATS、计算电流A 必填，"
             "型号可留空由程序从已核验型号库选型；一柜至多一行。填好后自动多出一张双电源切换原理图。", ""),
            ("9. 改动工作簿后重跑生成即可，不要手工改 DXF。", ""),
        ]
        for a, b in lines:
            guide.append([a, b])
        guide.column_dimensions["A"].width = 100
        wb.save(path)
        return path


def load(path):
    """按扩展名读取：.xlsx/.xlsm 或 CSV 目录。"""
    if os.path.isdir(path):
        return Design.from_csv_dir(path)
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        return Design.from_xlsx(path)
    if ext == ".csv":
        return Design.from_csv_dir(os.path.dirname(os.path.abspath(path)))
    raise ValueError(f"不支持的输入：{path}")
