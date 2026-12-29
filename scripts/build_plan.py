#!/usr/bin/env python3
"""
生成 A4 单页健康管理计划表（可打印）。

用法:
    python3 scripts/build_plan.py plan.json -o 健康管理计划表.docx
    python3 scripts/build_plan.py plan.json -o out.docx --pdf

plan.json 结构见 assets/plan-template.json。

示例:
    python3 scripts/build_plan.py ../体检/plan.json -o ../体检/计划表.docx --pdf
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

CN = "微软雅黑"


def _setup_stdout():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass


def main():
    _setup_stdout()
    ap = argparse.ArgumentParser(description="生成 A4 健康管理计划表")
    ap.add_argument("plan", help="plan.json 路径")
    ap.add_argument("-o", "--output", default="健康管理计划表.docx", help="输出 docx")
    ap.add_argument("--pdf", action="store_true", help="同时导出 PDF（需 LibreOffice）")
    args = ap.parse_args()

    src = Path(args.plan)
    if not src.exists():
        print(f"❌ 错误: 文件不存在: {src}")
        sys.exit(1)

    try:
        from docx import Document
        from docx.shared import Pt, Cm, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.oxml.ns import qn
        from docx.oxml import OxmlElement
    except ImportError:
        print("❌ 错误: 缺少 python-docx，请安装: pip install python-docx")
        sys.exit(1)

    plan = json.loads(src.read_text(encoding="utf-8-sig"))

    NAVY = RGBColor(0x1F, 0x38, 0x64)
    RED = RGBColor(0xC0, 0x00, 0x00)
    GRAY = RGBColor(0x59, 0x59, 0x59)
    WHITE = RGBColor(0xFF, 0xFF, 0xFF)
    W = 18.2

    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin, sec.bottom_margin = Cm(0.5), Cm(0.4)
    sec.left_margin = sec.right_margin = Cm(1.4)

    st = doc.styles["Normal"]
    st.font.name = CN
    st.font.size = Pt(9)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), CN)
    st.paragraph_format.space_before = Pt(0)
    st.paragraph_format.space_after = Pt(0)
    st.paragraph_format.line_spacing = 1.0

    def shade(cell, color):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), color)
        tcPr.append(shd)

    def margins(cell, t=6, b=6, l=50, r=50):
        tcPr = cell._tc.get_or_add_tcPr()
        mar = OxmlElement("w:tcMar")
        for tag, val in (("top", t), ("bottom", b), ("start", l), ("end", r)):
            el = OxmlElement(f"w:{tag}")
            el.set(qn("w:w"), str(val))
            el.set(qn("w:type"), "dxa")
            mar.append(el)
        tcPr.append(mar)

    def borders(table, color="B4C6E7", sz=4):
        tblPr = table._tbl.tblPr
        b = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            el = OxmlElement(f"w:{edge}")
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), str(sz))
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), color)
            b.append(el)
        tblPr.append(b)

    def widths(table, ws):
        table.autofit = False
        tbl = table._tbl
        tblPr = tbl.tblPr
        for tag in ("w:tblLayout", "w:tblW"):
            for old in tblPr.findall(qn(tag)):
                tblPr.remove(old)
        lay = OxmlElement("w:tblLayout")
        lay.set(qn("w:type"), "fixed")
        tblPr.append(lay)
        tw = OxmlElement("w:tblW")
        tw.set(qn("w:w"), str(int(sum(ws) * 567)))
        tw.set(qn("w:type"), "dxa")
        tblPr.append(tw)
        for g in tbl.findall(qn("w:tblGrid")):
            tbl.remove(g)
        grid = OxmlElement("w:tblGrid")
        for w in ws:
            gc = OxmlElement("w:gridCol")
            gc.set(qn("w:w"), str(int(w * 567)))
            grid.append(gc)
        tblPr.addnext(grid)
        for row in table.rows:
            for i, w in enumerate(ws):
                if i < len(row.cells):
                    row.cells[i].width = Cm(w)

    def rs(run, size, bold=False, color=None):
        run.font.name = CN
        run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), CN)
        run.font.size = Pt(size)
        run.bold = bold
        if color is not None:
            run.font.color.rgb = color

    def put(p, segs, size=7, align=None):
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        if align is not None:
            p.alignment = align
        if isinstance(segs, str):
            segs = [(segs, False, None)]
        for txt, bold, color in segs:
            rs(p.add_run(txt), size, bold, color)

    def block(fill=None, mg=(7, 7, 60, 60)):
        t = doc.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        borders(t, color="1F3864", sz=4)
        widths(t, [W])
        c = t.rows[0].cells[0]
        if fill:
            shade(c, fill)
        margins(c, *mg)
        return c

    def sub(header, rows, ws_, body=6.6, rm=2):
        """rows 中若首行与 header 相同，则自动剔除，避免重复表头。"""
        if rows and list(rows[0]) == list(header):
            rows = rows[1:]
        t = doc.add_table(rows=1, cols=len(header))
        borders(t)
        for i, h in enumerate(header):
            cc = t.rows[0].cells[i]
            shade(cc, "1F3864")
            margins(cc, 5, 5, 45, 45)
            put(cc.paragraphs[0], [(h, True, WHITE)], 7, WD_ALIGN_PARAGRAPH.CENTER)
        for ri, row in enumerate(rows, 1):
            r = t.add_row()
            for ci, val in enumerate(row):
                cc = r.cells[ci]
                margins(cc, rm, rm, 45, 45)
                if ri % 2 == 0:
                    shade(cc, "F2F6FC")
                if isinstance(val, tuple):
                    txt, bold, color = val
                else:
                    txt, bold, color = val, False, None
                put(cc.paragraphs[0], [(txt, bold, color)], body)
        widths(t, ws_)
        return t

    # ---------- 标题 ----------
    c = block("1F3864", (26, 26, 60, 60))
    put(c.paragraphs[0], [(plan.get("title", "个人健康管理计划"), True, WHITE)], 14,
        WD_ALIGN_PARAGRAPH.CENTER)
    p = c.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    put(p, [(plan.get("subtitle", ""), False, RGBColor(0xD6, 0xE0, 0xF0))], 7)

    # ---------- 核心结论 ----------
    c = block("FDE9E9", (7, 7, 60, 60))
    put(c.paragraphs[0], [("【核心结论】", True, RED),
                          (plan.get("conclusion", ""), False, None)], 6.6)

    # ---------- 问题清单 ----------
    c = block("DCE6F1", (7, 7, 60, 60))
    put(c.paragraphs[0], [("一、问题清单与个人目标", True, NAVY)], 9)
    sub(["优先级", "问题", "当前值 / 记录", "个人目标"],
        plan.get("issues", []), [0.9, 3.4, 8.0, 5.6])

    # ---------- 饮食 ----------
    c = block("DCE6F1", (7, 7, 60, 60))
    put(c.paragraphs[0], [("二、怎么吃", True, NAVY)], 9)
    sub(["要点", "具体做法"], plan.get("diet", []), [3.8, 13.8])

    # ---------- 运动 ----------
    c = block("DCE6F1", (7, 7, 60, 60))
    put(c.paragraphs[0], [("三、怎么动", True, NAVY)], 9)
    sub(["阶段", "剂量", "具体做法"], plan.get("exercise", []), [3.6, 4.6, 9.4])

    # ---------- 复查 ----------
    c = block("DCE6F1", (7, 7, 60, 60))
    put(c.paragraphs[0], [("四、复查与就诊时间表（做完打钩）", True, NAVY)], 9)
    sub(["✓ 时间", "要做什么〔科室〕", "目的 / 判读"],
        plan.get("followup", []), [2.0, 8.4, 7.2])

    # ---------- 危险信号 ----------
    c = block("FDE9E9", (12, 12, 60, 60))
    put(c.paragraphs[0], [("⚠ 出现任何一条，别等体检随访，直接急诊：", True, RED)], 8)
    p = c.add_paragraph()
    put(p, [(plan.get("danger_signs", ""), False, None)], 6.6)

    # ---------- 打卡 ----------
    c = block("DCE6F1", (7, 7, 60, 60))
    put(c.paragraphs[0], [("五、月度打卡（每月 1 次，看趋势不看单点）", True, NAVY)], 9)
    cols = plan.get("checkup_columns", ["月份", "体重", "腰围", "血压", "运动(次)", "备注"])
    t = doc.add_table(rows=1, cols=len(cols))
    borders(t)
    for i, h in enumerate(cols):
        cc = t.rows[0].cells[i]
        shade(cc, "1F3864")
        margins(cc, 5, 5, 45, 45)
        put(cc.paragraphs[0], [(h, True, WHITE)], 7, WD_ALIGN_PARAGRAPH.CENTER)
    for m in plan.get("checkup_months", ["01", "02", "03", "04", "05", "06"]):
        r = t.add_row()
        cc = r.cells[0]
        margins(cc, 11, 11, 45, 45)
        put(cc.paragraphs[0], [(str(m), True, NAVY)], 7)
        for j in range(1, len(cols)):
            margins(r.cells[j], 11, 11, 45, 45)
    wsum = W
    widths(t, [wsum / len(cols)] * len(cols))

    c = block("F2F2F2", (7, 7, 60, 60))
    put(c.paragraphs[0], [(plan.get("footer",
        "说明：本表供自我管理参考，不构成医疗诊断；用药与治疗方案须由专科医生决定。"),
        False, GRAY)], 6.2, WD_ALIGN_PARAGRAPH.CENTER)

    out = Path(args.output)
    doc.save(out)
    print(f"✅ 已生成: {out}")

    if args.pdf:
        pdf = out.with_suffix(".pdf")
        try:
            subprocess.run(
                ["libreoffice", "--headless", "--convert-to", "pdf",
                 "--outdir", str(out.parent), str(out)],
                check=True, capture_output=True, timeout=180)
            print(f"✅ 已生成: {pdf}" if pdf.exists() else "⚠️  PDF 未生成，请手动转换")
        except (FileNotFoundError, subprocess.SubprocessError):
            print("⚠️  未找到 LibreOffice 或无图形环境，请手动将 docx 转为 PDF")


if __name__ == "__main__":
    main()
