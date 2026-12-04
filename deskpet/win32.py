"""Windows API：分層視窗、多螢幕、DPI、全螢幕偵測、行程優先順序、MFPlay 音效。

LayeredWindow 與 MediaPlayer 移植自 AIchanDesk（MIT, jyunnnnnn）。
"""
import ctypes
from ctypes import wintypes

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


user32.GetParent.restype = wintypes.HWND
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetWindowLongW.restype = ctypes.c_long
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT), ctypes.POINTER(wintypes.SIZE),
    wintypes.HDC, ctypes.POINTER(wintypes.POINT), wintypes.DWORD, ctypes.POINTER(BLENDFUNCTION),
    wintypes.DWORD]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, wintypes.UINT]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.MonitorFromWindow.restype = wintypes.HANDLE
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.GetTickCount.restype = wintypes.DWORD
kernel32.GetCurrentProcess.restype = wintypes.HANDLE
kernel32.GetCurrentThread.restype = wintypes.HANDLE
kernel32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.SetThreadPriority.argtypes = [wintypes.HANDLE, ctypes.c_int]

MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                     ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.c_void_p, MONITORENUMPROC, wintypes.LPARAM]


# ---------------------------------------------------------------- 行程
def set_dpi_aware():
    """Per-Monitor V2：兩個縮放比例不同的螢幕都用實際像素，不會糊也不會錯位。要在建立任何視窗之前呼叫。"""
    try:
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        user32.SetProcessDPIAware()


def set_low_priority():
    """整個行程設成「低於標準」：永遠讓遊戲先用 CPU。"""
    kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x00004000)


def lower_this_thread():
    kernel32.SetThreadPriority(kernel32.GetCurrentThread(), -2)      # THREAD_PRIORITY_LOWEST


_mutex = None


def single_instance(name="DeskPet.SingleInstance"):
    global _mutex
    _mutex = kernel32.CreateMutexW(None, False, name)
    return ctypes.GetLastError() != 183                                # ERROR_ALREADY_EXISTS


# ---------------------------------------------------------------- 計時器精度
_hires = False


def high_res_timer(on):
    """丟擲、掉落時暫時把系統計時精度調到 1ms（不然 60/90 FPS 會被 15.6ms 的預設精度卡住、忽快忽慢）；
    動作結束就恢復，平常不影響耗電。"""
    global _hires
    if on == _hires:
        return
    try:
        winmm = ctypes.windll.winmm
        (winmm.timeBeginPeriod if on else winmm.timeEndPeriod)(1)
        _hires = on
    except OSError:
        pass


# ---------------------------------------------------------------- 滑鼠、鍵盤、閒置
def cursor_pos():
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def key_down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def key_hit(vk):
    """從上次問到現在，這個鍵（滑鼠鍵）有沒有被按過（含現在正按著）。"""
    return bool(user32.GetAsyncKeyState(vk) & 0x8001)


def idle_seconds():
    li = LASTINPUTINFO()
    li.cbSize = ctypes.sizeof(LASTINPUTINFO)
    user32.GetLastInputInfo(ctypes.byref(li))
    return ((kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0


# ---------------------------------------------------------------- 螢幕
def _rect(r):
    return (r.left, r.top, r.right, r.bottom)


def monitors():
    """[(工作區, 整個螢幕)]，主螢幕排第一個，其他由左到右。"""
    out = []

    def cb(hmon, hdc, lprc, data):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        out.append((_rect(mi.rcWork), _rect(mi.rcMonitor), bool(mi.dwFlags & 1)))
        return True

    user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(cb), 0)
    out.sort(key=lambda m: (not m[2], m[1][0]))
    return [(w, m) for w, m, _ in out] or [((0, 0, 1920, 1040), (0, 0, 1920, 1080))]


_SHELL = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


def fullscreen_monitor(own=()):
    """前景視窗蓋滿整個螢幕（遊戲、全螢幕影片）時，回傳那個螢幕的範圍；不然 None。"""
    hwnd = user32.GetForegroundWindow()
    if not hwnd or hwnd in own:
        return None
    buf = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, buf, 64)
    if buf.value in _SHELL:
        return None
    r = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi))
    m = mi.rcMonitor
    if r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom:
        return _rect(m)
    return None


# ---------------------------------------------------------------- 分層視窗
try:
    _imm = ctypes.windll.imm32
    _imm.ImmAssociateContextEx.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.DWORD]
except OSError:
    _imm = None


def no_ime(hwnd):
    """這個視窗不用輸入法：不然點到角色時，中文輸入法會在螢幕左上角放一個小小的輸入框。"""
    if _imm is not None and hwnd:
        try:
            _imm.ImmAssociateContextEx(hwnd, None, 0x0001)          # IACE_CHILDREN：連子視窗一起
            _imm.ImmAssociateContextEx(hwnd, None, 0)
        except OSError:
            pass


class LayeredWindow:
    """把預乘好的 BGRA 像素直接貼成視窗外觀：透明的地方點得穿。"""

    def __init__(self, tkwin, click_through=False):
        tkwin.update_idletasks()
        self.hwnd = user32.GetParent(tkwin.winfo_id()) or tkwin.winfo_id()
        no_ime(self.hwnd)
        no_ime(tkwin.winfo_id())
        ex = user32.GetWindowLongW(self.hwnd, -20)
        ex |= 0x00080000 | 0x00000080 | 0x08000000           # LAYERED | TOOLWINDOW | NOACTIVATE
        if click_through:
            ex |= 0x00000020                                     # TRANSPARENT：滑鼠直接穿過
        user32.SetWindowLongW(self.hwnd, -20, ex)
        self.pos = (0, 0)
        self.size = (0, 0)
        self.dib = None
        self.visible = True

    def _dib(self, w, h):
        if self.dib and self.dib[:2] == (w, h):
            return self.dib
        self.free()
        screen = user32.GetDC(None)
        mem = gdi32.CreateCompatibleDC(screen)
        bmi = BITMAPINFOHEADER(40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        gdi32.SelectObject(mem, hbmp)
        user32.ReleaseDC(None, screen)
        self.dib = (w, h, mem, hbmp, bits)
        return self.dib

    def free(self):
        if self.dib:
            gdi32.DeleteObject(self.dib[3])
            gdi32.DeleteDC(self.dib[2])
            self.dib = None

    def show_raw(self, data, w, h, x, y):
        """data：w*h*4 位元組的預乘 BGRA。"""
        _, _, mem, hbmp, bits = self._dib(w, h)
        ctypes.memmove(bits, data, w * h * 4)
        screen = user32.GetDC(None)
        user32.UpdateLayeredWindow(self.hwnd, screen, ctypes.byref(wintypes.POINT(int(x), int(y))),
                                   ctypes.byref(wintypes.SIZE(w, h)), mem,
                                   ctypes.byref(wintypes.POINT(0, 0)), 0,
                                   ctypes.byref(BLENDFUNCTION(0, 0, 255, 1)), 2)
        user32.ReleaseDC(None, screen)
        self.pos = (int(x), int(y))
        self.size = (w, h)

    def show(self, img, x, y):
        self.show_raw(img.tobytes("raw", "BGRa"), img.size[0], img.size[1], x, y)

    def move(self, x, y):
        x, y = int(x), int(y)
        if (x, y) != self.pos:
            user32.SetWindowPos(self.hwnd, None, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010)
            self.pos = (x, y)

    def topmost(self):
        user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)

    def set_visible(self, on):
        """藏起來＝換成 1x1 全透明、搬到畫面外；不用 ShowWindow。
        （用 ShowWindow 藏了再顯示，Tk 會晚一步把視窗改回它自己記得的大小位置，貼好的圖就被蓋掉。）
        重新顯示時，呼叫的人要自己再 show 一次。"""
        if on == self.visible:
            return
        self.visible = on
        if not on:
            self.show_raw(b"\0\0\0\0", 1, 1, -32000, -32000)


# ---------------------------------------------------------------- 音效（MFPlay）
class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class _PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", wintypes.USHORT), ("r1", wintypes.USHORT), ("r2", wintypes.USHORT), ("r3", wintypes.USHORT),
                ("val", ctypes.c_longlong), ("pad", ctypes.c_longlong)]


class MediaPlayer:
    """Windows 內建的 Media Foundation 播放器：m4a/mp3/wav 都能播，只出聲音。建立時就開始播。"""

    _lib = None

    def __init__(self, path):
        if MediaPlayer._lib is None:
            lib = ctypes.windll.mfplay
            lib.MFPCreateMediaPlayer.argtypes = [wintypes.LPCWSTR, wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p,
                                                 wintypes.HWND, ctypes.POINTER(ctypes.c_void_p)]
            lib.MFPCreateMediaPlayer.restype = ctypes.HRESULT
            try:
                ctypes.windll.ole32.CoInitializeEx(None, 2)
            except OSError:
                pass
            MediaPlayer._lib = lib
        self.obj = ctypes.c_void_p()
        MediaPlayer._lib.MFPCreateMediaPlayer(str(path), True, 0, None, None, ctypes.byref(self.obj))
        vt = ctypes.cast(self.obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        F = lambda i, *a: ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *a)(vt[i])
        self._state = F(13, ctypes.POINTER(ctypes.c_int))
        self._vol = F(20, ctypes.c_float)
        self._shutdown = F(38)
        self._release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vt[2])

    def _call(self, fn, *a):
        try:
            fn(self.obj, *a)
            return True
        except OSError:
            return False

    def volume(self, v):
        return self._call(self._vol, ctypes.c_float(max(0.0, min(1.0, v))))

    def state(self):
        """0 空的、1 停了、2 播放中、3 暫停、4 關掉了。"""
        st = ctypes.c_int(-1)
        self._call(self._state, ctypes.byref(st))
        return st.value

    def close(self):
        if self.obj:
            self._call(self._shutdown)
            try:
                self._release(self.obj)
            except OSError:
                pass
            self.obj = ctypes.c_void_p()


# ---------------------------------------------------------------- 視窗（給角色站在上面）
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsWindow.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
try:
    _dwm = ctypes.windll.dwmapi
    _dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
except OSError:
    _dwm = None


def window_rect(hwnd):
    """看得到的外框（不含 Win10 隱形的縮放邊框）；視窗不在、縮小、被 cloak 時回傳 None。"""
    if not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
        return None
    if _dwm is not None:
        cloaked = wintypes.DWORD()
        _dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
        if cloaked.value:
            return None
        r = wintypes.RECT()
        if _dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) == 0:
            return _rect(r)
    r = wintypes.RECT()
    return _rect(r) if user32.GetWindowRect(hwnd, ctypes.byref(r)) else None


def top_windows(own=()):
    """由上到下（Z 順序）列出看得到的一般視窗：[(hwnd, (l, t, r, b))]。"""
    out = []
    buf = ctypes.create_unicode_buffer(64)

    def cb(hwnd, _):
        if hwnd in own or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        ex = user32.GetWindowLongW(hwnd, -20)
        if ex & 0x80 or not user32.GetWindowTextLengthW(hwnd):      # 工具視窗、沒標題的
            return True
        user32.GetClassNameW(hwnd, buf, 64)
        if buf.value in _SHELL:
            return True
        r = window_rect(hwnd)
        if r and r[2] - r[0] > 120 and r[3] - r[1] > 60:
            out.append((hwnd, r))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out
