# 技能架构说明

本文档记录 `dsh-health-report` 的内部结构、文件职责与设计决策，供维护者参考。
面向使用者的说明见 [README.md](README.md)；工作流见 [SKILL.md](SKILL.md)。

## 一、概述

| 项目 | 值 |
|------|-----|
| 技能名 | dsh-health-report |
| 类型 | 流程型（多步骤固定工作流） |
| 位置 | `~/.agents/skills/dsh-health-report/` |
| 规模 | 20 个文件，约 234 KB |
| 规范 | SKILL.md ≤ 500 行，当前 242 行 |

## 二、目录结构

```text
dsh-health-report/
├── SKILL.md                    主控：AI 只读它即可跑完全流程
├── README.md                   门面：面向使用者
├── ARCHITECTURE.md             本文档
│
├── scripts/                    确定性计算
│   ├── extract_labs.py         PDF → labs.json
│   ├── build_trend.py          labs.json → trend.json
│   ├── risk_score.py           trend.json → risk.json
│   ├── reference_lookup.py     按性别年龄查标准区间
│   ├── body_metrics.py         身高体重 → BMI / 目标体重
│   ├── build_charts.py         产出①：分组趋势图
│   ├── build_plan.py           产出③：A4 计划表
│   └── export_ranges_xlsx.py   标准库 JSON → Excel
│
├── references/                 知识库（按需加载）
│   ├── indicator-glossary.md   指标白话解释
│   ├── report-outline.md       报告三段式骨架
│   ├── layout-patterns.md      4 种报告版式解析规则
│   ├── clinical-thresholds.md  风险分层与阈值
│   └── reference-ranges.md     参考区间出处说明
│
└── assets/                     数据与模板
    ├── reference-ranges.json   ★ 核心数据源（81 项指标）
    ├── reference-ranges.xlsx   人类可读镜像（生成物）
    ├── questionnaire.md        问诊清单
    ├── profile-template.json   问卷数据结构
    └── plan-template.json      计划表数据结构
```

## 三、三层职责划分

设计原则：**把「确定性计算」与「需要判断的事」分开**。

| 层 | 目录 | 动词 | 为什么这样分 |
|----|------|------|-------------|
| 主控 | SKILL.md | 调度 | AI 加载技能只读一个文件，靠它决定后续动作 |
| 计算 | scripts/ | 算 | 数值不能每次让 AI 重推，否则两次结果可能不同 |
| 知识 | references/ | 查 | 知识量大，全放 SKILL.md 会突破 500 行上限 |
| 数据 | assets/ | 存 | 需被脚本直接读取，故用 JSON 而非 Markdown |

## 四、数据流

```text
体检 PDF
   │  extract_labs.py（识别版式、提取、置信度自检）
   ▼
labs.json ── 人工核对（断点，不可跳过）
   │  build_trend.py（套用统一参考区间、算趋势与断档）
   ▼
trend.json
   │  risk_score.py（心血管风险分层）
   ▼
risk.json
   │
   ├── build_charts.py ──▶ 产出① 健康趋势总览.xlsx（报告 ≥ 2 份时）
   ├── AI 撰写       ──▶ 产出② 体检分析报告
   └── build_plan.py  ──▶ 产出③ 健康管理计划表

旁路工具：
  reference_lookup.py  按性别年龄查标准区间
  body_metrics.py      身高体重 → BMI / 目标体重
  export_ranges_xlsx.py 标准库 JSON → Excel
```

前三个脚本是**串行管道**，产出工具是**并列**的。

## 五、文件职责详表

### 主干

| 文件 | 行数 | 职责 |
|------|------|------|
| SKILL.md | 242 | 8 步工作流、分析原则、错误处理、禁止事项 |
| README.md | 56 | 四个产出是什么、怎么用 |
| ARCHITECTURE.md | — | 本文档 |

### scripts/

| 脚本 | 行数 | 输入 → 输出 | 职责 |
|------|------|-------------|------|
| extract_labs.py | 525 | PDF → labs.json | 识别 4 种版式，提取检验值，输出置信度 |
| build_trend.py | 224 | labs.json → trend.json | 多年度合成序列，套用统一区间，标记异常年 |
| risk_score.py | 245 | trend.json → risk.json | 指南风险分层，算个人化目标 |
| reference_lookup.py | 186 | 命令行 → 查询结果 | 按性别年龄查区间，可判定单值 |
| body_metrics.py | 187 | 身高体重 → BMI | WS/T 428 反推目标体重 |
| build_charts.py | 237 | trend.json → xlsx | 按系统分组出图，< 2 份报告拒绝执行 |
| build_plan.py | 275 | plan.json → docx | A4 单页计划表 |
| export_ranges_xlsx.py | 373 | JSON → xlsx | 导出可读 Excel，带文件占用检测 |

### references/

| 文档 | 行数 | 读取时机 |
|------|------|---------|
| indicator-glossary.md | 222 | 撰写逐项解读时 |
| reference-ranges.md | 162 | 追溯数据出处时 |
| report-outline.md | 135 | 撰写报告时 |
| layout-patterns.md | 129 | 解析 PDF 时 |
| clinical-thresholds.md | 106 | 判定风险时 |

### assets/

| 文件 | 规模 | 职责 |
|------|------|------|
| reference-ranges.json | 2230 行 / 61 KB | 核心数据源，81 项指标 |
| reference-ranges.xlsx | 31 KB | 可读镜像，6 个工作表 |
| questionnaire.md | 58 行 | 问诊清单 |
| profile-template.json | 36 行 | 问卷数据结构 |
| plan-template.json | 44 行 | 计划表数据结构 |

## 六、核心设计机制

### 机制一：数据与代码分离

81 项参考区间集中在一个 JSON，8 个脚本共用。修改标准只需改一处。

这是技能最初要解决的问题 —— 不同医院的参考区间不一致，若分散在各脚本中，改动成本极高。

### 机制二：双重表述与单向同步

```text
reference-ranges.json  ──export_ranges_xlsx.py──▶  reference-ranges.xlsx
   机器读（唯一真相）                                 人读（只读投影）
```

**同步是单向的。** 手动编辑 Excel 会被下次导出覆盖，此规则已写入 SKILL.md 禁止事项。

`export_ranges_xlsx.py` 在写入前检测文件占用，被 Excel 打开时给出提示而非堆栈报错。

### 机制三：置信度与强制核对

`extract_labs.py` 对每条数据输出 `confidence` 与 `issues`，低置信度条目必须对照原文核对。

该机制源于实际故障：

| 指标 | 正确值 | 误提取值 | 原因 |
|------|--------|----------|------|
| 白细胞计数 | 6.50 | 1.032 | 误取尿常规的尿比重 |
| 白蛋白 | 45.0 | 2.1 | 误取白蛋白/球蛋白比值 |
| 尿素 | 5.2 | 13 | 误取 13C 尿素呼气试验 |
| 同型半胱氨酸 | 12.0 | 26 | 误取审核时间戳 |

跳过核对会直接产出错误结论。

### 机制四：参考区间的三层来源标注

| 级别 | 含义 | 数量 |
|------|------|------|
| 一级 | 标准/指南原文直接列出该数值 | 61 |
| 衍生 | 基于标准，但涉及换算、检测系统选择或区间外推 | 5 |
| 二级 | 标准未覆盖，取自指南、操作规程或试剂说明书 | 15 |

「衍生」与「二级」的区别：前者出处是标准但数值不是照抄，后者出处本身不是标准。

### 机制五：参考区间与目标值分离

| 层 | 用途 | 数据位置 |
|----|------|---------|
| reference | 判断「是否超出化验正常范围」 | `rules` |
| target | 判断「是否达标」 | `target` / `target_by_risk` |

例：尿酸 380 μmol/L 在参考区间（≤428）内属正常，但目标值 <360 时仍属超标。
只看化验单箭头会漏掉真正需要干预的人。

## 七、维护指南

### 修改参考区间

1. 编辑 `assets/reference-ranges.json`
2. 运行 `python3 scripts/export_ranges_xlsx.py`
3. 运行 `python3 scripts/reference_lookup.py --sex 男 --age 40 --indicator ALT` 抽查

**禁止手工编辑 `reference-ranges.xlsx`。**

### 新增指标

必须满足：数值能在 `meta.sources` 所列标准原文中查到。无出处不得录入。

JSON 字段规范：

```json
"指标名": {
  "name_cn": "中文名",
  "alias": ["别名1", "别名2"],
  "unit": "单位",
  "rules": [
    {"sex": "male|female|any", "age_min": 18, "age_max": 120, "low": 9, "high": 50}
  ],
  "source": "sources 中的 key",
  "source_level": "primary|derived|secondary",
  "source_desc": "具体依据说明",
  "note": "补充说明（可选）"
}
```

### 新增报告版式

在 `scripts/extract_labs.py` 中扩展解析逻辑，并在 `references/layout-patterns.md` 补充该版式特征与陷阱。

## 八、已知限制与改进方向

### 限制一：extract_labs.py 已 525 行

承担 4 种版式解析。若新增第 5 种（如其他连锁体检机构），建议按版式拆分：

```text
scripts/
  extract_labs.py       主入口，负责调度
  parsers/
    parser_aikang.py
    parser_ruici.py
    parser_huashan.py
```

当前 4 种版式已覆盖主流体检机构，暂不需要拆分。

### 限制二：无官方身高-体重对照表标准

WS/T 428-2013 只规定 BMI 分类，未按身高列体重范围。目标体重由
`23.9 × 身高(m)²` 反推。Broca 等民间公式（身高−105）无国家标准依据，未采用。

### 限制三：部分指标无权威参考区间

Lp-PLA2、脂联素、胃泌素17、胃蛋白酶原、血清铁蛋白等，见
`reference-ranges.json` 的 `excluded` 段。

### 改进方向

- 影像学报告（CT、超声）的结构化提取
- 个人基线：以历史正常年份的均值 ± 2SD 作为个人参考带
- 多用户档案管理（当前按工作目录隔离）

## 九、变更记录

| 日期 | 变更 |
|------|------|
| 2026-12-28 | 首版：8 步工作流、3 个核心脚本 |
| 2026-12-28 | 重构为多个产出（趋势图 / 分析报告 / 计划表） |
| 2026-12-28 | 参考区间规范表 34 项 → 76 项，覆盖 WS/T 404 全部 10 部分 |
| 2026-12-28 | 新增 Excel 镜像与单向同步机制 |
| 2026-12-29 | 补充 CA19-9、小而密LDL、胰岛素、C肽、TPOAb，共 81 项 |
| 2026-12-29 | 出处精确到「发布机构 + 年份 + 具体依据」，引入三级来源标注 |
| 2026-12-29 | 新增 body_metrics.py 与身高-体重对照表，BMI 增加 65 岁以上分段 |
| 2026-12-31 | 产出扩展为四个：新增趋势大图 PNG（每指标一图拼合），分析报告改出 docx |
