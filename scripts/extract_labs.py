#!/usr/bin/env python3
"""
体检报告检验值提取器（多机构版式，带置信度与冲突检测）

设计原则：
    脚本只做「粗提取 + 自检」，不做最终裁决。
    输出中每条结果都带 confidence 与 issues，供上层逐项复核。
    低置信度条目必须人工核对原文后才能进入分析。

支持版式:
    A 爱康(2018-2021):   "3.5 -- 9.5WBC 4.22 10^9/L白细胞计数"
    B 瑞慈(2022-2024):   "血清尿酸 408.30 μmol/L 202~416 μmol/L 410.20"（首个数字为本次）
    C 华山(2026):        "丙氨酸转氨酶 70 ↑ 9-50 U/L"（区间在数值之后）
    D 扫描件(仁济2025):   无文字层，需外部 OCR 或视觉读图后手工录入

用法:
    python3 scripts/extract_labs.py report.pdf [report2.pdf ...] -o labs.json
    python3 scripts/extract_labs.py --text 2026.txt --year 2026 -o labs.json

示例:
    python3 scripts/extract_labs.py ../体检/2024.pdf --year 2024
    python3 scripts/extract_labs.py ../体检/*.pdf -o ../体检/labs.json
"""

import argparse
import json
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------- 指标词表
# 标准名 -> 别名列表。别名按长度降序匹配，长名优先。
ALIASES = {
    "白细胞计数": ["白细胞计数", "白细胞"],
    "红细胞计数": ["红细胞计数"],
    "血红蛋白": ["血红蛋白"],
    "红细胞压积": ["红细胞压积", "红细胞比积"],
    "平均红细胞体积": ["平均红细胞体积"],
    "平均红细胞血红蛋白量": ["平均红细胞血红蛋白量", "平均血红蛋白量"],
    "平均红细胞血红蛋白浓度": ["平均红细胞血红蛋白浓度", "平均血红蛋白浓度"],
    "血小板计数": ["血小板计数"],
    "中性粒细胞百分比": ["中性粒细胞百分比", "中性粒细胞%"],
    "淋巴细胞百分比": ["淋巴细胞百分比", "淋巴细胞%"],
    "单核细胞百分比": ["单核细胞百分比", "单核细胞%"],
    "嗜酸性粒细胞百分比": ["嗜酸性粒细胞百分比", "嗜酸性细胞百分比"],
    "总蛋白": ["总蛋白"],
    "白蛋白": ["白蛋白"],
    "球蛋白": ["球蛋白"],
    "白球比": ["白球比"],
    "前白蛋白": ["前白蛋白"],
    "总胆红素": ["总胆红素"],
    "直接胆红素": ["直接胆红素"],
    "间接胆红素": ["间接胆红素"],
    "碱性磷酸酶": ["碱性磷酸酶"],
    "ALT": ["丙氨酸氨基转移酶", "丙氨酸转氨酶", "谷丙转氨酶"],
    "AST": ["天冬氨酸氨基转移酶", "天门冬氨酸氨基转移酶", "谷草转氨酶"],
    "GGT": ["γ-谷氨酰转移酶", "r-谷氨酰转移酶", "谷氨酰转肽酶"],
    "乳酸脱氢酶": ["乳酸脱氢酶"],
    "肌酸激酶": ["肌酸激酶", "磷酸肌酸激酶"],
    "总胆汁酸": ["总胆汁酸", "血清胆汁酸"],
    "肌酐": ["肌酐"],
    "尿素": ["尿素氮", "尿素"],
    "尿酸": ["尿酸"],
    "eGFR": ["EGFR-EPI", "eGFR", "肾小球滤过率"],
    "空腹血糖": ["空腹血葡萄糖", "空腹血糖", "葡萄糖"],
    "糖化血红蛋白": ["糖化血红蛋白"],
    "胰岛素": ["胰岛素"],
    "C肽": ["C-肽", "C肽"],
    "总胆固醇": ["总胆固醇", "胆固醇"],
    "甘油三酯": ["甘油三酯"],
    "HDL-C": ["高密度脂蛋白胆固醇", "高密度脂蛋白"],
    "LDL-C": ["低密度脂蛋白胆固醇", "低密度脂蛋白"],
    "非HDL-C": ["非高密度脂蛋白"],
    "载脂蛋白A1": ["载脂蛋白-A1", "载脂蛋白A1"],
    "载脂蛋白B": ["载脂蛋白-B", "载脂蛋白B"],
    "脂蛋白a": ["脂蛋白(a)", "脂蛋白α"],
    "小而密LDL": ["小而密低密度脂蛋白胆固醇", "小而密低密度脂蛋白"],
    "TSH": ["促甲状腺激素"],
    "TPOAb": ["甲状腺过氧化物酶抗体"],
    "同型半胱氨酸": ["同型半胱氨酸"],
    "甲胎蛋白": ["甲胎蛋白"],
    "癌胚抗原": ["癌胚抗原"],
    "CA19-9": ["糖类抗原19-9", "CA19-9"],
    "CYFRA21-1": ["细胞角蛋白19片段", "CYFRA21-1"],
    "NSE": ["神经元特异性烯醇", "烯醇化酶"],
    "SCC": ["鳞状上皮细胞癌抗原", "鳞癌抗原"],
    "PSA": ["总前列腺特异抗原", "前列腺特异抗原"],
    "fPSA": ["游离前列腺特异"],
    "Lp-PLA2": ["脂蛋白相关磷脂酶"],
    "脂联素": ["脂联素"],
    "胃泌素17": ["胃泌素17"],
    "胃蛋白酶原I": ["胃蛋白酶原Ⅰ", "胃蛋白酶原I"],
    "胃蛋白酶原II": ["胃蛋白酶原Ⅱ", "胃蛋白酶原II"],
    "幽门螺杆菌": ["13碳尿素呼气", "C13"],
}

_FLAT = sorted(
    [(n, std) for std, names in ALIASES.items() for n in names],
    key=lambda x: -len(x[0]))

UNIT_RE = re.compile(
    r"(mmol/L|μmol/L|umol/L|U/L|IU/L|g/L|mg/L|mg/ml|ng/mL|ng/ml|μg/L|ug/L|"
    r"pmol/L|nmol/L|mIU/L|uIU/L|fL|pg|%|10\^?\d+|×10\^?\d+)", re.I)
NUM_RE = re.compile(r"(?<![\d.])(\d{1,4}(?:\.\d{1,3})?)(?![\d.])")
RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:--|~|—|－|～|-)\s*(\d+(?:\.\d+)?)")

# 科普/建议段落特征词
PROSE = ["建议", "治疗", "饮食", "复查", "可引起", "可导致", "什么是",
         "预防", "患者", "药物", "增高者", "降低者", "因素", "临床"]
# 说明性行首
# 说明性行首/行内标记：遇到即视为表头或说明，不参与取值
HEADER = ("参考值", "参考区间", "提示", "小结", "项目", "本次结果", "历史结果",
          "【", "检验中", "项 ", "项⽬", "报告时间", "采样时间", "检查者")


def _setup_stdout():
    """Windows 控制台默认 GBK，统一转 UTF-8 避免输出报错。"""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass


def norm(s):
    """全角/异体字归一，便于匹配。"""
    for a, b in (("⾎", "血"), ("⽩", "白"), ("⾼", "高"), ("⾕", "谷"),
                 ("（", "("), ("）", ")"), ("：", ":")):
        s = s.replace(a, b)
    return s


def read_pages(pdf_path):
    """返回逐页文本。扫描件返回空文本。"""
    try:
        from pypdf import PdfReader
    except ImportError:
        print("❌ 错误: 缺少 pypdf，请安装: pip install pypdf")
        sys.exit(1)
    reader = PdfReader(str(pdf_path))
    pages = []
    for page in reader.pages:
        raw = page.extract_text() or ""
        try:  # 部分中文 PDF 的 CID 编码会解成 latin-1，需回转 gbk
            fixed = raw.encode("latin-1").decode("gbk")
        except (UnicodeEncodeError, UnicodeDecodeError):
            fixed = raw
        pages.append(norm(fixed))
    return pages


def is_result_line(line):
    """判断是否为检验结果行（而非科普/建议/表头）。

    结果行的特征：中文汉字占比低，或形如「项目名 数值 单位」的紧凑结构。
    科普段落的特征：长句、中文占比高、带序号「1、2、」或标点丰富。
    """
    s = line.strip()
    if not s:
        return False
    if any(h in s for h in ("本次结果", "历史结果", "参考值", "检验中")):
        return False
    if re.search(r"20\d{2}-\d{2}-\d{2}", s):
        return False
    # 建议段落序号：「1、」「2.」「（3）」「(4)」。
    # 小数点后紧跟数字的是小数（3.1 / 5.7），不是序号
    if re.match(r"^[（(]?\d{1,2}\s*[、．)）]", s):
        return False
    if re.match(r"^\d{1,2}\.\s+", s):
        return False
    if "参考值" in s:
        return False
    # 复查建议表：形如「1 低密度脂蛋白胆固醇增高 3-6个月复查。」
    if any(w in s for w in ("复查建议", "以临床医师意见为准", "个月复查", "建议复查")):
        return False
    if "建议" in s and "、" in s:
        return False
    cjk = len(re.findall(r"[\u4e00-\u9fff]", s))
    has_num = bool(NUM_RE.search(s))
    has_unit = bool(UNIT_RE.search(s))
    has_latin = bool(re.search(r"[A-Za-z]", s))
    if not has_num:
        return False
    # 无单位、无拉丁缩写时（如 "固醇 4.50 参照右侧心血管危险分层"），
    # 只要行内出现「中文项目名 + 空格 + 数值」的紧凑模式，仍视为结果行
    compact = re.search(r"[\u4e00-\u9fff]{2,10}\s+\d+(?:\.\d+)?", s)
    if not (has_unit or has_latin):
        return bool(compact) and cjk >= 2
    if not compact and len(s) <= 16 and cjk >= 2:
        return True
    # 有单位但若同时含科普关键词且行很长 → 散文；
    # 除非行内有「项目名 + 数值」的紧凑模式（说明夹带了结果）
    if len(s) > 36 and any(p in s for p in PROSE):
        if not compact:
            return False
    return True


def is_prose(line):
    """科普/建议段落，不是检验结果。"""
    return not is_result_line(line)


def is_summary(line):
    """异常汇总行：「项目:数值单位 ↑；项目:数值单位 ↑」。"""
    return bool(re.search(
        r"[\u4e00-\u9fff]\s*:\s*[\d.]+\s*(mmol|μmol|umol|U/L|g/L|ng|%)", line))


def pick_value(text):
    """取“本次结果”数值。返回 (float|None, 说明)。"""
    # 错误识别还原：扫描件 OCR 常把小写字母当成数字（I.17 → 1.17），
    # 并把数字与小数点拆开（5. 66 → 5.66）。这里先做修复。
    text = re.sub(r"(?<![A-Za-z])[Il]\s*\.\s*(?=\d)", "1.", text)   # I.17 → 1.17
    text = re.sub(r"(?<![A-Za-z])[Oo]\s*\.\s*(?=\d)", "0.", text)   # O.9 → 0.9
    text = re.sub(r"(\d)\s*\.\s+(\d)", r"\1.\2", text)              # 5. 66 → 5.66
    text = re.sub(r"(\d)\s+\.\s*(\d)", r"\1.\2", text)              # 5 .66 → 5.66
    # 去掉指标名中的数字编号（CA19-9 / CYFRA21-1 / T-12 等），避免编号被当成结果
    text = re.sub(r"(?i)CA[\s_\-]?\d{1,3}(?:[\s_\-]\d{1,3})?", " ", text)
    text = re.sub(r"糖类抗原\d{1,3}[\s\-]\d{1,3}", " ", text)
    text = re.sub(r"(?i)CYFRA[\s\-]?\d{1,3}", " ", text)
    text = re.sub(r"(?i)T[\s\-]?12", " ", text)
    # 缩写里的数字（HBA1c 的 1、Apo-B 等）不能当结果
    text = re.sub(r"(?i)HBA1c", " ", text)
    text = re.sub(r"(?i)A1c", " ", text)
    nums = NUM_RE.findall(text)
    if not nums:
        return None, "无数字"

    rr = find_first_range(text)
    if rr:
        head = NUM_RE.findall(text[:rr.start()])
        tail = NUM_RE.findall(text[rr.end():])
        # 爱康版式：区间在行首，结果在区间之后
        if not head and tail:
            return float(tail[0]), "区间在首，取区间后值"
        # 华山版式：区间在行尾，结果在区间之前
        if head:
            return float(head[-1]), "区间在尾，取区间前值"

    m = re.search(r"[<>≤≥]\s*\d+(?:\.\d+)?", text)
    if m:
        head = NUM_RE.findall(text[:m.start()])
        if head:
            return float(head[-1]), "单边界前取值"

    return float(nums[0]), "无区间取首值"


def find_first_range(text):
    """找出真正的参考区间。

    排除两类误判：
      - 日期片段（2024-12-13 中的 2024-12）
      - 小数被拆开（"19-9" 来自 CA19-9；"0.400 0.100-0.420" 中的 100-0）
    只接受「两端都是完整数字且不被小数点包裹」的区间。
    """
    for m in RANGE_RE.finditer(text):
        left, right = m.group(1), m.group(2)
        s, e = m.start(), m.end()
        # 左端前面紧邻 '.' → 是小数的一部分
        if s > 0 and text[s - 1] == ".":
            continue
        # 右端后面紧邻 '.' → 是小数的一部分
        if e < len(text) and text[e] == ".":
            continue
        # 两侧数值差距 > 1000 倍 → 视为非同一指标区间
        lv, rv = float(left), float(right)
        if rv > 0 and lv > 0 and (rv / lv > 1000 or lv / rv > 1000):
            continue
        if lv > rv:  # 区间写反（如 9-19 来自名称），跳过
            continue
        return m
    return None


def match_line(line):
    """在一行内匹配所有指标，返回候选列表。"""
    if not line.strip() or NUM_RE.fullmatch(line):
        return []
    out, taken = [], []
    for alias, std in _FLAT:
        start = line.find(alias)
        if start < 0:
            continue
        end = start + len(alias)
        # 排除包含关系：短别名后面紧跟更长词时跳过
        if alias == "尿酸" and line[end:end + 1] == "碱":
            continue
        if alias == "胆固醇" and line[end:end + 2] == "增高":
            continue
        if any(not (end <= a or start >= b) for a, b in taken):
            continue
        # 先按「别名之后的文本」取值（华山/瑞慈版式：项目名在前）
        tail = line[end:]
        value, how = pick_value(tail) if tail.strip() else (None, "")
        if value is None:
            # 爱康版式：数值在项目名之前（"0 -- 50ALT 30 U/L丙氨酸氨基转移酶"），
            # 项目名只是行尾标签，此时用整行取值
            value, how = pick_value(line)
            how = "项目名在行尾，" + how
        if value is None:
            continue
        rr = find_first_range(tail)
        if rr is None:
            # 爱康版式：项目名在行尾，取不到直属区间时回退到整行
            rr = find_first_range(line)
        out.append({
            "std": std, "value": value, "how": how,
            "flag": ("↑" in line or "↓" in line),
            "ref": [float(rr.group(1)), float(rr.group(2))] if rr else None,
            "source": line[:140],
            "priority": 2 if is_summary(line) else 1,
        })
        taken.append((start, end))
    return out


# 未知指标识别的排除词：这些行即使形如「项目名 数值 单位」也不是检验项
_UNKNOWN_EXCLUDE = (
    # 表头与说明
    "参考", "区间", "单位", "项目名称", "结果", "提示", "小结", "建议",
    "受检", "医师", "医生", "日期", "编号", "号码", "电话", "热线", "地址",
    "科室", "总检", "主检", "审核", "检查", "报告", "样品", "标本", "方法",
    "仪器", "年龄", "性别", "姓名", "序号", "打印", "页", "共", "第",
    # 标本来源（行尾出现的 "本院/血/尿液" 之类）
    "本院", "金域", "外送", "血本院", "尿液本院",
    # 统计量与计算项名称（不是检验指标）
    "标准差", "变异系数", "百分比", "绝对值", "比值", "指数", "均值",
    # 尿液常规项（多为定性，不适合做趋势）
    "尿", "镜检", "管型", "结晶", "酵母菌", "酸碱度", "比重", "浊度",
    "酮体", "亚硝酸盐", "潜血", "尿糖", "尿蛋白",
    # 其他非检验项
    "视力", "听力", "身高体重", "BMI", "体重指数",
)

# 数值型未知项的合理范围（过滤掉编号、日期等）
_UNKNOWN_MIN_LEN = 2
_UNKNOWN_MAX_LEN = 12


_KNOWN_CACHE = None


def _load_known_from_ranges():
    """从 assets/reference-ranges.json 读取所有已收录指标名与别名。"""
    global _KNOWN_CACHE
    if _KNOWN_CACHE is not None:
        return _KNOWN_CACHE
    names = set()
    path = Path(__file__).resolve().parent.parent / "assets" / "reference-ranges.json"
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            for k, v in data.get("indicators", {}).items():
                names.add(k)
                if v.get("name_cn"):
                    names.add(v["name_cn"])
                for a in v.get("alias", []):
                    names.add(a)
            exc = data.get("excluded", {})
            for e in exc.get("items", []):
                if e.get("name"):
                    names.add(e["name"])
            # 非检验项（尿常规、一般检查等）也算「不需要捕获」
            for n in exc.get("non_test_items", {}).get("items", []):
                names.add(n)
        except (json.JSONDecodeError, KeyError):
            pass
    _KNOWN_CACHE = names
    return names


def find_unknown_indicators(pages, known_names):
    """找出报告里出现但词表未收录的指标。

    判定：一行文本形如「项目名 + 数值 + 单位」或「项目名 数值」，
    且项目名不在已知词表、不含排除词。
    返回 [{name, value, unit, ref, source}]。
    """
    found = {}
    for page in pages:
        lines = [l.strip() for l in page.splitlines() if l.strip()]
        for i, line in enumerate(lines):
            if not is_result_line(line):
                continue
            if any(w in line for w in _UNKNOWN_EXCLUDE):
                continue

            # 尝试拆出「名称 + 数值」
            # 模式 A：名称在前 "游离睾酮 15.2 ng/dL"
            m = re.match(
                r"^([\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z0-9\-\(\)（）]{1,11})"
                r"\s+(\d+(?:\.\d+)?)\s*"
                r"([a-zA-Zμµ/%\^0-9\.\-]*)",
                line,
            )
            name = value = unit = None
            if m:
                name = m.group(1).strip()
                value = float(m.group(2))
                unit = m.group(3).strip() or None
            else:
                # 模式 B：名称在行尾 "15.2 ng/dL游离睾酮"
                m2 = re.match(r"^(\d+(?:\.\d+)?)\s*(.*?)([\u4e00-\u9fff]{2,12})$", line)
                if m2:
                    value = float(m2.group(1))
                    name = m2.group(3).strip()
                    unit = None

            if not name or value is None:
                continue
            if not (_UNKNOWN_MIN_LEN <= len(name) <= _UNKNOWN_MAX_LEN):
                continue
            # 已知指标名（含别名）的子串命中 → 跳过
            if any(k in name or name in k for k in known_names):
                continue
            # 名字里必须含中文（纯英文缩写不易判定，跳过避免误报）
            if not re.search(r"[\u4e00-\u9fff]", name):
                continue
            # 排除伪指标名（结论词、状态词）
            if any(w in name for w in ("增高", "降低", "偏高", "偏低", "异常",
                                       "正常", "阴性", "阳性", "未见", "提示")):
                continue
            # 指标名必须以医学名词性结尾（数、值、量、率、比、白、酸、素、
            # 酶、原、体、质、醇、糖、清、数、细胞、蛋白、抗体、抗原、测定、
            # 检查、分析、电泳、比值等）
            if not re.search(
                r"(数|值|量|率|比|白|酸|素|酶|原|体|质|醇|糖|清|细胞|蛋白|"
                r"抗体|抗原|测定|检查|分析|电泳|计数|浓度|活性|压积|体积|"
                r"比率|宽度|容积|含量|度|氮|钙|铁|镁|磷|钾|钠|氯)$",
                name,
            ):
                continue
            # 不以「血」「尿」单字开头（那是标本来源，不是指标名）
            if name.startswith(("血", "尿")) and len(name) <= 3:
                continue
            # 数值合理性：排除年份、编号
            if value > 100000:
                continue

            if name not in found:
                rr = find_first_range(line)
                found[name] = {
                    "value": value,
                    "unit": unit,
                    "ref": [float(rr.group(1)), float(rr.group(2))] if rr else None,
                    "source": line[:120],
                }
    return found


def extract_from_pages(pages, year):
    # ---- 整份质检：文字层乱码率过高时降级为「需读图核对」----
    full = "\n".join(pages)
    cjk = len(re.findall(r"[\u4e00-\u9fff]", full))
    garbled = len(re.findall(r"[\u02b0-\u02ff\ufffd]", full))   # 明显乱码字符
    spaced = len(re.findall(r"\d\s+\.\s*\d|\.\s+\d", full))      # 数字被拆开
    quality_warnings = []
    if cjk and garbled / max(cjk, 1) > 0.05:
        quality_warnings.append("文字层含大量乱码字符，判定为 OCR 文本，需读图核对")
    if spaced > 40:
        quality_warnings.append("数字被大量拆开（如 5. 66），疑似 OCR 文本，需读图核对")

    cands = []
    for page in pages:
        lines = [l.strip() for l in page.splitlines() if l.strip()]
        # --- 预处理 A：修复被换行拆开的参考区间 ---
        # 形如上一行 "202.3 --"、下一行 "416.5UA 340.00 μmol/L尿酸"
        # 合并为 "202.3 -- 416.5UA 340.00 μmol/L尿酸"
        i = 0
        while i < len(lines) - 1:
            cur, nxt = lines[i], lines[i + 1]
            if re.search(r"\d+(?:\.\d+)?\s*(?:--|~|—|－)\s*$", cur) \
                    and re.match(r"^\d+(?:\.\d+)?\s*[A-Za-z]", nxt):
                lines[i] = f"{cur} {nxt}"
                del lines[i + 1]
                continue
            i += 1
        # --- 预处理：合并「项目名 / 缩写 / 数值 / [区间] / 单位」多行式（爱康 2021）---
        consumed = set()
        for i in range(len(lines) - 3):
            name, abbr, val = lines[i], lines[i + 1], lines[i + 2]
            if not (len(name) <= 14 and not NUM_RE.search(name)
                    and re.fullmatch(r"[A-Za-z%\-\.]{1,12}", abbr)
                    and re.fullmatch(r"[\d.]+", val)):
                continue
            # 向后找单位行，中间最多隔一个参考区间
            for k in (3, 4):
                if i + k >= len(lines):
                    break
                unit = lines[i + k]
                if not UNIT_RE.fullmatch(unit.strip()):
                    continue
                mids = [lines[i + j] for j in range(3, k)]
                if all(find_first_range(x) for x in mids):
                    lines[i] = f"{name} {val} {' '.join(mids)} {unit}".strip()
                    consumed.update(range(i + 1, i + k + 1))
                break
        lines = [l for j, l in enumerate(lines) if j not in consumed]
        for i, line in enumerate(lines):
            if line.startswith(HEADER):
                continue
            # 断行修复必须在 is_prose 之前完成：被截断的项目名本身没有数字/单位，
            # 若先过滤会被误判为散文而丢弃
            variants = []
            if not NUM_RE.search(line) and not UNIT_RE.search(line) and len(line) <= 18 \
                    and i + 1 < len(lines):
                nxt = lines[i + 1]
                if NUM_RE.search(nxt) or UNIT_RE.search(nxt):
                    variants.append(line + nxt)
                elif i + 2 < len(lines):
                    # 项目名被拆成两行，数值在第三行
                    nxt2 = lines[i + 2]
                    if NUM_RE.search(nxt2) or UNIT_RE.search(nxt2):
                        variants.append(line + nxt + nxt2)
            # 反向断行：上一行是项目名的前半（如 "低密度脂蛋白胆"），
            # 本行是后半 + 数值（如 "固醇 4.50 ↑ <3.4"）→ 由上一行负责拼接，
            # 这里跳过本行，避免半个名字匹配到错误指标
            if i > 0 and len(lines[i - 1]) <= 18 \
                    and not NUM_RE.search(lines[i - 1]) \
                    and not UNIT_RE.search(lines[i - 1]) \
                    and (NUM_RE.search(line) or UNIT_RE.search(line)):
                continue
            if is_prose(line) and not variants:
                continue
            variants.append(line)
            for v in variants:
                if not is_result_line(v):
                    continue
                for c in match_line(v):
                    # 拼接修复得到的候选更可信，优先级提升
                    if v != line:
                        c["priority"] = max(0, c["priority"] - 1)
                    cands.append(c)

    cands.sort(key=lambda c: c["priority"])
    results = {}
    for c in cands:
        if c["std"] in results:
            continue
        # 数值与参考区间相差 3 倍以上 → 疑似错位，丢弃
        if c["ref"]:
            lo, hi = c["ref"]
            if hi > 0 and (c["value"] > hi * 3 or (lo > 0 and c["value"] < lo / 3)):
                continue
        results[c["std"]] = c

    # ---- 自检：识别可疑条目 ----
    clean = {}
    for std, c in results.items():
        issues = []
        if c["ref"]:
            lo, hi = c["ref"]
            inside = lo <= c["value"] <= hi
            # 有箭头却落在区间内，或没箭头却落在区间外 → 可疑
            if c["flag"] and inside:
                issues.append("标注异常但数值在参考区间内")
            if (not c["flag"]) and (not inside):
                issues.append("数值超出参考区间但未标注异常")
            # 数值与参考区间明显不符（超出 3 倍）
            if hi > 0 and (c["value"] > hi * 3 or (lo > 0 and c["value"] < lo / 3)):
                issues.append("数值与参考区间数量级不符")
        if c["priority"] == 2:
            issues.append("来自异常汇总行，非检验明细")
        clean[std] = {
            "value": c["value"],
            "unit": None,
            "ref": c["ref"],
            "flag": c["flag"],
            "source": c["source"],
            "from_summary": c["priority"] == 2,
            "confidence": "low" if issues else "high",
            "issues": issues,
        }

    # 质检警告：整份降级时所有条目标为低置信
    if quality_warnings:
        for item in clean.values():
            item["confidence"] = "low"
            item["issues"] = list(item.get("issues", [])) + quality_warnings

    # ---- 捕获标准库外的未知指标 ----
    # 判定依据是 assets/reference-ranges.json（81 项标准库），
    # 而不是提取词表 ALIASES —— 后者只覆盖常见项，容易把已收录指标误判为未知。
    known = set()
    for names in ALIASES.values():
        known.update(names)
    known.update(ALIASES.keys())
    known.update(_load_known_from_ranges())
    unknown_raw = find_unknown_indicators(pages, known)
    unknown = {}
    for name, info in unknown_raw.items():
        unknown[name] = {
            "value": info["value"],
            "unit": info["unit"],
            "ref": info["ref"],
            "flag": False,
            "source": info["source"],
            "from_summary": False,
            "confidence": "low",
            "issues": ["未收录于技能标准库，无权威参考区间"],
            "unknown": True,
        }

    return {
        "year": year,
        "quality_warnings": quality_warnings,
        "labs": {**clean, **unknown},
        "unknown_indicators": sorted(unknown.keys()),
        "missing": sorted(set(ALIASES) - set(clean)),
        "low_confidence": sorted(k for k, v in clean.items() if v["confidence"] == "low"),
    }


def main():
    _setup_stdout()
    ap = argparse.ArgumentParser(description="体检报告检验值提取器")
    ap.add_argument("inputs", nargs="*", help="PDF 文件路径，可多个")
    ap.add_argument("--text", help="已提取的纯文本文件")
    ap.add_argument("--year", type=int, help="年份（配合 --text 使用）")
    ap.add_argument("-o", "--output", default="labs.json", help="输出 JSON")
    args = ap.parse_args()

    if not args.inputs and not args.text:
        ap.print_help()
        print("\n❌ 错误: 至少需要一个 PDF 文件或 --text")
        sys.exit(1)

    records = []
    for pdf in args.inputs:
        p = Path(pdf)
        if not p.exists():
            print(f"❌ 错误: 文件不存在: {p}")
            sys.exit(1)
        year = args.year
        if not year:
            m = re.search(r"(20\d{2})", p.stem)
            if not m:
                print(f"❌ 错误: 无法推断年份，请加 --year: {p.name}")
                sys.exit(1)
            year = int(m.group(1))
        pages = read_pages(p)
        cjk = sum(len(re.findall(r"[\u4e00-\u9fff]", t)) for t in pages)
        if cjk < 500:
            print(f"⚠️  {p.name}: 无有效文字层（扫描件），跳过。请 OCR 或视觉读图后手工录入")
            continue
        rec = extract_from_pages(pages, year)
        records.append(rec)
        low = len(rec["low_confidence"])
        print(f"✅ {p.name} ({year}): 提取 {len(rec['labs'])} 项，低置信 {low} 项")

    if args.text:
        tp = Path(args.text)
        if not tp.exists():
            print(f"❌ 错误: 文件不存在: {tp}")
            sys.exit(1)
        if not args.year:
            print("❌ 错误: 使用 --text 时必须提供 --year")
            sys.exit(1)
        pages = [norm(tp.read_text(encoding="utf-8"))]
        rec = extract_from_pages(pages, args.year)
        records.append(rec)
        print(f"✅ {tp.name} ({args.year}): 提取 {len(rec['labs'])} 项")

    if not records:
        print("❌ 错误: 没有可处理的数据源")
        sys.exit(1)

    records.sort(key=lambda r: r["year"])
    out = Path(args.output)
    out.write_text(json.dumps({"reports": records}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    total_low = sum(len(r["low_confidence"]) for r in records)
    print(f"\n✅ 完成: {out}（共 {len(records)} 份报告）")
    if total_low:
        print(f"⚠️  有 {total_low} 项低置信度结果，必须对照原文逐项核对后才能用于分析")
    else:
        print("⚠️  自动提取仍可能错位，分析前须抽样核对原文")


if __name__ == "__main__":
    main()
