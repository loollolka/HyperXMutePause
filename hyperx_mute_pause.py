"""HyperX Cloud III Wireless: the mute button of the microphone works as play/pause for the player.

  pythonw hyperx_mute_pause.py           with the window
  pythonw hyperx_mute_pause.py --tray    only with the icon near the clock
  python  hyperx_mute_pause.py           with the log in the console

All options are listed in mutepause/app.py.
"""
import sys
from pathlib import Path

# install.bat puts the libraries next to this file: pip install --target lib -r requirements.txt
sys.path.insert(1, str(Path(__file__).resolve().parent / "lib"))

from mutepause.app import main  # noqa: E402  (after the path)

if __name__ == "__main__":
    sys.exit(main())
