"""L0 数据地基回归基线校验（v4 §5 FR-03 回归基线表）。

用法：python -m app.services.regression_l0
全部达标退出码 0，否则退出码 1。
"""

import sys

from ..db import SessionLocal
from ..models import Observation, Report
from ..services.values import is_descriptive

TARGETS = {
    "需人工逐行判断字段数": 10,
    "OTHER 占比": 0.20,
    "指标日期正确率": 1.0,
    "非数值记录进入指标表": 0,
    "报告 report_date 为空": 0,
    # v4.1 新增（不做阈值展示，仅用于 DoD 判定）
    "报告类型识别率": 1.0,
    "跨单位错误对比": 0,
}


def check() -> tuple[dict, bool]:
    db = SessionLocal()
    try:
        reports = db.query(Report).all()
        obs = db.query(Observation).all()
        total = len(obs)

        # 1) 需人工逐行判断：低置信/异常/无区间字段（近似：needs_confirm 口径）
        from ..services.values import classify_field
        needs = sum(
            1 for o in obs
            if classify_field(o.item_name, o.value_raw, o.unit, o.ref_text or "", o.flag, o.confidence)["needs_confirm"]
        )

        # 2) OTHER 占比
        other = sum(1 for o in obs if o.item_code == "OTHER")
        other_rate = other / total if total else 0

        # 3) 指标日期正确率：measured_at 与所属报告 report_date 一致
        report_dates = {r.id: r.report_date for r in reports}
        date_ok = sum(
            1 for o in obs
            if o.report_id in report_dates
            and report_dates[o.report_id] is not None
            and o.measured_at == report_dates[o.report_id]
        )
        date_rate = date_ok / total if total else 0

        # 4) 非数值记录
        desc_in_table = sum(1 for o in obs if is_descriptive(o.item_name, o.value_raw, o.unit))

        # 5) 报告日期缺失
        date_missing = sum(1 for r in reports if r.report_date is None)

        # 6) v4.1 新增：类型识别 / 单位归一 / 跨单位错误对比
        # 6a) 类型已识别（非"其他"或有自动/人工来源）
        typed = sum(
            1 for r in reports
            if r.report_type and (r.report_type != "其他" or r.report_type_source in {"auto", "llm", "manual"})
        )
        type_rate = typed / len(reports) if reports else 0
        # 6b) 单位可归一的指标已带 analysis_unit（unit_source='same'/'table'），无缺失
        normalized = sum(
            1 for o in obs
            if o.unit_source in {"same", "table", "equivalent"} and o.analysis_unit is not None
        )
        unknown = sum(1 for o in obs if o.unit_source == "unknown" or not o.unit_source)
        # 6b-2) 回填完整性：v4.1 之前入库的指标 unit_source 不应还是 none（未跑 reindex）
        pending = sum(1 for o in obs if o.unit_source == "none" or not o.unit_source)
        # 6c) 跨单位错误对比：同一 item_code 出现多个 analysis_unit（排除 unknown）即异常
        unit_sets: dict[str, set[str]] = {}
        for o in obs:
            if o.unit_source in {"same", "table", "equivalent"} and o.analysis_unit:
                unit_sets.setdefault(o.item_code, set()).add(o.analysis_unit)
        # OTHER 是未归类的杂项桶（多种指标混在一个 code 下），不参与「同一指标跨单位」判定
        cross_unit_errors = sum(
            1 for code, units in unit_sets.items() if code != "OTHER" and len(units) > 1
        )

        metrics = {
            "需人工逐行判断字段数": needs,
            "OTHER 占比": round(other_rate, 4),
            "指标日期正确率": round(date_rate, 4),
            "非数值记录进入指标表": desc_in_table,
            "报告 report_date 为空": date_missing,
            "报告类型识别率": round(type_rate, 4),
            "已归一指标数": normalized,
            "未识别单位指标数": unknown,
            "跨单位错误对比": cross_unit_errors,
            "未归一待处理指标数": pending,
        }
        passed = (
            needs <= TARGETS["需人工逐行判断字段数"]
            and other_rate < TARGETS["OTHER 占比"]
            and date_rate >= TARGETS["指标日期正确率"]
            and desc_in_table <= TARGETS["非数值记录进入指标表"]
            and date_missing <= TARGETS["报告 report_date 为空"]
            and type_rate >= 1.0
            and cross_unit_errors <= 0
            and pending == 0
        )
        return metrics, passed
    finally:
        db.close()


def main() -> None:
    metrics, passed = check()
    print("=== L0 数据地基回归基线 ===")
    for name, value in metrics.items():
        target = TARGETS.get(name)
        if target is None:
            print(f"  {name}: {value}")
            continue
        print(f"  {name}: {value}  (目标 {'≤' if name in ('需人工逐行判断字段数','非数值记录进入指标表','报告 report_date 为空','跨单位错误对比') else '<' if name=='OTHER 占比' else '≥'}{target})")
    print("结论:", "全部达标 ✅" if passed else "未达标 ❌")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
