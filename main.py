"""DeskPet 入口：python main.py（或 pythonw main.py 不開主控台）。"""
import sys
import traceback

from deskpet import win32
from deskpet.config import LOG_FILE


def main():
    win32.set_dpi_aware()                 # 一定要在建立任何視窗之前
    if not win32.single_instance():
        return
    win32.set_low_priority()
    from deskpet.world import World
    try:
        World().run()
    except SystemExit as e:
        if e.code and not isinstance(e.code, int):
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(e.code), "DeskPet", 0x10)
    except Exception:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(traceback.format_exc() + "\n")
        raise


if __name__ == "__main__":
    sys.exit(main())
