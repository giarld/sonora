"""The interface language is independent of project and recording languages."""

import locale

from . import MAC, read_json, write_json

_current = {"preference": "system", "language": "zh"}


def system_language():
    if MAC:
        from Foundation import NSLocale

        preferred = NSLocale.preferredLanguages()
        name = str(preferred[0]) if preferred else "en"
    else:
        name = locale.getlocale()[0] or "en"
    return "zh" if name.lower().startswith(("zh", "chinese")) else "en"


def resolve(preference):
    if preference not in ("system", "zh", "en"):
        raise ValueError(t("不支持的界面语言", "Unsupported interface language"))
    return dict(
        preference=preference,
        language=system_language() if preference == "system" else preference,
    )


def load(home):
    global _current
    try:
        preference = read_json(home / "interface.json", {}).get("preference", "system")
        _current = resolve(preference)
    except (ValueError, AttributeError, OSError):
        _current = resolve("system")
    return current()


def change(home, preference):
    global _current
    updated = resolve(preference)
    write_json(home / "interface.json", {"preference": preference})
    _current = updated
    return current()


def current():
    return _current.copy()


def t(zh, en):
    return en if _current["language"] == "en" else zh
