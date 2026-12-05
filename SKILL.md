---
name: kcylp-elec-cad
display_name: 开诚电气施工图（kcylp）
display_name_en: kcylp Electrical Construction Drawings
description: "把技术方案 / 技术协议 / 配置清单转成可直接施工的电气与自控施工图：低压配电系统图、PLC 配置图、控制原理图（直接启动/星三角/变频/软起/正反转/双速/电动阀/双电源切换）、端子排图、柜内布置图、主要设备材料表（Excel）与设计说明，输出 DXF（可另存 DWG/PDF）。内置正泰/德力西/西门子/汇川/三菱/明纬等 14 个系列、30863 个可订货型号（其中 2331 条逐条核对），型号逐个可溯源，禁止编造型号；支持按参考图纸风格出图，风格与参考图不一致即为不合格。适用于「根据技术方案画电气图」「画配电柜系统图」「出材料表」「按这张参考图的风格画」等请求。"
description_zh: "把技术方案 / 技术协议 / 配置清单转成可直接施工的电气与自控施工图：低压配电系统图、PLC 配置图、控制原理图（直接启动/星三角/变频/软起/正反转/双速/电动阀/双电源切换）、端子排图、柜内布置图、主要设备材料表（Excel）与设计说明，输出 DXF（可另存 DWG/PDF）。内置正泰/德力西/西门子/汇川/三菱/明纬等 14 个系列、30863 个可订货型号（其中 2331 条逐条核对），型号逐个可溯源，禁止编造型号；支持按参考图纸风格出图，风格与参考图不一致即为不合格。适用于「根据技术方案画电气图」「画配电柜系统图」「出材料表」「按这张参考图的风格画」等请求。"
description_en: "Turn technical proposals, technical agreements and configuration lists into construction-ready electrical drawings: LV distribution single-line diagram, PLC configuration, motor control schematics (DOL/star-delta/VFD/soft starter), terminal diagrams, cabinet layout, bill of materials (Excel) and design notes. Outputs DXF (DWG/PDF via AutoCAD). Verified part-number catalog with per-item sourcing; fabricating model numbers is forbidden. Can follow a reference drawing's style exactly."
examples_zh:
  - "根据这份技术方案画一套低压配电柜施工图，出材料表"
  - "按这张参考图纸的风格，把这个项目的 PLC 柜画出来"
  - "帮我核对一下这份配置清单里的型号，能不能买到"
examples_en:
  - "Draw a complete LV switchgear drawing set from this technical proposal, with a BOM"
  - "Follow the style of this reference drawing and draw the PLC cabinet for this project"
  - "Check whether the model numbers in this configuration list are real and available"
version: "2.0"
metadata: {"openclaw":{"category":"engineering","emoji":"⚡","keywords":["电气施工图","配电系统图","PLC配置图","控制原理图","端子排图","柜内布置图","材料表","BOM","CAD","DXF","DWG","AutoCAD","ezdxf","低压配电","煤矿","防爆","煤安","MA","正泰","德力西","西门子","S7-1200","S7-1500","汇川","变频器","星三角","软启动","技术方案","技术协议","配置清单","kcylp"]},"file_types":["xlsx","csv","docx","pdf","dxf","dwg","png","jpg"]}
---

# 开诚电气施工图（kcylp）

本技能把**技术方案 / 技术协议 / 配置清单**变成一套能直接交柜厂制造的施工图。核心不是"画得像"，而是**每一个型号都能买到、每一根线都接得通、每一张图都有出处**。

## 硬规则（违反即不合格，不得交付）

1. **禁止编造型号。** 所有进入图纸和材料表的型号，必须能在 `catalog/` 已核验库中精确匹配（`kcylp catalog <型号>` 返回"通过"）。查不到就**停下问用户**，或走查证流程补录（见 §5），**绝不**用"相似型号""系列名+推测后缀"凑数。
2. **禁止在图上写"待确认/待定/TBD/XXX/暂定"**。图面只出现确定信息；确实缺的参数，先问清楚再画。质量门会直接判错。
3. **给了参考图纸，风格必须完全服从。** 图框、图层、线宽、字高、字宽比、符号样式、标题栏字段、图幅、布局习惯，一律以参考图为准；不得以"我觉得更好看"为由改动。风格学习见 §4。
4. **先 PLAN，后出图。** 没把方案读懂、没列清楚柜号/回路/负载/控制方式/IO 点之前，不许动手画。
5. **交付即校验。** 生成后必须跑完质量门：`错误 0` 才能交付；警告要逐条判断，能修就修。
6. **防爆场所**：防爆柜内器件必须有有效煤安标志（MA），证书过期或无证不得选用；非防爆柜不做 MA 校核。

## 0. 运行环境（每次开工先确认，30 秒）

本技能是一套 Python 程序 + 型号库，任何电脑装好 Python 3.10+ 就能用（Windows / macOS / Linux）。

**怎么调用**（下文所有 `kcylp <子命令>` 都按这里替换）：

| 情况 | 命令 |
|---|---|
| Windows，技能目录里有 `kcylp.cmd`（跑过 install.bat 就有） | `<技能目录>\kcylp.cmd <子命令>` |
| macOS / Linux，技能目录里有 `kcylp.sh` | `<技能目录>/kcylp.sh <子命令>` |
| 都没有（技能是直接解压/导入的） | `python <技能目录>/tools/kcylp.py <子命令>`；Windows 上 `python` 不可用时用 `py -3` |

**第一次在这台电脑上用，先自检：**

```
kcylp doctor
```

- 全部 `OK` → 直接开工。
- 依赖 `FAIL` → 执行 `python -m pip install -r <技能目录>/requirements.txt`（国内网络慢加 `-i https://pypi.tuna.tsinghua.edu.cn/simple`），再跑一次 doctor。也可以让用户双击技能目录里的 `install.bat`（macOS/Linux：`bash install.sh`），它会自动装依赖、生成 kcylp.cmd 并自检。
- 中文字体 `WARN` → 只影响 PNG/PDF 预览里的中文，DXF 不受影响；按提示装字体。
- DWG 转换器 `--` → 正常，没有 AutoCAD/ODA 时交 DXF + PDF。

输出目录用用户指定的位置；没指定就放在方案文件旁边的 `施工图_<项目名>/`，**不要**写进技能目录。

## 1. 工作流程

### 第 0 步：PLAN（必做，先写再画）

读方案后，先用一段结构化文字向用户确认（不要直接开画）：

- 项目/子项/图号前缀/图幅/比例/设计阶段
- 柜体清单：柜号、名称、柜型（GGD/GCK/XL-21/防爆箱）、外形尺寸、防护等级、安装地点、是否防爆
- 回路清单：回路号、名称、负载类型（电机/风机/泵/照明/加热/阀门）、功率、电压、相数、启动方式（DOL/YD/VFD/SOFT/REV/2SPD/VALVE）、控制电压
- PLC：站号、CPU 型号、模块清单（槽位/型号/点数）
- IO 点表：位号、说明、信号类型、量程、端子号、电缆号
- 电源：市电/UPS/切换装置、容量、后备时间
- 电缆：型号、截面、长度、敷设方式
- 参考图纸（可选）：文件路径 → 先做风格学习

PLAN 输出后**等用户确认或补充**，再进入第 1 步。用户说"就按这个来"则直接继续。

### 第 1 步：生成设计工作簿

```
kcylp template 设计.xlsx          # 带示例行
kcylp template 设计.xlsx --blank  # 空白模板（推荐）
```

工作簿 8 个工作表，字段见 §3。把 PLAN 的内容填进去；型号列**可以留空**，由选型引擎从型号库自动选（推荐），也可手填已核验型号。

### 第 2 步：选型与校验

```
kcylp build 设计.xlsx -o 输出目录
```

引擎按 §6 的规则完成：电动机电流计算、断路器/接触器/热继/电缆选型、PLC 点容量校核、柜内排布，然后逐张出图。

### 第 3 步：质量门

`校验报告.txt` 必须 `错误 0`。然后**逐张看预览图**（`预览/*.png`），确认：

- 文字不出框、不压线、不压叠
- 导线无悬空端、符号端口对齐
- 表格列宽合理、型号未被截断成半截
- 标题栏项目名/图号/张次正确

### 第 4 步：交付

输出目录结构：

```
输出目录/
  01_图纸/            *.dxf（AutoCAD 打开后可另存 DWG）
  PDF/*.pdf           A3 矢量 PDF（可直接打印、交审）
  *-材料表.xlsx       材料表 / 电缆表 / IO 点表 / 柜体表 / 校验报告
  预览/*.png          逐张预览（用于目检和汇报）
  校验报告.txt
  manifest.json
```

有 AutoCAD 时可用 `tools/to_dwg.ps1` 批量转 DWG（见 §8）；PDF 由 build 直接出，不依赖 AutoCAD。

## 2. 常用命令

| 命令 | 用途 |
|---|---|
| `kcylp doctor [--full]` | 环境自检（Python/依赖/中文字体/型号库/DWG 转换器；--full 再完整出一次示例图） |
| `kcylp template <xlsx> [--blank]` | 生成设计工作簿模板 |
| `kcylp build <xlsx> -o <dir> [--style gb-default] [--no-preview]` | 出整套图 + 材料表 |
| `kcylp preview <dxf> <png>` | 单张 DXF 转预览 |
| `kcylp styles` | 列出可用风格 |
| `kcylp catalog <型号> [--brand 正泰]` | 查型号是否在核验库内 |
| `python tools/style_learn.py <参考.dwg或.dxf> --name <风格名>` | 从参考图学习风格 |
| `python tools/fetch_source.py <SOURCE_ID> <官方URL> --brand <品牌> --title <标题>` | 抓取官方样本建档（只收官方域名，遇防护不绕过） |
| `python tools/ingest_*.py …` / `catalog_ingest.py` | 从官方样本抽型号入库，见 `references/04-型号库维护.md` |
| `powershell -File tools/to_dwg.ps1 -Src <dir>/01_图纸 -Out <dir>/DWG` | DXF 批量转 DWG（AutoCAD 任意版本或免费 ODA File Converter） |
| `python tools/pack.py` | 打发布包 `dist/kcylp-elec-cad-v<版本>.zip`（给别人装） |
| `python tests/run_tests.py` | 回归自测（12 项） |

## 3. 设计工作簿字段

### 项目
项目名称 `project`、子项名称 `subproject`、套图名称 `drawing_set`、图号前缀 `drawing_prefix`、设计单位 `company`、设计阶段 `stage`、日期 `date`、比例 `scale`、图幅 `paper`、版次 `rev`。

### 柜体
柜号 `cabinet`、名称 `name`、柜型 `kind`、宽 `w`、高 `h`、深 `d`（mm）、防护等级 `ip`、防爆标志 `ex`（如 ExdIIBT4，非防爆留空）、安装地点 `location`、进线电压 `u_in`、相数 `phases`、计算容量 `cap_kw`、备用回路数 `spare`。

### 回路
柜号 `cabinet`、回路号 `no`、回路名称 `name`、负载类型 `kind`（motor/lighting/heater/valve/other）、功率 `kw`、电压 `u`、相数 `phases`、启动方式 `start`（DOL 直接 / YD 星三角 / VFD 变频 / SOFT 软起 / REV 正反转 / 2SPD 双速 / VALVE 电动阀）、转速 `speed`、控制电压 `u_ctrl`、就地/远方 `mode`、电缆型号 `cable_model`、电缆截面 `cable_mm2`、备注 `note`。（断路器/接触器/热继可留空自动选；手填则作为锁定值）

### PLC配置
站号 `station`、站名 `station_name`、机架 `rack`、槽位 `slot`、类别 `kind`（CPU/DI/DQ/AI/AQ/CM/PSU）、品牌 `brand`、型号 `model`、数量 `qty`、备注 `note`。

### IO点表
站号 `station`、地址 `addr`、位号 `tag`、说明 `desc`、信号类型 `sig`（DI/DO/AI/AQ/RTD/TC）、量程 `range`、端子号 `term`、电缆号 `cable`、备注 `note`。

### 电缆
编号 `id`、起点 `src`、终点 `dst`、型号 `model`、芯数×截面 `spec`、长度 `len`、敷设方式 `lay`、备注 `note`。

### 电源
柜号 `cabinet`、编号 `id`、类型 `kind`（UPS/市电/切换）、品牌 `brand`、型号 `model`、容量 `va`、输入 `in`、输出 `out`、后备时间 `backup_min`、备注 `note`。

### 锁定器件
柜号 `cabinet`、回路号 `circuit`、位号 `tag`、类别 `kind`、品牌 `brand`、型号 `model`、数量 `qty`、备注 `note`。（方案里点名的器件放这里，绕过自动选型）

## 4. 风格：参考图纸说了算

用户给了参考图（DWG/DXF/PDF/照片）：

1. 先跑 `python tools/style_learn.py <参考图> --name <风格名>`，得到 `styles/<风格名>/`（style.json + titleblock.dxf + symbols.dxf + preview.png）。
2. **核对** preview.png 与参考图：图框比例、层次、字高、线宽、标题栏字段是否一致；不一致就调 style.json 再学，直到一致。
3. 出图时 `--style <风格名>`。
4. 交付前把成图与参考图并排放，逐项对比；风格不一致即为不合格。

无参考图时用内置 `gb-default`（A3 横框、GB/T 14689 图幅、GB/T 4728 符号）。

## 5. 型号库：只进核验过的

- 每个型号在 `catalog/items/<品牌>.csv` 里有完整订货号、规格、外形尺寸、出处（样本 ID + 页码）。
- 系列规则在 `catalog/series/<品牌>.json`：模板 + 轴 + 约束 + 查表，用于生成合法组合并做校验。
- 拿不到官方样本的，登记到 `catalog/brands.json` 并标 `browser_required`，**不得凭记忆补型号**。
- 新增型号流程：`fetch_source.py` 抓官方样本 → `catalog_ingest.py extract` 抽候选 → 人工核对（订货号、参数、页码）→ `import` 入库。
- 经销商转载、二手样本一律标 `verify_pending`，不得自动选用。

## 6. 选型规则（内置）

- 电动机额定电流按 380V 三相功率表；单相/220V 按功率因数折算。
- 断路器：`In ≥ 1.25 × Ie`（电机回路按 1.3 倍），并按短路分断能力校核。
- 接触器：按 AC-3 使用类别对应功率档，线圈电压/频率与控制回路一致。
- 热继电器：整定范围覆盖 `0.95~1.05 × Ie`。
- 电缆：按载流量表（B1/C 敷设）选取，`载流量 ≥ 断路器 In`；长距离按电压降复核（>5% 报警）。
- PLC：IO 点数不得超过模块容量；模拟量与数字量分开统计；24V 负载按 1.3 倍余量配电源。
- 防爆柜：所有器件查煤安证有效期，过期/无证报错。

## 7. 控制原理图画法（GB/T 6988.1 / IEC 61082-1 展开图）

- 上方功能说明栏逐支路写作用，下方图区编号栏；L 母线在上、N 母线在下，线圈和指示灯统一落在最下一行。
- 参照代号按 GB/T 5094 / GB/T 20939（IEC 81346）：-QF -KM -FR -KA -KT -SB -SS -SA -HR/-HG/-HY/-HW -X1 -FU -UF/-UR -M。
- 符号按 GB/T 4728：按钮/急停蘑菇头/旋钮/热继触点/延时触点带各自操作件；端子号 13-14、21-22、95-96、97-98、A1-A2、X1-X2。
- 线圈下方给触点索引：左列常开所在图区（主触点记"主"），右列常闭所在图区。
- 导线号写在导线左侧，端子号写在器件右侧；相线侧奇数编号。
- 指示灯/按钮颜色按 16D303：运行红、停止绿、故障黄、电源白；启动绿、停止红、急停红色蘑菇头。
- 星三角：-KM1 主、-KM2 角接、-KM3 星接，-FR 串在相绕组回路按 0.58Ie 整定，-KM2/-KM3 电气互锁。
- 正反转：两台接触器对调 L1/L3（斜线换相），电气互锁 + 按钮互锁，两方向共用 -FR。
- 双速（双绕组）：-KM1 低速、-KM2 高速，经 -KT 延时并确认低速运行后切换，热继按低速整定。
- 电动阀：-KM1 开、-KM2 关，-SQ1/-SQ2 行程开关到位断开，-FR 作过力矩保护。
- 双电源切换：常用/备用两路各经 4 极进线断路器 -QF1/-QF2 进 CB 级 ATS -ATS1（内置机械联锁 + 控制器电气联锁），合闸信号为有源 AC230V 只接柜内灯，发电机启动/切换故障为无源干接点经 -X1 引出；切换参数表按 0～180s。“电源”表加一行（电源角色=切换，计算电流A 必填）即自动出这张图。
- 变频器/软起只按功能标注控制端子（启动输入、公共端、故障输出、4~20mA），不编造某品牌端子名。

## 8. DWG 导出

```
powershell -ExecutionPolicy Bypass -File tools/to_dwg.ps1 -Src 输出目录\01_图纸 -Out 输出目录\DWG
```

自动找本机 AutoCAD（任意版本的 `accoreconsole.exe`），没有就找免费的 ODA File Converter；都没有时交 DXF + `PDF/`（AutoCAD/中望/浩辰均可打开 DXF 另存 DWG）。
PDF 由 build 直接按 A3 幅面出矢量图，不依赖 AutoCAD。

## 9. 出问题怎么办

- **型号查不到** → 问用户要样本/配置清单原件；或按 §5 建档。不要猜。
- **图纸有警告** → 先看 `校验报告.txt` 的坐标，回到对应生成器改几何；不要靠"调大容差"掩盖。
- **风格对不上** → 回 §4 重学，不要手动改单张图。
- **方案本身矛盾**（如 7.5kW 配 63A 断路器）→ 在 PLAN 阶段指出，由用户确认后按确认值出图。

## 10. 参考文件

- `references/01-方案解析.md`：从技术方案/协议/清单提取设计要素的检查表
- `references/02-选型计算.md`：电流、断路器、接触器、热继、电缆、PLC 容量计算与表格
- `references/03-图纸规范.md`：GB 图幅、图层、线宽、字高、符号、标题栏
- `references/04-型号库维护.md`：建档、抽取、核验、入库的完整流程
- `references/05-防爆与煤安.md`：防爆型式、区域划分、MA 证书核验
- `references/06-常见错误清单.md`：交付前逐条自查
