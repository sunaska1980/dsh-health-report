#!/usr/bin/env python3
"""
按性别与年龄查询标准参考区间。

数据源：assets/reference-ranges.json（所有阈值均引用权威标准，见其中 meta.sources）。

用法:
    python3 scripts/reference_lookup.py --sex 男 --age 46
    python3 scripts/reference_lookup.py --sex 男 --age 46 --indicator ALT --value 70
    python3 scripts/reference_lookup.py --sex 女 --age 65 --json

示例:
    python3 scripts/reference_lookup.py --sex 男 --age 46 --indicator 尿酸 --value 400
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA = ROOT / "assets" / "reference-ranges.json"

SEX_MAP = {"男": "male", "女": "female", "male": "male", "female": "female", "m": "male", "f": "female"}


def _setup_stdout():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass


def load(data_path):
    p = Path(data_path)
    if not p.exists():
        print(f"❌ 错误: 数据文件不存在: {p}")
        sys.exit(1)
    return json.loads(p.read_text(encoding="utf-8-sig"))


def pick_rule(indicator, sex, age):
    """从 rules 中选出适用于该性别与年龄的区间。"""
    rules = indicator.get("rules", [])
    for r in rules:
        if r.get("sex") not in ("any", sex):
            continue
        if r.get("age_min", 0) <= age <= r.get("age_max", 120):
            return r
    # 退而求其次：仅按性别匹配（年龄超范围时）
    for r in rules:
        if r.get("sex") in ("any", sex):
            return r
    return None


def find_indicator(data, name):
    """按标准名或别名查找指标。"""
    inds = data.get("indicators", {})
    if name in inds:
        return name, inds[name]
    low = name.lower()
    for key, item in inds.items():
        if key.lower() == low or item.get("name_cn") == name:
            return key, item
        for a in item.get("alias", []):
            if a.lower() == low:
                return key, item
    # 模糊匹配
    for key, item in inds.items():
        if key.lower() in low or low in key.lower():
            return key, item
        if any(a.lower() in low for a in item.get("alias", [])):
            return key, item
    return None, None


def judge(value, rule, higher_better=False):
    if rule is None or value is None:
        return None
    lo, hi = rule.get("low"), rule.get("high")
    if higher_better:
        return "偏低" if (lo is not None and value < lo) else "正常"
    if lo is not None and value < lo:
        return "偏低"
    if hi is not None and value > hi:
        return "偏高"
    return "正常"


def main():
    _setup_stdout()
    ap = argparse.ArgumentParser(description="按性别年龄查询标准参考区间")
    ap.add_argument("--sex", required=True, help="性别：男 / 女")
    ap.add_argument("--age", required=True, type=int, help="年龄（岁）")
    ap.add_argument("--indicator", help="指标名（不填则列出全部）")
    ap.add_argument("--value", type=float, help="待判定数值（配合 --indicator）")
    ap.add_argument("--data", default=str(DEFAULT_DATA), help="reference-ranges.json 路径")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出")
    args = ap.parse_args()

    sex = SEX_MAP.get(args.sex.lower() if args.sex.isascii() else args.sex)
    if not sex:
        print(f"❌ 错误: 无法识别性别 '{args.sex}'，请用 男/女")
        sys.exit(1)

    data = load(args.data)

    # 单指标查询
    if args.indicator:
        key, item = find_indicator(data, args.indicator)
        if not item:
            print(f"❌ 未找到指标: {args.indicator}")
            print("   运行时不带 --indicator 可查看全部已收录指标")
            sys.exit(1)
        rule = pick_rule(item, sex, args.age)
        result = {
            "indicator": key,
            "name_cn": item.get("name_cn"),
            "unit": item.get("unit"),
            "sex": sex,
            "age": args.age,
            "low": rule.get("low") if rule else None,
            "high": rule.get("high") if rule else None,
            "source": item.get("source"),
            "note": item.get("note"),
        }
        if args.value is not None:
            result["value"] = args.value
            result["judgement"] = judge(args.value, rule, item.get("targeted") and key == "HDL-C")
        if item.get("target"):
            result["target"] = item["target"]
        if item.get("target_by_risk"):
            result["target_by_risk"] = item["target_by_risk"]

        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=1))
        else:
            print(f"{result['name_cn']}（{key}）  单位 {result['unit']}")
            print(f"  参考区间：{result['low']} – {result['high']}")
            if args.value is not None:
                print(f"  本次值：{args.value}  →  {result['judgement']}")
            print(f"  出处：{result['source']}")
            if result.get("note"):
                print(f"  说明：{result['note']}")
        return

    # 全部列出
    rows = []
    for key, item in data.get("indicators", {}).items():
        rule = pick_rule(item, sex, args.age)
        rows.append({
            "指标": key,
            "中文名": item.get("name_cn"),
            "单位": item.get("unit"),
            "下限": rule.get("low") if rule else None,
            "上限": rule.get("high") if rule else None,
            "出处": item.get("source"),
        })

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return

    print(f"标准参考区间（性别 {sex}，年龄 {args.age} 岁）")
    print(f"数据版本 {data['meta']['version']}，更新于 {data['meta']['updated']}")
    print("-" * 78)
    print(f"{'指标':<14}{'单位':<10}{'下限':>8}{'上限':>10}   出处")
    print("-" * 78)
    for r in rows:
        lo = "" if r["下限"] is None else f"{r['下限']:g}"
        hi = "" if r["上限"] is None else f"{r['上限']:g}"
        src = (r["出处"] or "")[:8]
        print(f"{r['指标']:<14}{(r['单位'] or ''):<10}{lo:>8}{hi:>10}   {src}")
    print("-" * 78)
    print(f"共 {len(rows)} 项。完整出处见 assets/reference-ranges.json 的 meta.sources")
    exc = data.get("excluded", {}).get("items", [])
    if exc:
        print(f"\n未纳入的 {len(exc)} 项（无统一权威区间，沿用报告原值）：")
        for e in exc:
            print(f"  · {e['name']}：{e['reason']}")


if __name__ == "__main__":
    main()
