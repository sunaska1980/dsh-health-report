#!/usr/bin/env python3
"""
多年度趋势合并与缺口分析

输入: extract_labs.py 产出的 labs.json（可多份合并）
输出: trend.json —— 每项指标的逐年序列、变化量、异常年数、断档年份、趋势判断

用法:
    python3 scripts/build_trend.py labs.json -o trend.json

示例:
    python3 scripts/build_trend.py ../体检/labs.json -o ../体检/trend.json
"""

import argparse
import json
import sys
from pathlib import Path

# 越低越好的指标（超上限为异常）；其余按上限判定。目标区间另行给出。
ROOT = Path(__file__).resolve().parent.parent

BOUNDS = {
    "白细胞计数": (3.5, 9.5), "红细胞计数": (4.3, 5.8), "血红蛋白": (130, 175),
    "红细胞压积": (40, 50), "平均红细胞体积": (82, 100), "血小板计数": (125, 350),
    "中性粒细胞百分比": (40, 75), "淋巴细胞百分比": (20, 50),
    "单核细胞百分比": (3, 10), "嗜酸性粒细胞百分比": (0.4, 8),
    "总蛋白": (65, 85), "白蛋白": (40, 55), "球蛋白": (20, 40),
    "总胆红素": (0, 26), "直接胆红素": (0, 8), "碱性磷酸酶": (45, 125),
    "ALT": (9, 50), "AST": (15, 40), "GGT": (10, 60),
    "乳酸脱氢酶": (120, 250), "肌酸激酶": (50, 310), "总胆汁酸": (0, 10),
    "肌酐": (57, 97), "尿素": (3.1, 8.0), "尿酸": (0, 420),
    "空腹血糖": (3.9, 6.1), "糖化血红蛋白": (4.0, 6.0),
    "总胆固醇": (0, 5.2), "甘油三酯": (0, 1.70),
    "HDL-C": (1.04, 99), "LDL-C": (0, 3.4), "非HDL-C": (0, 4.1),
    "载脂蛋白A1": (0.86, 1.45), "载脂蛋白B": (0.47, 1.08),
    "TSH": (0.27, 4.2), "同型半胱氨酸": (0, 15),
    "甲胎蛋白": (0, 10), "癌胚抗原": (0, 5), "PSA": (0, 4.1),
    "CA19-9": (0, 37), "CYFRA21-1": (0, 3.3), "NSE": (0, 20), "SCC": (0, 2.7),
    "Lp-PLA2": (0, 659),
}

# 核心指标：报告缺这些会影响风险评估
CORE = ["体重", "BMI", "收缩压", "舒张压", "ALT", "GGT", "尿酸",
        "空腹血糖", "糖化血红蛋白", "总胆固醇", "甘油三酯", "HDL-C", "LDL-C",
        "肌酐", "甲胎蛋白"]


 # 需要按 μmol/L 统一单位的指标（部分报告给 mmol/L，数值差 1000 倍）
UMOL_TARGETS = {"尿酸", "肌酐", "尿素"}


def normalize_unit(key, value):
    """把 mmol/L 口径的小数值换算成 μmol/L，避免跨院单位混用。"""
    if value is None or key not in UMOL_TARGETS:
        return value
    if key == "尿素":
        return value                      # 尿素本身用 mmol/L，不换算
    if value < 10:                        # 尿酸/肌酐正常都在数十以上
        return round(value * 1000, 1)
    return value


def _setup_stdout():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass


def judge_trend(values_by_year):
    """基于首末值给出趋势描述。"""
    pts = [(y, v) for y, v in sorted(values_by_year.items()) if v is not None]
    if len(pts) < 2:
        return "数据不足", None
    first, last = pts[0][1], pts[-1][1]
    if first == 0:
        return "无法计算", None
    change = (last - first) / abs(first) * 100
    if change >= 20:
        label = "显著上升"
    elif change >= 8:
        label = "上升"
    elif change <= -20:
        label = "显著下降"
    elif change <= -8:
        label = "下降"
    else:
        label = "基本平稳"
    return label, round(change, 1)


def main():
    _setup_stdout()
    ap = argparse.ArgumentParser(description="多年度趋势合并与缺口分析")
    ap.add_argument("input", help="labs.json 路径")
    ap.add_argument("-o", "--output", default="trend.json", help="输出 JSON")
    ap.add_argument("--questionnaire", help="问卷 JSON（提供体重/血压等非检验项）")
    args = ap.parse_args()

    src = Path(args.input)
    if not src.exists():
        print(f"❌ 错误: 文件不存在: {src}")
        sys.exit(1)

    data = json.loads(src.read_text(encoding="utf-8-sig"))
    reports = data.get("reports", [])
    if not reports:
        print("❌ 错误: labs.json 中没有 reports 数据")
        sys.exit(1)

    # 问卷里的体重/血压等，也按“年度”并入
    extra = {}
    sex, age = "男", 30
    if args.questionnaire:
        qp = Path(args.questionnaire)
        if not qp.exists():
            print(f"❌ 错误: 问卷文件不存在: {qp}")
            sys.exit(1)
        q = json.loads(qp.read_text(encoding="utf-8-sig"))
        extra = q.get("measured", {})
        sex = q.get("sex", sex)
        age = q.get("age", age)

    # 参考区间：优先用统一规范表（按性别年龄），缺失项回退内置默认值
    bounds = dict(BOUNDS)
    ranges_path = ROOT / "assets" / "reference-ranges.json"
    ranges_from_file = 0
    if ranges_path.exists():
        try:
            rdata = json.loads(ranges_path.read_text(encoding="utf-8-sig"))
            sex_key = {"男": "male", "女": "female"}.get(sex, "male")
            for key, item in rdata.get("indicators", {}).items():
                for r in item.get("rules", []):
                    if r.get("sex") not in ("any", sex_key):
                        continue
                    if r.get("age_min", 0) <= age <= r.get("age_max", 120):
                        bounds[key] = (r.get("low"), r.get("high"))
                        ranges_from_file += 1
                        break
        except (json.JSONDecodeError, KeyError) as e:
            print(f"⚠️  规范表读取失败，回退内置区间: {e}")
    if ranges_from_file:
        print(f"   使用统一参考区间（{sex}，{age} 岁）：{ranges_from_file} 项来自规范表")

    years = sorted({r["year"] for r in reports})
    all_keys = set()
    for r in reports:
        all_keys.update(r.get("labs", {}).keys())
    all_keys.update(bounds.keys())

    series = {}
    for k in sorted(all_keys):
        by_year, flags, sources, low_conf_years = {}, {}, {}, []
        is_unknown = False
        unit = None
        for r in reports:
            item = r.get("labs", {}).get(k)
            if not item:
                by_year[r["year"]] = None
                continue
            by_year[r["year"]] = normalize_unit(k, item["value"])
            flags[r["year"]] = bool(item.get("flag"))
            sources[r["year"]] = item.get("source", "")
            if item.get("confidence") == "low":
                low_conf_years.append(r["year"])
            if item.get("unknown"):
                is_unknown = True
            if unit is None and item.get("unit"):
                unit = item["unit"]

        present = [y for y in years if by_year.get(y) is not None]
        lo, hi = bounds.get(k, (None, None))
        abn = [y for y in present if lo is not None and not (lo <= by_year[y] <= hi)]
        label, pct = judge_trend({y: by_year.get(y) for y in present})

        series[k] = {
            "values": {str(y): by_year.get(y) for y in years},
            "present_years": present,
            "coverage": f"{len(present)}/{len(years)}",
            "abnormal_years": abn,
            "abnormal_count": len(abn),
            "bounds": [lo, hi],
            "trend": label,
            "change_pct": pct,
            "low_confidence_years": low_conf_years,
            "sources": {str(y): s for y, s in sources.items()},
            "info": {"unknown": is_unknown, "unit": unit},
        }

    # 断档：在两个有值年份之间缺失
    gaps = {}
    for k, s in series.items():
        ys = s["present_years"]
        if len(ys) < 2:
            continue
        missing = [y for y in years if ys[0] < y < ys[-1] and y not in ys]
        if missing:
            gaps[k] = missing

    # 从未查过的核心指标
    never = [k for k in CORE if k not in series or not series[k]["present_years"]]

    out = {
        "years": years,
        "report_count": len(reports),
        "series": series,
        "gaps": gaps,
        "core_never_measured": never,
        "questionnaire_extra": extra,
    }
    dst = Path(args.output)
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"✅ 完成: {dst}")
    print(f"   年份: {years[0]}–{years[-1]}（{len(years)} 年，{len(reports)} 份报告）")
    flagged = [k for k, s in series.items() if s["abnormal_count"] > 0]
    print(f"   有异常记录的指标: {len(flagged)} 项")
    for k in flagged:
        s = series[k]
        ys = ",".join(str(y) for y in s["abnormal_years"])
        print(f"     - {k}: {s['coverage']} 年覆盖，异常年份 [{ys}]，趋势 {s['trend']}")
    if gaps:
        print(f"   存在断档的指标: {len(gaps)} 项（中间年份未查）")
    if never:
        print(f"   从未检测的核心指标: {', '.join(never)}")


if __name__ == "__main__":
    main()
