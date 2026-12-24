# The recipe of HyperXMutePause.exe for PyInstaller: one file, no console. build.cmd prepares everything and runs it.
import sys

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo)

sys.path.insert(0, SPECPATH)
from mutepause import NAME, VERSION

numbers = (*map(int, VERSION.split(".")), 0)
details = {
    "FileDescription": NAME,  # Task Manager shows this one
    "FileVersion": VERSION,
    "InternalName": NAME,
    "OriginalFilename": f"{NAME}.exe",
    "ProductName": NAME,
    "ProductVersion": VERSION,
    "Comments": "The mute button of HyperX Cloud III Wireless works as play/pause",
}
version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[StringFileInfo([StringTable("040904B0", [StringStruct(*item) for item in details.items()])]),
          VarFileInfo([VarStruct("Translation", [0x0409, 1200])])])

# asyncio and other parts of the library can use these, but the program does not
unused = ["bz2", "compression", "decimal", "doctest", "email", "http", "lzma", "multiprocessing", "pdb", "pydoc", "ssl",
          "unicodedata", "unittest", "xml", "_bz2", "_decimal", "_hashlib", "_lzma", "_pydecimal", "_ssl", "_wmi", "_zstd"]
analysis = Analysis(["hyperx_mute_pause.py"], pathex=[SPECPATH], excludes=unused)
EXE(PYZ(analysis.pure), analysis.scripts, analysis.binaries, analysis.datas,
    name=NAME, icon="app.ico", version=version, console=False, upx=False)
