#!/usr/bin/env python3
"""
身高体重与 BMI 计算：判断是否超重/肥胖，算出个体化目标体重。

依据：WS/T 428-2013《成人体重判定》BMI 分类标准。
中国无官方的「身高-体重对照表」标准，本脚本按 BMI 阈值 × 身高² 反推，
Broca 等民间公式（身高-105）无国家标准依据，本脚本不采用。

用法:
    python3 scripts/body_metrics.py --height 170 --weight 70
    python3 scripts/body_metrics.py --height 170 --weight 70 --age 66
    python3 scripts/body_metrics.py --table              # 生成身高-体重对照表
    python3 scripts/body_metrics.py --table --json

示例:
    python3 scripts/body_metrics.py --height 170 --weight 70 --sex 男
"""

import argparse
import json
import sys


def _setup_stdout():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass


# WS/T 428-2013 成人 BMI 分类（18–64 岁）
T_BMI_NORMAL_HIGH = 23.9
T_OVERWEIGHT = 24.0
T_OBESITY = 28.0
T_UNDERWEIGHT = 18.5

# 65 岁以上适宜范围（《中国居民膳食指南2022》）
T_ELDER_LOW = 20.0
T_ELDER_HIGH = 26.9


def thresholds(age):
    """返回该年龄适用的 (正常下限, 正常上限, 超重线, 肥胖线)。"""
    if age >= 65:
        return T_ELDER_LOW, T_ELDER_HIGH, T_OVERWEIGHT, T_OBESITY
    return T_UNDERWEIGHT, T_BMI_NORMAL_HIGH, T_OVERWEIGHT, T_OBESITY


def weight_at(bmi, height_cm):
    """给定 BMI 阈值，反推对应体重（kg）。"""
    h = height_cm / 100.0
    return round(bmi * h * h, 1)


def classify(bmi, age):
    """按 WS/T 428 分类。"""
    low, high, ow, ob = thresholds(age)
    if bmi < low:
        return "体重过低"
    if bmi < high + 0.05:
        return "体重正常"
    if bmi < ob:
        return "超重"
    return "肥胖"


def evaluate(height_cm, weight_kg, age=30, sex="男"):
    h = height_cm / 100.0
    bmi = weight_kg / (h * h)
    low, high, ow, ob = thresholds(age)
    cat = classify(bmi, age)

    w_target = weight_at(high, height_cm)
    w_under = weight_at(T_UNDERWEIGHT, height_cm)
    w_over = weight_at(ow, height_cm)
    w_obese = weight_at(ob, height_cm)

    diff = round(weight_kg - w_target, 1)
    result = {
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "age": age,
        "sex": sex,
        "bmi": round(bmi, 1),
        "category": cat,
        "bmi_reference": {"low": low, "high": high},
        "target_weight_max": w_target,
        "underweight_line": w_under,
        "overweight_line": w_over,
        "obesity_line": w_obese,
        "diff_to_target": diff,
        "source": "WS/T 428-2013《成人体重判定》",
    }

    if diff > 0:
        result["action"] = f"需减重 {diff} kg 达到 BMI {high} 的上限"
    elif weight_kg < w_under:
        result["action"] = f"体重低于下限，建议增加 {round(w_under - weight_kg, 1)} kg"
    else:
        result["action"] = "体重在目标范围内，保持即可"
    return result


def build_table(ages=(18, 65), heights=None):
    """生成身高-体重对照表。"""
    if heights is None:
        heights = list(range(150, 191, 5))
    rows = []
    for age in ages:
        low, high, ow, ob = thresholds(age)
        for h in heights:
            rows.append({
                "age_group": "18–64 岁" if age < 65 else "65 岁及以上",
                "height_cm": h,
                "bmi_low": low,
                "bmi_high": high,
                "underweight_below": weight_at(T_UNDERWEIGHT, h),
                "target_max": weight_at(high, h),
                "overweight_from": weight_at(ow, h),
                "obesity_from": weight_at(ob, h),
            })
    return rows


def main():
    _setup_stdout()
    ap = argparse.ArgumentParser(description="身高体重与 BMI 计算")
    ap.add_argument("--height", type=float, help="身高 cm")
    ap.add_argument("--weight", type=float, help="体重 kg")
    ap.add_argument("--age", type=int, default=30, help="年龄（默认 30）")
    ap.add_argument("--sex", default="男", help="性别（默认 男）")
    ap.add_argument("--table", action="store_true", help="生成身高-体重对照表")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出")
    args = ap.parse_args()

    if args.table:
        rows = build_table()
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=1))
            return
        print("身高-体重对照表（依据 WS/T 428-2013 BMI 分类反推）")
        print("注：中国无官方的身高-体重对照表标准；BMI 判定不分性别\n")
        cur = None
        for r in rows:
            if r["age_group"] != cur:
                cur = r["age_group"]
                print(f"【{cur}】目标 BMI {r['bmi_low']}~{r['bmi_high']}")
                print(f"{'身高cm':>7}{'过低<':>9}{'目标上限':>10}{'超重≥':>9}{'肥胖≥':>9}")
                print("-" * 46)
            print(f"{r['height_cm']:>7}{r['underweight_below']:>9}"
                  f"{r['target_max']:>10}{r['overweight_from']:>9}"
                  f"{r['obesity_from']:>9}")
        print("\n提示：单位为 kg。目标上限 = 23.9 × 身高(m)²（65岁以上为 26.9）")
        return

    if args.height is None or args.weight is None:
        print("❌ 错误: 需要 --height 与 --weight，或用 --table 生成对照表")
        sys.exit(1)
    if not (80 <= args.height <= 250):
        print(f"❌ 错误: 身高 {args.height} cm 超出合理范围（80–250）")
        sys.exit(1)
    if not (20 <= args.weight <= 400):
        print(f"❌ 错误: 体重 {args.weight} kg 超出合理范围（20–400）")
        sys.exit(1)

    r = evaluate(args.height, args.weight, args.age, args.sex)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return

    print(f"身高 {r['height_cm']} cm　体重 {r['weight_kg']} kg　"
          f"{r['sex']}　{r['age']} 岁")
    print(f"BMI：{r['bmi']}　→　{r['category']}")
    print(f"参考区间：BMI {r['bmi_reference']['low']}~{r['bmi_reference']['high']}")
    print()
    print(f"  目标体重上限：{r['target_weight_max']} kg")
    print(f"  超重起点    ：{r['overweight_line']} kg（BMI {T_OVERWEIGHT}）")
    print(f"  肥胖起点    ：{r['obesity_line']} kg（BMI {T_OBESITY}）")
    print(f"  体重过低线  ：{r['underweight_line']} kg（BMI {T_UNDERWEIGHT}）")
    print()
    print(f"结论：{r['action']}")
    print(f"\n依据：{r['source']}")


if __name__ == "__main__":
    main()
