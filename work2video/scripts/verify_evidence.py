#!/usr/bin/env python3
"""严格校验 spec/evidence.json 全部数据绑定、展示值数字完备性与分镜引用，禁止 eval，输出脱敏 out/evidence-lock.json。"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any


class ChineseArgumentParser(argparse.ArgumentParser):
    def format_usage(self) -> str:
        return super().format_usage().replace("usage: ", "用法：", 1)

    def format_help(self) -> str:
        return super().format_help().replace("usage: ", "用法：", 1)

    def error(self, message: str) -> None:
        replacements = (
            ("the following arguments are required:", "缺少必需参数："),
            ("unrecognized arguments:", "无法识别的参数："),
            ("ignored explicit argument ", "忽略了多余的显式参数值 "),
            ("expected at least one argument", "至少需要一个参数值"),
            ("expected one argument", "需要一个参数值"),
            ("expected 1 argument", "需要 1 个参数值"),
            ("not allowed with argument ", "不能同时使用参数 "),
            ("ambiguous option:", "存在歧义的选项："),
            ("could match", "可能匹配"),
            ("invalid choice:", "无效选项："),
            ("choose from", "可选范围："),
            ("invalid int value:", "无效整数："),
            ("invalid float value:", "无效小数："),
            ("argument ", "参数 "),
        )
        for src, dst in replacements:
            message = message.replace(src, dst)
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: 错误：{message}\n")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_rel_path(target: Path, project: Path) -> str:
    try:
        return os.path.relpath(str(target), str(project)).replace("\\", "/")
    except Exception:
        return target.name


TOKEN_RE = re.compile(r"([A-Za-z0-9_\-\u4e00-\u9fff]+)|\[([^\]]+)\]")
NUM_RE = re.compile(r"[-+−]?\d+(?:\.\d+)?")


def resolve_selector(data: Any, selector: str) -> Any:
    """安全解析受限 JSON 路径，禁止 eval。"""
    if not selector or selector == "$":
        return data
    cur = data
    pos = 0
    length = len(selector)
    while pos < length:
        if selector[pos] == ".":
            pos += 1
            continue
        m = TOKEN_RE.match(selector, pos)
        if not m:
            raise ValueError(f"无法解析选择器位置 {pos}：{selector}")
        pos = m.end()
        key, bracket = m.group(1), m.group(2)
        if key is not None:
            if not isinstance(cur, dict) or key not in cur:
                raise KeyError(f"路径字段不存在：{key}（选择器：{selector}）")
            cur = cur[key]
        else:
            bracket = bracket.strip()
            if "=" in bracket:
                if not isinstance(cur, list):
                    raise TypeError(f"条件筛选 [{bracket}] 只能用于数组（选择器：{selector}）")
                k, raw_v = bracket.split("=", 1)
                k = k.strip()
                v = raw_v.strip().strip('"').strip("'")
                matches = [row for row in cur if isinstance(row, dict) and str(row.get(k)) == v]
                if len(matches) != 1:
                    raise KeyError(f"条件 [{bracket}] 匹配到 {len(matches)} 条记录，预期 1 条（选择器：{selector}）")
                cur = matches[0]
            elif re.fullmatch(r"-?\d+", bracket):
                if not isinstance(cur, list):
                    raise TypeError(f"数字下标 [{bracket}] 只能用于数组（选择器：{selector}）")
                cur = cur[int(bracket)]
            else:
                key_str = bracket.strip('"').strip("'")
                if not isinstance(cur, dict) or key_str not in cur:
                    raise KeyError(f"括号键名不存在：{key_str}（选择器：{selector}）")
                cur = cur[key_str]
    return cur


def count_nested_equals(obj: Any, target: Any) -> int:
    if isinstance(obj, list):
        return sum(count_nested_equals(x, target) for x in obj)
    return 1 if obj == target else 0


def eval_formula(formula: str, values: list[float]) -> float:
    if any(not math.isfinite(v) for v in values):
        raise ValueError("公式输入包含非有限数（NaN/Inf）")
    if formula == "ratio":
        if len(values) != 2 or values[1] == 0:
            raise ValueError("ratio 需要 2 个参数且分母不为 0")
        return values[0] / values[1]
    if formula == "pct_increase":
        if len(values) != 2 or values[1] == 0:
            raise ValueError("pct_increase 需要 2 个参数且分母不为 0")
        return (values[0] / values[1] - 1.0) * 100.0
    if formula == "pct_reduction":
        if len(values) != 2 or values[1] == 0:
            raise ValueError("pct_reduction 需要 2 个参数且分母不为 0")
        return (1.0 - values[0] / values[1]) * 100.0
    if formula == "diff":
        if len(values) != 2:
            raise ValueError("diff 需要 2 个参数")
        return values[0] - values[1]
    if formula == "sum":
        if not values:
            raise ValueError("sum 需要至少 1 个参数")
        return sum(values)
    if formula == "gmean":
        if not values or any(v <= 0 for v in values):
            raise ValueError("gmean 要求所有输入为正数")
        return math.exp(sum(math.log(v) for v in values) / len(values))
    if formula == "max":
        return max(values)
    if formula == "min":
        return min(values)
    if formula == "neg":
        if len(values) != 1:
            raise ValueError("neg 需要 1 个参数")
        return -values[0]
    raise ValueError(f"不支持的公式类型：{formula}")


def flatten_numbers(obj: Any) -> list[float]:
    if isinstance(obj, list):
        out: list[float] = []
        for x in obj:
            out.extend(flatten_numbers(x))
        return out
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        f = float(obj)
        if not math.isfinite(f):
            raise ValueError("数据中包含非有限数（NaN/Inf）")
        return [f]
    return []


def compute_display_scale(unit: str, display: str, explicit_scale: float | None) -> float:
    if explicit_scale is not None:
        return float(explicit_scale)
    if unit == "ms" and re.search(r"(?<![A-Za-z])s(?![A-Za-z])", display) and "ms" not in display:
        return 0.001
    return 1.0


def token_matches_numeric(token: str, value: float, scale: float) -> bool:
    clean = token.replace("−", "-")
    shown = float(clean)
    decimals = len(clean.split(".")[1]) if "." in clean else 0
    expected_shown = float(value) * scale
    tol = (0.55 * (10.0 ** (-decimals))) + 1e-6
    return abs(shown - expected_shown) <= tol


def verify_display_consistency(
    actual: Any,
    display: str,
    unit: str,
    display_scale: float | None,
    context_ids: list[str],
    resolved_values: dict[str, Any],
    item_meta: dict[str, dict[str, Any]],
) -> None:
    """
    严格校验展示字符串中的所有数字：
    1. 若实测值为数值，则 display 中必须至少有一个数字与实测值换算后一致；
    2. display 中出现的任何其他数字，必须明确由 contextIds 指向已校验通过的证据条目（或对字符串型实测值，原样出现在实测文本中），
       严禁出现“1 卡 999 PFLOPS”这类夹带未核验数字的写法。
    """
    if not display:
        return
    tokens = NUM_RE.findall(display)
    if not tokens:
        return

    # 校验 contextIds 均已解析
    ctx_numeric: list[tuple[float, float]] = []
    for cid in context_ids:
        if cid not in resolved_values:
            raise ValueError(f"contextIds 引用了不存在或未通过校验的证据 ID：{cid}")
        cval = resolved_values[cid]
        if isinstance(cval, (int, float)) and not isinstance(cval, bool):
            cmeta = item_meta.get(cid, {})
            cscale = compute_display_scale(str(cmeta.get("unit", "")), display, cmeta.get("displayScale"))
            ctx_numeric.append((float(cval), cscale))
            if cscale != 1.0:
                ctx_numeric.append((float(cval), 1.0))

    if isinstance(actual, (int, float)) and not isinstance(actual, bool):
        scale = compute_display_scale(unit, display, display_scale)
        matched_primary = False
        unmatched_tokens: list[str] = []
        for tok in tokens:
            if token_matches_numeric(tok, float(actual), scale):
                matched_primary = True
                continue
            if any(token_matches_numeric(tok, cv, cs) for cv, cs in ctx_numeric):
                continue
            unmatched_tokens.append(tok)

        if not matched_primary:
            expected_shown = float(actual) * scale
            raise ValueError(
                f"展示值 display={display!r} 中没有任何数字与实测换算值 {expected_shown:.6g} 匹配（解析到 {tokens}）"
            )
        if unmatched_tokens:
            raise ValueError(
                f"展示值 display={display!r} 夹带未核验的多余数字 {unmatched_tokens}（如需保留上下文数字，请通过 contextIds 绑定已核验证据）"
            )
    else:
        actual_text = str(actual)
        # 严格按完整数字词元比对，禁止子串误判（如 G12 不得匹配 G1）
        actual_num_tokens = {
            t.replace("−", "-").lstrip("+") for t in NUM_RE.findall(actual_text)
        }
        unmatched_tokens = []
        for tok in tokens:
            clean = tok.replace("−", "-").lstrip("+")
            if clean in actual_num_tokens:
                continue
            if any(token_matches_numeric(tok, cv, cs) for cv, cs in ctx_numeric):
                continue
            unmatched_tokens.append(tok)
        if unmatched_tokens:
            raise ValueError(
                f"文本证据 display={display!r} 包含未在源文本 {actual_text!r} 中完整出现且未通过 contextIds 绑定的数字 {unmatched_tokens}"
            )


def parse_args() -> argparse.Namespace:
    parser = ChineseArgumentParser(
        add_help=False,
        description="严格核验 spec/evidence.json 全部数据绑定、展示值数字完备性与分镜引用，并写入脱敏 out/evidence-lock.json。",
    )
    parser._positionals.title = "位置参数"
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument("--project", required=True, type=Path, help="视频工程根目录")
    parser.add_argument("--strict", action="store_true", help="任意校验失败则返回非零退出码")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    project = args.project.expanduser().resolve()
    evidence_path = project / "spec" / "evidence.json"
    if not evidence_path.is_file():
        print(f"错误：未找到证据契约文件：{evidence_path}", file=sys.stderr)
        return 2

    try:
        spec = json.loads(evidence_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"错误：读取或解析证据契约失败（spec/evidence.json）：{exc}", file=sys.stderr)
        return 2
    items = spec.get("items")
    errors: list[tuple[str, str]] = []
    results: list[dict[str, Any]] = []

    if not isinstance(items, list) or len(items) == 0:
        errors.append(("<root>", "证据契约 items 不能为空，严格模式禁止空列表放行"))
        items = []

    json_cache: dict[Path, Any] = {}
    text_cache: dict[Path, str] = {}
    hash_cache: dict[Path, str] = {}
    resolved_values: dict[str, Any] = {}
    item_meta: dict[str, dict[str, Any]] = {}
    pending_display_checks: list[tuple[dict[str, Any], dict[str, Any]]] = []
    seen_ids: set[str] = set()

    # Pass 1：解析每条证据的来源、哈希与实测值
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append((f"item[{idx}]", "条目必须为 JSON 对象"))
            continue
        eid = str(item.get("id", "")).strip()
        if not eid:
            errors.append((f"item[{idx}]", "缺少非空 id 字段"))
            continue
        if eid in seen_ids:
            errors.append((eid, f"检测到重复证据 ID：{eid}"))
            results.append({"id": eid, "status": "failed", "error": f"重复证据 ID：{eid}"})
            continue
        seen_ids.add(eid)

        entry: dict[str, Any] = {
            "id": eid,
            "display": item.get("display", ""),
            "baseline": item.get("baseline", ""),
            "unit": item.get("unit", ""),
            "evidenceType": item.get("evidenceType", ""),
            "status": "ok",
        }
        try:
            if "expected" not in item:
                raise ValueError("缺少必填字段 expected（严格模式禁止无预期值放行）")
            if not str(item.get("evidenceType", "")).strip():
                raise ValueError("缺少必填字段 evidenceType（必须标明仿真/实测/硬件规格等口径）")
            if args.strict and item.get("displayCheck") is False:
                raise ValueError("严格模式禁止通过 displayCheck=false 跳过展示值核验")

            if "derivedFrom" in item:
                if not str(item.get("derivedFromSha256", "")).strip():
                    raise ValueError("存在 derivedFrom 时必须同时提供 derivedFromSha256 以锁定原文件")
                raw_df = Path(item["derivedFrom"]).expanduser()
                df = raw_df.resolve() if raw_df.is_absolute() else (project / raw_df).resolve()
                if not df.is_file():
                    raise FileNotFoundError(f"派生溯源原文件不存在：{safe_rel_path(df, project)}")
                df_sha = hash_cache.setdefault(df, sha256_file(df))
                entry["derivedFrom"] = safe_rel_path(df, project)
                entry["derivedFromSha256"] = df_sha
                if item["derivedFromSha256"] != df_sha:
                    raise ValueError(f"派生原文件哈希不匹配：期望 {item['derivedFromSha256']}，实际 {df_sha}")

            if "formula" in item:
                inputs = item.get("inputs")
                if not isinstance(inputs, list) or not inputs:
                    raise ValueError("公式条目缺少非空 inputs 列表")
                for ref_id in inputs:
                    if ref_id not in resolved_values:
                        raise KeyError(f"公式引用了尚未解析或不存在的证据 ID：{ref_id}")
                input_vals = [float(resolved_values[ref_id]) for ref_id in inputs]
                actual: Any = eval_formula(str(item["formula"]), input_vals)
                entry["formula"] = item["formula"]
                entry["inputs"] = inputs
            else:
                if "source" not in item:
                    raise ValueError("非公式条目必须提供 source 文件路径")
                raw_src = Path(item["source"]).expanduser()
                src = raw_src.resolve() if raw_src.is_absolute() else (project / raw_src).resolve()
                if not src.is_file():
                    raise FileNotFoundError(f"数据来源文件不存在：{safe_rel_path(src, project)}")
                src_sha = hash_cache.setdefault(src, sha256_file(src))
                entry["source"] = safe_rel_path(src, project)
                entry["sourceSha256"] = src_sha

                if "regex" in item:
                    content = text_cache.setdefault(src, src.read_text(encoding="utf-8"))
                    m = re.search(item["regex"], content, flags=re.MULTILINE)
                    if not m:
                        raise ValueError(f"文本正则未命中：{item['regex']}")
                    actual = m.group(1) if m.groups() else m.group(0)
                    if isinstance(item.get("expected"), (int, float)) and not isinstance(item.get("expected"), bool):
                        actual = float(actual)
                else:
                    data = json_cache.setdefault(src, json.loads(src.read_text(encoding="utf-8")))
                    val = resolve_selector(data, item.get("selector", "$"))
                    if "countEquals" in item:
                        actual = count_nested_equals(val, item["countEquals"])
                    elif item.get("aggregate") == "max":
                        actual = max(flatten_numbers(val))
                    elif item.get("aggregate") == "min":
                        actual = min(flatten_numbers(val))
                    elif item.get("aggregate") == "mean":
                        nums = flatten_numbers(val)
                        actual = sum(nums) / len(nums)
                    else:
                        actual = val

            if isinstance(actual, (int, float)) and not isinstance(actual, bool) and not math.isfinite(float(actual)):
                raise ValueError(f"解析结果为非有限数：{actual}")

            expected = item["expected"]
            entry["actual"] = actual
            entry["expected"] = expected
            tol = float(item.get("tolerance", 1e-3))
            if isinstance(expected, (int, float)) and not isinstance(expected, bool):
                if not isinstance(actual, (int, float)) or isinstance(actual, bool):
                    raise TypeError(f"类型不匹配：期望数值 {expected}，实得 {actual!r}")
                if not math.isfinite(float(expected)):
                    raise ValueError(f"expected 为非有限数：{expected}")
                if abs(float(actual) - float(expected)) > tol:
                    raise ValueError(f"数值偏差超限：期望 {expected}，实得 {actual}（容差 {tol}）")
            elif str(actual) != str(expected):
                raise ValueError(f"字段不匹配：期望 {expected!r}，实得 {actual!r}")

            resolved_values[eid] = actual
            item_meta[eid] = item
            if args.strict or item.get("displayCheck", True):
                pending_display_checks.append((item, entry))
        except Exception as exc:
            entry["status"] = "failed"
            entry["error"] = str(exc)
            errors.append((eid, str(exc)))

        results.append(entry)

    # Pass 2：统一校验所有 display 数字完备性（支持前向或后向 contextIds）
    for item, entry in pending_display_checks:
        eid = entry["id"]
        try:
            ctx_ids = item.get("contextIds", [])
            if not isinstance(ctx_ids, list):
                raise ValueError("contextIds 必须为字符串列表")
            verify_display_consistency(
                actual=entry["actual"],
                display=str(item.get("display", "")),
                unit=str(item.get("unit", "")),
                display_scale=item.get("displayScale"),
                context_ids=[str(c) for c in ctx_ids],
                resolved_values=resolved_values,
                item_meta=item_meta,
            )
        except Exception as exc:
            entry["status"] = "failed"
            entry["error"] = str(exc)
            errors.append((eid, str(exc)))
            resolved_values.pop(eid, None)

    # Pass 3：交叉校验 spec/shots.json 中引用的 evidenceIds 完备性
    shots_path = project / "spec" / "shots.json"
    shot_ref_checks: list[dict[str, Any]] = []
    if not shots_path.is_file():
        if args.strict:
            errors.append(("shots", "严格模式要求存在 spec/shots.json 以核验分镜证据引用"))
    else:
        try:
            shots_spec = json.loads(shots_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(("shots", f"读取或解析 spec/shots.json 失败：{exc}"))
            shots_spec = {}
        shots_list = shots_spec.get("shots")
        if not isinstance(shots_list, list) or len(shots_list) == 0:
            if args.strict:
                errors.append(("shots", "严格模式禁止 spec/shots.json 中 shots 缺失或为空"))
            shots_list = []
        total_refs = 0
        for shot in shots_list:
            if not isinstance(shot, dict):
                errors.append(("shots", "分镜条目必须为 JSON 对象"))
                continue
            sid = shot.get("id", "<unknown>")
            refs = shot.get("evidenceIds", [])
            exempt_raw = shot.get("evidenceExempt", False)
            if not isinstance(exempt_raw, bool):
                errors.append((f"shot:{sid}", f"evidenceExempt 必须为布尔值 true/false，不能为 {exempt_raw!r}"))
                exempt = False
            else:
                exempt = exempt_raw
            if not isinstance(refs, list):
                errors.append((f"shot:{sid}", "evidenceIds 必须为数组"))
                refs = []
            total_refs += len(refs)
            missing = [r for r in refs if r not in resolved_values]
            shot_ref_checks.append({"shot": sid, "count": len(refs), "exempt": exempt, "missing": missing})
            for r in missing:
                errors.append((f"shot:{sid}", f"分镜引用了不存在或未通过校验的证据 ID：{r}"))
            if args.strict and len(refs) == 0 and not exempt:
                errors.append((f"shot:{sid}", "严格模式要求每个非豁免分镜至少绑定 1 条证据 ID（如需豁免纯过场镜请显式标记 evidenceExempt:true）"))
        if args.strict and shots_list and total_refs == 0:
            errors.append(("shots", "严格模式禁止全片所有分镜 evidenceIds 均为空"))

    out_dir = project / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    lock_path = out_dir / "evidence-lock.json"
    lock_doc = {
        "total": len(results),
        "passed": sum(1 for r in results if r.get("status") == "ok"),
        "failed": len(errors),
        "strictPass": len(errors) == 0 and len(results) > 0,
        "shotReferences": shot_ref_checks,
        "items": results,
    }
    lock_path.write_text(json.dumps(lock_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"数据校验完成：共 {len(results)} 项，通过 {lock_doc['passed']} 项，错误 {len(errors)} 项。")
    print(f"脱敏锁证文件：{safe_rel_path(lock_path, project)}")
    for eid, msg in errors:
        print(f"  [失败] {eid}: {msg}", file=sys.stderr)

    if args.strict and not lock_doc["strictPass"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
