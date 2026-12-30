"""存量数据重算（FR-03 / Q-02）。

对新别名表、检查日期/地点识别规则生效之前已入库的报告，重新计算：
- Report.report_date（从原件重新识别，仅在为空时）
- Report.hospital（从原件重新识别检查地点，仅在为空时）
- 报告型时间线节点的 event_date（同步回报告日期）
- Observation.item_code / category（用最新别名表）
- Observation.measured_at（取所属报告的检查日期）
- 删除描述性/非数值的 Observation 记录

用法：
    python -m app.services.reindex            # 应用重算
    python -m app.services.reindex --dry-run  # 只打印将要变更的条目，不落库

重算是幂等的，可重复执行。
"""

import argparse

from ..db import SessionLocal
from ..models import HealthRecord, Observation, Report, ReportSummary
from ..services.date_extract import extract_report_date, extract_report_location
from ..services.deident import deidentify
from ..services.llm import extract_summaries
from ..services.local_extract import extract_summaries_local
from ..services.parser import save_report_summaries
from ..services.text_extract import extract_text
from ..services.timeline import ensure_report_node
from ..services.report_type import detect_report_type
from ..services.units import normalize_observation
from ..services.values import category_for, is_descriptive, item_code_for, parse_reference


def reindex(dry_run: bool = False) -> dict:
    db = SessionLocal()
    stats = {
        "reports_date_fixed": 0, "reports_location_fixed": 0, "nodes_date_fixed": 0,
        "summaries_added": 0, "reports_type_set": 0,
        "obs_recode": 0, "obs_date_fixed": 0, "obs_desc_removed": 0, "obs_ref_fixed": 0,
        "obs_unit_normalized": 0,
    }
    try:
        reports = db.query(Report).all()
        for report in reports:
            needs_summaries = db.query(ReportSummary.id).filter(ReportSummary.report_id == report.id).first() is None
            needs_type = report.report_type_source != "manual" and (
                not report.report_type or report.report_type == "其他" or report.report_type_source == "default"
            )
            # ① 报告日期/地点/总结：仅在缺失时从原件重新识别（OCR 较慢）
            if (report.report_date is None or not report.hospital or needs_summaries or needs_type) and report.source_file:
                try:
                    text, _ = extract_text(report.source_file)
                    detected = extract_report_date(text, report.original_name) if report.report_date is None else None
                    location = extract_report_location(text) if not report.hospital else ""
                    if detected is not None:
                        if not dry_run:
                            report.report_date = detected
                        stats["reports_date_fixed"] += 1
                    if location:
                        if not dry_run:
                            report.hospital = location
                        stats["reports_location_fixed"] += 1
                    # FR-13：存量报告类型回填（manual 不覆盖）
                    if needs_type:
                        detected_type, type_source, type_conf = detect_report_type(text, report.original_name)
                        if not dry_run:
                            report.report_type = detected_type
                            report.report_type_source = type_source
                            report.report_type_confidence = type_conf
                        stats["reports_type_set"] += 1
                    if needs_summaries:
                        clean_text = deidentify(text)
                        rows: list[dict] = []
                        source = "llm"
                        model = ""
                        try:
                            rows, model = extract_summaries(clean_text)
                        except Exception:
                            rows = []
                        if not rows:
                            rows = extract_summaries_local(clean_text)
                            source = "local"
                            model = "local-fallback"
                        if rows:
                            stats["summaries_added"] += len(rows)
                            if not dry_run:
                                save_report_summaries(db, report.id, rows, source, model)
                except Exception:
                    pass  # 原件缺失/解析失败时跳过，不阻断重算

            # ② 报告日期同步回所属健康记录（DB-06：时间线只认健康记录）
            rec = db.get(HealthRecord, report.record_id) if report.record_id else None
            if rec is not None and rec.kind == "checkup" and report.report_date is not None and rec.start_date != report.report_date:
                stats["nodes_date_fixed"] += 1
                if not dry_run:
                    ensure_report_node(db, report)

            obs_list = db.query(Observation).filter(Observation.report_id == report.id).all()
            for obs in obs_list:
                # ③ 描述性字段：剔除
                if is_descriptive(obs.item_name, obs.value_raw, obs.unit):
                    if not dry_run:
                        db.delete(obs)
                    stats["obs_desc_removed"] += 1
                    continue
                # ④ 别名重算
                new_code = item_code_for(obs.item_name)
                new_cat = category_for(obs.item_name)
                if obs.item_code != new_code or obs.category != new_cat:
                    if not dry_run:
                        obs.item_code = new_code
                        obs.category = new_cat
                    stats["obs_recode"] += 1
                # ⑤ 检查日期刷新
                if report.report_date is not None and obs.measured_at != report.report_date:
                    if not dry_run:
                        obs.measured_at = report.report_date
                    stats["obs_date_fixed"] += 1
                # ⑥ 参考区间回填（旧数据解析失败/ref_source=none 的项）
                if obs.ref_text:
                    lo, hi = parse_reference(obs.ref_text)
                    if (lo is not None or hi is not None) and (obs.ref_low != lo or obs.ref_high != hi):
                        if not dry_run:
                            obs.ref_low = lo
                            obs.ref_high = hi
                            obs.ref_source = "report"
                        stats["obs_ref_fixed"] += 1
                # ⑦ FR-14：单位归一重算（原文/ flag 不动）
                unit_norm = normalize_observation(obs.item_code, obs.value_num, obs.unit)
                if (
                    obs.analysis_value != unit_norm["analysis_value"]
                    or obs.analysis_unit != unit_norm["analysis_unit"]
                    or obs.unit_source != unit_norm["unit_source"]
                    or obs.unit_convert_note != unit_norm["unit_convert_note"]
                ):
                    if not dry_run:
                        obs.analysis_value = unit_norm["analysis_value"]
                        obs.analysis_unit = unit_norm["analysis_unit"]
                        obs.unit_convert_note = unit_norm["unit_convert_note"]
                        obs.unit_source = unit_norm["unit_source"]
                    stats["obs_unit_normalized"] += 1

        if not dry_run:
            db.commit()
        return stats
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="重算存量指标编码与检查日期")
    parser.add_argument("--dry-run", action="store_true", help="只统计不落库")
    args = parser.parse_args()
    result = reindex(dry_run=args.dry_run)
    prefix = "[dry-run] " if args.dry_run else ""
    print(prefix + "重算完成：" + ", ".join(f"{k}={v}" for k, v in result.items()))


if __name__ == "__main__":
    main()
