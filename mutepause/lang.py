"""English and Russian. Every visible text is written in place as a pair: T("русский", "English")."""

LANGUAGES = ("en", "ru")
_current = "en"


def set_language(code: str) -> None:
    global _current
    _current = code if code in LANGUAGES else "en"


def language() -> str:
    return _current


def T(ru: str, en: str) -> str:
    return ru if _current == "ru" else en


def seconds(value: float, digits: int = 1) -> str:
    """0.3 s / 0,3 с"""
    text = f"{value:.{digits}f}"
    return T(text.replace(".", ",") + " с", text + " s")
