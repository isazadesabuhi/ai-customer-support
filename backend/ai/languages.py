from typing import Literal

DraftLanguage = Literal["en", "fr"]
DetectedLanguage = Literal["en", "fr", "und"]
LANGUAGES: tuple[DraftLanguage, ...] = ("en", "fr")
DETECTED_LANGUAGES: tuple[DetectedLanguage, ...] = (*LANGUAGES, "und")
