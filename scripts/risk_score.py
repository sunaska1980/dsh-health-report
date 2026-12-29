#!/usr/bin/env python3
"""
风险评估：按《中国血脂管理指南2023》等指南做心血管风险分层，
生成每个指标的个人化目标值与达标状况。

输入: trend.json（build_trend.py 产出）+ 问卷 JSON
输出: risk.json

用法:
    python3 scripts/risk_score.py trend.json --questionnaire profile.json -o risk.json

示例:
    python3 scripts/risk_score.py ../体检/trend.json --questionnaire ../体检/profile.json
"""

import argparse
import json
import sys
from pathlib import Path


def _setup_stdout():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass


def latest(series, key):
    """取某指标的最新有效值（按数值年份，不按字典顺序）。"""
    item = series.get(key)
    if not item:
        return None
    vals = []
    for y, v in item["values"].items():
        if v is None:
            continue
        # 跳过低置信度年份，避免把错位值当结论
        if int(y) in set(item.get("low_confidence_years", [])):
            continue
        vals.append((int(y), v))
    if not vals:
        return None
    value = max(vals)[1]
    # 单位归一：尿酸/肌酐若以 mmol/L 给出（数值 <10），换算为 μmol/L
    if key in ("尿酸", "肌酐") and value < 10:
        value = value * 1000
    return value


def latest_year(series, key):
    item = series.get(key)
    if not item:
        return None
    vals = [int(y) for y, v in item["values"].items() if v is not None]
    return max(vals) if vals else None


def classify_ascvd(q, series):
    """心血管风险分层。返回 (层级, 依据列表)。"""
    reasons = []
    ldl = latest(series, "LDL-C")
    age = q.get("age")
    sx = q.get("sex", "男")

    # 已患 ASCVD
    if q.get("has_ascvd"):
        return "极高危", ["已确诊冠心病/脑卒中/外周动脉疾病"]

    # 糖尿病
    dm = q.get("diabetes")
    if dm and q.get("has_ascvd"):
        return "极高危", ["糖尿病合并确诊心血管病"]
    if dm and q.get("hypertension"):
        return "高危", ["糖尿病合并高血压"]

    # 其他危险因素计数
    risks = []
    if q.get("smoking"):
        risks.append("吸烟")
    if q.get("hypertension"):
        risks.append("高血压")
    if q.get("diabetes"):
        risks.append("糖尿病")
    if q.get("family_history"):
        risks.append("早发心血管病家族史")
    if q.get("ckd"):
        risks.append("慢性肾病")
    if q.get("obesity"):
        risks.append("肥胖")

    if ldl is not None and ldl >= 4.9:
        risks.append(f"LDL-C ≥4.9（当前 {ldl}）")

    # 颈动脉斑块：属于高血压靶器官损害，按指南计入危险因素（内中膜单纯增厚只提示，
    # 不单独定级，需结合危险因素数量）
    if q.get("carotid_plaque"):
        risks.append("颈动脉斑块")
        reasons.append("颈动脉斑块（靶器官损害）")
    elif q.get("carotid_imt_thick"):
        reasons.append("颈动脉内中膜增厚（亚临床动脉粥样硬化提示）")

    # 《中国血脂管理指南2023》简化分层：危险因素 ≥3 个为高危
    if len(risks) >= 3:
        return "高危", reasons + risks
    if len(risks) == 2:
        return "中危", reasons + risks
    if len(risks) == 1:
        return "低危", reasons + risks
    # 无危险因素但有年龄因素
    if age and age >= 45 and sx == "男":
        return "低危", reasons + ["男性 ≥45 岁"]
    return "低危", reasons + ["无明显危险因素"]


LDL_TARGET = {"超高危": 1.4, "极高危": 1.8, "高危": 1.8, "中危": 2.6, "低危": 3.4}

# 通用目标（非血脂类）
GENERAL_TARGETS = {
    "体重": ("低于", "按 BMI 23.9 反推"),
    "BMI": ("低于", 23.9),
    "收缩压": ("低于", 130),
    "舒张压": ("低于", 80),
    "空腹血糖": ("低于", 6.1),
    "糖化血红蛋白": ("低于", 6.0),
    "尿酸": ("低于", 360),
    "ALT": ("低于", 40),
    "GGT": ("低于", 50),
    "甘油三酯": ("低于", 1.7),
    "甲胎蛋白": ("低于", 10),
}


def main():
    _setup_stdout()
    ap = argparse.ArgumentParser(description="按指南做风险评估与个人化目标")
    ap.add_argument("trend", help="trend.json 路径")
    ap.add_argument("--questionnaire", required=True, help="问卷 JSON 路径")
    ap.add_argument("-o", "--output", default="risk.json", help="输出 JSON")
    args = ap.parse_args()

    tp, qp = Path(args.trend), Path(args.questionnaire)
    for p in (tp, qp):
        if not p.exists():
            print(f"❌ 错误: 文件不存在: {p}")
            sys.exit(1)

    # utf-8-sig 可兼容带 BOM 的文件（Windows 下用 PowerShell 写出的 JSON 常带 BOM）
    trend = json.loads(tp.read_text(encoding="utf-8-sig"))
    q = json.loads(qp.read_text(encoding="utf-8-sig"))
    series = trend["series"]

    level, reasons = classify_ascvd(q, series)
    ldl_target = LDL_TARGET.get(level, 3.4)

    ldl = latest(series, "LDL-C")
    tc = latest(series, "总胆固醇")
    tgl = latest(series, "甘油三酯")
    hdl = latest(series, "HDL-C")
    height = q.get("height_cm")
    weight = q.get("weight_kg")

    findings = []

    def add(name, value, target, direction, note):
        if value is None:
            findings.append({"indicator": name, "value": None, "target": target,
                             "status": "缺数据", "note": note})
            return
        ok = value < target if direction == "below" else value > target
        findings.append({
            "indicator": name, "value": value, "target": target,
            "status": "达标" if ok else "未达标", "note": note,
        })

    add("LDL-C", ldl, ldl_target, "below",
        f"按 {level} 人群目标 <{ldl_target} mmol/L")
    add("总胆固醇", tc, max(ldl_target + 1.6, 4.8), "below",
        "随 LDL-C 同步管理")
    add("甘油三酯", tgl, 1.7, "below", "受饮食与酒精影响最大")
    if hdl is not None:
        findings.append({"indicator": "HDL-C", "value": hdl, "target": 1.04,
                         "status": "达标" if hdl >= 1.04 else "未达标",
                         "note": "主要靠运动提升，药物无效"})

    already = {"LDL-C", "总胆固醇", "甘油三酯", "HDL-C", "体重", "BMI"}
    for key, (direction, tgt) in GENERAL_TARGETS.items():
        if key in already:
            continue
        v = latest(series, key)
        if v is not None:
            add(key, v, tgt, "below", "通用目标")

    # BMI 与体重目标
    if height and weight:
        bmi = round(weight / (height / 100) ** 2, 1)
        target_w = round(23.9 * (height / 100) ** 2, 1)
        findings.append({"indicator": "BMI", "value": bmi, "target": 23.9,
                         "status": "达标" if bmi < 23.9 else "未达标",
                         "note": f"目标体重 ≤{target_w} kg"})
        findings.append({"indicator": "体重", "value": weight, "target": target_w,
                         "status": "达标" if weight <= target_w else "未达标",
                         "note": f"需减 {round(weight - target_w, 1)} kg"})

    # 异常项（来自趋势）
    abnormal = []
    for k, s in series.items():
        if s["abnormal_count"] >= 2:
            abnormal.append({
                "indicator": k,
                "coverage": s["coverage"],
                "abnormal_years": s["abnormal_years"],
                "trend": s["trend"],
                "change_pct": s["change_pct"],
            })
    abnormal.sort(key=lambda x: -x["abnormal_years"].__len__())

    out = {
        "ascvd_level": level,
        "ascvd_reasons": reasons,
        "ldl_target": ldl_target,
        "findings": findings,
        "repeated_abnormal": abnormal,
        "gaps": trend.get("gaps", {}),
        "core_never_measured": trend.get("core_never_measured", []),
    }
    dst = Path(args.output)
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"✅ 完成: {dst}")
    print(f"   心血管风险分层: {level}（LDL-C 目标 <{ldl_target} mmol/L）")
    for r in reasons:
        print(f"     · {r}")
    print("\n   达标情况:")
    for f in findings:
        v = "—" if f["value"] is None else f["value"]
        print(f"     [{f['status']}] {f['indicator']}: {v}（目标 {f['target']}）")
    un = [f["indicator"] for f in findings if f["status"] == "未达标"]
    if un:
        print(f"\n   未达标 {len(un)} 项: {', '.join(un)}")


if __name__ == "__main__":
    main()
