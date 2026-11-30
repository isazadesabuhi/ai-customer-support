import pytest
from django.core.exceptions import ImproperlyConfigured

from config.base_settings import _positive_limit


@pytest.mark.parametrize("value", ["", "0", "-1", "+1", "1.5", "nan", "101", " 5"])
def test_analysis_limit_setting_rejects_invalid_or_unbounded_values(monkeypatch, value):
    monkeypatch.setenv("TEST_ANALYSIS_LIMIT", value)
    with pytest.raises(ImproperlyConfigured, match="TEST_ANALYSIS_LIMIT"):
        _positive_limit("TEST_ANALYSIS_LIMIT", 5, 100)


def test_analysis_limit_setting_uses_documented_default_and_accepts_boundary(
    monkeypatch,
):
    monkeypatch.delenv("TEST_ANALYSIS_LIMIT", raising=False)
    assert _positive_limit("TEST_ANALYSIS_LIMIT", 5, 100) == 5
    monkeypatch.setenv("TEST_ANALYSIS_LIMIT", "100")
    assert _positive_limit("TEST_ANALYSIS_LIMIT", 5, 100) == 100
