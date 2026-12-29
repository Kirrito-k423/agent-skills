#!/usr/bin/env python3
"""中文文章用词与 AI 浓缩腔自动初筛脚本（仅依赖 Python 标准库）。

用途：
  扫描 Markdown 或纯文本中文稿件中的高发表达问题，输出行号、问题归类、命中片段
  与改写提示，帮助在人工语义润色前快速定位高频“AI 浓缩腔”和翻译硬词。

注意：
  本脚本仅提供上下文核查线索，不是机械禁词黑名单；最终取舍必须结合读者和上下文决定。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Tuple


@dataclass
class Finding:
    rule_id: str
    category: str
    severity: str
    line: int
    snippet: str
    matched: str
    suggestion: str


SEMI_CLASSICAL_PATTERNS: List[Tuple[str, str]] = [
    (r"须配", "半文言压缩词，建议改为“需要配/需要配置”"),
    (r"方达", "半文言压缩词，建议改为“才能达到”"),
    (r"方能", "半文言压缩词，建议改为“才能”"),
    (r"即留", "半文言压缩词，建议改为“就能保留/就能保住”"),
    (r"即降", "半文言压缩词，建议改为“就能降低/就能缩短”"),
    (r"即可降", "半文言压缩词，建议改为“就能让……下降”"),
    (r"仍留", "半文言压缩词，建议改为“依然能保住/仍能保留”"),
    (r"无须购置", "偏书面/文言压缩，建议改为“不用专门买/无需采购”"),
    (r"无须", "偏文言压缩，通俗文稿建议改为“不用/不需要”"),
    (r"据此", "公文/文言过渡词，建议改为“基于这些结果/因此”"),
    (r"仅省", "单字压缩，建议改为“只省下/只能省”"),
    (r"提至", "单字压缩，建议改为“提高到/提升到”"),
    (r"压至", "单字压缩，建议改为“压到/压缩到/限制在”"),
    (r"亦需", "半文言压缩词，建议改为“也需要”"),
    (r"尚待", "半文言压缩词，通俗文稿建议改为“还需要/还没验证”"),
    (r"所限", "偏文言结构，建议改为“受到……限制”"),
]

COINED_COMPRESSED_PATTERNS: List[Tuple[str, str]] = [
    (r"单步步时", "语义叠字且过度压缩，建议改为“单步训练时间/单步耗时”"),
    (r"理论单步步时降幅", "超长浓缩名词，建议拆成动词句或简称“理论收益”"),
    (r"步时", "偏压缩缩写，若读者不熟悉建议改为“单步耗时/单步训练时间”"),
    (r"盘宽", "疑似生造两字缩略词，建议改为“SSD 带宽/硬盘带宽”"),
    (r"(?<!预)估写(?!入)", "疑似生造缩略词，建议改为“预估写入量”"),
    (r"写量", "疑似生造缩略词，建议改为“写入量”"),
    (r"总费", "过度压缩，建议改为“总费用/总成本”"),
    (r"剪容", "生僻自造词，建议改为“压缩容量需求/筛掉低价值数据”"),
    (r"减容", "偏生硬压缩词，建议改为“节省容量/减少内存占用”"),
    (r"写穿", "偏小众硬词，建议改为“写坏/耗尽闪存寿命”"),
    (r"控量", "过度压缩，建议改为“控制卸载比例/控制规模”"),
    (r"分岔选型", "生造四字词，建议改为“按架构分两条路线选型”"),
    (r"整层全", "“整层”与“全”语义重复，建议删去“全”字"),
    (r"在途放大", "英文 in-flight 直译压缩，首次出现需展开解释并发占用机制"),
    (r"算存比鸿沟", "略显夸张的压缩短语，建议直说“算存比差了几个数量级”"),
    (r"省算保留率|免重算算量保留率", "拗口浓缩指标名，建议改为“理论收益保留比例/保住的收益比例”"),
]

STIFF_TRANSLATION_PATTERNS: List[Tuple[str, str]] = [
    (r"崖壁", "英文 cliff 生僻直译，建议改为“性能骤降/突然掉速/拐点”"),
    (r"全线溢出|溢出", "若指内存装不下（overflow 直译），建议改为“装不下/爆内存/超出内存上限”；整数或缓冲区溢出场景可保留"),
    (r"朴素", "英文 naive 高频硬译，除非是“朴素贝叶斯”等固定名词，否则建议改为“简单/直接/未经优化的”"),
    (r"下沉", "英文 sink 或汇报黑话，指数据落盘时建议改为“直接卸到/写到”"),
    (r"缩放模型", "英文 scaled models 生硬直译，建议改为“更大规模的模型”"),
    (r"理想误差", "含义不够直观，建议明确指出是什么条件下的估算误差"),
    (r"核定", "略带公文腔，技术文稿建议改为“算清/确定”"),
    (r"界定", "略偏书面抽象，可按语境改为“划清/确定……边界”"),
    (r"客观规律洞察", "修饰词叠床架屋，建议改为“关键规律”或“核心发现”"),
]

AI_SHELL_PATTERNS: List[Tuple[str, str]] = [
    (r"随着[^，,。；;\n]{2,18}的(?:发展|推进|演进|普及|攀升)", "经典 AI 空泛开场，若不承载必要背景建议删去并直切问题"),
    (r"值得注意的是|需要指出的是|不可否认的是|毋庸置疑|显而易见|众所周知", "AI 过渡垫话，删除后通常更干脆"),
    (r"综上所述|总而言之|总体而言|总的来说", "模板化总结词，可直接陈述结论或下一步动作"),
    (r"赋能|抓手|闭环|打造一站式|里程碑意义|开启新篇章|奠定(?:了)?坚实基础|底层逻辑", "高频汇报/AI 浮夸词，建议还原为具体动作与结果"),
    (r"不是[^，,。；;\n]{1,20}[，,]而是", "高频 AI 对比壳；若无真实纠偏作用，直接陈述后半句"),
    (r"不仅[^，,。；;\n]{1,25}[，,](?:而且|更)", "高频 AI 递进壳，建议拆成直接并列或因果陈述"),
    (r"进行[^，,。；;\n]{1,12}的(?:评估|分析|优化|处理|修改|计算|配置|调度|管理)", "“进行+动词名词化”冗余结构，建议直接用动词"),
    (r"(?:键值缓存|固态硬盘|算力利用率)\s*[（(]\s*(?:KV Cache|SSD|MFU)\s*[）)]", "面向技术读者时，KV Cache/SSD/MFU 可直接用英文，减少括号翻译拖沓"),
]

# 连续“的”字长定语链（如：完全消除重算的理论单步步时降幅 / 面向……的……的……）
LONG_DE_CHAIN_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9\-]{2,}的[\u4e00-\u9fffA-Za-z0-9\-]{2,}的[\u4e00-\u9fffA-Za-z0-9\-]{2,}")
# 超长无标点浓缩名词块（>=11 个汉字且以典型抽象后缀结尾，且不含常见连词动词）
LONG_NOUN_STACK_RE = re.compile(
    r"(?<![\u4e00-\u9fff])[\u4e00-\u9fff]{11,}(?:降幅|增幅|比率|占比|效率|框架|机制|体系|能力|策略|边界|误差|成本|费用|预算|指标)"
)
MULTI_SLASH_UNIT_RE = re.compile(
    r"(?<![:/\w])(?:[A-Za-z0-9\.]+/){2,}(?:[A-Za-z0-9\.]+|[机卡秒天年核层步节点]{1,2})"
)
INLINE_ENUM_RE = re.compile(r"[（(]\s*[1-9]\s*[）)]")
PAREN_PAIR_RE = re.compile(r"[（(][^）)\n]{1,80}[）)]")
URL_RE = re.compile(r"https?://\S+")
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
INLINE_MATH_RE = re.compile(r"\$[^$\n]+\$")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def strip_protected_spans(line: str) -> str:
    """做 NFKC 兼容汉字归一（修复 PDF 复制出的康熙部首），并移除行内代码、URL 与行内公式。"""
    normalized = unicodedata.normalize("NFKC", line)
    cleaned = URL_RE.sub(" ", normalized)
    cleaned = INLINE_CODE_RE.sub(" ", cleaned)
    cleaned = INLINE_MATH_RE.sub(" ", cleaned)
    return cleaned


def extract_body_lines(text: str) -> List[Tuple[int, str]]:
    """提取需要检查的正文行，自动跳过 front matter、围栏代码块与多行公式块。"""
    lines = text.splitlines()
    result: List[Tuple[int, str]] = []
    in_frontmatter = False
    in_fence = False
    in_math_block = False

    for idx, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if idx == 1 and stripped == "---":
            in_frontmatter = True
            continue
        if in_frontmatter:
            if stripped == "---":
                in_frontmatter = False
            continue
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if stripped.startswith("$$"):
            if stripped == "$$" or not stripped.endswith("$$") or len(stripped) == 2:
                in_math_block = not in_math_block
            continue
        if in_math_block:
            continue
        # 跳过纯 Markdown 表格分隔行与纯链接引用行
        if re.match(r"^\|?[\s:\-|]+\|?$", stripped) and "-" in stripped:
            continue
        result.append((idx, raw))
    return result


def make_snippet(text: str, start: int, end: int, radius: int = 16) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    prefix = "…" if left > 0 else ""
    suffix = "…" if right < len(text) else ""
    return f"{prefix}{text[left:right].strip()}{suffix}"


def count_cjk(text: str) -> int:
    return len(CJK_RE.findall(text))


def lint_text(text: str) -> List[Finding]:
    findings: List[Finding] = []
    body_lines = extract_body_lines(text)

    # 1. 逐行扫描词汇、定语火车、双斜杠与长句
    for line_no, raw_line in body_lines:
        clean_line = strip_protected_spans(raw_line)
        if not clean_line.strip():
            continue

        # 规则组：半文言 / 自造浓缩词 / 硬直译 / AI 模板壳
        rule_groups = [
            ("semi-classical-compress", "半文言单字压缩", "中", SEMI_CLASSICAL_PATTERNS),
            ("coined-compressed-term", "疑似自造浓缩词", "高", COINED_COMPRESSED_PATTERNS),
            ("stiff-translation-metaphor", "生僻隐喻或英文硬直译", "高", STIFF_TRANSLATION_PATTERNS),
            ("ai-shell-or-redundant-trans", "AI 模板句或冗余翻译", "中", AI_SHELL_PATTERNS),
        ]
        for rule_id, category, severity, patterns in rule_groups:
            raw_hits: List[Tuple[int, int, str, str]] = []
            for pattern, suggestion in patterns:
                for m in re.finditer(pattern, clean_line):
                    raw_hits.append((m.start(), m.end(), m.group(0), suggestion))
            # 同一规则组内，去除被更长命中区间完全包含的重叠短命中
            raw_hits.sort(key=lambda h: (h[0], -(h[1] - h[0])))
            kept_spans: List[Tuple[int, int]] = []
            for start, end, matched_text, suggestion in raw_hits:
                if any(ks <= start and end <= ke for ks, ke in kept_spans):
                    continue
                kept_spans.append((start, end))
                findings.append(
                    Finding(
                        rule_id=rule_id,
                        category=category,
                        severity=severity,
                        line=line_no,
                        snippet=make_snippet(clean_line, start, end),
                        matched=matched_text,
                        suggestion=suggestion,
                    )
                )

        # 规则：超长定语链或浓缩名词串
        for m in LONG_DE_CHAIN_RE.finditer(clean_line):
            if count_cjk(m.group(0)) >= 12:
                findings.append(
                    Finding(
                        rule_id="long-noun-stack",
                        category="超长定语火车",
                        severity="中",
                        line=line_no,
                        snippet=make_snippet(clean_line, m.start(), m.end()),
                        matched=m.group(0),
                        suggestion="定语链过长，建议拆成“先条件、再动作”的短句",
                    )
                )

        for m in LONG_NOUN_STACK_RE.finditer(clean_line):
            matched = m.group(0)
            # 排除含明显谓语动词或连接词的正常陈述/动宾结构
            if not re.search(
                r"[是在有为被把将使让会能要从对与和及但若如]|^(?:划定|确定|建立|提出|评估|分析|计算|限制|保住|节省|压缩|控制|降低|提升|提高|缩短)",
                matched,
            ):
                findings.append(
                    Finding(
                        rule_id="long-noun-stack",
                        category="超长浓缩名词串",
                        severity="高",
                        line=line_no,
                        snippet=make_snippet(clean_line, m.start(), m.end()),
                        matched=matched,
                        suggestion="超过 11 字的连续名词堆叠，建议拆成动词短句并给自然简称",
                    )
                )

        # 规则：多重斜杠复合单位（如 GB/s/机）
        for m in MULTI_SLASH_UNIT_RE.finditer(clean_line):
            matched = m.group(0)
            # 排除类似路径片段（含前导斜杠或常见扩展名）
            if not re.search(r"\.(?:py|md|txt|json|yaml|yml|csv|html|pdf|png|svg)$", matched, re.I):
                findings.append(
                    Finding(
                        rule_id="multi-slash-unit",
                        category="多重斜杠复合单位",
                        severity="中",
                        line=line_no,
                        snippet=make_snippet(clean_line, m.start(), m.end()),
                        matched=matched,
                        suggestion="多重斜杠读起来卡嘴，建议拆成“单机 34–180 GB/s”之类自然表达",
                    )
                )

        # 规则：超长分句与超长整句
        sentences = [s.strip() for s in re.split(r"[。！？!?]", clean_line) if s.strip()]
        for sent in sentences:
            sent_cjk = count_cjk(sent)
            if sent_cjk > 95:
                findings.append(
                    Finding(
                        rule_id="long-clause",
                        category="超长整句",
                        severity="中",
                        line=line_no,
                        snippet=sent[:42] + "…",
                        matched=f"单句约 {sent_cjk} 个汉字",
                        suggestion="整句超过 95 个汉字，建议按语义拆成两到三句",
                    )
                )
            clauses = [c.strip() for c in re.split(r"[，,；;：:]", sent) if c.strip()]
            for clause in clauses:
                clause_cjk = count_cjk(clause)
                if clause_cjk > 32:
                    findings.append(
                        Finding(
                            rule_id="long-clause",
                            category="超长分句",
                            severity="提示",
                            line=line_no,
                            snippet=clause[:38] + ("…" if len(clause) > 38 else ""),
                            matched=f"分句约 {clause_cjk} 个汉字",
                            suggestion="逗号间超过 32 个汉字，默读容易换不过气，建议断句或拆分定语",
                        )
                    )

    # 2. 按自然段扫描“砖块段”与“括号过密”
    paragraphs: List[Tuple[int, str]] = []
    cur_start = 0
    cur_buf: List[str] = []
    prev_line_no = -1
    for line_no, raw_line in body_lines:
        clean = strip_protected_spans(raw_line).strip()
        if not clean:
            if cur_buf:
                paragraphs.append((cur_start, " ".join(cur_buf)))
                cur_buf = []
            continue
        if cur_buf and line_no > prev_line_no + 1:
            paragraphs.append((cur_start, " ".join(cur_buf)))
            cur_buf = []
        if not cur_buf:
            cur_start = line_no
        cur_buf.append(clean)
        prev_line_no = line_no
    if cur_buf:
        paragraphs.append((cur_start, " ".join(cur_buf)))

    for para_line, para_text in paragraphs:
        para_cjk = count_cjk(para_text)
        enum_hits = INLINE_ENUM_RE.findall(para_text)
        paren_hits = PAREN_PAIR_RE.findall(para_text)

        if para_cjk >= 240 and len(enum_hits) >= 3:
            findings.append(
                Finding(
                    rule_id="brick-paragraph-or-paren-bloat",
                    category="高密度压缩砖块段",
                    severity="高",
                    line=para_line,
                    snippet=para_text[:45] + "…",
                    matched=f"单段约 {para_cjk} 字，内联 {len(enum_hits)} 处编号",
                    suggestion="把多条独立发现挤在同一大段里极难阅读，建议拆成列表或分短段展开",
                )
            )

        if para_cjk >= 80 and len(paren_hits) >= 3:
            density = len(paren_hits) / (para_cjk / 200.0)
            if density >= 3.0:
                findings.append(
                    Finding(
                        rule_id="brick-paragraph-or-paren-bloat",
                        category="括号过密",
                        severity="中",
                        line=para_line,
                        snippet=para_text[:45] + "…",
                        matched=f"约 {para_cjk} 字内出现 {len(paren_hits)} 对括号",
                        suggestion="括号过多会频繁打断主句阅读，建议把重要补充拆成独立短句或删去冗余中英互译",
                    )
                )

    return findings


def run_selftest() -> int:
    sample_bad = """---
title: 示例
---

相对整层全重算基线，完全消除重算的理论单步步时降幅为 22.3%–24.9%。
朴素按层卸载全线溢出，直接下沉固态硬盘（SSD）受盘宽所限且 0.76 年写穿，压至 200 GB/s/机仍留九成收益，须配 2 TB 内存方达最优，无须购置大盘。
在带宽达到临界点之后就会出现明显的性能崖壁，值得注意的是这不仅提升了效率，而且进行了全面优化。

基于统一建模，本文提炼三条规律。（1）算存比鸿沟：训练激活比推理键值缓存（KV Cache）低很多（这里补充条件一）（这里再补充条件二），且多批并发（例如 8K 序列）使空间迅速放大，导致常规主机内存完全装不下。（2）张量价值悬殊：同模型内不同张量性价比相差极大（占空间 34%–65% 的缓冲只省极少算量），如果不按性价比筛掉这些低价值张量就直接把全部数据搬出去，最终还是会撞上内存和带宽上限。（3）容量需求巨大：随着模型规模从现网主流模型扩展到未来超大规模模型，单机需要的峰值存储空间会一路飙升到十几 TB，单纯依靠单机常规内存配置已经难以满足全量保存的需求，必须综合考虑软件裁剪与内存扩展方案。
"""
    sample_good = """```python
# 代码块里的 溢出 崖壁 盘宽 须配 应该被跳过
x = "GB/s/机"
```

如果不做重算，单步训练时间理论上能缩短 22.3%–24.9%。
直接按层卸载在 1 TB 内存下根本装不下；写到 SSD 上又会受带宽限制，不到一年就会耗尽闪存寿命。
把单机带宽限制在 200 GB/s 时，依然能保住将近九成的峰值收益；结合三年预估写入量，划定不同存储介质的长期适用边界。
"""
    # 额外验证 PDF 复制出的康熙部首（如 ⽆须）也能被 NFKC 归一化并检出
    kangxi_findings = lint_text("本⽂测试：⽆须购置大盘，⾼频写⼊很快写穿。")
    if not any(f.matched in ("无须购置", "无须", "写穿") for f in kangxi_findings):
        print("[自测失败] 未能识别含康熙部首字符的中文文本", file=sys.stderr)
        return 1
    bad_findings = lint_text(sample_bad)
    good_findings = lint_text(sample_good)
    bad_rules = {f.rule_id for f in bad_findings}
    expected_rules = {
        "semi-classical-compress",
        "coined-compressed-term",
        "stiff-translation-metaphor",
        "ai-shell-or-redundant-trans",
        "multi-slash-unit",
        "brick-paragraph-or-paren-bloat",
    }
    missing = expected_rules - bad_rules
    if missing:
        print(f"[自测失败] 坏样例漏检规则：{sorted(missing)}", file=sys.stderr)
        return 1
    if good_findings:
        print(f"[自测失败] 好样例出现误报：{[asdict(f) for f in good_findings]}", file=sys.stderr)
        return 1
    print(f"[自测通过] 坏样例命中 {len(bad_findings)} 处（覆盖 {len(bad_rules)} 类规则），好样例与代码块零误报。")
    return 0


def format_report(findings: List[Finding], source_name: str) -> str:
    if not findings:
        return f"初筛完成（{source_name}）：未命中高发浓缩词、半文言或 AI 模板线索。"

    by_severity = {"高": 0, "中": 0, "提示": 0}
    for f in findings:
        by_severity[f.severity] = by_severity.get(f.severity, 0) + 1

    lines = [
        f"初筛报告：{source_name}",
        f"共发现 {len(findings)} 条线索（高优先 {by_severity['高']} 条，中优先 {by_severity['中']} 条，提示 {by_severity['提示']} 条）。",
        "说明：以下为上下文核查线索，请结合读者与语境决定改写或保留。",
        "",
    ]
    severity_order = {"高": 0, "中": 1, "提示": 2}
    ordered = sorted(findings, key=lambda x: (severity_order.get(x.severity, 9), x.line))
    for i, f in enumerate(ordered, start=1):
        lines.append(
            f"{i}. [{f.severity}][第 {f.line} 行][{f.category}] 命中「{f.matched}」\n"
            f"   上下文：{f.snippet}\n"
            f"   建议：{f.suggestion}"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="扫描中文文章中的 AI 浓缩腔、生僻直译、半文言单字与砖块段线索。"
    )
    parser.add_argument("path", nargs="?", help="待检查的 Markdown 或文本文件路径；传 - 表示从标准输入读取")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出检测结果")
    parser.add_argument("--strict", action="store_true", help="存在高优先线索时返回非零退出码")
    parser.add_argument("--selftest", action="store_true", help="运行内置正反用例自测")
    args = parser.parse_args()

    if args.selftest:
        return run_selftest()

    if not args.path:
        parser.error("请提供待检查的文件路径，或使用 --selftest 运行自测。")

    if args.path == "-":
        text = sys.stdin.read()
        source_name = "标准输入"
    else:
        file_path = Path(args.path)
        if not file_path.is_file():
            print(f"错误：找不到文件 {file_path}", file=sys.stderr)
            return 2
        text = file_path.read_text(encoding="utf-8")
        source_name = str(file_path)

    findings = lint_text(text)
    if args.json:
        print(json.dumps([asdict(f) for f in findings], ensure_ascii=False, indent=2))
    else:
        print(format_report(findings, source_name))

    if args.strict and any(f.severity == "高" for f in findings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
