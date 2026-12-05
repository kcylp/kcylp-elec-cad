# DXF -> DWG 批量转换
# 优先用本机 AutoCAD（任意版本的 accoreconsole.exe），没有 AutoCAD 时用免费的 ODA File Converter。
# 用法：
#   powershell -ExecutionPolicy Bypass -File to_dwg.ps1 -Src "输出目录\01_图纸" -Out "输出目录\DWG"
#   可选 -Converter "D:\xxx\accoreconsole.exe" 或 "D:\xxx\ODAFileConverter.exe" 指定转换器
# PDF 不走这里：build 已在 输出目录\PDF 里出好（矢量、A3 幅面）。
param(
    [Parameter(Mandatory = $true)][string]$Src,
    [Parameter(Mandatory = $true)][string]$Out,
    [string]$Converter = ""
)

$ErrorActionPreference = "Stop"

function Find-Converter {
    if ($Converter) {
        if (Test-Path $Converter) { return (Resolve-Path $Converter).Path }
        throw "指定的转换器不存在：$Converter"
    }
    $bases = @($env:ProgramFiles, $env:ProgramW6432, ${env:ProgramFiles(x86)}) | Where-Object { $_ } | Select-Object -Unique
    foreach ($b in $bases) {
        $acad = Get-ChildItem -Path (Join-Path $b "Autodesk") -Directory -Filter "AutoCAD*" -ErrorAction SilentlyContinue |
                Sort-Object Name -Descending |
                ForEach-Object { Join-Path $_.FullName "accoreconsole.exe" } |
                Where-Object { Test-Path $_ } | Select-Object -First 1
        if ($acad) { return $acad }
    }
    foreach ($b in $bases) {
        $oda = Get-ChildItem -Path (Join-Path $b "ODA") -Directory -Filter "ODAFileConverter*" -ErrorAction SilentlyContinue |
               Sort-Object Name -Descending |
               ForEach-Object { Join-Path $_.FullName "ODAFileConverter.exe" } |
               Where-Object { Test-Path $_ } | Select-Object -First 1
        if ($oda) { return $oda }
    }
    return $null
}

$exe = Find-Converter
if (-not $exe) {
    Write-Host "未找到 DWG 转换器。任选其一：" -ForegroundColor Yellow
    Write-Host "  1) 安装 AutoCAD 2018 及以上（自带 accoreconsole.exe）"
    Write-Host "  2) 安装免费的 ODA File Converter（opendesign.com 下载）"
    Write-Host "  3) 直接交 DXF + PDF：DXF 用任何 CAD 打开后另存为 DWG 即可"
    exit 2
}

New-Item -ItemType Directory -Force -Path $Out | Out-Null
$files = Get-ChildItem -Path $Src -Filter *.dxf -File
if (-not $files) { Write-Host "源目录没有 DXF：$Src" -ForegroundColor Yellow; exit 1 }

$fail = 0
if ((Split-Path $exe -Leaf) -ieq "ODAFileConverter.exe") {
    # ODA：整目录转换。参数：输入目录 输出目录 版本 格式 递归 审核 过滤
    Write-Host "使用 ODA File Converter：$exe"
    & $exe (Resolve-Path $Src).Path (Resolve-Path $Out).Path "ACAD2018" "DWG" "0" "1" "*.DXF" | Out-Null
    foreach ($f in $files) {
        $dwg = Join-Path $Out ($f.BaseName + ".dwg")
        if (Test-Path $dwg) { Write-Host "DWG  $($f.BaseName)" -ForegroundColor Green }
        else { $fail++; Write-Host "DWG 失败 $($f.Name)" -ForegroundColor Red }
    }
} else {
    Write-Host "使用 AutoCAD：$exe"
    # accoreconsole 的脚本文件按系统 ANSI 代码页读取（中文 Windows 为 GBK）：写成 UTF-8 会让中文文件名变乱码
    $acp = [System.Globalization.CultureInfo]::CurrentCulture.TextInfo.ANSICodePage
    try { $enc = [System.Text.Encoding]::GetEncoding($acp) } catch { $enc = [System.Text.Encoding]::GetEncoding(936) }

    function Invoke-Cad([string]$dxf, [string[]]$lines, [int]$timeoutSec = 180) {
        $scr = Join-Path $env:TEMP ("kcylp_" + [guid]::NewGuid().ToString("N").Substring(0, 8) + ".scr")
        [System.IO.File]::WriteAllText($scr, (($lines -join "`r`n") + "`r`n"), $enc)
        # 超时保护：脚本一旦卡在某个提示上，到时间强制结束，不会无限挂起
        $p = Start-Process -FilePath $exe -ArgumentList @("/i", "`"$dxf`"", "/s", "`"$scr`"") `
                           -NoNewWindow -PassThru -RedirectStandardOutput ([System.IO.Path]::GetTempFileName())
        if (-not $p.WaitForExit($timeoutSec * 1000)) {
            try { $p.Kill() } catch { }
            Write-Host "  超时 ${timeoutSec}s，已中止" -ForegroundColor Yellow
        }
        Remove-Item $scr -ErrorAction SilentlyContinue
    }

    foreach ($f in $files) {
        $dwg = Join-Path $Out ($f.BaseName + ".dwg")
        if (Test-Path $dwg) { Remove-Item $dwg -Force }      # 已存在时 SAVEAS 会多问一句“是否替换”，先删掉
        # 脚本里空格等于回车：路径必须加双引号，否则含空格的目录会被截断、命令卡在提示上
        Invoke-Cad $f.FullName @("FILEDIA", "0", "SAVEAS", "2018", ('"' + $dwg.Replace("\", "/") + '"'), "QUIT")
        if (Test-Path $dwg) {
            Write-Host "DWG  $($f.BaseName)" -ForegroundColor Green
        } else {
            $fail++
            Write-Host "DWG 失败 $($f.Name)（可能含外部参照或字体缺失）" -ForegroundColor Red
        }
    }
}

Write-Host "输出目录：$Out"
if ($fail -gt 0) { exit 1 }
