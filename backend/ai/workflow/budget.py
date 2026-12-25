"""Conservative output-token reservation for one queued analysis."""

from ..classification.service import CLASSIFICATION_OUTPUT_TOKENS
from ..draft_generation.service import DRAFT_OUTPUT_TOKENS
from ..draft_safety.service import SAFETY_OUTPUT_TOKENS
from ..language_detection import DETECTION_OUTPUT_TOKENS
from ..sentiment_urgency.service import ANALYSIS_OUTPUT_TOKENS

STAGE_OUTPUT_TOKEN_CAPS = (
    DETECTION_OUTPUT_TOKENS,
    CLASSIFICATION_OUTPUT_TOKENS,
    ANALYSIS_OUTPUT_TOKENS,
    DRAFT_OUTPUT_TOKENS,
    SAFETY_OUTPUT_TOKENS,
)


def max_analysis_output_reservation(
    configured_output_limit: int, max_retries: int
) -> int:
    """Reserve stage ceilings for every bounded attempt, not just successes."""
    return sum(
        min(configured_output_limit, stage_limit)
        for stage_limit in STAGE_OUTPUT_TOKEN_CAPS
    ) * (max_retries + 1)
