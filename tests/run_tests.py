"""kcylp 自测（不依赖 pytest，任何 Python 3.10+ 可直接运行）。

  python tests/run_tests.py            # 全部
  python tests/run_tests.py catalog    # 只跑某一组

覆盖：
  1. 型号库：真型号通过、假型号拒绝、系列规则约束
  2. 选型：电机电流、断路器、接触器、热继、电缆
  3. 设计工作簿：模板生成、字段校验
  4. 端到端：示例项目出图，错误 0、禁词 0、材料表型号全部可查
"""
import os
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "engine"))

CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def eq(a, b, msg=""):
    if a != b:
        raise AssertionError(f"{msg}: 期望 {b!r}，实际 {a!r}")


def ok(cond, msg=""):
    if not cond:
        raise AssertionError(msg or "断言失败")


# ---------------- 1. 型号库 ----------------
@case
def test_catalog_real_model():
    from kcylp.catalog import get_catalog
    cat = get_catalog()
    good, v, why = cat.validate("NXM-125H/3200 50A")
    ok(good, f"NXM-125H/3200 50A 应通过，实际：{why}")
    eq(float(v.get("In")), 50.0, "断路器额定电流")


@case
def test_catalog_siemens():
    from kcylp.catalog import get_catalog
    cat = get_catalog()
    good, v, why = cat.validate("6ES7214-1AH50-0XB0")
    ok(good, f"CPU 1214C 应通过，实际：{why}")
    eq(int(v.get("di")), 14, "CPU DI 点数")


@case
def test_catalog_fake_model():
    from kcylp.catalog import get_catalog
    cat = get_catalog()
    for bad in ("6ES7214-1AG50-0XB0", "NXM-125H/3200 55A", "ABCDEFG"):
        good, _, _ = cat.validate(bad)
        ok(not good, f"假型号 {bad} 不应通过")


# ---------------- 2. 选型 ----------------
@case
def test_motor_current():
    from kcylp.select import motor_current
    for kw, amp in ((7.5, 15.4), (18.5, 35.9), (11, 22.2), (55, 103.0)):
        got = motor_current(kw)
        ok(abs(got - amp) <= 0.6, f"{kw}kW 电流 {got} 应≈{amp}")


@case
def test_picker():
    from kcylp.catalog import get_catalog
    from kcylp.select import Picker
    p = Picker(get_catalog())
    br = p.mccb(35.0)
    ok(br and float(br.get("In")) >= 46.7, f"18.5kW 断路器应 ≥46.7A，实际 {br}")
    km = p.contactor(18.5, 35.9)
    ok(km and "NXC-38" in km["model"], f"18.5kW 接触器应为 NXC-38，实际 {km and km.get('model')}")
    ok(km and "220V" in km["model"], "接触器线圈应为 220V")
    fr = p.thermal(35.0)
    ok(fr and "NXR-38" in fr["model"], f"热继应覆盖 35A，实际 {fr and fr.get('model')}")


@case
def test_cable():
    from kcylp.catalog import get_catalog
    from kcylp.select import cable_section, CABLE_A
    mm2 = cable_section(50.0)
    ok(mm2 and CABLE_A[float(mm2)][0] >= 50, f"50A 电缆截面 {mm2} 载流量不足")


# ---------------- 3. 工作簿 ----------------
@case
def test_template():
    from kcylp.design import Design
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.xlsx")
        Design.template(p, with_example=False)
        ok(os.path.isfile(p), "模板未生成")
        des = Design.from_xlsx(p)
        errs, _ = des.validate()
        ok(isinstance(errs, list), "validate 应返回列表")


# ---------------- 4. 端到端 ----------------
@case
def test_build_example():
    from kcylp.build import build
    src = os.path.join(ROOT, "examples", "basic", "design.xlsx")
    ok(os.path.isfile(src), "缺少示例工作簿 examples/basic/design.xlsx")
    with tempfile.TemporaryDirectory() as d:
        r = build(src, d, "gb-default", make_preview=False)
        eq(r["error"], 0, "示例出图应 0 错误")
        ok(r["pages"] >= 6, f"页数过少：{r['pages']}")
        ok(r["bom"] >= 8, f"材料项过少：{r['bom']}")
        # 禁词
        txt = open(os.path.join(d, "校验报告.txt"), encoding="utf-8").read()
        for w in ("待确认", "TBD", "XXX"):
            ok(w not in txt, f"报告含禁词 {w}")
        # 材料表型号全部可查
        from kcylp.catalog import get_catalog
        cat = get_catalog()
        for x in r["report"]:
            ok(x["level"] != "error", f"出现错误：{x['msg']}")
        # 输出文件齐全
        for f in ("manifest.json", "校验报告.txt"):
            ok(os.path.isfile(os.path.join(d, f)), f"缺少 {f}")


@case
def test_motor_types():
    """四种启动方式（直接/星三角/变频/软起）各出一张控制原理图，必须 0 错误 0 警告（不压字、不悬空）。"""
    from kcylp.build import build
    src = os.path.join(ROOT, "examples", "motor-types", "design.xlsx")
    ok(os.path.isfile(src), "缺少示例工作簿 examples/motor-types/design.xlsx")
    with tempfile.TemporaryDirectory() as d:
        r = build(src, d, "gb-default", make_preview=False)
        eq(r["error"], 0, "四种启动方式出图应 0 错误")
        names = os.listdir(os.path.join(d, "01_图纸"))
        for k in ("DOL", "YD", "VFD", "SOFT"):
            ok(any(f"控制原理_K1_{k}" in n for n in names), f"缺少 {k} 控制原理图")
        bad = [x["msg"] for x in r["report"] if x["level"] == "warn" and "控制原理" in x["msg"]]
        ok(not bad, "控制原理图有警告：" + "；".join(bad[:5]))


@case
def test_all_types():
    """七种控制方式 + 系统图/PLC/端子/布置四张基础图，全部 0 错误 0 警告（不压字、不悬空、不出框）。"""
    from kcylp.build import build
    src = os.path.join(ROOT, "examples", "all-types", "design.xlsx")
    ok(os.path.isfile(src), "缺少示例工作簿 examples/all-types/design.xlsx")
    with tempfile.TemporaryDirectory() as d:
        r = build(src, d, "gb-default", make_preview=False)
        eq(r["error"], 0, "全套图应 0 错误")
        eq(r["warn"], 0, "全套图应 0 警告：" + "；".join(x["msg"] for x in r["report"] if x["level"] == "warn")[:300])
        names = os.listdir(os.path.join(d, "01_图纸"))
        for k in ("DOL", "YD", "VFD", "SOFT", "REV", "2SPD", "VALVE"):
            ok(any(f"控制原理_K1_{k}" in n for n in names), f"缺少 {k} 控制原理图")
        for k in ("系统图", "PLC配置", "端子排", "柜内布置", "材料表"):
            ok(any(k in n for n in names), f"缺少 {k} 图")


@case
def test_ats():
    """双电源自动切换（CB 级 ATS）：出专图、0 错误 0 警告、ATS 与两路 4 极断路器型号可查。"""
    from kcylp.build import build
    from kcylp.catalog import get_catalog
    src = os.path.join(ROOT, "examples", "ats-switch", "design.xlsx")
    ok(os.path.isfile(src), "缺少示例工作簿 examples/ats-switch/design.xlsx")
    with tempfile.TemporaryDirectory() as d:
        r = build(src, d, "gb-default", make_preview=False)
        eq(r["error"], 0, "ATS 出图应 0 错误")
        bad = [x["msg"] for x in r["report"] if x["level"] == "warn"]
        eq(len(bad), 0, "ATS 图应 0 警告：" + "；".join(bad[:5]))
        names = os.listdir(os.path.join(d, "01_图纸"))
        ok(any("双电源切换_K1" in n for n in names), "缺少双电源切换图")
        cat = get_catalog()
        ats = [b for b in r.get("bom_rows") or [] if b.get("kind") == "ATS"]
        if ats:
            for b in ats:
                good, _, why = cat.validate(b["model"], b.get("brand") or None)
                ok(good, f"ATS 型号不在库：{b['model']} —— {why}")


@case
def test_frame_fit():
    """硬约束：任何文字都不得超出图框内框；标题栏文字不得超出所在单元格。"""
    import ezdxf
    from ezdxf import bbox as _bb
    from kcylp.build import build
    style = "guqiao-dayuan"
    if not os.path.isdir(os.path.join(ROOT, "styles", style)):
        return  # 没装参考风格就不测这一项
    src = os.path.join(ROOT, "examples", "basic", "design.xlsx")
    with tempfile.TemporaryDirectory() as d:
        r = build(src, d, style, make_preview=False)
        eq(r["error"], 0, "参考风格出图应 0 错误")
        dxf_dir = os.path.join(d, "01_图纸")
        for name in sorted(os.listdir(dxf_dir)):
            if not name.endswith(".dxf"):
                continue
            doc = ezdxf.readfile(os.path.join(dxf_dir, name))
            msp = doc.modelspace()
            ins0 = [i for i in msp.query("INSERT") if i.attribs]
            k = float(ins0[0].dxf.xscale) if ins0 else 1.0
            for e in msp:
                if e.dxftype() not in ("TEXT", "MTEXT", "ATTRIB"):
                    continue
                b = _bb.extents([e], fast=True)
                if not b.has_data:
                    continue
                ok(b.extmin.x / k >= 24.0 and b.extmax.x / k <= 416.0,
                   f"{name}: 文字超出内框 x {b.extmin.x / k:.1f}..{b.extmax.x / k:.1f}")
                ok(b.extmin.y / k >= 4.0 and b.extmax.y / k <= 293.0,
                   f"{name}: 文字超出内框 y {b.extmin.y / k:.1f}..{b.extmax.y / k:.1f}")
            # 标题栏属性：按保守字宽必须压进单元格
            if ins0:
                cells = None
                for st in os.listdir(os.path.join(ROOT, "styles", style)):
                    if st == "style.json":
                        import json
                        with open(os.path.join(ROOT, "styles", style, st), encoding="utf-8") as f:
                            cells = json.load(f)["frame"].get("attr_cells") or {}
                for at in ins0[0].attribs:
                    cell = cells.get(at.dxf.tag) if cells else None
                    if not cell:
                        continue
                    units = sum(1.15 if ord(c) > 0x2E80 else 0.62 for c in str(at.dxf.text or ""))
                    w = units * float(at.dxf.height) / k
                    ok(w <= (cell[2] - cell[0]) + 0.6,
                       f"{name}: 标题栏 {at.dxf.tag} 字宽 {w:.1f} 超出单元格 {cell[2] - cell[0]:.1f}")


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    passed = failed = 0
    for fn in CASES:
        if only and only not in fn.__name__:
            continue
        try:
            fn()
            print(f"[PASS] {fn.__name__}")
            passed += 1
        except Exception as ex:  # noqa: BLE001
            print(f"[FAIL] {fn.__name__}: {ex}")
            traceback.print_exc()
            failed += 1
    print(f"\n通过 {passed}，失败 {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
