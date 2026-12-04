"""系統匣圖示：直接用 Windows API（Shell_NotifyIcon），不靠第三方套件。

隱藏的訊息視窗跟 Tk 在同一個執行緒，Tk 的訊息迴圈會順便把系統匣的訊息派送過來。
左鍵點兩下＝控制面板；右鍵＝選單；notify()＝右下角通知。檔案總管重開時會自動把圖示加回去。
"""
import collections
import ctypes
import threading
import tkinter as tk
from ctypes import wintypes

from PIL import Image

from .. import win32
from ..i18n import tr

user32, shell32, gdi32, kernel32 = ctypes.windll.user32, ctypes.windll.shell32, ctypes.windll.gdi32, ctypes.windll.kernel32
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
WM_TRAY = 0x8001
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 1, 2, 4, 0x10


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH), ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD), ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HICON)]


class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                ("hbmMask", wintypes.HBITMAP), ("hbmColor", wintypes.HBITMAP)]


user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                   wintypes.HINSTANCE, wintypes.LPVOID]
user32.CreateWindowExW.restype = wintypes.HWND
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
user32.CreateIconIndirect.argtypes = [ctypes.POINTER(ICONINFO)]
user32.CreateIconIndirect.restype = wintypes.HICON
user32.DestroyIcon.argtypes = [wintypes.HICON]
user32.DestroyWindow.argtypes = [wintypes.HWND]
shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
gdi32.CreateBitmap.restype = wintypes.HBITMAP


def _hicon(img):
    """PIL RGBA → HICON（32 位元含透明）。"""
    img = img.convert("RGBA").resize((32, 32), Image.Resampling.LANCZOS)
    w, h = img.size
    screen = user32.GetDC(None)
    bmi = win32.BITMAPINFOHEADER(40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    color = gdi32.CreateDIBSection(screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    user32.ReleaseDC(None, screen)
    data = img.tobytes("raw", "BGRA")
    ctypes.memmove(bits, data, len(data))
    mask = gdi32.CreateBitmap(w, h, 1, 1, None)
    icon = user32.CreateIconIndirect(ctypes.byref(ICONINFO(True, 0, 0, mask, color)))
    gdi32.DeleteObject(mask)
    gdi32.DeleteObject(color)
    return icon


class Tray:
    def __init__(self, world, img, tip="DeskPet 桌寵"):
        self.world = world
        self.tip = tip
        self.taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")   # 建視窗時訊息就會進來，先設好
        self.proc = WNDPROC(self._wndproc)            # 要一直留著，不然會被回收
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSW(0, self.proc, 0, 0, hinst, None, None, None, None, "DeskPetTrayWindow")
        user32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(0, "DeskPetTrayWindow", "DeskPetTray", 0, 0, 0, 0, 0, None, None, hinst, None)
        self.hicon = _hicon(img)
        # 系統匣的訊息是在 Tk 處理事件的途中送進來的，這時候絕對不能呼叫 Tk（會弄壞 Python 的執行緒狀態而當掉）。
        # 所以只把要做的事放進佇列、叫醒一條小執行緒，由它透過 tkinter 的跨執行緒機制交回主執行緒執行。
        self._pending = collections.deque()
        self._signal = threading.Event()
        threading.Thread(target=self._relay, name="tray-relay", daemon=True).start()
        self._add()

    def _nid(self, flags):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd, nid.uID, nid.uFlags = self.hwnd, 1, flags
        nid.uCallbackMessage, nid.hIcon = WM_TRAY, self.hicon
        nid.szTip = tr(self.tip)[:127]
        return nid

    def _add(self):
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid(NIF_MESSAGE | NIF_ICON | NIF_TIP)))

    def _wndproc(self, hwnd, msg, wp, lp):
        if msg == WM_TRAY:
            ev = lp & 0xFFFF
            if ev == 0x0203:                          # 左鍵點兩下
                self._post(self.world.open_panel)
            elif ev == 0x0205:                        # 右鍵放開
                self._post(self.popup)
            return 0
        if msg == 0x0312 and wp == 1:                 # WM_HOTKEY：Ctrl+Alt+P
            self._post(self.world.toggle_hidden)
            return 0
        if msg == self.taskbar_created:               # 檔案總管重開：把圖示加回去
            self._add()
            return 0
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def _post(self, fn):
        """在視窗程序裡呼叫：只排隊、不碰 Tk。"""
        self._pending.append(fn)
        self._signal.set()

    def _relay(self):
        """平常睡著不佔 CPU；有事才醒來，從這條執行緒排程到主執行緒（tkinter 會安全地轉交）。"""
        while True:
            self._signal.wait()
            self._signal.clear()
            while self._pending:
                fn = self._pending.popleft()
                try:
                    self.world.root.after(0, fn)
                except (RuntimeError, tk.TclError):            # 程式正在結束
                    return

    def popup(self):
        w = self.world
        x, y = win32.cursor_pos()
        m = tk.Menu(w.root, tearoff=0)
        m.add_command(label="開啟控制面板", command=w.open_panel)
        m.add_command(label="顯示／藏起來（Ctrl+Alt+P）", command=w.toggle_hidden)
        m.add_command(label="把大家叫回主螢幕", command=w.gather)
        m.add_separator()
        m.add_command(label="結束", command=w.quit)
        from .menu import popup_menu
        popup_menu(m, x, y)

    def register_hotkey(self):
        """向系統註冊 Ctrl+Alt+P（MOD_ALT|MOD_CONTROL|MOD_NOREPEAT）；被別的程式佔用時回傳 False。"""
        try:
            user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
            self.hotkey = bool(user32.RegisterHotKey(self.hwnd, 1, 0x0001 | 0x0002 | 0x4000, 0x50))
        except OSError:
            self.hotkey = False
        return self.hotkey

    def notify(self, text, title="DeskPet"):
        nid = self._nid(NIF_INFO)
        nid.szInfo = tr(text)[:255]
        nid.szInfoTitle = tr(title)[:63]
        nid.dwInfoFlags = 1                           # NIIF_INFO
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def stop(self):
        if getattr(self, "hotkey", False):
            user32.UnregisterHotKey(self.hwnd, 1)
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid(0)))
        if self.hicon:
            user32.DestroyIcon(self.hicon)
            self.hicon = None
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None


def start_tray(world):
    pk = world.packs.get("claude") or next(iter(world.packs.values()))
    try:
        img = Image.open(pk.avatar).convert("RGBA")
        bb = img.getbbox()
        if bb:
            img = img.crop(bb)
        side = max(img.size)
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        sq.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
        img = sq
    except (OSError, AttributeError, TypeError):
        img = Image.new("RGBA", (32, 32), (232, 163, 61, 255))
    try:
        return Tray(world, img)
    except OSError:
        return None
