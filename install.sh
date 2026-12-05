#!/usr/bin/env bash
# kcylp 电气施工图技能 - 安装脚本（macOS / Linux）
# 用法：bash install.sh [--target auto|workbuddy|claude|deepseek|kun|codex|all] [--skills-dir DIR] [--python /path/python3] [--with-catalog-tools]
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAME="kcylp-elec-cad"
TARGET="auto"; SKILLS_DIR=""; PY=""; CATALOG=0; SELFTEST=1
while [ $# -gt 0 ]; do
  case "$1" in
    --target) TARGET="$2"; shift 2;;
    --skills-dir) SKILLS_DIR="$2"; shift 2;;
    --python) PY="$2"; shift 2;;
    --with-catalog-tools) CATALOG=1; shift;;
    --skip-selftest) SELFTEST=0; shift;;
    *) echo "未知参数：$1"; exit 2;;
  esac
done
step() { printf '\033[36m==> %s\033[0m\n' "$*"; }

ok_py() { "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; }
if [ -z "$PY" ]; then
  for c in python3.13 python3.12 python3.11 python3.10 python3 python; do
    if command -v "$c" >/dev/null 2>&1 && ok_py "$(command -v "$c")"; then PY="$(command -v "$c")"; break; fi
  done
fi
[ -n "$PY" ] && ok_py "$PY" || { echo "找不到 Python 3.10+，请先安装（macOS: brew install python；Ubuntu: apt install python3 python3-pip）"; exit 1; }
step "使用 Python：$PY"

install_req() {
  local req="$1"
  if ls "$HERE/vendor/wheels/"*.whl >/dev/null 2>&1; then
    "$PY" -m pip install --disable-pip-version-check --no-index --find-links "$HERE/vendor/wheels" -r "$req" && return 0
  fi
  "$PY" -m pip --version >/dev/null 2>&1 || "$PY" -m ensurepip --upgrade || true
  for extra in "" "--user" "--break-system-packages --user"; do
    for ix in "" "https://pypi.tuna.tsinghua.edu.cn/simple" "https://mirrors.aliyun.com/pypi/simple"; do
      step "pip 安装 $(basename "$req") ${ix:+（源 $ix）} $extra"
      # shellcheck disable=SC2086
      if "$PY" -m pip install --disable-pip-version-check -r "$req" ${ix:+-i "$ix"} $extra; then return 0; fi
    done
  done
  echo "依赖安装失败；可在能上网的机器 pip download -r requirements.txt -d vendor/wheels 后离线安装"; exit 1
}
need=$("$PY" -c "import importlib.util as u; print(','.join(m for m in ['ezdxf','openpyxl','matplotlib'] if not u.find_spec(m)))")
if [ -n "$need" ]; then step "缺少依赖：$need"; install_req "$HERE/requirements.txt"; else step "核心依赖已就绪"; fi
[ "$CATALOG" = 1 ] && install_req "$HERE/requirements-catalog.txt"

dests=()
if [ -n "$SKILLS_DIR" ]; then
  dests+=("$SKILLS_DIR/$NAME")
else
  for h in workbuddy claude dsh kun codex; do
    case "$h" in dsh) d="$HOME/.dsh";; *) d="$HOME/.$h";; esac
    if [ "$TARGET" = all ] || [ "$TARGET" = "$h" ] || { [ "$TARGET" = auto ] && [ -d "$d" ]; }; then dests+=("$d/skills/$NAME"); fi
  done
  [ ${#dests[@]} -eq 0 ] && dests+=("$HOME/.workbuddy/skills/$NAME")
fi

for dest in "${dests[@]}"; do
  step "安装到：$dest"
  mkdir -p "$dest"
  if [ "$(cd "$dest" && pwd)" != "$HERE" ]; then
    (cd "$HERE" && tar cf - --exclude='__pycache__' --exclude='*.pyc' --exclude='*.bak' --exclude='out' \
       --exclude='out_style' --exclude='_chk' --exclude='dist' --exclude='.git' --exclude='*.pdf' \
       --exclude='_metrics*' --exclude='_inspect*' .) | (cd "$dest" && tar xf -)
  fi
  cat > "$dest/kcylp.sh" <<EOF
#!/usr/bin/env bash
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
exec "$PY" "\$(cd "\$(dirname "\${BASH_SOURCE[0]}")" && pwd)/tools/kcylp.py" "\$@"
EOF
  chmod +x "$dest/kcylp.sh"
  printf '%s' "$PY" > "$dest/.python"
done

if [ "$SELFTEST" = 1 ]; then
  step "自检"
  "${dests[0]}/kcylp.sh" doctor --full
fi
step "安装完成"
for dest in "${dests[@]}"; do echo "技能目录：$dest"; done
echo "命令行：<技能目录>/kcylp.sh build 设计.xlsx -o 输出目录"
