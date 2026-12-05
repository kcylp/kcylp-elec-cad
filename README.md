# kcylp · 电气施工图智能技能

> 把一份技术方案 / 技术协议 / 配置清单，变成能直接交柜厂制造的整套电气与自控施工图、材料表和设计说明。
>
> **版本 2.0** ｜ **适用于** WorkBuddy / Claude Code / DeepSeek harness / Kun / Codex ｜ **作者** 殷力鹏

---

## 这是什么

`kcylp` 是一套面向**工业低压配电与自控成套**的施工图生成技能（Skill）。它不是画草图工具，也不是 PPT 里的示意图生成器；它按设计院的出图规矩（GB/T 6988.1 / GB/T 4728 / GB/T 5094）产出**可用于柜厂制造、可用于图纸会审、可随投标文件提交**的正式图册。

输入是工程师手上的真实设计输入：

- 技术方案 / 技术协议（Word、PDF、Markdown）
- 配置清单 / 元器件清单（Excel、CSV）
- 柜体、回路、PLC 模块、IO 点表等结构化参数

输出是一整套可交付成果：

| 交付物 | 内容 |
|---|---|
| **图册（DXF / DWG / PDF / PNG）** | 封面、图纸目录、设计说明、低压配电系统图、PLC 配置图、控制原理图、端子排图、柜内布置图、主要设备材料表 |
| **材料表（Excel 多工作表）** | 材料表 / IO 点表 / 电缆表 / 柜体表 / 校验报告，逐条带型号出处 |
| **校验报告（文本）** | 每次出图自动执行质量门，错误 0 才允许交付 |

一句话验收：**一套图交到柜厂，电工能照着配线；一份材料表交到采购，型号能直接下单。**

---

## 为什么可信

工业出图最怕两件事：**型号编错、图纸画错**。`kcylp` 用两条硬约束把这两件事钉死。

### 一、型号全部来自已核验型号库，禁止编造

- 内置型号库覆盖 **14 个主流品牌系列、30,000+ 个可订货型号**（其中 2,331 条为逐条手工录入核对）。
- 每个型号都能**追溯到厂家官方样本的具体页码**，登记在 `catalog/sources.csv`，附官方 URL 与 sha256。
- 选型引擎只从库内取型号；**查不到就报错，绝不猜、不编**。图纸上永远不会出现「待确认」「TBD」「XXX」。
- 库里没有的，走标准补录流程：抓官方样本 → 抽取候选 → 人工核对 → 入库。经销商转载、二手资料一律标记待核，不自动选用。

### 二、出图有质量门，不是「画出来就算」

每次 `build` 都会跑一遍自检，任何一条不合格都要回到生成器改几何，不允许靠「调大容差」掩盖：

| 检查项 | 说明 |
|---|---|
| `MODEL` | 每个型号必须在库中精确匹配 |
| `TEXT` | 禁用词、文字出框、文字压线、文字互相压叠 |
| `WIRE` | 导线悬空端 |
| `MA` | 防爆柜器件的煤安证有效性 |
| `CABLE` | 电缆载流量校核 |
| `PLC` | 模块点数与 IO 表是否匹配 |

验收标准是**全册 0 错误、0 警告**。本项目自带的回归测试（12 项）会强制这条门禁。

---

## 能画什么图

### 低压配电系统图（单线图）

竖向主母线、进线断路器 + 电流互感器 + 电流表、浪涌保护器（SPD）、逐回路的断路器 / 接触器 / 热继 / 电缆、N 排与 PE 排，与右侧表格逐行对齐，含台数与规格说明。

### PLC 配置图

按模块真实宽度画的机架正视图、模块表（槽位 / 类别 / 订货号 / 名称 / DI / DO / AI / AQ）、IO 点数与余量校核、24V 电源容量核算、接地与屏蔽要求。

### 控制原理图（7 种 + 双电源）

GB/T 6988.1 展开图画法：顶部功能说明栏、图区编号栏、L/N 母线、线圈与指示灯统一落最下行、触点索引（常开 / 常闭 / 主触点）、导线线号、端子号。

| 控制方式 | 要点 |
|---|---|
| 直接启动 `DOL` | 基本启停、自锁、就地/远方、指示 |
| 星三角 `YD` | -KM1 主 / -KM3 星接 / -KM2 角接，-FR 按 0.58Ie 整定，互锁 |
| 变频 `VFD` | 变频器功能框、4~20mA 给定与反馈、故障干接点 |
| 软起 `SOFT` | 软起动器 + 旁路接触器、软停控制 |
| 正反转 `REV` | 两台接触器对调 L1/L3 换相、电气 + 按钮互锁 |
| 双速 `2SPD` | 低速/高速两套绕组、-KT 延时切换、热继按低速整定 |
| 电动阀 `VALVE` | 开/关接触器 + 行程开关到位 + 过力矩保护 |
| **双电源切换 `ATS`** | 常用/备用两路 4 极进线断路器 + CB 级 ATS 机械联锁、切换参数表、安装接线要求 |

### 端子排图

按信号类别分段；端子号、位号、信号说明、量程、内侧去向（PLC 地址）、外侧电缆，PE 与屏蔽层要求。

### 柜内布置图

1:10 柜体立面、安装板与柜门、五分区导轨（按元件真实尺寸）、编号元件表、制造要求。

---

## 安装（三种方式任选）

> 前置条件：电脑装有 **Python 3.10 或更高版本**（python.org 下载，安装时勾选 *Add Python to PATH*）。
> 其余依赖（ezdxf / openpyxl / matplotlib）安装脚本会自动装好，官方源失败自动切清华 / 阿里云镜像。

### 方式 A：一键安装脚本（推荐）

1. 到本仓库 **Releases** 下载对应你所用 AI 助手的压缩包：
   - `kcylp-elec-cad-v2.0-workbuddy.zip` —— WorkBuddy
   - `kcylp-elec-cad-v2.0-claude.zip` —— Claude Code
   - `kcylp-elec-cad-v2.0-deepseek.zip` —— DeepSeek harness
   - `kcylp-elec-cad-v2.0-kun.zip` —— Kun
   - `kcylp-elec-cad-v2.0-codex.zip` —— Codex
   - `kcylp-elec-cad-v2.0.zip` —— 通用包（自动识别本机装了哪个助手）
2. 解压到任意位置（中文路径、带空格路径都可以）。
3. **Windows** 双击 `install.bat`；**macOS / Linux** 在终端执行 `bash install.sh`。

安装脚本会自动完成：找 Python → 装依赖 → 复制到对应技能目录 → 生成启动器 `kcylp.cmd` / `kcylp.sh` → 用示例工程完整出一次图自检。看到「**环境就绪，可以出图**」即安装成功。

### 方式 B：手动指定目录

```bat
:: Windows
install.bat -SkillsDir D:\my-skills
install.bat -Target claude           :: 指定装到 Claude Code 技能目录
install.bat -PythonDir D:\Python312  :: 指定 Python 目录

:: macOS / Linux
bash install.sh --skills-dir ~/my-skills
bash install.sh --target claude
```

### 方式 C：不跑安装脚本

把整个文件夹放进 AI 助手的技能目录，在助手里说一句「**先跑 kcylp doctor 自检**」，它会按 `SKILL.md` 第 0 节自己装依赖。

### 安装到哪

| 本机有 | 技能目录 |
|---|---|
| WorkBuddy | `~/.workbuddy/skills/kcylp-elec-cad` |
| Claude Code | `~/.claude/skills/kcylp-elec-cad` |
| DeepSeek harness | `~/.dsh/skills/kcylp-elec-cad` |
| Kun | `~/.kun/skills/kcylp-elec-cad` |
| Codex | `~/.codex/skills/kcylp-elec-cad` |

---

## 怎么用

### 在 AI 助手里（最常用）

装好后，直接在助手对话框里说人话即可：

> 根据这份技术方案画一套低压配电柜施工图，出材料表

> 按这张参考图纸的风格，把这个项目的 PLC 柜画出来

> 帮我核对一下这份配置清单里的型号，能不能买到

助手会按 `SKILL.md` 的流程执行：**读方案 → 生成设计工作簿 → 出图册 + 材料表 → 跑校验报告**。遇到型号查不到或参数矛盾，它会在 PLAN 阶段指出来问你，绝不会编。

### 在命令行里

```bat
kcylp.cmd doctor                          :: 环境自检（Python / 依赖 / 字体 / 型号库 / DWG 转换器）
kcylp.cmd template 设计.xlsx --blank      :: 生成空白设计工作簿
kcylp.cmd template 设计.xlsx              :: 生成带示例数据的工作簿（照格式填）
kcylp.cmd build 设计.xlsx -o 输出目录      :: 出整套图 + 材料表 + 校验报告
kcylp.cmd catalog "NXM-125H/3200 50A"     :: 查型号是否在库、参数是什么、出处在哪
```

（macOS / Linux 把 `kcylp.cmd` 换成 `./kcylp.sh`）

### 设计工作簿怎么填

工作簿共 8 张表：`项目` / `柜体` / `回路` / `PLC配置` / `IO点表` / `电缆` / `电源` / `器件锁定`。核心三张：

- **柜体**：柜号、柜型、尺寸、防护等级、防爆标志、安装地点、进线电压 / 相数 / 容量、备用回路数。
- **回路**：柜号、回路号、回路名称、负荷类型（motor / feeder / lighting / spare / instrument / ups / heater / valve）、功率、电压、相数、**启动方式**（DOL / YD / VFD / SOFT / REV / 2SPD / VALVE）、控制电压、电缆。
- **电源**：需要双电源自动切换时增加一行，**电源角色**填「切换」，**计算电流A** 必填，型号可留空由程序从已核验库选型。

> 型号一律填厂家**完整订货型号**（如 `CDM3S-250S/3300 250A`）。不确定就留空，程序按品牌偏好从库里选；选不到会报错，不会编造。

改动工作簿后重跑 `build` 即可，**不要手工改 DXF**。

### DWG 导出

有 AutoCAD 2018+ 或免费的 ODA File Converter 时，可批量把 DXF 转 DWG：

```powershell
powershell -ExecutionPolicy Bypass -File tools/to_dwg.ps1 -Src 输出目录\01_图纸 -Out 输出目录\DWG
```

两者都没有也没关系——build 直接按 A3 幅面出矢量 PDF，DXF 用 AutoCAD / 中望 / 浩辰都能打开另存。

---

## 目录结构

| 目录 | 说明 |
|---|---|
| `engine/kcylp/` | 设计解析、选型、绘图、BOM、质量门（约 4,800 行） |
| `catalog/` | 型号库：品牌总表、系列规则、逐型号明细、官方样本登记与文本摘录、煤安缓存 |
| `styles/` | 风格档案（`gb-default` 国标默认 + `guqiao-dayuan` 从参考图学习的风格） |
| `tools/` | 命令行、样本抓取、型号抽取、风格学习、DWG 转换、打包 |
| `references/` | 方案解析、选型计算、图纸规范、型号库维护、防爆煤安、错误清单 |
| `tests/` | 回归自测（12 项，全册 0 错误 0 警告门禁） |
| `examples/` | 回归示例工作簿：`basic` 综合示例、`motor-types` 四种启动方式、`all-types` 全类型、`ats-switch` 双电源切换 |
| `docs/` | 本说明与配图 |

> 发布包不含厂家样本 PDF 原件（约 250MB）。每份样本的官方 URL、抓取日期、sha256 登记在 `catalog/sources.csv`，文本摘录在 `catalog/sources/*.txt`，需要时可重新下载核对。`python tools/pack.py --with-pdf` 可打带原件的完整包。

---

## 依赖与环境

- **必需**：Python 3.10+，`ezdxf`、`openpyxl`、`matplotlib`（见 `requirements.txt`）
- **可选**：`pymupdf`、`pypdf`（只在补录型号库时用，见 `requirements-catalog.txt`）
- **可选**：AutoCAD 2018+ 或 ODA File Converter（DWG 导出、从 DWG 参考图学风格）
- **预览中文字体**：Windows / macOS 自带即可；Linux 装 `fonts-noto-cjk` 或 `fonts-wqy-microhei`

---

## 已验证的兼容性

v2.0 在**干净 Python 环境**（无任何依赖）下逐一实测，五个客户端各自完成「解压 → 安装 → 依赖安装 → 自检 → 出图」全链路：

| 客户端 | 安装目标 | 12 项回归测试 | 示例出图 |
|---|---|---|---|
| WorkBuddy | `~/.workbuddy/skills/` | 通过 | 16 张 0 错 0 警 |
| Claude Code | `~/.claude/skills/` | 通过 | 16 张 0 错 0 警 |
| DeepSeek harness | `~/.dsh/skills/` | 通过 | 16 张 0 错 0 警 |
| Kun | `~/.kun/skills/` | 通过 | 16 张 0 错 0 警 |
| Codex | `~/.codex/skills/` | 通过 | 16 张 0 错 0 警 |

技能本身是标准 Skill 包：一个带 YAML 头的 `SKILL.md` + 一套 Python 命令行，任何按 `~/.<助手>/skills/<名字>/` 加载技能的工具都能直接使用。

### 兼容性路线：为什么能跨助手，怎么再加一个

这套技能不依赖任何助手的私有接口。它只有两样东西和一个约定：

1. **一个 `SKILL.md`**：带 YAML 头的描述文件，告诉助手这个技能能做什么、什么情况下触发、按什么步骤执行；
2. **一套 Python 命令行**：`template` / `build` / `catalog` / `doctor` 四个子命令，只要电脑上有 Python 3.10+ 就能跑；
3. **一个目录约定**：技能放在 `~/.<助手>/skills/<技能名>/` 下，助手就能发现它。

所以新增一个助手的支持，只需要三步，不需要改任何引擎代码：

| 步骤 | 做什么 | 在哪 |
|---|---|---|
| 1 | 确认该助手的技能目录名（如 `~/.xxx/skills/`） | 该助手的文档 |
| 2 | 在 `tools/pack.py` 的 `CLIENTS` 字典里加一行：键名、显示名、默认目录、提示语 | 一行代码 |
| 3 | 在 `install.ps1` 的 `-Target` 校验集与 hosts 映射里加上同一个键 | 各一行 |

然后执行 `python tools/pack.py --client <键名>` 即可产出该助手的专用包；`--client all` 会把所有客户端的包和通用包一起打出来。安装脚本、启动器、依赖安装、自检逻辑全部共用，不需要为每个助手维护一份。

**通用包**（不带客户端后缀的那个 zip）用来自动识别：安装时按本机已装目录顺序探测（WorkBuddy → Claude Code → DeepSeek harness → Kun → Codex），找到哪个就装到哪个；都不存在时默认装到 WorkBuddy 目录并给出提示，可用 `-Target` 覆盖。

**不适用的情况**也不少见，提前说明：只支持"读 SKILL.md 并调用命令行"的助手。纯聊天界面、没有本地文件系统和命令执行能力的助手无法使用——这不是兼容性问题，是这类工具本身不具备出图所需的运行环境。

---

## 文档下载

除在线阅读外，安装指南与使用手册各提供 Word 与 PDF 两个版本，可直接打印、可随方案一起发给同事：

| 文档 | 适合谁 | Markdown | Word | PDF |
|---|---|---|---|---|
| 安装指南 | 第一次安装的人，按步骤操作 | [安装指南.md](docs/安装指南.md) | [安装指南.docx](docs/安装指南.docx) | [安装指南.pdf](docs/安装指南.pdf) |
| 使用手册 | 安装完成后，日常出图时查阅 | [使用手册.md](docs/使用手册.md) | [使用手册.docx](docs/使用手册.docx) | [使用手册.pdf](docs/使用手册.pdf) |

Word / PDF 版均为 A4、黑体标题宋体正文、多级编号、每页带「第 X 页 共 Y 页」页码，可直接打印装订。

---

## 已知限制

- 端子排图按 IO 表生成，尚未做跨柜端子对应。
- DWG 参考图学风格需先转 DXF；超大 DWG（>10MB）转换可能要几分钟。
- 控制原理图每柜每种控制方式出「典型原理」一张，实际位号 = 回路号 + 位号，各回路主回路元件在「适用回路表」逐行列出。

---

## 关于作者

**殷力鹏** ｜ 中信重工智能装备有限公司 · 自动化技术部

长期从事煤矿、选煤、水处理等行业的低压配电与自控成套设计与投标工作。这套技能是在大量真实项目出图的基础上沉淀出来的，目标只有一个：**让懂工艺的人，不用记住 CAD 的每一个细节，也能产出经得起审图的正式施工图。**

- GitHub：[@kcylp](https://github.com/kcylp)
- 微信：扫描下方二维码添加

### 关于维护

这套技能从第一版到现在的 2.0，每一条型号逐个核对、每一类图逐张校到零警告。它免费开放给同行使用，也会继续维护下去。

如果它确实为你省下了时间，可以扫下方二维码请作者喝杯咖啡。这是纯粹的心意，不打赏也完全不影响使用和后续更新。

<table>
  <tr>
    <td align="center"><b>支付宝</b><br><img src="docs/images/donate-qr.png" width="200"></td>
    <td align="center"><b>微信</b><br><img src="docs/images/wechat-qr.png" width="200"></td>
  </tr>
</table>

---

## 许可证

本项目仅授权用于个人学习与本单位内部工程出图。未经作者书面许可，不得用于商业转售。型号库数据版权归各厂家所有，引用仅供选型核对。
