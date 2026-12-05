"""把设计工作簿"落实"成可出图、可采购的回路清单：每个回路选定品牌型号并分配位号。

任何一步选不出来（型号库无合适条目 / 锁定型号校验不过）都进 problems，build 直接失败。
"""
import math
from .select import Picker, motor_current, cable_section, CABLE_DEFAULT, CABLE_A


def _f(v, d=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


class RC(dict):
    """已落实的回路。"""

    @property
    def tag(self):
        return self["tag"]


def _tag(n, prefix):
    return f"-{prefix}{n}"


def resolve(design, cat, prefs=None, brand_map=None):
    pick = Picker(cat, prefs, brand_map)
    problems, notes = [], []
    out = []
    by_cab = {}
    for cab in design.cabinets:
        by_cab[str(cab["cabinet"])] = {"cab": cab, "circuits": [], "feeders": []}

    # 锁定型号先做校验（含 PLC / 电源）
    locked = {}
    for o in design.overrides:
        m = str(o.get("model") or "").strip()
        if not m:
            continue
        ok, v, why = cat.validate(m, o.get("brand") or None)
        if not ok:
            problems.append(f"锁定型号校验不过：{o.get('cabinet')}/{o.get('tag')} {o.get('brand')} {m} —— {why}")
        else:
            locked[(str(o.get("cabinet") or ""), str(o.get("circuit") or ""), str(o.get("tag") or ""))] = (v, why)
            locked[(str(o.get("cabinet") or ""), str(o.get("circuit") or ""), str(o.get("kind") or ""))] = (v, why)

    # 电源表：切换行（每柜至多一行）落实 ATS 与两路进线断路器
    ats_rows = {}
    for p in design.powers:
        if str(p.get("role") or "").strip() in ("切换", "ATS", "双电源"):
            ats_rows[str(p.get("cabinet") or "")] = p

    for cab_no, box in by_cab.items():
        cab = box["cab"]
        u = _f(cab.get("u_in"), 380)
        # 双电源自动切换（CB 级 ATS）：4 极、D 型控制器；两路进线各设 4 极断路器
        pr = ats_rows.get(cab_no)
        if pr:
            i_ats = _f(pr.get("in_a"))
            a = pick.ats(i_ats, poles=4, ctrl="D") if i_ats else None
            if a is None:
                problems.append(f"{cab_no} 双电源切换：{i_ats or '?'}A 找不到合适 ATS（型号库）")
            qf = pick.mccb(i_ats, min_icu=35.0, poles=4, for_motor=False) if i_ats else None
            if qf is None:
                problems.append(f"{cab_no} 双电源切换：{i_ats or '?'}A 找不到 4 极进线断路器")
            box["ats"] = {
                "id": pr.get("id") or "-ATS1", "model": (a or {}).get("model", ""),
                "brand": (a or {}).get("brand", ""), "in_a": i_ats,
                "poles": 4, "u": _f(pr.get("in"), u),
                "ats_in": (a or {}).get("In"),
                "src1": "常用电源（市电）" if not pr.get("note") else str(pr.get("note")).split("/")[0],
                "src2": "备用电源",
                "qf_model": (qf or {}).get("model", ""), "qf2_model": (qf or {}).get("model", ""),
                "variant": a,
            }
        # 进线
        cap = _f(cab.get("cap_kw"))
        if cap:
            i_in = pick.feeder_current(cap, u, 3)
            br = pick.mccb(i_in, min_icu=35.0, poles=3, for_motor=False)
            if br is None:
                problems.append(f"{cab_no} 进线 {cap}kW 找不到合适塑壳断路器")
            else:
                box["feeders"].append({"tag": "-QF0", "role": "incoming", "name": "进线总开关",
                                       "model": br["model"], "brand": br["brand"], "spec": br.get("spec", ""),
                                       "in_a": i_in, "variant": br, "source": br.get("source")})
        n = 0
        for c in design.circuits_of(cab_no):
            n += 1
            r = RC(c)
            r["cabinet"] = cab_no
            r["idx"] = n
            r["tag"] = str(c.get("no") or n)
            kind = c.get("kind") or "feeder"
            r["kind"] = kind
            kw = _f(c.get("kw"))
            uc = _f(c.get("u"), u)
            start0 = str(c.get("start") or "")
            if (kind == "motor" or start0 == "VALVE") and kw:
                cur = motor_current(kw, uc)
                r["in_a"] = round(cur, 1)
                r["tag_motor"] = f"{cab_no}-M{n}"
                r["tag_km"] = f"{cab_no}-KM{n}"
                r["tag_fr"] = f"{cab_no}-FR{n}"
                r["tag_qf"] = f"{cab_no}-QF{n}"
                start = c.get("start") or "DOL"
                r["start"] = start
                # 断路器
                key = (cab_no, str(c.get("no")), "-QF")
                if key in locked:
                    r["breaker"] = locked[key][0]
                else:
                    r["breaker"] = pick.mccb(cur, min_icu=25.0, poles=3, for_motor=True) or pick.mcb(cur * 1.6, "D", 3)
                # 接触器 / 热继
                if start in ("DOL", "YD", "SOFT", "REV", "VALVE"):
                    r["contactor"] = pick.contactor(kw, cur)
                if start in ("DOL", "YD", "SOFT", "REV", "VALVE") and not c.get("speed"):
                    r["thermal"] = pick.thermal(cur)
                if start in ("REV", "VALVE"):
                    r["contactor_rev"] = pick.contactor(kw, cur)
                if start == "2SPD":
                    low = _f(c.get("kw_low"), kw)
                    high = _f(c.get("kw_high"), kw)
                    r["contactor"] = pick.contactor(low, motor_current(low, uc))
                    r["contactor_high"] = pick.contactor(high, motor_current(high, uc))
                    r["thermal"] = pick.thermal(motor_current(low, uc))
                if start == "YD":
                    r["contactor_star"] = pick.contactor(kw / 3 * 2, cur / math.sqrt(3))
                if start == "VFD":
                    r["vfd_kw"] = kw
                if not r.get("breaker"):
                    problems.append(f"{cab_no}/{c.get('no')} {kw}kW 无可用断路器（型号库）")
                if start in ("DOL", "REV", "VALVE", "2SPD") and not r.get("contactor"):
                    problems.append(f"{cab_no}/{c.get('no')} {kw}kW 无可用接触器（型号库）")
                if start in ("REV", "VALVE", "2SPD") and not (r.get("contactor_rev") or r.get("contactor_high")):
                    problems.append(f"{cab_no}/{c.get('no')} {kw}kW 第二台接触器选不出（型号库）")
            else:
                cur = pick.feeder_current(kw, uc, int(c.get("phases") or 3)) if kw else None
                r["in_a"] = round(cur, 1) if cur else None
                r["tag_qf"] = f"{cab_no}-QF{n}"
                if cur:
                    r["breaker"] = pick.mccb(cur, poles=int(c.get("phases") or 3)) or pick.mcb(cur)
                    if not r.get("breaker"):
                        problems.append(f"{cab_no}/{c.get('no')} {kw}kW 馈电回路无可用断路器")
            # 电缆
            cm = c.get("cable_model") or CABLE_DEFAULT.get(kind, "ZR-YJV")
            mm2 = c.get("cable_mm2")
            if not mm2 and r.get("in_a"):
                mm2 = cable_section(r["in_a"] * 1.1, "conduit")
                r["cable_suggested"] = True
            r["cable_model"] = cm
            r["cable_mm2"] = mm2
            box["circuits"].append(r)
            out.append(r)
    return {"cabinets": by_cab, "circuits": out, "problems": problems, "notes": notes}

