"""The settings: a small JSON file. A missing or broken file means the defaults."""
import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path


@dataclass
class Settings:
    language: str = "en"
    continue_on_press: bool = True
    tray_hint_shown: bool = False


def load(path: Path) -> Settings:
    settings = Settings()
    try:
        saved = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return settings
    if isinstance(saved, dict):
        for field in fields(Settings):
            value = saved.get(field.name)
            if type(value) is type(field.default):
                setattr(settings, field.name, value)
    return settings


def save(path: Path, settings: Settings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(path.name + ".new")
    draft.write_text(json.dumps(asdict(settings), indent=2) + "\n", encoding="utf-8")
    draft.replace(path)  # so that a power cut cannot leave half a file
