"""官方资料抓取：下载厂家官网公开资料（样本PDF/产品页），存档、算哈希、抽文本，登记到 catalog/sources.csv。

只抓公开可访问的官方地址；遇到网站防护（403/WAF/验证码）直接报告“需浏览器人工核验”，绝不绕过。

用法:
  python fetch_source.py <source_id> <url> --brand 正泰 --title "NXB-63 样本" [--doc-no XXX]
  python fetch_source.py --discover <官网页面url> [--pattern pdf]     # 列出页面中的资料链接
"""
import argparse
import csv
import datetime
import hashlib
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC_DIR = os.path.join(ROOT, "catalog", "sources")
SRC_CSV = os.path.join(ROOT, "catalog", "sources.csv")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
FIELDS = ["source_id", "brand", "title", "doc_no", "url", "retrieved", "sha256", "file", "bytes", "access", "note"]
OFFICIAL_DOMAINS = (
    # 低压电器 / 配电
    "chint.com", "chintglobal.com", "delixi-electric.com", "delixi.com", "tengen.com", "people-electric.com",
    "shilin.com.cn", "changsuhk.com", "liangxin.com", "huyu.com.cn", "gwelectric.com",
    # 自动化 / PLC / IO
    "siemens.com", "siemens.com.cn", "support.industry.siemens.com", "cache.industry.siemens.com",
    "sieportal.siemens.com", "inouance.com", "inovance.com", "inovance.eu", "huceen.com", "huceen.cn", "odot.cn",
    "odotautomation.com", "mcgs.com.cn", "rockwellautomation.com", "ab.rockwellautomation.com",
    "mitsubishielectric-fa.cn", "mitsubishielectric.co.jp", "mitsubishielectric.com", "omron.com", "omron.com.cn", "delta.com",
    "deltaww.com", "advantech.com", "advantech.com.cn", "schneider-electric.com", "schneider-electric.cn",
    "se.com", "abb.com", "abb.com.cn", "ls-electric.com", "fatek.com", "keyence.com.cn",
    # 网络 / 交换机
    "kyland.com", "moxa.com", "h3c.com", "ruijie.com.cn", "tp-link.com.cn",
    # 端子 / 连接 / 隔离
    "phoenixcontact.com", "phoenixcontact.com.cn", "wago.com", "wago.cn", "weidmuller.com",
    "weidmuller.cn", "palocn.com", "turck.com", "pepperl-fuchs.com", "sick.com", "balluff.com",
    # 继电器 / 按钮 / 元件
    "fujielectric.com", "fujielectric.com.cn", "idec.com", "idec.com.cn", "fuji-con.com",
    "meanwell.com", "meanwell.com.cn", "cosel.co.jp", "tdk.com",
    # UPS / 电源
    "santakups.com.cn", "santak.com.cn", "eastups.com", "eaton.com", "apc.com", "huawei.com",
    # 仪表 / 变频 / 软起
    "yudian.com.cn", "hrgs.com.cn", "invt.com.cn", "veichi.com", "sinovo.com.cn", "renle.com",
    # 煤矿安标
    "aqbz.org",
    # 西门子中国下载中心的文件存储（ad.siemens.com.cn/download 页面直链到该桶）
    "slc-di-cs-css-prod.oss-cn-beijing.aliyuncs.com",
)


def is_official(url):
    host = urllib.parse.urlparse(url).hostname or ""
    return any(host == d or host.endswith("." + d) for d in OFFICIAL_DOMAINS)


def _curl(url, timeout):
    """部分国内官网（含阿里云 OSS 跳转）与 Python ssl 握手不兼容，用系统 curl 再取一次。"""
    import subprocess
    import tempfile
    fd, tmp = tempfile.mkstemp()
    os.close(fd)
    try:
        r = subprocess.run(["curl", "-sL", "--max-time", str(timeout), "-A", UA, "-o", tmp,
                            "-w", "%{http_code} %{content_type}", url], capture_output=True, text=True)
        code, _, ctype = (r.stdout or "0 ").partition(" ")
        with open(tmp, "rb") as f:
            return int(code or 0), f.read(), ctype
    finally:
        os.remove(tmp)


def get(url, timeout=90):
    url = urllib.parse.quote(url, safe=":/?&=%#+,;@~")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        return e.code, e.read() if hasattr(e, "read") else b"", ""
    except (urllib.error.URLError, OSError):
        return _curl(url, timeout)


def blocked(status, body, ctype):
    if status in (401, 403, 405, 429, 567):
        return True
    head = body[:4000].decode("utf-8", "ignore").lower()
    return any(k in head for k in ("aliyun_waf", "acw_sc__v2", "captcha", "access denied", "请求已被拦截",
                                   "cf-chl", "challenge-platform"))


def pdf_text(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        return None
    try:
        r = PdfReader(path)
        return "\n".join(f"=== p{i + 1}\n{(p.extract_text() or '')}" for i, p in enumerate(r.pages))
    except Exception as e:  # noqa: BLE001
        return f"[PDF文本提取失败: {e}]"


def register(row):
    os.makedirs(os.path.dirname(SRC_CSV), exist_ok=True)
    rows = []
    if os.path.isfile(SRC_CSV):
        with open(SRC_CSV, encoding="utf-8-sig", newline="") as f:
            rows = [r for r in csv.DictReader(f) if r["source_id"] != row["source_id"]]
    rows.append(row)
    rows.sort(key=lambda r: r["source_id"])
    with open(SRC_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)


def fetch(source_id, url, brand, title, doc_no="", note=""):
    if not is_official(url):
        print(f"[拒绝] {url} 不是登记的厂家官方域名；第三方转载不能作为型号依据。")
        return 2
    status, body, ctype = get(url)
    today = datetime.date.today().isoformat()
    if status != 200 or blocked(status, body, ctype):
        print(f"[需浏览器核验] {url} 返回 {status}（官网防护/不可达）。请在浏览器打开该官方页面核对，"
              f"再用 catalog_tool.py add-evidence 登记引用原文。")
        register(dict(source_id=source_id, brand=brand, title=title, doc_no=doc_no, url=url, retrieved=today,
                      sha256="", file="", bytes="0", access="browser-required", note=note or f"HTTP {status}"))
        return 3
    os.makedirs(SRC_DIR, exist_ok=True)
    is_pdf = body[:5] == b"%PDF-" or "pdf" in ctype.lower()
    ext = ".pdf" if is_pdf else ".html"
    fn = re.sub(r"[^\w\-.]+", "_", source_id) + ext
    path = os.path.join(SRC_DIR, fn)
    with open(path, "wb") as f:
        f.write(body)
    sha = hashlib.sha256(body).hexdigest()
    if is_pdf:
        txt = pdf_text(path)
        if txt is not None:
            with open(path[:-4] + ".txt", "w", encoding="utf-8") as f:
                f.write(txt)
    register(dict(source_id=source_id, brand=brand, title=title, doc_no=doc_no, url=url, retrieved=today,
                  sha256=sha, file=fn, bytes=str(len(body)), access="direct", note=note))
    print(f"[已存档] {source_id} {len(body)} bytes sha256={sha[:16]}… -> catalog/sources/{fn}")
    return 0


def discover(url, pattern):
    status, body, _ = get(url)
    if status != 200 or blocked(status, body, ""):
        print(f"[需浏览器核验] {url} 返回 {status}")
        return 3
    html = body.decode("utf-8", "ignore")
    links = sorted(set(re.findall(r'(?:href|src|data-href)="([^"]+)"', html)))
    for ln in links:
        full = urllib.parse.urljoin(url, ln)
        if re.search(pattern, full, re.I):
            print(full)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source_id", nargs="?")
    ap.add_argument("url", nargs="?")
    ap.add_argument("--brand", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--doc-no", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--discover")
    ap.add_argument("--pattern", default=r"\.pdf")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.discover:
        return discover(a.discover, a.pattern)
    if not (a.source_id and a.url):
        ap.error("需要 source_id 和 url")
    return fetch(a.source_id, a.url, a.brand, a.title, a.doc_no, a.note)


if __name__ == "__main__":
    sys.exit(main())
