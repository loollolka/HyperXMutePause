# HyperXMutePause

English | [Русский](README.ru.md)

The microphone mute button of the **HyperX Cloud III Wireless** headset also becomes play/pause for music and video on a Windows PC: one press pauses the player, the next one continues it.

**Works only with HyperX Cloud III Wireless.** Other headsets are not supported, other HyperX models included, see [Another headset](#another-headset).

## Download

**[Download HyperXMutePause.exe](https://github.com/loollolka/HyperXMutePause/releases/latest/download/HyperXMutePause.exe)** (6 MB, Windows 10 or 11, 64-bit, HyperX Cloud III Wireless)

1. Put the file in a folder where it will stay. There is nothing to install.
2. Run it. The file has no paid signature, so Windows may show "Windows protected your PC": click "More info", then "Run anyway". The very first start can take about 10 seconds while Windows checks the new file. The SHA-256 is in the release notes, and you can build the program yourself, see below.
3. If you want it to work all the time, turn on "Start with Windows" in its window.
4. The close button hides the window, and the program keeps working. Its icon is near the clock, Windows 11 may keep it behind the ^ arrow. To close the program for good, press Exit in the window.
5. To update, exit the program and replace the file. Your settings stay.
6. To remove it, turn off "Start with Windows", press Exit, then delete the file and the folder `%LOCALAPPDATA%\HyperXMutePause`.

The program starts in English. To switch to Russian, press RU at the bottom of the window.

## Screenshots

| | |
|---|---|
| **Paused**<br>[![Paused](docs/paused-en.jpg)](docs/paused-en.jpg) | **Continued**<br>[![Continued](docs/continued-en.jpg)](docs/continued-en.jpg) |
| **The headset is off**<br>[![The headset is off](docs/off-en.jpg)](docs/off-en.jpg) | **A different headset is plugged in**<br>[![A different headset is plugged in](docs/not-found-en.jpg)](docs/not-found-en.jpg) |

The data in the pictures is made up. The window is dark or light like Windows.

## What is inside

- **Every press counts**, muting and unmuting alike. If something is playing, it is paused at once. If nothing is playing, the current player continues after 0.3 seconds.
- **All players from the media panel of Windows**: browsers (YouTube, Twitch and so on), Spotify and others. If several are playing, all of them are paused.
- **Nothing starts on its own.** When the headset is switched on or off, also by itself, it sends the same signal as the button. So a player continues only if the headset was connected for at least 6 seconds before the press and still answers after it. If the headset goes away within 4 seconds after that, the player is paused again.
- **Continue on the next press** can be turned off, then the button only pauses.
- **A window** with the battery, the microphone and what the last press did.
- **An icon near the clock**, start with Windows without administrator rights, and a log with every press.

## Requirements

- **HyperX Cloud III Wireless with its USB receiver.** The program looks for the receiver with the number `03F0:05B7`. If it does not find it, the window says so and names another HyperX headset if there is one. The wired Cloud III and the Cloud III S Wireless are different headsets.
- **Windows 10 version 1809 or newer, or Windows 11, 64-bit.** So far it was run only on Windows 11.
- HyperX NGENUITY is not needed. Whether the two get along was not checked.

## Good to know

- **The microphone** is still muted and unmuted by the button, the headset does that itself.
- **Music with a muted microphone**: the press that unmutes the microphone pauses the music, because every press counts.
- **The state of the microphone** is unknown until the first press: the headset reports it only then.
- **Every 2 seconds the program asks the headset for its battery level**, this is how it knows that the headset is on. It sends nothing else to the headset. The effect on battery life was not measured.
- **The old version**: before 1.0 this was a Python script started by the scheduled task "HyperX Mute Pause". Two of them would undo each other's work, so while the old one is running, the new one only watches and offers to replace it.
- **The log** has the time of every press and the names of the players, but not what was playing. It is in `%LOCALAPPDATA%\HyperXMutePause`, takes 2 MB at most and stays on your PC. The program does not go online.

## Another headset

Other models have other numbers and signals. `hid_listen.py` shows them. It only listens and sends nothing. You need [Python](https://www.python.org/downloads/) 3.11 or newer and the source code (Code → Download ZIP):

```
python -m pip install -r requirements.txt
python hid_listen.py
python hid_listen.py 03F0:05B7 60
```

The second line lists the HyperX devices that are plugged in, with their numbers. The third shows the signals of one of them for 60 seconds, put the number of yours there. Press the mute button a few times, then switch the headset off and on. This is what HyperX Cloud III Wireless sends:

| Signal | Meaning |
|---|---|
| `66 0A 01 01` | the microphone is muted |
| `66 0A 00 01` | the microphone is on |
| `66 89 10 30 64` | the answer to the question about the battery, `64` is 100% |

Then add a `Model` with the numbers of your headset to the list `MODELS` in `mutepause/headset.py`. The only thing `hid_listen.py` cannot show is the question about the battery, `66 89` here: without an answer to it the program pauses, but does not continue. For this headset the question was found in [battery-widget](https://github.com/ibrahimk63/battery-widget).

## Building

1. Install [Python](https://www.python.org/downloads/) 3.11 or newer, 64-bit.
2. Double-click `build.cmd`. The program appears in the `dist` folder.

To run the program without building it, double-click `install.bat`: it puts the libraries into the `lib` folder next to it and starts the program.

Every visible text is written in place as a pair, `T("русский", "English")`, see `mutepause/lang.py`. The tests need neither a headset nor a player: `python -m unittest`. The program can save pictures of its window with made-up data: `python hyperx_mute_pause.py --shots=<folder> --lang=en`. All options are listed in `mutepause/app.py`.

The .exe contains Python and a few libraries, see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). HyperXMutePause is not affiliated with or endorsed by HP or HyperX.
