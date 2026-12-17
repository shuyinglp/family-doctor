"""FR-13 类型识别自测（v4.1 P0）。

用法：python -m app.services.report_type_selftest
每个类型 ≥3 个样例；全部命中退出码 0，否则 1。
"""

from __future__ import annotations

from .report_type import detect_report_type, should_extract_indicators

SAMPLES: list[tuple[str, str, str]] = [
    # (期望类型, 文件名, 正文)
    ("体检报告", "2026年体检报告.pdf", "健康体检报告单\n体检套餐：35岁以上-男\n总检结论：未见明显异常。\n内科 外科 眼科\n血压 120/80"),
    ("体检报告", "入职体检.pdf", "入职体检报告单\n体检结论：合格。\n内科、外科、眼科、耳鼻喉科检查均未见异常。"),
    ("体检报告", "健康体检2024.pdf", "健康体检报告\n总检：血脂偏高，建议复查。\n内科 外科 眼科 心电图"),
    ("检验单", "血常规化验单.pdf", "检验报告单\n检验项目 结果 参考区间\n白细胞计数 6.2 3.5-9.5\n红细胞计数 4.8 4.3-5.8"),
    ("检验单", "生化检验报告.pdf", "XX医院检验报告单\n项目名称 结果 单位 参考范围\n空腹血糖 5.6 mmol/L 3.9-6.1\n总胆固醇 4.8 mmol/L <5.2"),
    ("检验单", "甲功化验单.pdf", "化验单\n检验项目 检验结果 参考区间\n促甲状腺激素 2.1 0.27-4.2"),
    ("检查影像", "胸部CT报告.pdf", "CT检查报告单\n检查所见：双肺纹理清晰，未见明显异常。\n影像诊断：未见明显异常。"),
    ("检查影像", "腹部超声.pdf", "超声检查报告单\n检查所见：肝、胆、胰、脾未见明显异常。\n影像诊断：脂肪肝。"),
    ("检查影像", "头颅MRI.pdf", "MRI检查报告\n影像学表现：脑实质未见异常信号。\n影像诊断：未见异常。"),
    ("病理报告", "胃镜活检病理.pdf", "病理诊断报告\n镜下所见：黏膜慢性炎。\n病理诊断：慢性浅表性胃炎。\n免疫组化结果：阴性。"),
    ("病理报告", "病理检查报告单.pdf", "病理检查报告单\n组织学诊断：纤维腺瘤。\n病理分级：良性。"),
    ("病理报告", "手术病理.pdf", "病理报告\n病理诊断：甲状腺乳头状癌。\n免疫组化：CK19(+)。"),
    ("出院小结", "出院小结.pdf", "出院小结\n入院日期：2026-03-01\n出院诊断：急性支气管炎\n住院经过：抗感染治疗5天。\n出院医嘱：按时服药，一周后复查。"),
    ("出院小结", "出院记录.pdf", "出院记录\n出院诊断：高血压2级\n入院情况：血压控制不佳。\n出院情况：血压平稳。\n出院医嘱：低盐饮食。"),
    ("出院小结", "住院病案.pdf", "住院病案首页\n入院日期 2026-01-05 出院诊断 肺炎\n住院经过 抗感染治疗"),
    ("门诊病历", "门诊病历.pdf", "门诊病历\n主诉：咳嗽3天。\n现病史：患者3天前出现咳嗽。\n查体：咽部充血。\n处理意见：止咳对症治疗。"),
    ("门诊病历", "呼吸科就诊记录.pdf", "门诊就诊记录\n主诉：发热2天\n现病史：...\n门诊诊断：上呼吸道感染\n处理意见：多饮水，对症。"),
    ("门诊病历", "处方单.pdf", "门诊病历\n主诉：头痛。\n既往史：无。\n查体：神经系统未见异常。"),
    ("其他", "scan_001.pdf", "abc 123 xyz\nno medical features here\nhello world"),
    ("其他", "unknown.pdf", "这是一份普通的扫描件，内容无法判断。"),
    ("其他", "misc.pdf", "以下为随意记录：今天天气不错。\n会议纪要：项目进度正常。"),
]


def main() -> int:
    ok = 0
    for expected, filename, text in SAMPLES:
        report_type, source, confidence = detect_report_type(text, filename)
        hit = report_type == expected
        ok += 1 if hit else 0
        print(f"{'✓' if hit else '✗'} 期望={expected:<6} 实际={report_type:<6} source={source:<7} conf={confidence}  [{filename}]")
    rate = ok / len(SAMPLES)
    print(f"\n命中 {ok}/{len(SAMPLES)} = {rate:.1%}（目标 ≥90%）")
    # 抽取策略断言：影像/病理/出院小结/门诊 不抽指标
    for t in ("检查影像", "病理报告", "出院小结", "门诊病历"):
        assert not should_extract_indicators(t), f"{t} 不应抽指标"
    for t in ("体检报告", "检验单", "其他"):
        assert should_extract_indicators(t), f"{t} 应抽指标"
    print("抽取策略断言通过：影像/病理/出院小结/门诊不抽指标")
    return 0 if rate >= 0.9 else 1


if __name__ == "__main__":
    raise SystemExit(main())
