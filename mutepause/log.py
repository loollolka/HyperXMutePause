"""The log: a plain text file, at most 1 MB, plus one older file next to it."""
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

MAX_BYTES = 1_000_000


class Log:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.Lock()

    def __call__(self, text: str) -> None:
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {text}\n"
        with self.lock:
            if sys.stdout is not None:  # there is no console under pythonw and in the .exe
                try:
                    print(line, end="", flush=True)
                except (OSError, ValueError):
                    pass
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                if self.path.exists() and self.path.stat().st_size > MAX_BYTES:
                    self.path.replace(self.path.with_name(self.path.stem + ".old" + self.path.suffix))
                with self.path.open("a", encoding="utf-8") as file:
                    file.write(line)
            except OSError:
                pass  # a full disk or a locked file must not stop the program

    def error(self, text: str) -> None:
        """The text and the exception that is being handled now."""
        self(f"{text}\n{traceback.format_exc().rstrip()}")
