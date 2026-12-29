---
name: dsh-health-report
description: 读取多年度体检报告 PDF，结合问卷做跨年趋势分析与指南分层风险评估，输出个人化健康管理计划。当用户提供体检报告要求解读、追问历年指标趋势、或需要健康风险评估与干预建议时触发。
title: 体检报告分析与健康风险管理
category: 效率
---

# 体检报告分析与健康风险管理

把历年体检报告变成可执行的健康管理方案。核心价值不在于「这次哪项超标」，而在于**从多年数据中找出真正的驱动因素与趋势**，再按指南给出个人化目标。

## 技能工作流

调用 `todo_write` 工具创建待办任务：

采集报告 → 提取数据 → 人工核对 → 收集问卷 → 趋势分析 → 风险评估 → 产出总览图与分析报告 → 输出计划表

### 产出物一览

| 产出 | 何时生成 | 内容 |
|------|----------|------|
| ① 健康趋势总览.xlsx | 报告 ≥ 2 份 | 按系统分组的折线图 + 数据表 |
| ② 体检分析报告 | 始终 | 总结 → 逐项解读 → 四类建议 |
| ③ 健康管理计划表 | 始终 | A4 单页，可打印贴墙 |

### 步骤 1：采集报告与识别版式

从工作目录收集全部体检 PDF，先判断每份报告属于哪种情形：

| 情形 | 判断方法 | 处理 |
|------|----------|------|
| 文本型 PDF | `pypdf` 提取出中文 > 500 字 | 交给 `scripts/extract_labs.py` |
| 扫描件（无文字层） | 提取文本为空或中文 < 500 字 | 渲染为图片，逐页视觉读图后手工录入 |
| 扫描件（带 OCR 文字层） | 有文字但含大量错字、数字被拆开（`5. 66`） | 仍可提取，但整份标记为低置信，必须读图核对 |
| 非体检文档 | 首页无「体检报告」字样 | 跳过并在报告中说明 |

同一目录下文件名常与内容不符（例如名为 `2025.pdf` 实为 2026 年报告）。以报告首页的**体检日期**为准，不要相信文件名。

扫描件经 OCR 后仍会带文字层，脚本据此给出 `quality_warnings`（如「数字被大量拆开」）。出现警告时该份报告的**全部条目**都会被标为低置信，必须逐项读图核对数值，不能直接采信。

### 步骤 2：提取检验数据

对每份文本型 PDF 执行：

```bash
python3 scripts/extract_labs.py 报告1.pdf 报告2.pdf -o labs.json
```

脚本会自动识别 4 种版式（爱康/瑞慈/华山/爱康分行式），并输出每条结果的 `confidence` 与 `issues`。

扫描件用 `document_render` 渲染为图片后读图，把结果手工补进 `labs.json`，`source` 字段填写页码。

### 步骤 3：人工核对（不可跳过）

脚本必须配合核对才能进入分析。核对方法：

1. 打开 `labs.json`，筛出 `confidence` 为 `low` 的条目
2. 对照原文核实这些条目，修正或删除
3. 抽样复核覆盖率最高的 5 项核心指标（ALT、LDL-C、总胆固醇、尿酸、肌酐）

核对时重点排查三类错位：数值落在参考区间内、数值与区间数量级不符、来自「异常汇总行」而非检验明细。

### 步骤 4：收集问卷

读取 `assets/questionnaire.md`，把全部问题一次性交给用户（用 `ask_user_question` 或直接列出）。必答项缺失会导致风险分层失效。

用户回答后按 `assets/profile-template.json` 的结构保存为 `profile.json`。

### 步骤 5：趋势分析

```bash
python3 scripts/build_trend.py labs.json --questionnaire profile.json -o trend.json
```

输出包含：每项指标的逐年序列、异常年份、变化百分比、断档年份、从未检测的核心指标。

**参考区间统一**：脚本自动读取 `assets/reference-ranges.json`，按问卷中的性别与年龄取标准区间，覆盖报告上各院不一致的参考值。所有阈值引用 WS/T 404/405 与国家级指南，出处见 [references/reference-ranges.md](references/reference-ranges.md)。

**体格指标计算**：身高体重不设固定区间，按 BMI 反推个体化目标：

```bash
python3 scripts/body_metrics.py --height 170 --weight 70 --age 45
python3 scripts/body_metrics.py --table     # 生成身高-体重对照表
```

依据 WS/T 428-2013。Broca 等民间公式（身高−105）无国家标准依据，不得使用。

**Excel 同步**：规范表同时维护一份 Excel 供人阅读。每次修改 JSON 后必须重新导出：

```bash
python3 scripts/export_ranges_xlsx.py
```

不要手动编辑 `assets/reference-ranges.xlsx`，它是 JSON 的只读投影。

需要单独核对某项时：

```bash
python3 scripts/reference_lookup.py --sex 男 --age 46 --indicator ALT --value 70
```

对输出做三件事：
- 找出**贯穿多年持续恶化的指标**（这是真正的风险源）
- 找出**反复异常但自动回落的指标**（多为可逆的代谢问题）
- 找出**中间年份断档的指标**（体检套餐缺项，是监测盲区）

### 步骤 6：风险评估

```bash
python3 scripts/risk_score.py trend.json --questionnaire profile.json -o risk.json
```

按《中国血脂管理指南（2023）》做心血管风险分层，得出个人化的 LDL-C 目标值，并逐项判定是否达标。

风险分层依赖问卷中的危险因素（吸烟、高血压、糖尿病、家族史、慢病肾病、肥胖、颈动脉斑块）。分层依据与阈值见 [references/clinical-thresholds.md](references/clinical-thresholds.md)。

**注意两层标准的区别**：`reference`（标准参考区间）判断「是否超出化验正常值」，`target`（个人目标值）判断「是否达标」。以 LDL-C 为例，参考上限 3.4，但中危人群目标为 2.6——查不出箭头不代表达标。

### 步骤 7：产出三个文件

根据报告份数决定产出。三个产物的分工：总览图给眼睛看，分析报告给脑子看，计划表给手用。

| 产出 | 触发条件 | 作用 |
|------|----------|------|
| ① 健康趋势总览.xlsx | **报告 ≥ 2 份** | 按系统分组的趋势图 |
| ② 体检分析报告 | 始终生成 | 总结 + 逐项解读 + 分类建议 |
| ③ 健康管理计划表 | 始终生成 | A4 单页可打印 |

**只有 1 份报告时跳过 ①**，只在 ② 中注明「仅一份报告，无法判断趋势」。

### 产出①：健康趋势总览

```bash
python3 scripts/build_charts.py trend.json -o 健康趋势总览.xlsx --risk risk.json
```

按系统分组出图（体重血压 / 血脂 / 肝功能 / 肾功能 / 血糖 / 血常规 / 肿瘤标志物 / 甲状腺），每组一张，同组多条线画在一起以体现联动。

报告少于 2 份时脚本会拒绝执行并退出码 2，此时跳过本产出。

### 产出②：体检分析报告

按 [references/report-outline.md](references/report-outline.md) 撰写，三段结构：

1. **总结**（400 字内）：整体判断、风险定位、心理定调
2. **逐项解读**：对每一个有数据的指标都给一段，正常项也要写
3. **建议**：四分类 —— 🚨 需要立即行动 / ⚠️ 需要关注 / 🔬 需要复查 / ✅ 需要保持

逐项解读按三段式写：**这个指标是什么 → 本次值与往年比如何 → 所以意味着什么**。指标的白话解释见 [references/indicator-glossary.md](references/indicator-glossary.md)。

🚨 类必须少而硬（戒烟、需就诊的紧急项、关键检查），不要把「少吃油」放进去。
✅ 类必须写，这是用户的心理支撑。

### 产出③：健康管理计划表

先按 [assets/plan-template.json](assets/plan-template.json) 填好数据，再生成：

```bash
python3 scripts/build_plan.py plan.json -o 健康管理计划表.docx
```

包含：核心结论、问题清单与目标、怎么吃、怎么动、复查时间表、危险信号、月度打卡。

排版约束：单页容纳、按医学科室分组、每个复查项标注科室。

## 分析原则

**找出驱动因素，而不是罗列异常项。** 十项异常背后常只有一个驱动因素（体重、饮酒、缺觉）。先定位驱动因素，再谈各指标。

**对比而非孤立判断。** 同一个数值，在不同年份、不同医院、不同参考区间下含义完全不同。跨年对比前先统一单位。

**区分可逆与不可逆。** 反复异常又能自动回落的指标（如随体重波动的转氨酶）通常可逆；持续单向上行的指标（如颈动脉内中膜厚度）需要长期管理。

**给数字，不给形容词。** 写「LDL-C 需降 42%，其中生活方式贡献 10-15%，其余需药物」而不是「要大力降脂」。

**标注不确定性。** 相互矛盾的数据（如两个医院测同一指标差 3 倍）要明说，并给出核实方法，不要替用户下结论。

## 使用说明

### 快速使用

```
用户：看一下我的体检报告
```

技能会依次：扫描目录 → 提取 → 核对 → 发问卷 → 分析 → 出报告。

### 单份报告

只有一份报告时：**不生成健康趋势总览**，只出分析报告与计划表。报告中明确说明「仅一份报告，无法判断趋势」，并把建议随访的项目列为下一年重点。

### 多年度报告

两份以上才生成趋势总览。年份跨度越大、断档越少，结论越可靠。断档超过 2 年的指标在做趋势判断时降低置信度。

### 输出文件命名

```
健康趋势总览_<姓名>_<起始年>-<截止年>.xlsx    # 仅 ≥2 份报告
体检分析报告_<姓名>_<年份>.md
健康管理计划表_<姓名>_<年份>.pdf
```

## 错误处理

| 错误 | 处理方式 |
|------|----------|
| 扫描件提取为空 | 用 `document_render` 渲染成图片读图，手工录入 |
| 文件名年份与内容不符 | 以报告首页体检日期为准，重命名或在报告中注明 |
| 自动提取数值明显错位 | 对照 `source` 字段回查原文，修正后降低该条 `confidence` |
| 尿酸为小数值（0.x） | 该报告用 mmol/L，乘 1000 换算为 μmol/L |
| 参考区间跨院不一致 | 统一采用本技能规定的目标值，并在报告中说明差异 |
| 问卷缺项导致无法分层 | 明确告知缺失项对分层的影响，按最保守情形估计 |
| 只有 1 份报告 | 跳过趋势总览，`build_charts.py` 会以退出码 2 拒绝执行 |

## 禁止事项

- ❌ 跳过步骤 3 的人工核对，直接用脚本输出做分析
- ❌ 把单项肿瘤标志物轻度升高直接解读为肿瘤
- ❌ 在缺少历史数据时断言趋势或进展
- ❌ 替用户决定是否用药，只能说明「需由专科医生评估」
- ❌ 忽略报告首页的实际体检日期，按文件名推断年份
- ❌ 跨年直接比较不同单位的数值（mmol/L 与 μmol/L、ng/mL 与 nmol/L）
- ❌ 单份报告也生成趋势总览（没有趋势可言）
- ❌ 逐项解读时只写异常项，漏掉正常项的解释
- ❌ 修改 reference-ranges.json 后不重新导出 Excel，导致两份数据不一致
- ❌ 手动编辑 reference-ranges.xlsx（它是生成物，改动会被覆盖）
- ❌ 使用 Broca 等民间公式（身高−105）计算标准体重，与 BMI 体系冲突

## 参考资料

- 参考区间出处与维护规则 → [references/reference-ranges.md](references/reference-ranges.md)
- 参考区间数据源 → [assets/reference-ranges.json](assets/reference-ranges.json)
- 参考区间可读版（由 JSON 生成）→ [assets/reference-ranges.xlsx](assets/reference-ranges.xlsx)
- 身高体重计算 → [scripts/body_metrics.py](scripts/body_metrics.py)
- 内部结构与维护指南 → [ARCHITECTURE.md](ARCHITECTURE.md)
- 指标阈值与指南分层 → [references/clinical-thresholds.md](references/clinical-thresholds.md)
- 指标白话解释（逐项解读必备）→ [references/indicator-glossary.md](references/indicator-glossary.md)
- 多机构版式对照 → [references/layout-patterns.md](references/layout-patterns.md)
- 三个产出的结构规范 → [references/report-outline.md](references/report-outline.md)
- 问卷模板 → [assets/questionnaire.md](assets/questionnaire.md)
- 问卷数据格式 → [assets/profile-template.json](assets/profile-template.json)
- 计划表数据格式 → [assets/plan-template.json](assets/plan-template.json)
