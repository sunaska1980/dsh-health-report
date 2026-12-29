#!/usr/bin/env python3
"""
生成健康趋势总览：按系统分组的折线图 + 逐年数据表 + 核对记录。

设计要点：
    - 每组一张图（不是每指标一张），同组多条线画在一起，方便看联动
    - 报告数 < 2 时拒绝生成（单份报告没有趋势可言）

用法:
    python3 scripts/build_charts.py trend.json -o 健康趋势总览.xlsx
    python3 scripts/build_charts.py trend.json -o out.xlsx --risk risk.json --fixes fixes.json

示例:
    python3 scripts/build_charts.py ../体检/trend.json -o ../体检/健康趋势总览.xlsx
"""

import argparse
import json
import sys
from pathlib import Path

# 分组：(组名, 组说明, [(指标, 单位, 越高越好?), ...])
GROUPS = [
    ("体重与血压", "代谢问题的上游驱动因素", [
        ("体重", "kg", False), ("BMI", "", False),
        ("收缩压", "mmHg", False), ("舒张压", "mmHg", False),
    ]),
    ("血脂", "动脉粥样硬化的核心指标", [
        ("总胆固醇", "mmol/L", False), ("LDL-C", "mmol/L", False),
        ("HDL-C", "mmol/L", True), ("甘油三酯", "mmol/L", False),
    ]),
    ("肝功能", "肝细胞损伤与代谢负担", [
        ("ALT", "U/L", False), ("AST", "U/L", False), ("GGT", "U/L", False),
    ]),
    ("肾功能与代谢", "肾脏滤过与嘌呤代谢", [
        ("肌酐", "μmol/L", False), ("尿素", "mmol/L", False),
        ("尿酸", "μmol/L", False), ("同型半胱氨酸", "μmol/L", False),
    ]),
    ("血糖", "糖尿病前期筛查", [
        ("空腹血糖", "mmol/L", False), ("糖化血红蛋白", "%", False),
    ]),
    ("血常规", "贫血、感染与血液浓缩", [
        ("白细胞计数", "10⁹/L", False), ("血红蛋白", "g/L", False),
        ("红细胞压积", "%", False), ("血小板计数", "10⁹/L", False),
    ]),
    ("肿瘤标志物", "单项轻度升高多无临床意义", [
        ("甲胎蛋白", "ng/mL", False), ("癌胚抗原", "ng/mL", False),
        ("PSA", "ng/mL", False), ("CYFRA21-1", "ng/mL", False),
    ]),
    ("甲状腺", "代谢调节", [
        ("TSH", "mIU/L", False),
    ]),
]

PALETTE = ["2E75B6", "C00000", "1E6B3A", "BF8F00", "7030A0", "ED7D31"]
HF = ("微软雅黑", 9)


def _setup_stdout():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def main():
    _setup_stdout()
    ap = argparse.ArgumentParser(description="生成按系统分组的健康趋势总览")
    ap.add_argument("trend", help="trend.json 路径")
    ap.add_argument("-o", "--output", default="健康趋势总览.xlsx", help="输出 xlsx")
    ap.add_argument("--risk", help="risk.json 路径（可选，用于表头显示风险分层）")
    ap.add_argument("--fixes", help="人工核对记录 JSON（可选）")
    args = ap.parse_args()

    tp = Path(args.trend)
    if not tp.exists():
        print(f"❌ 错误: 文件不存在: {tp}")
        sys.exit(1)

    trend = load(tp)
    years = [str(y) for y in trend["years"]]
    if len(years) < 2:
        print(f"❌ 错误: 仅 {len(years)} 个年份的数据，趋势图无意义。")
        print("   单份报告请跳过趋势总览，直接生成分析报告。")
        sys.exit(2)

    try:
        from openpyxl import Workbook
        from openpyxl.chart import LineChart, Reference
        from openpyxl.chart.marker import Marker
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("❌ 错误: 缺少 openpyxl，请安装: pip install openpyxl")
        sys.exit(1)

    HDR = PatternFill("solid", fgColor="1F3864")
    SUBF = PatternFill("solid", fgColor="DCE6F1")
    ALT = PatternFill("solid", fgColor="F2F6FC")
    HFONT = Font(name="微软雅黑", size=9, bold=True, color="FFFFFF")
    F = Font(name="微软雅黑", size=9)
    FB = Font(name="微软雅黑", size=9, bold=True)
    FR = Font(name="微软雅黑", size=9, bold=True, color="C00000")
    thin = Side(style="thin", color="B4C6E7")
    BD = Border(left=thin, right=thin, top=thin, bottom=thin)

    wb = Workbook()
    ws = wb.active
    ws.title = "趋势数据"
    ws["A1"] = f"健康指标趋势总览　{years[0]}–{years[-1]}（{len(years)} 年）"
    ws["A1"].font = Font(name="微软雅黑", size=13, bold=True, color="1F3864")
    ws.merge_cells("A1:L1")

    risk = load(args.risk) if args.risk and Path(args.risk).exists() else None
    if risk:
        ws["A2"] = (f"心血管风险分层：{risk['ascvd_level']}　"
                    f"LDL-C 目标 <{risk['ldl_target']} mmol/L　"
                    f"依据：{'、'.join(risk.get('ascvd_reasons', []))}")
        ws["A2"].font = Font(name="微软雅黑", size=9, bold=True, color="C00000")
    else:
        ws["A2"] = "红色数值＝超出参考区间；空白＝该年未检测"
        ws["A2"].font = Font(name="微软雅黑", size=8, color="595959")
    ws.merge_cells("A2:L2")

    hdr = ["指标", "参考区间"] + years + ["覆盖", "异常年数", "趋势"]
    for i, h in enumerate(hdr, 1):
        c = ws.cell(row=4, column=i, value=h)
        c.fill, c.font, c.border = HDR, HFONT, BD
        c.alignment = Alignment(horizontal="center", wrap_text=True)
    ws.freeze_panes = "C5"

    r = 5
    chart_plan = []
    for gname, gdesc, items in GROUPS:
        present = [(k, u, hi) for k, u, hi in items if k in trend["series"]]
        if not present:
            continue
        # 组标题行
        ws.cell(row=r, column=1, value=f"{gname}　{gdesc}").font = Font(
            name="微软雅黑", size=10, bold=True, color="1F3864")
        for ci in range(1, len(hdr) + 1):
            ws.cell(row=r, column=ci).fill = SUBF
            ws.cell(row=r, column=ci).border = BD
        r += 1

        start_row = r
        for k, unit, higher_better in present:
            s = trend["series"][k]
            ws.cell(row=r, column=1, value=k).font = FB
            b = s["bounds"]
            lo, hi = b[0], b[1]
            ws.cell(row=r, column=2,
                    value=f"{lo}–{hi}" if lo is not None else "—").font = F
            for j, y in enumerate(years):
                v = s["values"].get(y)
                c = ws.cell(row=r, column=3 + j, value=v)
                c.font, c.alignment = F, Alignment(horizontal="center")
                if v is not None and lo is not None:
                    bad = (v > hi) if higher_better is False else (v < lo)
                    if bad:
                        c.font = FR
            ws.cell(row=r, column=3 + len(years), value=s["coverage"]).font = F
            ws.cell(row=r, column=4 + len(years),
                    value=s["abnormal_count"]).font = FR if s["abnormal_count"] else F
            ws.cell(row=r, column=5 + len(years), value=s["trend"]).font = F
            for ci in range(1, 6 + len(years)):
                ws.cell(row=r, column=ci).border = BD
                if r % 2 == 0:
                    ws.cell(row=r, column=ci).fill = ALT
            r += 1
        chart_plan.append((gname, start_row, r - 1, [k for k, _, _ in present]))

    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 13
    for i in range(len(years)):
        ws.column_dimensions[get_column_letter(3 + i)].width = 8
    for i, w in zip(range(3 + len(years), 6 + len(years)), [8, 9, 12]):
        ws.column_dimensions[get_column_letter(i)].width = w

    # ---- 每组一张图 ----
    for idx, (gname, r0, r1, keys) in enumerate(chart_plan):
        sh = wb.create_sheet(f"{idx+1} {gname}"[:28])
        ch = LineChart()
        ch.title = gname
        ch.height = 9
        ch.width = 17
        ch.y_axis.title = "数值"
        ch.x_axis.title = "年份"
        data = Reference(ws, min_col=3, max_col=2 + len(years), min_row=r0, max_row=r1)
        cats = Reference(ws, min_col=3, max_col=2 + len(years), min_row=4, max_row=4)
        ch.add_data(data, titles_from_data=True)
        ch.set_categories(cats)
        for i, sr in enumerate(ch.series):
            sr.graphicalProperties.line.solidFill = PALETTE[i % len(PALETTE)]
            sr.graphicalProperties.line.width = 22000
            sr.marker = Marker(symbol="circle", size=6)
            sr.smooth = False
        ch.legend.position = "b"
        sh.add_chart(ch, "A1")
        sh.sheet_view.showGridLines = False

    # ---- 核对记录 ----
    if args.fixes and Path(args.fixes).exists():
        fixes = load(args.fixes)
        ws2 = wb.create_sheet("核对记录", 1)
        ws2["A1"] = "自动提取的人工核对修正"
        ws2["A1"].font = Font(name="微软雅黑", size=12, bold=True, color="1F3864")
        ws2["A2"] = "脚本提取得出的数值经逐项对照原文核实，以下为修正项"
        ws2["A2"].font = Font(name="微软雅黑", size=8, color="595959")
        for i, h in enumerate(["年份", "指标", "修正后", "依据"], 1):
            c = ws2.cell(row=4, column=i, value=h)
            c.fill, c.font, c.border = HDR, HFONT, BD
        rr = 5
        for item in fixes.get("corrections", []):
            for ci, key in enumerate(["year", "indicator", "value", "reason"], 1):
                c = ws2.cell(row=rr, column=ci, value=item.get(key))
                c.font = FB if ci == 2 else F
                c.border = BD
            rr += 1
        for col, w in zip("ABCD", [9, 16, 14, 58]):
            ws2.column_dimensions[col].width = w

    out = Path(args.output)
    wb.save(out)
    print(f"✅ 已生成: {out}")
    print(f"   年份跨度 {years[0]}–{years[-1]}（{len(years)} 年）")
    print(f"   分组趋势图 {len(chart_plan)} 张，覆盖指标 "
          f"{sum(len(k) for _, _, _, k in chart_plan)} 项")


if __name__ == "__main__":
    main()
