class DraftSafetyError(Exception):
    """The review request or evaluator output violated the checker contract."""


class InvalidDraftSafetyInput(DraftSafetyError):
    pass


class InvalidDraftSafetyOutput(DraftSafetyError):
    pass
