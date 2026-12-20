"""Find the Ninja World client's top-level window."""
import ctypes
import ctypes.wintypes as wt

user32 = ctypes.windll.user32


def client_window():
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        if buf.value == "plaync100.net" and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    if not found:
        raise RuntimeError("client window not found")
    return found[0]


def unminimize_behind():
    """If the client is minimized, restore it behind every other window without focusing it.
    A minimized Chromium window draws nothing, so the bot can't see the game; behind other
    windows it keeps drawing and stays out of Keshav's way. Returns True if it was minimized."""
    h = client_window()
    if not user32.IsIconic(h):
        return False
    prev = user32.GetForegroundWindow()
    user32.ShowWindow(h, 4)                                   # SW_SHOWNOACTIVATE
    user32.SetWindowPos(h, 1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # HWND_BOTTOM; no size/move/activate
    if prev and prev != h and user32.GetForegroundWindow() == h:
        user32.SetForegroundWindow(prev)                      # give focus back to what Keshav was using
    return True


def compact(log=print):
    """Size the client window to just hold the game (Keshav 11-24: "the window ... cannot be made
    smaller, it is fullscreen"): the app opens at the full screen with no resize border, while the
    game frame is 1259 x 650 page px at the page's scale (50 px down). The window keeps its place;
    only its size changes, so the bot's view (the frame, the same scale) is unchanged. Returns the
    new (width, height) or None."""
    from game import Game
    h = client_window()
    if user32.IsIconic(h):
        return None
    r, cr = wt.RECT(), wt.RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    user32.GetClientRect(h, ctypes.byref(cr))
    g = Game(lock=False)
    try:
        x, y, w, hh, _dpr = g.frame()
        inner_w = g.s.eval("window.innerWidth")
    finally:
        g.close()
    if cr.right <= 0 or cr.bottom <= 0 or not inner_w:
        return None
    scale = cr.right / inner_w
    need_w, need_h = int((x + w) * scale) + 2, int((y + hh) * scale) + 2
    W = need_w + (r.right - r.left) - cr.right
    H = need_h + (r.bottom - r.top) - cr.bottom
    if abs((r.right - r.left) - W) <= 2 and abs((r.bottom - r.top) - H) <= 2:
        return W, H
    user32.SetWindowPos(h, 0, 0, 0, W, H, 0x0002 | 0x0004 | 0x0010)   # NOMOVE | NOZORDER | NOACTIVATE
    log(f"client window sized to fit the game: {r.right - r.left}x{r.bottom - r.top} -> {W}x{H}")
    return W, H
