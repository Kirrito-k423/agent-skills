#!/usr/bin/env python3
"""实验图数据与统计自洽性校验器（仅依赖 Python 标准库）。

用法示例：
  python3 scripts/validate_data.py data_spec.json

校验规则：
1. 必须显式声明 evidence_level（measured / calibrated_simulation / analytical_estimate）与 source。
2. 所有数值项不得出现 NaN / Inf；OOM 或缺测必须以 status="oom"/"na" 标明，value 为 null，禁止填 0。
3. 堆叠分解分量必须非负，且各分量之和等于对应归一化总步时（100 * r）。
4. 若同时存在 speedup 与 normalized_breakdown，必须严格满足 S * (sum(B_k) / 100) == 1（容差 1e-3）。
5. 自动重算有效负载集合上的 GMEAN（几何平均），核对声明值与覆盖样本数，防止把 OOM 混入或按分量误求几何平均。
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
from typing import Any

VALID_EVIDENCE = {"measured", "calibrated_simulation", "analytical_estimate"}
VALID_STATUS = {"ok", "oom", "na"}


def _is_finite_num(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def _gmean(vals: list[float]) -> float:
    return math.exp(sum(math.log(v) for v in vals) / len(vals))


def validate_spec(spec: dict[str, Any], tol: float = 1e-3) -> list[str]:
    """执行数据清单校验，返回所有错误描述列表（为空表示通过）。"""
    errors: list[str] = []

    ev = spec.get("evidence_level")
    if ev not in VALID_EVIDENCE:
        errors.append(f"evidence_level 缺失或非法：{ev!r}，必须为 {sorted(VALID_EVIDENCE)} 之一")
    if not str(spec.get("source", "")).strip():
        errors.append("缺少数据来源说明字段 source")

    records = spec.get("records")
    if not isinstance(records, list) or not records:
        errors.append("records 必须为非空数组")
        return errors

    # 索引 (workload, method) -> record，供跨指标自洽检查
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    methods_seen: list[str] = []
    workloads_seen: list[str] = []

    for idx, rec in enumerate(records):
        tag = f"records[{idx}]"
        if not isinstance(rec, dict):
            errors.append(f"{tag} 必须为对象")
            continue
        w = str(rec.get("workload", "")).strip()
        m = str(rec.get("method", "")).strip()
        st = rec.get("status", "ok")
        if not w or not m:
            errors.append(f"{tag} 缺少 workload 或 method")
            continue
        if st not in VALID_STATUS:
            errors.append(f"{tag} ({w}/{m}) 非法 status: {st!r}")
            continue
        if (w, m) in by_key:
            errors.append(f"重复的 (workload, method) 记录：{w}/{m}")
        by_key[(w, m)] = rec
        if m not in methods_seen:
            methods_seen.append(m)
        if w not in workloads_seen:
            workloads_seen.append(w)

        sp = rec.get("speedup")
        nr = rec.get("norm_step_pct")
        brk = rec.get("breakdown_pct")

        if st in ("oom", "na"):
            if sp is not None or nr is not None:
                errors.append(f"{tag} ({w}/{m}) 状态为 {st}，speedup/norm_step_pct 必须为 null（禁止填 0）")
            if brk is not None and len(brk) > 0:
                errors.append(f"{tag} ({w}/{m}) 状态为 {st}，breakdown_pct 必须为 null 或空")
            continue

        # status == ok 的严格数值校验
        if sp is not None:
            if not _is_finite_num(sp) or float(sp) <= 0.0:
                errors.append(f"{tag} ({w}/{m}) speedup 必须为正有限数，收到 {sp!r}")
        if nr is not None:
            if not _is_finite_num(nr) or float(nr) <= 0.0:
                errors.append(f"{tag} ({w}/{m}) norm_step_pct 必须为正有限数，收到 {nr!r}")

        sum_brk = None
        if brk is not None:
            if not isinstance(brk, dict) or not brk:
                errors.append(f"{tag} ({w}/{m}) breakdown_pct 必须为非空字典")
            else:
                total = 0.0
                for ck, cv in brk.items():
                    if not _is_finite_num(cv) or float(cv) < -1e-9:
                        errors.append(f"{tag} ({w}/{m}) 分量 {ck} 必须非负有限，收到 {cv!r}")
                    else:
                        total += float(cv)
                sum_brk = total
                if nr is not None and abs(sum_brk - float(nr)) > tol * 100.0:
                    errors.append(
                        f"{tag} ({w}/{m}) 堆叠分量之和 {sum_brk:.3f}% 与 norm_step_pct {float(nr):.3f}% 不一致"
                    )

        # 关键自洽性检查：S * (sum_B / 100) == 1
        eff_pct = sum_brk if sum_brk is not None else (float(nr) if nr is not None else None)
        if sp is not None and eff_pct is not None and _is_finite_num(sp):
            prod = float(sp) * (eff_pct / 100.0)
            if abs(prod - 1.0) > tol:
                errors.append(
                    f"{tag} ({w}/{m}) 违反自洽约束 S*(sum_B/100)=1：speedup={float(sp):.4f}, "
                    f"norm_pct={eff_pct:.3f}%, 乘积={prod:.5f}"
                )

    # 校验声明的 GMEAN（如存在）
    declared_gmean = spec.get("gmean")
    if isinstance(declared_gmean, dict):
        for m, gm_info in declared_gmean.items():
            ok_recs = [
                by_key[(w, m)]
                for w in workloads_seen
                if (w, m) in by_key and by_key[(w, m)].get("status", "ok") == "ok"
            ]
            if not ok_recs:
                if gm_info.get("speedup") is not None or gm_info.get("norm_step_pct") is not None:
                    errors.append(f"gmean[{m}] 无有效样本，但声明了非空均值")
                continue

            if "n" in gm_info and int(gm_info["n"]) != len(ok_recs):
                errors.append(f"gmean[{m}] 声明样本数 n={gm_info['n']} 与实际有效数 {len(ok_recs)} 不符")

            if gm_info.get("speedup") is not None:
                vals = [float(r["speedup"]) for r in ok_recs if r.get("speedup") is not None]
                if len(vals) != len(ok_recs):
                    errors.append(f"gmean[{m}] 部分有效记录缺少 speedup")
                else:
                    calc = _gmean(vals)
                    if abs(calc - float(gm_info["speedup"])) > tol:
                        errors.append(
                            f"gmean[{m}].speedup 声明 {gm_info['speedup']} 与重算几何平均 {calc:.5f} 不一致"
                        )

            if gm_info.get("norm_step_pct") is not None:
                vals = []
                for r in ok_recs:
                    if r.get("norm_step_pct") is not None:
                        vals.append(float(r["norm_step_pct"]))
                    elif isinstance(r.get("breakdown_pct"), dict):
                        vals.append(sum(float(v) for v in r["breakdown_pct"].values()))
                if len(vals) != len(ok_recs):
                    errors.append(f"gmean[{m}] 部分有效记录缺少 norm_step_pct")
                else:
                    calc = _gmean(vals)
                    if abs(calc - float(gm_info["norm_step_pct"])) > tol * 100.0:
                        errors.append(
                            f"gmean[{m}].norm_step_pct 声明 {gm_info['norm_step_pct']} 与重算几何平均 {calc:.3f}% 不一致"
                        )

            # 若声明了分摊后的 gmean 堆叠构成，验证其和严格等于总几何均值（而非逐分量求几何均值！）
            if isinstance(gm_info.get("breakdown_share_pct"), dict) and gm_info.get("norm_step_pct") is not None:
                s_alloc = sum(float(v) for v in gm_info["breakdown_share_pct"].values())
                if abs(s_alloc - float(gm_info["norm_step_pct"])) > tol * 100.0:
                    errors.append(
                        f"gmean[{m}].breakdown_share_pct 分摊和 {s_alloc:.3f}% 不等于总几何均值 {float(gm_info['norm_step_pct']):.3f}%"
                    )

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="论文实验数据与统计口径一致性校验器。")
    parser.add_argument("spec", type=pathlib.Path, help="实验数据规格 JSON 路径")
    parser.add_argument("--tol", type=float, default=1e-3, help="浮点一致性容差（默认 1e-3）")
    args = parser.parse_args(argv)

    if not args.spec.is_file():
        raise SystemExit(f"错误：找不到数据清单文件：{args.spec}")
    data = json.loads(args.spec.read_text(encoding="utf-8"))
    errs = validate_spec(data, tol=args.tol)
    if errs:
        print(f"[FAIL] {args.spec} 未通过数据一致性校验（{len(errs)} 项错误）：")
        for e in errs:
            print(f"  - {e}")
        return 1
    print(f"[OK] {args.spec} 数据校验通过（证据等级：{data['evidence_level']}，共 {len(data['records'])} 条记录）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
