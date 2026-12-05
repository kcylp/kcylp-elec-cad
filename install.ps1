# kcylp 电气施工图技能 - 安装脚本（Windows PowerShell 5.1 / PowerShell 7 均可）
# 用法：
#   双击 install.bat
#   powershell -ExecutionPolicy Bypass -File install.ps1
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Target claude
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Target deepseek    (DeepSeek harness, ~/.dsh)
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Target kun         (Kun, ~/.kun)
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Target codex       (Codex, ~/.codex)
#   powershell -ExecutionPolicy Bypass -File install.ps1 -PythonDir "D:\Python312" -SkillsDir "D:\my-skills"
param(
    [string]$PythonDir = "",          # 指定 Python 目录（含 python.exe）；缺省自动查找
    [string]$SkillsDir = "",          # 指定技能安装目录（装到 <SkillsDir>\kcylp-elec-cad）；给了就不再自动探测
    [ValidateSet("auto", "workbuddy", "claude", "deepseek", "kun", "codex", "all")]
    [string]$Target = "auto",         # auto=本机装了哪个 AI 助手就装到哪个；都没装则装到 WorkBuddy 目录
    [switch]$WithCatalogTools,        # 同时安装型号库维护依赖（pymupdf/pypdf）
    [switch]$SkipSelfTest
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$skillName = "kcylp-elec-cad"

function Write-Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }

# ---------- 1. 找 Python 3.10+ ----------
function Test-Py([string]$exe) {
    if (-not $exe -or -not (Test-Path $exe)) { return $false }
    if ($exe -match "\\WindowsApps\\") { return $false }      # 应用商店占位程序，不是真 Python
    try {
        $v = & $exe -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if (-not $v) { return $false }
        $p = $v.Trim().Split(".")
        return ([int]$p[0] -eq 3 -and [int]$p[1] -ge 10)
    } catch { return $false }
}

function Find-Python([string]$dir) {
    $cands = @()
    if ($dir) { $cands += (Join-Path $dir "python.exe"); $cands += (Join-Path $dir "Scripts\python.exe") }
    $wb = Join-Path $env:USERPROFILE ".workbuddy\binaries\python\versions"
    if (Test-Path $wb) {
        $cands += Get-ChildItem $wb -Recurse -Filter python.exe -ErrorAction SilentlyContinue |
                  Where-Object { $_.FullName -notmatch "\\Scripts\\|\\Lib\\" } |
                  Sort-Object FullName -Descending | ForEach-Object { $_.FullName }
    }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        try { $cands += (& py -3 -c "import sys; print(sys.executable)" 2>$null) } catch { }
    }
    foreach ($n in @("python", "python3")) {
        Get-Command $n -All -ErrorAction SilentlyContinue | ForEach-Object { $cands += $_.Source }
    }
    $cands += Get-ChildItem (Join-Path $env:LOCALAPPDATA "Programs\Python") -Directory -ErrorAction SilentlyContinue |
              Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName "python.exe" }
    foreach ($c in $cands) { if (Test-Py $c) { return $c } }
    return $null
}

$python = Find-Python $PythonDir
if (-not $python) {
    throw "找不到 Python 3.10 及以上版本。请从 python.org 安装 Python 3.10+（安装时勾选 Add to PATH），或用 -PythonDir 指定目录。"
}
Write-Step "使用 Python：$python"
& $python -c "import sys; print(sys.version)"

# ---------- 2. 依赖 ----------
function Install-Req([string]$req) {
    $hasPip = $true
    try { & $python -m pip --version 2>$null | Out-Null; if ($LASTEXITCODE -ne 0) { $hasPip = $false } } catch { $hasPip = $false }
    if (-not $hasPip) {
        Write-Step "该 Python 没有 pip，先补装 pip"
        & $python -m ensurepip --upgrade
    }
    $wheels = Join-Path $here "vendor\wheels"
    if ((Get-ChildItem $wheels -Filter *.whl -ErrorAction SilentlyContinue | Measure-Object).Count -gt 0) {
        Write-Step "从本地 vendor\wheels 离线安装"
        & $python -m pip install --disable-pip-version-check --no-index --find-links $wheels -r $req
        if ($LASTEXITCODE -eq 0) { return }
    }
    # 官方源 → 清华 → 阿里云；系统级 Python 没有写权限时退到 --user
    $indexes = @("", "https://pypi.tuna.tsinghua.edu.cn/simple", "https://mirrors.aliyun.com/pypi/simple")
    foreach ($user in @($false, $true)) {
        foreach ($ix in $indexes) {
            $pipArgs = @("-m", "pip", "install", "--disable-pip-version-check", "-r", $req)
            if ($ix) { $pipArgs += @("-i", $ix) }
            if ($user) { $pipArgs += "--user" }
            Write-Step ("pip 安装 " + (Split-Path $req -Leaf) + $(if ($ix) { "（源：$ix）" } else { "" }) + $(if ($user) { "（--user）" } else { "" }))
            & $python @pipArgs
            if ($LASTEXITCODE -eq 0) { return }
        }
    }
    throw "依赖安装失败：检查网络；或在能上网的电脑执行 pip download -r requirements.txt -d vendor\wheels 后拷过来再装。"
}

$need = & $python -c "import importlib.util as u; print(','.join(m for m in ['ezdxf','openpyxl','matplotlib'] if not u.find_spec(m)))"
if ($need) {
    Write-Step "缺少依赖：$need"
    Install-Req (Join-Path $here "requirements.txt")
} else {
    Write-Step "核心依赖已就绪（ezdxf / openpyxl / matplotlib）"
}
if ($WithCatalogTools) { Install-Req (Join-Path $here "requirements-catalog.txt") }

# ---------- 3. 决定安装位置 ----------
$dests = @()
if ($SkillsDir) {
    $dests += (Join-Path $SkillsDir $skillName)
} else {
    $hosts = [ordered]@{
        "workbuddy" = (Join-Path $env:USERPROFILE ".workbuddy");
        "claude"    = (Join-Path $env:USERPROFILE ".claude");
        "deepseek"  = (Join-Path $env:USERPROFILE ".dsh");
        "kun"       = (Join-Path $env:USERPROFILE ".kun");
        "codex"     = (Join-Path $env:USERPROFILE ".codex")
    }
    foreach ($k in $hosts.Keys) {
        $want = ($Target -eq "all") -or ($Target -eq $k) -or ($Target -eq "auto" -and (Test-Path $hosts[$k]))
        if ($want) { $dests += (Join-Path $hosts[$k] "skills\$skillName") }
    }
    if (-not $dests) { $dests += (Join-Path $env:USERPROFILE ".workbuddy\skills\$skillName") }
}

function Copy-Skill([string]$dest) {
    $src = (Resolve-Path $here).Path.TrimEnd("\")
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    $dst = (Resolve-Path $dest).Path.TrimEnd("\")
    if ($src -ieq $dst) { Write-Step "已在安装目录内运行，跳过复制"; return }
    # 不复制：出图结果、缓存、打包产物、厂家样本 PDF 原件（体积大；文本摘录 .txt 与 sha256 登记照常带上）
    $rc = @($src, $dst, "/E", "/NFL", "/NDL", "/NJH", "/NJS", "/NP",
            "/XD", "out", "out_style", "_chk", "__pycache__", ".git", "dist", "_staging",
            "/XF", "*.pyc", "*.bak", "*.pdf", "_metrics*", "_inspect*")
    & robocopy @rc | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "文件复制失败（robocopy 返回 $LASTEXITCODE）" }
}

function Write-Launcher([string]$dest) {
    # kcylp.cmd：固定用安装时找到的 Python，AI 助手和用户都直接调它，不受 PATH 影响
    $cmd = "@echo off`r`nset PYTHONIOENCODING=utf-8`r`nset PYTHONUTF8=1`r`n`"$python`" `"%~dp0tools\kcylp.py`" %*`r`n"
    [System.IO.File]::WriteAllText((Join-Path $dest "kcylp.cmd"), $cmd, (New-Object System.Text.UTF8Encoding($false)))
    [System.IO.File]::WriteAllText((Join-Path $dest ".python"), $python, (New-Object System.Text.UTF8Encoding($false)))
}

foreach ($dest in $dests) {
    Write-Step "安装到：$dest"
    Copy-Skill $dest
    Write-Launcher $dest
}

# ---------- 4. 自检 ----------
if (-not $SkipSelfTest) {
    $d0 = $dests[0]
    Write-Step "自检（Python / 依赖 / 中文字体 / 型号库 / 示例出图）"
    & (Join-Path $d0 "kcylp.cmd") doctor --full | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "自检未通过，按上面 FAIL 项处理后重新运行 install.bat" }
}

Write-Step "安装完成"
Write-Host ""
foreach ($dest in $dests) { Write-Host "技能目录：$dest" -ForegroundColor Green }
Write-Host "在 AI 助手里说：根据这份技术方案画一套配电柜施工图，出材料表" -ForegroundColor Green
Write-Host "命令行直接用：<技能目录>\kcylp.cmd build 设计.xlsx -o 输出目录"
Write-Host ""
Write-Host "DWG：有 AutoCAD 2018+ 或免费的 ODA File Converter 时可批量转换（tools\to_dwg.ps1）；都没有就交 DXF + PDF。"
