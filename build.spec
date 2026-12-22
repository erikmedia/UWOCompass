# PyInstaller recipe, run by build.py. Edit here to change what gets packed.
import sys

# Parts of Qt and Pillow the app never loads; matched against each packed file's path.
DROP = ("opengl32sw", "Qt6Quick", "Qt6Qml", "Qt6Pdf", "Qt6VirtualKeyboard", "QtNetwork",
        "qtvirtualkeyboard", "qpdf", "qdirect2d", "PySide6/translations", "PySide6/Qt/translations",
        "plugins/tls/", "plugins/networkinformation/", "plugins/generic/", "_avif")
if sys.platform == "win32":  # on Linux something still links against it
    DROP += ("Qt6Network",)


def keep(entries):
    return [e for e in entries if not any(part in e[0].replace("\\", "/") for part in DROP)]


a = Analysis(["app.py"],
             datas=[(name, ".") for name in ("map.png", "BlueBlackMap.png", "nums.bmp", "icon.ico",
                                             "UWOCompass.ini", "LICENSE")] + [("data/" + name, "data") for name in ("land.json", "quests.db", "aides.json", "shipbuild.json", "ships.json", "recipes.json")],
             excludes=["PIL._avif", "PIL.AvifImagePlugin", "PySide6.QtNetwork"])
a.binaries, a.datas = keep(a.binaries), keep(a.datas)
pyz = PYZ(a.pure)
options = dict(name="UWOCompass", console=False, icon="icon.ico")
if sys.platform == "win32":  # one file
    EXE(pyz, a.scripts, a.binaries, a.datas, **options)
else:  # a folder, wrapped into an AppImage by build.py
    COLLECT(EXE(pyz, a.scripts, exclude_binaries=True, **options), a.binaries, a.datas, name="UWOCompass")
