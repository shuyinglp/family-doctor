"""v5.12 儿童生长曲线：WHO 0–5 岁 LMS 百分位测试。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.growth import age_months, percentile, value_at_percentile, zscore  # noqa: E402
from datetime import date


def test_lms_median_is_p50():
    # 男童 24 月 身高中位数 87.13cm → z≈0、P50
    z = zscore(87.13, 24, "male", "height")
    p = percentile(87.13, 24, "male", "height")
    assert abs(z) < 0.05, z
    assert 49 <= p <= 51, p


def test_lms_reference_points():
    # WHO 2006 男童 0 月龄：身高 49.88、体重 3.35、头围 34.46
    assert abs(value_at_percentile(0, 50, "male", "height") - 49.88) < 0.2
    assert abs(value_at_percentile(0, 50, "male", "weight") - 3.35) < 0.1
    assert abs(value_at_percentile(0, 50, "male", "head") - 34.46) < 0.2
    # 女童 0 月龄略低于男童
    assert value_at_percentile(0, 50, "female", "weight") < value_at_percentile(0, 50, "male", "weight")
    # 头围（数据里键名 ofc→head）必须有值
    assert value_at_percentile(24, 50, "male", "head") is not None


def test_percentile_monotonic_and_bounds():
    low = percentile(80.0, 24, "male", "height")
    mid = percentile(87.1, 24, "male", "height")
    high = percentile(95.0, 24, "male", "height")
    assert low < mid < high
    assert 0 <= low <= 100 and 0 <= high <= 100


def test_out_of_range_month():
    # 超出 0–60 月龄 → 不给百分位
    assert zscore(120, 70, "male", "height") is None
    assert percentile(120, 70, "male", "height") is None


def test_age_months():
    # 2024-08-01 → 2024-12-19 ≈ 4.6 月龄（按天数/30.4375）
    m = age_months(date(2024, 8, 1), date(2024, 12, 19))
    assert 4.5 < m < 4.7, m
