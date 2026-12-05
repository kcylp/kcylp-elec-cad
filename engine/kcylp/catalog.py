"""型号库：只从“有出处”的系列规则与条目中取型号；任何不在库内的型号一律判为不合格。

catalog/
  sources.csv          官方资料登记（URL、抓取日期、sha256、存档文件）
  series/*.json        系列规则：模板+取值轴+约束+查表属性，或逐条 items（含出处页码）
  items/*.csv          单品订货号（如西门子 6ES7…），每行带出处
  ma/*.json            煤矿安全标志(MA/KA)证书缓存（安标国家中心）
"""
import csv
import datetime
import glob
import itertools
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
CAT = os.path.join(ROOT, "catalog")


class Variant(dict):
    """一个具体可订货型号：model, series, brand, type, attrs..., source"""

    @property
    def model(self):
        return self["model"]


def _num(v):
    try:
        f = float(v)
        return int(f) if f.is_integer() else f
    except (TypeError, ValueError):
        return v


def _fmt(tpl, vals):
    out = tpl
    for k, v in vals.items():
        out = out.replace("{" + k + "}", str(v))
    return re.sub(r"\s+", " ", out).strip()


def _match(cond, vals):
    for k, v in cond.items():
        cur = vals.get(k)
        if isinstance(v, list):
            if str(cur) not in [str(x) for x in v]:
                return False
        elif str(cur) != str(v):
            return False
    return True


def _allowed(constraints, vals):
    for c in constraints or []:
        if _match(c["if"], vals):
            for k, lst in c["allow"].items():
                if str(vals.get(k)) not in [str(x) for x in lst]:
                    return False
    return True


class Series:
    def __init__(self, d, brand, maker, verified):
        self.d = d
        self.id = d["id"]
        self.brand = brand
        self.maker = maker
        self.verified = d.get("verified", verified)
        self.type = d["type"]
        self.name = d.get("name", "")
        self.pending = d.get("verify_pending") or []
        self._variants = None

    def variants(self):
        if self._variants is not None:
            return self._variants
        d = self.d
        axes = d.get("axes", {})
        items = d.get("items") or [{}]
        keys = list(axes)
        out = []
        for it in items:
            for combo in itertools.product(*[axes[k] for k in keys]) if keys else [()]:
                vals = dict(it)
                vals.update(dict(zip(keys, combo)))
                if not _allowed(d.get("constraints"), vals):
                    continue
                attrs = dict(d.get("attrs", {}))
                for name, lk in d.get("lookup", {}).items():
                    key = "|".join(str(vals.get(k, "")) for k in lk["key"])
                    if key in lk["map"]:
                        attrs[name] = lk["map"][key]
                    elif name in ("Icu_kA",):
                        attrs = None     # 查不到分断能力的组合视为不存在
                        break
                if attrs is None:
                    continue
                v = Variant(vals)
                v.update({f"a_{k}": x for k, x in attrs.items()})
                v["model"] = _fmt(d["template"], {**vals, **attrs})
                if d.get("spec_template"):
                    v["spec"] = _fmt(d["spec_template"], {**vals, **attrs})
                v["series"] = self.id
                v["brand"] = self.brand
                v["maker"] = self.maker
                v["type"] = self.type
                v["name"] = self.name
                v["source"] = d.get("source", [])
                v["base_only"] = bool(d.get("base_only"))
                out.append(v)
        self._variants = out
        return out


class Catalog:
    def __init__(self, root=CAT):
        self.root = root
        self.series = {}
        self.items = []
        self.sources = {}
        self.ma = []
        self._load()

    def _load(self):
        p = os.path.join(self.root, "sources.csv")
        if os.path.isfile(p):
            with open(p, encoding="utf-8-sig", newline="") as f:
                self.sources = {r["source_id"]: r for r in csv.DictReader(f)}
        for fp in sorted(glob.glob(os.path.join(self.root, "series", "*.json"))):
            with open(fp, encoding="utf-8") as f:
                d = json.load(f)
            for s in d["series"]:
                self.series[s["id"]] = Series(s, d.get("brand", ""), d.get("maker", ""), d.get("verified", ""))
        for fp in sorted(glob.glob(os.path.join(self.root, "items", "*.csv"))):
            with open(fp, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    r = {k: (v or "").strip() for k, v in r.items()}
                    r["model"] = r.get("order_no") or r.get("model")
                    self.items.append(Variant(r))
        for fp in sorted(glob.glob(os.path.join(self.root, "ma", "*.json"))):
            with open(fp, encoding="utf-8") as f:
                d = json.load(f)
            self.ma.extend(d.get("certs", d) if isinstance(d, dict) else d)

    # ---------- 查询 ----------
    def usable(self, series_id):
        s = self.series[series_id]
        return not s.pending

    def find(self, type_, brand=None, pred=None, key=None):
        """按类型/品牌筛选可用变体；pred 过滤，key 排序（取第一个为最小满足）。"""
        res = []
        for s in self.series.values():
            if s.type != type_ or (brand and s.brand != brand) or s.pending:
                continue
            for v in s.variants():
                if pred is None or pred(v):
                    res.append(v)
        for it in self.items:
            if it.get("type") == type_ and (not brand or it.get("brand") == brand) and (pred is None or pred(it)):
                res.append(it)
        if key:
            res.sort(key=key)
        return res

    def validate(self, model, brand=None):
        """返回 (ok, variant或None, 说明)。型号须与库中某条完全一致（忽略多余空格）。"""
        m = re.sub(r"\s+", " ", str(model)).strip()
        # 西门子订货号常印成 “6ES7 288-1ST30-0AA1”，与 “6ES7288-1ST30-0AA1” 是同一个号
        m = re.sub(r"^(6[A-Z]{2}\d) (\d{3}-)", r"\1\2", m)
        for s in self.series.values():
            if brand and s.brand != brand:
                continue
            for v in s.variants():
                if v["model"] == m:
                    if s.pending:
                        return False, v, f"{s.id} 仍有待核对项：{s.pending}"
                    return True, v, self.cite(v)
        for it in self.items:
            if it["model"] == m and (not brand or it.get("brand") == brand):
                return True, it, self.cite(it)
        return False, None, "型号不在已核验型号库中（需先用 tools/fetch_source.py 抓取官方资料并补录）"

    def cite(self, v):
        src = v.get("source")
        if isinstance(src, list):
            parts = []
            for s in src[:2]:
                meta = self.sources.get(s["id"], {})
                parts.append(f"{s['id']} {s.get('page', '')} {meta.get('url', '')}".strip())
            return "；".join(parts)
        sid = v.get("source_id", "")
        meta = self.sources.get(sid, {})
        return f"{sid} {v.get('page', '')} {meta.get('url', '')}".strip()

    # ---------- 煤安证 ----------
    def ma_lookup(self, model=None, holder=None, name=None, on=None):
        on = on or datetime.date.today().isoformat()
        res = []
        for c in self.ma:
            if model and str(c.get("mo", "")).replace(" ", "") != str(model).replace(" ", ""):
                continue
            if holder and holder not in (c.get("c") or c.get("m12") or ""):
                continue
            if name and name not in (c.get("c11") or ""):
                continue
            valid = (c.get("a1") == "正常") and str(c.get("dp2", ""))[:10] >= on
            res.append(dict(cert=c.get("m11"), name=c.get("c11"), model=c.get("mo"), holder=c.get("c") or c.get("m12"),
                            kind=c.get("ab2"), status=c.get("a1"), expires=str(c.get("dp2", ""))[:10], valid=valid,
                            scope=c.get("s2", ""), std=c.get("b1", "")))
        return res


_CAT = None


def get_catalog():
    global _CAT
    if _CAT is None:
        _CAT = Catalog()
    return _CAT
