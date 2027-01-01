#!/usr/bin/env python3
"""
生成健康趋势总览：按系统分组的折线图。

同时产出两种形态：
    xlsx —— 数据表 + 每组一张 Excel 原生图表（可交互、可编辑）
    png  —— 每个指标一张子图，按系统分组拼合成一张大图（便于一眼总览）

设计要点：
    - 按系统分组，同组多指标画在一起，便于看出指标间的联动
    - 报告数 < 2 时拒绝生成（单份报告没有趋势可言）

用法:
    python3 scripts/build_charts.py trend.json -o 健康趋势总览.xlsx
    python3 scripts/build_charts.py trend.json -o 趋势.xlsx --png 趋势大图.png
    python3 scripts/build_charts.py trend.json -o out.xlsx --risk risk.json

示例:
    python3 scripts/build_charts.py ../体检/trend.json -o ../体检/健康趋势总览.xlsx
"""

import argparse
import json
import sys
from pathlib import Path

# 分组：(组名, 说明, [(指标, 单位, 越高越好), ...])
GROUPS = [
    ("基础指标", "体重、体型与血压", [
        ("体重", "kg", False), ("BMI", "kg/m²", False),
        ("收缩压", "mmHg", False), ("舒张压", "mmHg", False),
    ]),
    ("血脂", "动脉粥样硬化的核心指标", [
        ("总胆固醇", "mmol/L", False), ("LDL-C", "mmol/L", False),
        ("HDL-C", "mmol/L", True), ("甘油三酯", "mmol/L", False),
        ("载脂蛋白A1", "g/L", True), ("载脂蛋白B", "g/L", False),
        ("小而密LDL", "mmol/L", False), ("脂蛋白a", "mg/L", False),
        ("非HDL-C", "mmol/L", False),
    ]),
    ("肝功能", "肝细胞损伤与代谢负担", [
        ("ALT", "U/L", False), ("AST", "U/L", False), ("GGT", "U/L", False),
        ("碱性磷酸酶", "U/L", False), ("乳酸脱氢酶", "U/L", False),
        ("总蛋白", "g/L", False), ("白蛋白", "g/L", False), ("球蛋白", "g/L", False),
        ("总胆红素", "μmol/L", False), ("直接胆红素", "μmol/L", False),
        ("间接胆红素", "μmol/L", False), ("总胆汁酸", "μmol/L", False),
        ("前白蛋白", "mg/L", False), ("白球比", "", False),
    ]),
    ("肾功能与代谢", "肾脏滤过与嘌呤代谢", [
        ("肌酐", "μmol/L", False), ("尿素", "mmol/L", False),
        ("尿酸", "μmol/L", False), ("胱抑素C", "mg/L", False),
        ("同型半胱氨酸", "μmol/L", False),
    ]),
    ("血糖与内分泌", "糖代谢与激素", [
        ("空腹血糖", "mmol/L", False), ("糖化血红蛋白", "%", False),
        ("胰岛素", "mIU/L", False), ("C肽", "ng/mL", False),
        ("睾酮", "nmol/L", True), ("泌乳素", "ng/mL", False),
    ]),
    ("血常规", "贫血、感染与血液浓缩", [
        ("白细胞计数", "x10^9/L", False), ("红细胞计数", "x10^12/L", False),
        ("血红蛋白", "g/L", False), ("红细胞压积", "%", False),
        ("血小板计数", "x10^9/L", False), ("平均红细胞体积", "fL", False),
        ("中性粒细胞绝对值", "x10^9/L", False), ("淋巴细胞绝对值", "x10^9/L", False),
        ("单核细胞绝对值", "x10^9/L", False), ("平均血小板体积", "fL", False),
        ("血小板分布宽度", "fL", False), ("大血小板比率", "%", False),
        ("血小板压积", "%", False),
    ]),
    ("肿瘤标志物", "单项轻度升高多无临床意义", [
        ("甲胎蛋白", "ng/mL", False), ("癌胚抗原", "ng/mL", False),
        ("CA19-9", "U/mL", False), ("CA15-3", "U/mL", False),
        ("PSA", "ng/mL", False), ("fPSA", "ng/mL", False),
        ("CYFRA21-1", "ng/mL", False), ("NSE", "ng/mL", False),
        ("SCC", "ng/mL", False),
    ]),
    ("甲状腺", "代谢调节", [
        ("TSH", "mIU/L", False), ("TPOAb", "IU/mL", False),
    ]),
]

# 「已收录但不属六大常规系统」的指标，统一归入「其他」
OTHER_GROUP = ("其他", "非六大常规系统的补充检查", [
    ("幽门螺杆菌", "—", False), ("胃泌素17", "pmol/L", False),
    ("胃蛋白酶原I", "ng/mL", False), ("胃蛋白酶原II", "ng/mL", False),
    ("Lp-PLA2", "U/L", False), ("脂联素", "mg/L", True),
    ("肌红蛋白", "ng/mL", False), ("抗链球菌溶血素O", "IU/mL", False),
    ("EB病毒壳抗原IgA", "—", False),
])

# 「未收录」组的组名（标准库外的指标）
UNKNOWN_GROUP_NAME = "未收录"
UNKNOWN_GROUP_DESC = "标准库未收录，无权威参考区间，待用户指定处理方式"

PALETTE = ["2E75B6", "C00000", "1E6B3A", "BF8F00", "7030A0", "ED7D31"]
FONT = r"C:\Windows\Fonts\msyh.ttc"
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"


def _setup_stdout():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def _is_unknown(trend, key):
    """判断某指标是否属于「标准库未收录」。"""
    s = trend["series"].get(key) or {}
    info = s.get("info") or {}
    return bool(info.get("unknown"))


def active_groups(trend, include_single=True):
    """按分组返回待绘制的指标。

    include_single=True 时，只要出现过 1 次就纳入（用户要求：出现过就画）；
    为 False 时要求至少 2 个数据点（旧行为）。

    分组顺序：六大常规系统 → 其他 → 未收录（最后）
    """
    min_pts = 1 if include_single else 2

    def ok(k):
        s = trend["series"].get(k)
        if not s:
            return False
        return sum(1 for v in s["values"].values() if v is not None) >= min_pts

    out = []
    used = set()

    # 常规六大组
    for name, desc, items in GROUPS:
        keep = [(k, u, hb) for k, u, hb in items if ok(k) and not _is_unknown(trend, k)]
        if keep:
            out.append((name, desc, keep))
            used.update(k for k, _, _ in keep)

    # 其他组
    keep = [(k, u, hb) for k, u, hb in OTHER_GROUP[2] if ok(k) and not _is_unknown(trend, k)]
    if keep:
        out.append((OTHER_GROUP[0], OTHER_GROUP[1], keep))
        used.update(k for k, _, _ in keep)

    # 未收录组：凡不在任何已定义分组、且有数据的指标
    unknown = []
    for k, s in trend["series"].items():
        if k in used or not ok(k):
            continue
        info = s.get("info") or {}
        if info.get("unknown"):
            unit = info.get("unit") or "—"
            unknown.append((k, unit, False))
    if unknown:
        out.append((UNKNOWN_GROUP_NAME, UNKNOWN_GROUP_DESC, sorted(unknown)))
    return out


# ==========================================================
#  Excel 输出
# ==========================================================
def _build_xlsx(trend, years, risk, out_path, fixes_path):
    from openpyxl import Workbook
    from openpyxl.chart import LineChart, Reference
    from openpyxl.chart.marker import Marker
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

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
    for gname, gdesc, items in active_groups(trend):
        ws.cell(row=r, column=1, value=f"{gname}　{gdesc}").font = Font(
            name="微软雅黑", size=10, bold=True, color="1F3864")
        for ci in range(1, len(hdr) + 1):
            ws.cell(row=r, column=ci).fill = SUBF
            ws.cell(row=r, column=ci).border = BD
        r += 1
        start_row = r
        for k, unit, hb in items:
            s = trend["series"][k]
            ws.cell(row=r, column=1, value=k).font = FB
            lo, hi = s["bounds"][0], s["bounds"][1]
            ws.cell(row=r, column=2,
                    value=f"{lo}–{hi}" if lo is not None else "—").font = F
            for j, y in enumerate(years):
                v = s["values"].get(y)
                c = ws.cell(row=r, column=3 + j, value=v)
                c.font, c.alignment = F, Alignment(horizontal="center")
                if v is not None and lo is not None and hi is not None:
                    bad = (v < lo) if hb else (v > hi)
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
        chart_plan.append((gname, start_row, r - 1))

    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 13
    for i in range(len(years)):
        ws.column_dimensions[get_column_letter(3 + i)].width = 8
    for i, w in zip(range(3 + len(years), 6 + len(years)), [8, 9, 12]):
        ws.column_dimensions[get_column_letter(i)].width = w

    # 每组一张 Excel 原生图表
    for idx, (gname, r0, r1) in enumerate(chart_plan):
        sh = wb.create_sheet(f"{idx+1} {gname}"[:28])
        ch = LineChart()
        ch.title = gname
        ch.height, ch.width = 9, 17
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

    # 核对记录
    if fixes_path and Path(fixes_path).exists():
        fixes = load(fixes_path)
        ws2 = wb.create_sheet("核对记录", 1)
        ws2["A1"] = "自动提取的人工核对修正"
        ws2["A1"].font = Font(name="微软雅黑", size=12, bold=True, color="1F3864")
        for i, h in enumerate(["年份", "指标", "修正后", "依据"], 1):
            c = ws2.cell(row=3, column=i, value=h)
            c.fill, c.font, c.border = HDR, HFONT, BD
        rr = 4
        for item in fixes.get("corrections", []):
            for ci, key in enumerate(["year", "indicator", "value", "reason"], 1):
                c = ws2.cell(row=rr, column=ci, value=item.get(key))
                c.font = FB if ci == 2 else F
                c.border = BD
            rr += 1
        for col, w in zip("ABCD", [9, 16, 14, 58]):
            ws2.column_dimensions[col].width = w

    wb.save(out_path)
    print(f"✅ 已生成 Excel: {out_path}")
    print(f"   分组图表 {len(chart_plan)} 张")


# ==========================================================
#  PNG 大图输出
# ==========================================================
def _build_png(trend, years, risk, out_path):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("⚠️  缺少 Pillow，跳过 PNG 大图（pip install Pillow）")
        return

    groups = active_groups(trend)
    total = sum(len(ks) for _, _, ks in groups)
    if not total:
        print("⚠️  无足够数据，跳过 PNG")
        return

    def F(sz, b=False):
        return ImageFont.truetype(FONT_B if b else FONT, int(sz * S))

    S = 2
    COLS = 4
    PW, PH = 520, 330
    GX, GY = 24, 22
    ML, MR = 40, 40
    TITLE_H, GROUP_H, FOOT_H = 130, 54, 70

    W = ML + COLS * PW + (COLS - 1) * GX + MR
    H = TITLE_H + 60
    for _, _, ks in groups:
        H += GROUP_H + ((len(ks) + COLS - 1) // COLS) * (PH + GY)
    H += FOOT_H

    img = Image.new("RGB", (W * S, H * S), "#FFFFFF")
    d = ImageDraw.Draw(img)

    def sc(v):
        return v * S

    NAVY, RED, GREEN, GRAY = "#1F3864", "#C00000", "#1E6B3A", "#8C8C8C"
    BLUE, GRID = "#2E75B6", "#E6ECF5"

    # 标题
    d.text((sc(W / 2), sc(44)), f"体检指标趋势（{years[0]}–{years[-1]}）",
           font=F(40, True), fill=NAVY, anchor="mm")
    sub = f"共 {len(years)} 次体检 · {total} 项指标"
    if risk:
        sub += (f" · 心血管风险分层：{risk['ascvd_level']}"
                f"（LDL-C 目标 <{risk['ldl_target']} mmol/L）")
    d.text((sc(W / 2), sc(88)), sub, font=F(17), fill=GRAY, anchor="mm")

    # 图例
    ly = sc(118)
    lx = sc(W / 2 - 235)
    d.line([(lx, ly), (lx + sc(42), ly)], fill=BLUE, width=int(sc(4)))
    d.ellipse([lx + sc(21) - sc(6), ly - sc(6), lx + sc(21) + sc(6), ly + sc(6)],
              fill=BLUE, outline="#FFF", width=int(sc(2)))
    d.text((lx + sc(52), ly), "实测值", font=F(16), fill="#404040", anchor="lm")
    lx += sc(130)
    d.line([(lx, ly), (lx + sc(42), ly)], fill=RED, width=int(sc(2.6)))
    d.text((lx + sc(52), ly), "参考限", font=F(16), fill="#404040", anchor="lm")
    lx += sc(130)
    d.ellipse([lx + sc(21) - sc(6), ly - sc(6), lx + sc(21) + sc(6), ly + sc(6)], fill=RED)
    d.text((lx + sc(32), ly), "超出", font=F(15), fill="#404040", anchor="lm")
    lx += sc(90)
    d.ellipse([lx + sc(21) - sc(6), ly - sc(6), lx + sc(21) + sc(6), ly + sc(6)], fill=GREEN)
    d.text((lx + sc(32), ly), "正常", font=F(15), fill="#404040", anchor="lm")
    lx += sc(90)
    d.text((lx + sc(21), ly), "灰虚线=未查", font=F(15), fill=GRAY, anchor="lm")

    def panel(px, py, key, unit, higher_better):
        s = trend["series"][key]
        vals = [s["values"].get(y) for y in years]
        lo_b, hi_b = s["bounds"][0], s["bounds"][1]

        d.rounded_rectangle([sc(px), sc(py), sc(px + PW), sc(py + PH)], radius=sc(10),
                            fill="#FCFDFF", outline="#D6E0EF", width=int(sc(1.8)))

        x0, y0 = px + 62, py + 56
        x1, y1 = px + PW - 20, py + PH - 34

        nums = [v for v in vals if v is not None] or [0]
        d_lo, d_hi = min(nums), max(nums)
        d_span = (d_hi - d_lo) or max(abs(d_hi) * 0.2, 1)
        # 数据跨度相对数值太小（如同一值反复出现）时，按数值量级撑开
        if len(nums) >= 2 and (d_hi - d_lo) < abs(d_hi) * 0.02:
            pad = max(abs(d_hi) * 0.15, 0.1)
            d_lo, d_hi = d_lo - pad, d_hi + pad
            d_span = d_hi - d_lo
        # 只采纳落在数据附近的参考线，避免「99」这类哨兵值把轴撑爆
        ref = [b for b in (lo_b, hi_b)
               if b is not None and b < 900 and d_lo - d_span * 3 <= b <= d_hi + d_span * 3]
        allv = nums + ref
        lo, hi = min(allv), max(allv)
        span = (hi - lo) or 1
        lo -= span * 0.25
        hi += span * 0.20
        if min(nums) >= 0 and lo < 0:
            lo = 0

        mx = lambda i: x0 + (x1 - x0) * i / (len(years) - 1)
        my = lambda v: y1 - (y1 - y0) * (v - lo) / (hi - lo)

        for g in range(4):
            gy = y1 - (y1 - y0) * g / 3
            d.line([(sc(x0), sc(gy)), (sc(x1), sc(gy))], fill=GRID, width=int(sc(1)))
            val = lo + (hi - lo) * g / 3
            sv = hi - lo
            lab = (f"{val:.0f}" if sv >= 50 else
                   f"{val:.1f}" if sv >= 5 else
                   f"{val:.2f}" if sv >= 0.5 else f"{val:.3f}")
            d.text((sc(x0 - 8), sc(gy)), lab, font=F(12), fill="#9AA6B8", anchor="rm")

        for b, lab in ((hi_b, "上限"), (lo_b, "下限")):
            if b is None or b >= 900 or not (lo <= b <= hi):
                continue
            by = my(b)
            d.line([(sc(x0), sc(by)), (sc(x1), sc(by))], fill=RED, width=int(sc(1.8)))
            d.text((sc(x1 - 1), sc(by - 8)), lab, font=F(11), fill=RED, anchor="rs")

        for i, y in enumerate(years):
            if i % 2 == 0 or i == len(years) - 1:
                d.text((sc(mx(i)), sc(y1 + 10)), "'" + y[2:], font=F(12),
                       fill="#66707F", anchor="mt")

        pts = [(i, v) for i, v in enumerate(vals) if v is not None]
        seg, cur = [], []
        for i, v in enumerate(vals):
            if v is None:
                if cur:
                    seg.append(cur)
                cur = []
                continue
            cur.append((mx(i), my(v)))
        if cur:
            seg.append(cur)
        for sg in seg:
            if len(sg) > 1:
                d.line([(sc(a), sc(b)) for a, b in sg], fill=BLUE,
                       width=int(sc(3)), joint="curve")
        for k in range(len(pts) - 1):
            (i1, v1), (i2, v2) = pts[k], pts[k + 1]
            if i2 - i1 > 1:
                d.line([(sc(mx(i1)), sc(my(v1))), (sc(mx(i2)), sc(my(v2)))],
                       fill="#C3CEDF", width=int(sc(1.6)))
                for t in range(1, i2 - i1):
                    cx, cy = mx(i1 + t), my(v1 + (v2 - v1) * t / (i2 - i1))
                    d.ellipse([sc(cx - 3), sc(cy - 3), sc(cx + 3), sc(cy + 3)],
                              fill="#C3CEDF")

        for i, v in enumerate(vals):
            if v is None:
                continue
            cx, cy = mx(i), my(v)
            abn = ((hi_b is not None and v > hi_b) or
                   (lo_b is not None and v < lo_b))
            d.ellipse([sc(cx - 5.5), sc(cy - 5.5), sc(cx + 5.5), sc(cy + 5.5)],
                      fill=RED if abn else GREEN, outline="#FFF", width=int(sc(1.6)))

        if pts:
            li, lv = pts[-1]
            abn_last = ((hi_b is not None and lv > hi_b) or
                        (lo_b is not None and lv < lo_b))
            d.text((sc(mx(li) + 8), sc(my(lv) - 9)), f"{lv:g}", font=F(15, True),
                   fill=RED if abn_last else NAVY, anchor="lb")

        d.text((sc(px + 14), sc(py + 22)), key, font=F(17, True), fill=NAVY, anchor="lm")

        # 右上角：单位；若只有 1 个数据点，改标「仅 XXXX 年检测」
        if len(pts) == 1:
            only_year = years[pts[0][0]]
            d.text((sc(px + PW - 14), sc(py + 22)), f"仅 {only_year} 年检测",
                   font=F(12, True), fill="#BF8F00", anchor="rm")
        else:
            d.text((sc(px + PW - 14), sc(py + 22)), unit,
                   font=F(12), fill=GRAY, anchor="rm")

    y = TITLE_H
    for gname, gdesc, ks in groups:
        d.rounded_rectangle([sc(ML), sc(y), sc(W - MR), sc(y + 40)],
                            radius=sc(6), fill="#EDF2FA")
        d.text((sc(ML + 14), sc(y + 20)), f"{gname}　{gdesc}",
               font=F(19, True), fill=NAVY, anchor="lm")
        y += GROUP_H
        for idx, (k, u, hb) in enumerate(ks):
            r_, c_ = divmod(idx, COLS)
            panel(ML + c_ * (PW + GX), y + r_ * (PH + GY), k, u, hb)
        y += ((len(ks) + COLS - 1) // COLS) * (PH + GY)

    d.text((sc(W / 2), sc(H - 36)),
           "读图要点：关注持续单向上行的指标，以及能自行回落但反复超标的指标。",
           font=F(17, True), fill=RED, anchor="mm")

    img.save(out_path, "PNG", optimize=True)
    print(f"✅ 已生成大图: {out_path}")
    print(f"   {total} 项指标，{img.size[0]}×{img.size[1]} px")


def main():
    _setup_stdout()
    ap = argparse.ArgumentParser(description="生成健康趋势总览（Excel + 拼合大图）")
    ap.add_argument("trend", help="trend.json 路径")
    ap.add_argument("-o", "--output", default="健康趋势总览.xlsx", help="输出 xlsx")
    ap.add_argument("--png", help="拼合大图 PNG 路径（不填则与 xlsx 同名的 .png）")
    ap.add_argument("--risk", help="risk.json 路径（可选，用于表头显示分层）")
    ap.add_argument("--fixes", help="人工核对记录 JSON（可选）")
    ap.add_argument("--no-png", action="store_true", help="不生成 PNG 大图")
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

    risk = load(args.risk) if args.risk and Path(args.risk).exists() else None
    out = Path(args.output)

    _build_xlsx(trend, years, risk, out, args.fixes)

    if not args.no_png:
        png = Path(args.png) if args.png else out.with_suffix(".png")
        _build_png(trend, years, risk, png)


if __name__ == "__main__":
    main()
