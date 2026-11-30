import pytest

from ai.workflow.budget import max_analysis_output_reservation


@pytest.mark.parametrize(
    ("output_limit", "retries", "expected"),
    [(500, 2, 4920), (200, 0, 800), (4096, 3, 6560)],
)
def test_reservation_covers_all_stage_caps_and_retry_attempts(
    output_limit, retries, expected
):
    assert max_analysis_output_reservation(output_limit, retries) == expected
