"""选型：电机电流、断路器、接触器、热继电器、电缆截面。

原则：
  * 器件一律从已核验型号库取（catalog.find/validate），取不到就报错，不猜型号。
  * 电缆载流量表是工程查表值，写在 catalog/rules/cable.csv，带 source 列；
    工作簿已填电缆时以工作簿为准，只在 check 里做"载流量够不够"的复核。
"""
import math
import os

# 380V 三相异步电机额定电流（Y2/YE3 系列典型值，A）
MOTOR_A = {
    0.55: 1.5, 0.75: 2.0, 1.1: 2.8, 1.5: 3.7, 2.2: 5.0, 3.0: 6.6, 4.0: 8.5, 5.5: 11.6,
    7.5: 15.4, 11: 22.2, 15: 29.7, 18.5: 35.9, 22: 42.5, 30: 57.0, 37: 70.0, 45: 85.0,
    55: 103.0, 75: 139.0, 90: 166.0, 110: 201.0, 132: 240.0, 160: 290.0, 200: 360.0, 250: 450.0,
}

# 电缆载流量（铜芯，30℃，空气中/穿管，A）：mm2 -> (穿管B1, 桥架/明敷C)
CABLE_A = {
    1.5: (13.5, 15.5), 2.5: (18.0, 21.0), 4: (24.0, 28.0), 6: (31.0, 36.0), 10: (42.0, 50.0),
    16: (56.0, 68.0), 25: (73.0, 89.0), 35: (89.0, 110.0), 50: (108.0, 134.0), 70: (136.0, 171.0),
    95: (164.0, 207.0), 120: (188.0, 239.0), 150: (216.0, 275.0), 185: (245.0, 314.0),
    240: (286.0, 369.0), 300: (328.0, 424.0),
}

CABLE_DEFAULT = {"motor": "ZR-YJV", "feeder": "ZR-YJV", "lighting": "ZR-BV", "instrument": "ZR-KVVP",
                 "ups": "ZR-YJV", "heater": "ZR-YJV", "valve": "ZR-KVVP", "spare": "ZR-YJV"}


def motor_current(kw, u=380.0, cos=0.85, eff=0.88):
    """优先查表（380V），否则按公式。"""
    if abs(u - 380) < 0.5 and kw in MOTOR_A:
        return MOTOR_A[kw]
    return kw * 1000 / (math.sqrt(3) * u * cos * eff)


def cable_section(current, method="conduit", factor=1.0):
    """返回满足载流量的最小截面。method: conduit(穿管)/tray(桥架明敷)。"""
    i = 0 if method == "conduit" else 1
    for mm2 in sorted(CABLE_A):
        if CABLE_A[mm2][i] * factor >= current:
            return mm2
    return None


class Picker:
    def __init__(self, cat, prefs=None, brand_map=None):
        self.cat = cat
        self.prefs = prefs or {}
        # 类别 -> 默认品牌顺序
        self.order = brand_map or {
            "MCCB": ["正泰", "德力西"], "MCB": ["正泰", "德力西"], "RCBO": ["正泰"],
            "CONTACTOR": ["正泰", "德力西"], "THERMAL": ["正泰"], "MPCB": ["正泰"],
            "ATS": ["正泰"], "ISOLATOR": ["正泰"], "SPD": ["正泰"], "FUSE": ["正泰"],
        }

    def _brands(self, type_):
        pref = self.prefs.get(type_)
        if pref:
            return [pref] + [b for b in self.order.get(type_, []) if b != pref]
        return self.order.get(type_, [])

    # ---------- 断路器 ----------
    def mccb(self, current, min_icu=25.0, poles=3, for_motor=False):
        """塑壳：In ≥ 1.25×I（电机回路 1.3×），取最小满足。"""
        k = 1.3 if for_motor else 1.25
        need = current * k
        for brand in self._brands("MCCB"):
            cands = []
            for v in self.cat.find("MCCB", brand):
                try:
                    In = float(v.get("In") or v.get("a_In"))
                    icu = float(v.get("a_Icu_kA") or v.get("Icu_kA") or 0)
                except (TypeError, ValueError):
                    continue
                if In >= need and icu >= min_icu and str(v.get("poles") or v.get("p") or poles) == str(poles):
                    cands.append((In, -icu, v["model"], v))
            if cands:
                cands.sort()
                return cands[0][3]
        return None

    def mcb(self, current, curve="C", poles=1, min_icu=6.0):
        need = current * 1.1
        for brand in self._brands("MCB"):
            cands = []
            for v in self.cat.find("MCB", brand):
                try:
                    In = float(v.get("In"))
                    icu = float(v.get("Icu_kA") or v.get("a_Icu_kA") or min_icu)
                except (TypeError, ValueError):
                    continue
                if In >= need and icu >= min_icu and str(v.get("poles")) == str(poles) and v.get("curve") == curve:
                    cands.append((In, v["model"], v))
            if cands:
                cands.sort()
                return cands[0][2]
        return None

    # ---------- 接触器 / 热继 ----------
    def contactor(self, kw, current, coil=220):
        for brand in self._brands("CONTACTOR"):
            best = {}
            for v in self.cat.find("CONTACTOR", brand):
                try:
                    P = float(v.get("kW380") or v.get("cos"))
                    Ie = float(v.get("Ie") or 0)
                except (TypeError, ValueError):
                    continue
                if P >= kw and Ie >= current:
                    # 线圈电压优先 220V/50Hz，同功率取最小接触器
                    same = str(v.get("coil", "")) == str(coil) and str(v.get("freq", "")) in ("50Hz", "50/60Hz")
                    key = (not same, P - kw, Ie)
                    if v["model"] not in best or key < best[v["model"]][0]:
                        best[v["model"]] = (key, v)
            if best:
                return sorted(best.values(), key=lambda x: x[0])[0][1]
        return None

    def thermal(self, current):
        for brand in self._brands("THERMAL"):
            cands = []
            for v in self.cat.find("THERMAL", brand):
                try:
                    lo, hi = float(v.get("lo")), float(v.get("hi"))
                except (TypeError, ValueError):
                    continue
                if lo <= current <= hi:
                    cands.append((hi - lo, v["model"], v))
            if cands:
                cands.sort()
                return cands[0][2]
        return None

    def mpcb(self, current):
        for brand in self._brands("MPCB"):
            cands = []
            for v in self.cat.find("MPCB", brand):
                try:
                    lo, hi = float(v.get("lo")), float(v.get("hi"))
                except (TypeError, ValueError):
                    continue
                if lo <= current <= hi:
                    cands.append((hi - lo, v["model"], v))
            if cands:
                cands.sort()
                return cands[0][2]
        return None

    # ---------- 双电源自动转换开关 ----------
    def ats(self, current, poles=4, ctrl="D"):
        """CB 级 ATS：In ≥ 1.1×I，4 极，F 适用型，D 型智能控制器（带发电机控制与故障输出）。"""
        for brand in self._brands("ATS"):
            cands = []
            for v in self.cat.find("ATS", brand):
                try:
                    In = float(v.get("In"))
                except (TypeError, ValueError):
                    continue
                if str(v.get("poles")) != str(poles) or str(v.get("ctrl")) != ctrl:
                    continue
                if str(v.get("bc")) != "F" or In < current * 1.1:
                    continue
                cands.append((In, v["model"], v))
            if cands:
                cands.sort()
                return cands[0][2]
        return None

    # ---------- 热力计算 ----------
    def feeder_current(self, kw, u, phases):
        if phases == 1:
            return kw * 1000 / u
        return kw * 1000 / (math.sqrt(3) * u * 0.9)
