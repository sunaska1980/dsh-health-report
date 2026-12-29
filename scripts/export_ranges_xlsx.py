#!/usr/bin/env python3
"""
把 reference-ranges.json 导出为可阅读的 Excel。

设计要点：
    一行 = 一条规则（指标 × 性别 × 年龄段），便于在 Excel 中直接筛选。
    多规则指标（如尿素有 4 条）会展开成 4 行。

用法:
    python3 scripts/export_ranges_xlsx.py
    python3 scripts/export_ranges_xlsx.py -o 参考区间.xlsx

示例:
    python3 scripts/export_ranges_xlsx.py -o ../体检/指标参考区间.xlsx
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_JSON = ROOT / "assets" / "reference-ranges.json"
DEFAULT_OUT = ROOT / "assets" / "reference-ranges.xlsx"


def _setup_stdout():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass


def main():
    _setup_stdout()
    ap = argparse.ArgumentParser(description="导出参考区间为 Excel")
    ap.add_argument("-i", "--input", default=str(DEFAULT_JSON), help="reference-ranges.json")
    ap.add_argument("-o", "--output", default=str(DEFAULT_OUT), help="输出 xlsx")
    args = ap.parse_args()

    src = Path(args.input)
    if not src.exists():
        print(f"❌ 错误: 文件不存在: {src}")
        sys.exit(1)

    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("❌ 错误: 缺少 openpyxl，请安装: pip install openpyxl")
        sys.exit(1)

    data = json.loads(src.read_text(encoding="utf-8-sig"))
    meta = data.get("meta", {})
    inds = data.get("indicators", {})
    sources = meta.get("sources", {})

    CN = "微软雅黑"
    HDR = PatternFill("solid", fgColor="1F3864")
    SEC = PatternFill("solid", fgColor="DCE6F1")
    ALT = PatternFill("solid", fgColor="F2F6FC")
    HF = Font(name=CN, size=10, bold=True, color="FFFFFF")
    F = Font(name=CN, size=10)
    FB = Font(name=CN, size=10, bold=True)
    FSB = Font(name=CN, size=9, bold=True, color="C00000")
    thin = Side(style="thin", color="B4C6E7")
    BD = Border(left=thin, right=thin, top=thin, bottom=thin)
    CENTER = Alignment(horizontal="center", vertical="center")
    WRAP = Alignment(horizontal="left", vertical="center", wrap_text=True)

    SEX_CN = {"male": "男", "female": "女", "any": "男女"}

    def src_label(key):
        """把 source key 转成可读标签。"""
        if not key:
            return ""
        if key in sources:
            s = sources[key]
            return s.get("std") or s.get("name") or key
        return key

    wb = Workbook()

    # ================= 表1：参考区间总表 =================
    ws = wb.active
    ws.title = "参考区间"
    ws["A1"] = f"体检指标标准参考区间　v{meta.get('version', '')}　共 {len(inds)} 项"
    ws["A1"].font = Font(name=CN, size=14, bold=True, color="1F3864")
    ws.merge_cells("A1:M1")
    ws["A2"] = meta.get("purpose", "")
    ws["A2"].font = Font(name=CN, size=9, color="595959")
    ws.merge_cells("A2:M2")
    ws["A3"] = ("说明：一行 = 一条适用规则。多规则指标（如尿素按性别与年龄分 4 条）展开为多行。"
                "「级别」：一级 = 标准原文直接给出；衍生 = 基于标准但涉及换算/系统选择；二级 = 标准未覆盖，取自指南/规程/试剂说明书。")
    ws["A3"].font = Font(name=CN, size=9, color="C00000")
    ws.merge_cells("A3:M3")

    hdr = ["序号", "指标", "英文/别名", "单位", "适用性别", "年龄段",
           "下限", "上限", "出处（标准全称）", "发布机构 / 年份", "级别", "具体依据", "备注"]
    for i, h in enumerate(hdr, 1):
        c = ws.cell(row=5, column=i, value=h)
        c.fill, c.font, c.border, c.alignment = HDR, HF, BD, CENTER
    ws.freeze_panes = "B6"

    r = 6
    n = 0
    for key, item in inds.items():
        n += 1
        lvl = item.get("source_level", "primary")
        lvl_cn = {"primary": "一级", "derived": "衍生", "secondary": "二级"}.get(lvl, "一级")
        alias = " / ".join(item.get("alias", [])[:2])[:20]
        skey = item.get("source", "")
        sinfo = sources.get(skey, {})
        src = sinfo.get("name") or src_label(skey)
        org_year = ""
        if sinfo.get("org"):
            org_year = sinfo["org"] + (f" {sinfo['year']}" if sinfo.get("year") else "")
        desc = item.get("source_desc", "")
        note = item.get("note", "")
        rules = item.get("rules", []) or [{}]
        for ri, rule in enumerate(rules):
            vals = [
                n if ri == 0 else None,
                key if ri == 0 else None,
                alias if ri == 0 else None,
                item.get("unit", "") if ri == 0 else None,
                SEX_CN.get(rule.get("sex"), ""),
                f"{rule.get('age_min', '')}–{rule.get('age_max', '')} 岁",
                rule.get("low"),
                rule.get("high"),
                src if ri == 0 else None,
                org_year if ri == 0 else None,
                lvl_cn if ri == 0 else None,
                desc if ri == 0 else None,
                note if ri == 0 else None,
            ]
            for ci, v in enumerate(vals, 1):
                c = ws.cell(row=r, column=ci, value=v)
                c.font = FB if ci == 2 and v else F
                c.border = BD
                c.alignment = WRAP if ci in (3, 9, 10, 11, 12, 13) else CENTER
                if r % 2 == 0:
                    c.fill = ALT
                if ci == 11 and v == "二级":
                    c.font = FSB
                elif ci == 11 and v == "衍生":
                    c.font = Font(name=CN, size=9, bold=True, color="BF8F00")
            r += 1
        # 合并同一指标的重复单元格（视觉上更清楚）
        if len(rules) > 1:
            for ci in (1, 2, 3, 4, 9, 10, 11, 12, 13):
                ws.merge_cells(start_row=r - len(rules), start_column=ci,
                               end_row=r - 1, end_column=ci)

    for col, w in zip("ABCDEFGHIJKLM", [5, 17, 13, 9, 6, 10, 7, 7, 30, 20, 6, 42, 34]):
        ws.column_dimensions[col].width = w
    ws.row_dimensions[5].height = 26
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "5:5"

    # ================= 表2：治疗/分层目标 =================
    ws2 = wb.create_sheet("目标值")
    ws2["A1"] = "个人健康目标值（与参考区间不同，判断「是否达标」而非「是否正常」）"
    ws2["A1"].font = Font(name=CN, size=13, bold=True, color="1F3864")
    ws2.merge_cells("A1:E1")
    ws2["A2"] = ("参考区间回答「化验单有没有箭头」，目标值回答「你达标了没有」。"
                 "例：尿酸 400 在参考区间内（正常），但目标值 <360 时仍属超标。")
    ws2["A2"].font = Font(name=CN, size=9, color="C00000")
    ws2.merge_cells("A2:E2")

    for i, h in enumerate(["指标", "适用人群 / 分层", "目标值", "单位", "出处"], 1):
        c = ws2.cell(row=4, column=i, value=h)
        c.fill, c.font, c.border, c.alignment = HDR, HF, BD, CENTER

    r2 = 5
    for key, item in inds.items():
        if not (item.get("target") or item.get("target_by_risk")):
            continue
        src = src_label(item.get("source", ""))
        unit = item.get("unit", "")
        rows = []
        if item.get("target_by_risk"):
            for lvl, val in item["target_by_risk"].items():
                rows.append((f"ASCVD {lvl}", f"< {val}"))
        if item.get("target"):
            for tr in item["target"].get("rules", []):
                cond = tr.get("condition", "")
                lo, hi, one = tr.get("value_min"), tr.get("value_max"), tr.get("value")
                if lo is not None and hi is not None:
                    rows.append((cond, f"{lo} – {hi}"))
                elif hi is not None:
                    rows.append((cond, f"< {hi}"))
                elif lo is not None:
                    rows.append((cond, f"≥ {lo}"))
                elif one is not None:
                    rows.append((cond, f"< {one}"))
                else:
                    rows.append((cond, ""))
        for ri, (cond, val) in enumerate(rows):
            for ci, v in enumerate([key if ri == 0 else None,
                                    cond, val, unit if ri == 0 else None,
                                    src if ri == 0 else None], 1):
                c = ws2.cell(row=r2, column=ci, value=v)
                c.font = FB if ci == 1 and v else F
                c.border = BD
                c.alignment = CENTER
                if r2 % 2 == 0:
                    c.fill = ALT
            r2 += 1
        if len(rows) > 1:
            for ci in (1, 4, 5):
                ws2.merge_cells(start_row=r2 - len(rows), start_column=ci,
                                end_row=r2 - 1, end_column=ci)
    for col, w in zip("ABCDE", [18, 32, 16, 10, 26]):
        ws2.column_dimensions[col].width = w

    # ================= 表2b：身高-体重对照 =================
    ws_b = wb.create_sheet("身高-体重对照")
    ws_b["A1"] = "身高-体重对照表（依据 WS/T 428-2013 BMI 分类反推）"
    ws_b["A1"].font = Font(name=CN, size=13, bold=True, color="1F3864")
    ws_b.merge_cells("A1:G1")
    ws_b["A2"] = ("说明：中国没有官方的「身高-体重对照表」标准，本表由 WS/T 428-2013 的 BMI 阈值 × 身高² 反推得出。"
                  "BMI 判定不分性别（性别差异体现在腰围）。Broca 等民间公式（身高−105）无国家标准依据，本表不采用。")
    ws_b["A2"].font = Font(name=CN, size=9, color="C00000")
    ws_b.merge_cells("A2:G2")
    ws_b["A3"] = "用法：找到自己的身高行，「目标上限」以内为达标；达到「超重起点」即 BMI≥24.0；达到「肥胖起点」即 BMI≥28.0。"
    ws_b["A3"].font = Font(name=CN, size=9, color="595959")
    ws_b.merge_cells("A3:G3")

    bh = ["年龄段", "身高 (cm)", "正常下限 (kg)", "目标上限 (kg)",
          "超重起点 (kg)", "肥胖起点 (kg)", "对应 BMI 区间"]
    for i, h in enumerate(bh, 1):
        c = ws_b.cell(row=5, column=i, value=h)
        c.fill, c.font, c.border, c.alignment = HDR, HF, BD, CENTER
    ws_b.freeze_panes = "A6"

    def w_at(bmi, h):
        return round(bmi * (h / 100) ** 2, 1)

    rb = 6
    heights = list(range(150, 191, 2))
    for group, low, high in (("18–64 岁", 18.5, 23.9), ("65 岁及以上", 20.0, 26.9)):
        # 年龄段分组标题
        ws_b.cell(row=rb, column=1, value=group).font = FB
        for ci in range(1, 8):
            ws_b.cell(row=rb, column=ci).fill = SEC
            ws_b.cell(row=rb, column=ci).border = BD
        ws_b.cell(row=rb, column=7, value=f"正常 BMI {low}~{high}").font = FB
        rb += 1
        for h in heights:
            # 体重过低线与该年龄段的正常下限保持一致（成人 18.5，老人 20.0）
            vals = [None, h, w_at(low, h), w_at(high, h),
                    w_at(24.0, h), w_at(28.0, h), f"{low}~{high}"]
            for ci, v in enumerate(vals, 1):
                c = ws_b.cell(row=rb, column=ci, value=v)
                c.font = Font(name=CN, size=9, bold=(ci == 2))
                c.border = BD
                c.alignment = CENTER
                if rb % 2 == 0:
                    c.fill = ALT
            rb += 1
    for col, w in zip("ABCDEFG", [12, 11, 15, 15, 15, 15, 18]):
        ws_b.column_dimensions[col].width = w

    # ================= 表3：数据来源 =================
    ws3 = wb.create_sheet("数据来源")
    ws3["A1"] = "数据来源一览（所有数值均可在原文中查到）"
    ws3["A1"].font = Font(name=CN, size=13, bold=True, color="1F3864")
    ws3.merge_cells("A1:F1")
    for i, h in enumerate(["编号", "标准/指南全称", "发布机构", "年份", "覆盖范围", "链接"], 1):
        c = ws3.cell(row=3, column=i, value=h)
        c.fill, c.font, c.border, c.alignment = HDR, HF, BD, CENTER
    r3 = 4
    for key, s in sources.items():
        name = s.get("std") or s.get("name") or key
        if s.get("part"):
            name = f"{name}（{s['part']}：{s.get('name', '')}）"
        for ci, v in enumerate([key, name, s.get("org", ""), s.get("year", ""),
                                s.get("scope", ""), s.get("url", "")], 1):
            c = ws3.cell(row=r3, column=ci, value=v)
            c.font = F
            c.border = BD
            c.alignment = WRAP if ci in (2, 5, 6) else CENTER
            if r3 % 2 == 0:
                c.fill = ALT
            if ci == 6 and v:
                c.hyperlink = v
                c.font = Font(name=CN, size=9, color="0563C1", underline="single")
        ws3.row_dimensions[r3].height = 30
        r3 += 1
    for col, w in zip("ABCDEF", [12, 62, 26, 7, 30, 46]):
        ws3.column_dimensions[col].width = w

    # ================= 表4：未纳入指标 =================
    ws4 = wb.create_sheet("未纳入指标")
    ws4["A1"] = "未纳入统一标准的指标（无权威参考区间，仍沿用报告原值）"
    ws4["A1"].font = Font(name=CN, size=13, bold=True, color="1F3864")
    ws4.merge_cells("A1:C1")
    for i, h in enumerate(["指标", "未纳入原因"], 1):
        c = ws4.cell(row=3, column=i, value=h)
        c.fill, c.font, c.border, c.alignment = HDR, HF, BD, CENTER
    w4 = ws4.cell(row=3, column=3, value="建议")
    w4.fill, w4.font, w4.border, w4.alignment = HDR, HF, BD, CENTER
    r4 = 4
    for it in data.get("excluded", {}).get("items", []):
        for ci, v in enumerate([it.get("name"), it.get("reason"),
                                "判读时以报告所属实验室的参考值为准"], 1):
            c = ws4.cell(row=r4, column=ci, value=v)
            c.font = FB if ci == 1 else F
            c.border = BD
            c.alignment = WRAP
            if r4 % 2 == 0:
                c.fill = ALT
        r4 += 1
    for col, w in zip("ABC", [26, 50, 34]):
        ws4.column_dimensions[col].width = w

    # ================= 表5：维护说明 =================
    ws5 = wb.create_sheet("维护说明")
    ws5["A1"] = "维护规则"
    ws5["A1"].font = Font(name=CN, size=13, bold=True, color="1F3864")
    rules_txt = [
        ("数据源", "本 Excel 由 scripts/export_ranges_xlsx.py 从 assets/reference-ranges.json 生成，不要手动编辑本文件。"),
        ("修改流程", "改 JSON → 运行 export_ranges_xlsx.py → Excel 自动同步。"),
        ("新增指标", "必须能在「数据来源」表的原文中查到数值，不得凭记忆或二手转述填写。"),
        ("来源分级", "国家卫生行业标准或国家指南原文标「一级」；试剂说明书、行业共识标「二级」并在备注说明。"),
        ("年龄分段", "仅在标准原文提供时使用。国内无权威年龄分段的指标，统一写 18–120 岁。"),
        ("单位换算", "与标准原文单位不一致时，必须在备注中写明换算方式。"),
        ("禁止", "不得填入查不到出处的数值；不得对无权威分段的指标自行编造年龄区间。"),
    ]
    r5 = 3
    for k, v in rules_txt:
        c1 = ws5.cell(row=r5, column=1, value=k)
        c1.font = FB
        c1.alignment = Alignment(vertical="top")
        c2 = ws5.cell(row=r5, column=2, value=v)
        c2.font = F
        c2.alignment = WRAP
        r5 += 1
    ws5.column_dimensions["A"].width = 14
    ws5.column_dimensions["B"].width = 92

    out = Path(args.output)
    # 文件被 Excel 等程序打开时，openpyxl 会抛 PermissionError；
    # 提前探测并给出可操作的提示，而不是堆栈报错。
    if out.exists():
        try:
            with open(out, "a+b"):
                pass
        except PermissionError:
            print(f"❌ 无法写入 {out.name}：文件正被其他程序（如 Excel）占用。")
            print("   请关闭该文件后重新运行本脚本。")
            sys.exit(1)

    try:
        wb.save(out)
    except PermissionError:
        print(f"❌ 无法写入 {out.name}：文件正被占用，请关闭后重试。")
        sys.exit(1)

    rows = r - 6
    print(f"✅ 已生成: {out}")
    print(f"   参考区间 {len(inds)} 项，展开为 {rows} 行规则")
    print(f"   工作表：{', '.join(wb.sheetnames)}")


if __name__ == "__main__":
    main()
