"""打包发布：生成任何人拿到都能装的 zip（dist/kcylp-elec-cad-v<版本>.zip）。

  python tools/pack.py                 # 默认：不带厂家样本 PDF 原件（体积大，官方 URL 与 sha256 已登记，可重新下载核对）
  python tools/pack.py --client all    # 各客户端专用包 + 通用包
  python tools/pack.py --client workbuddy  # 只打 WorkBuddy 专用包
  python tools/pack.py --with-pdf      # 连样本 PDF 一起打（约 +250MB，离线核对用）
  python tools/pack.py --with-wheels   # 同时把依赖 wheel 下载进 vendor/wheels（离线安装用，按本机 Python 版本/平台）

zip 内顶层目录就是 kcylp-elec-cad/，解压后双击 install.bat（Windows）或 bash install.sh（macOS/Linux）。
"""
import argparse
import fnmatch
import hashlib
import os
import re
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NAME = "kcylp-elec-cad"

EXCLUDE_DIRS = {"__pycache__", ".git", "dist", "out", "out_style", "_chk", "_staging", ".pytest_cache"}
EXCLUDE_FILES = ["*.pyc", "*.bak", "_metrics*", "_inspect*", "kcylp.cmd", "kcylp.sh", ".python", "*.tmp", "~$*"]
# examples 只带回归用的设计工作簿，不带出图结果和临时文件
EXAMPLE_KEEP = ["design.xlsx", "README.md", "*.md"]

CLIENTS = {
    "workbuddy": ("WorkBuddy", "~/.workbuddy", "默认装到 ~/.workbuddy/skills/kcylp-elec-cad"),
    "claude": ("Claude Code", "~/.claude", "默认装到 ~/.claude/skills/kcylp-elec-cad"),
    "deepseek": ("DeepSeek harness", "~/.dsh", "默认装到 ~/.dsh/skills/kcylp-elec-cad"),
    "kun": ("Kun", "~/.kun", "默认装到 ~/.kun/skills/kcylp-elec-cad"),
    "codex": ("Codex", "~/.codex", "默认装到 ~/.codex/skills/kcylp-elec-cad"),
}


CLIENT_README = """# kcylp 电气施工图技能（{client}专用包）

这个包给 **{client}** 用：解压后双击 `install.bat`（macOS/Linux：`bash install.sh`）即可，{hint}。

安装脚本会自动：找到 Python 3.10+ → 装依赖（官方源失败自动换清华/阿里云镜像）→ 复制到 {client} 的技能目录
→ 生成启动器 `kcylp.cmd` / `kcylp.sh` → 跑一遍环境自检与示例出图。看到「环境就绪，可以出图」就装好了。

装好后在 {client} 里直接说：

> 根据这份技术方案画一套低压配电柜施工图，出材料表

详细说明书见同目录 `README.md`，AI 助手的执行规范见 `SKILL.md`。
"""


def _client_install(client):
    """只把安装脚本默认目标改成指定客户端，返回 (install.ps1 bytes, install.sh bytes)。"""
    ps1 = os.path.join(ROOT, "install.ps1")
    with open(ps1, "rb") as f:
        raw = f.read()
    bom = raw[:3].hex() == "efbbbf"
    t = raw.decode("utf-8-sig")
    old = '[string]$Target = "auto"'
    if old not in t:
        raise SystemExit("install.ps1 找不到默认 Target 行，无法生成客户端专用包")
    t = t.replace(old, '[string]$Target = "%s"' % client, 1)
    ps1_data = (("\ufeff" if bom else "") + t).encode("utf-8")
    shp = os.path.join(ROOT, "install.sh")
    with open(shp, encoding="utf-8") as f:
        s = f.read()
    if 'TARGET="auto"' not in s:
        raise SystemExit("install.sh 找不到默认 TARGET 行，无法生成客户端专用包")
    s = s.replace('TARGET="auto"', 'TARGET="%s"' % client, 1)
    return ps1_data, s.encode("utf-8")


def pack_one(zpath, with_pdf, client=None):
    """打一个包；client 为 None 时是通用包。"""
    top = NAME if not client else NAME + "-" + client
    override = _client_install(client) if client else None
    n, lines = 0, []
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for d, dirs, files in os.walk(ROOT):
            dirs[:] = sorted(x for x in dirs if x not in EXCLUDE_DIRS)
            for fn in sorted(files):
                full = os.path.join(d, fn)
                rel = os.path.relpath(full, ROOT)
                if not wanted(rel, with_pdf):
                    continue
                arc = top + "/" + rel.replace("\\", "/")
                data = None
                if override:
                    if rel == "install.ps1":
                        data = override[0]
                    elif rel == "install.sh":
                        data = override[1]
                if data is None:
                    z.write(full, arc)
                    with open(full, "rb") as f:
                        h = hashlib.sha256(f.read()).hexdigest()
                else:
                    z.writestr(arc, data)
                    h = hashlib.sha256(data).hexdigest()
                lines.append(h + "  " + rel.replace(os.sep, "/"))
                n += 1
        if client:
            name, _home, hint = CLIENTS[client]
            z.writestr(top + "/安装说明.md", CLIENT_README.format(client=name, hint=hint).encode("utf-8"))
            n += 1
        z.writestr(top + "/SHA256SUMS.txt", chr(10).join(lines) + chr(10))
    print("已打包 %d 个文件 -> %s（%.1f MB）" % (n, zpath, os.path.getsize(zpath) / 1e6))
    return n


def version():
    with open(os.path.join(ROOT, "engine", "kcylp", "__init__.py"), encoding="utf-8") as f:
        return re.search(r'__version__\s*=\s*"([^"]+)"', f.read()).group(1)


def wanted(rel, with_pdf):
    parts = rel.replace("\\", "/").split("/")
    if any(p in EXCLUDE_DIRS for p in parts[:-1]):
        return False
    fn = parts[-1]
    if any(fnmatch.fnmatch(fn, pat) for pat in EXCLUDE_FILES):
        return False
    if not with_pdf and parts[:2] == ["catalog", "sources"] and fn.lower().endswith(".pdf"):
        return False
    if parts[0] == "examples":
        # 只保留 examples/<项目>/design.xlsx 这类输入文件
        if len(parts) != 3 or not any(fnmatch.fnmatch(fn, k) for k in EXAMPLE_KEEP):
            return False
    if parts[0] == "vendor" and parts[-1] != ".keep" and not fn.endswith(".whl"):
        return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-pdf", action="store_true")
    ap.add_argument("--with-wheels", action="store_true")
    ap.add_argument("--client", default="",
                    help="客户端专用包：workbuddy / claude / deepseek / kun / codex / all")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "dist"))
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.with_wheels:
        wd = os.path.join(ROOT, "vendor", "wheels")
        os.makedirs(wd, exist_ok=True)
        subprocess.check_call([sys.executable, "-m", "pip", "download", "-r", os.path.join(ROOT, "requirements.txt"),
                               "-d", wd])
    ver = version()
    os.makedirs(a.out, exist_ok=True)
    if a.client:
        names = list(CLIENTS) if a.client == "all" else [a.client]
        for c in names:
            if c not in CLIENTS:
                print("未知客户端：%s（可选：%s，或 all）" % (c, ", ".join(CLIENTS)))
                return 2
            pack_one(os.path.join(a.out, NAME + "-v" + ver + "-" + c + ".zip"), a.with_pdf, c)
        pack_one(os.path.join(a.out, NAME + "-v" + ver + ".zip"), a.with_pdf, None)
        print("通用包发给不确定用哪个助手的人；专用包发给对应客户端的同事。")
    else:
        pack_one(os.path.join(a.out, NAME + "-v" + ver + ".zip"), a.with_pdf, None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
