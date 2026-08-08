#!/usr/bin/env python3
"""Controla a visibilidade do widget 'Suy Conky' (espelho do suy-monitor-control).

Modos:
  suy-conky-control.py                     # daemon: escuta socket, alterna janela, captura ESC
  suy-conky-control.py toggle              # cliente: manda 'toggle' (usado no keybinding)
  suy-conky-control.py show | hide         # cliente: força estado

Teclas:
  Ctrl+Shift+L (keybinding GNOME) -> suy-conky-control.py toggle
  ESC (XGrabKey, apenas enquanto visível) -> esconde o widget

Mecânica: o conky roda sempre; a janela X é desmapeada/mapeada via XMapWindow/
XUnmapWindow — operação leve, sem reiniciar o conky. Sem sudo, sem pacotes novos.
"""

import argparse
import ctypes
import ctypes.util
import os
import socket
import sys
import time

TITLE = "Suy Conky"
SOCK = "/tmp/opencode/suy-conky.sock"

# X11
KeyPress = 2
ButtonPress = 4
ButtonRelease = 5
GrabModeAsync = 1
CurrentTime = 0
XK_Escape = 0xFF1B
ShiftMask = 1 << 0
ControlMask = 1 << 2

START = "/home/suy/Desktop/ai-projects/suy-conky/start-suy-conky.sh"


class X11:
    def __init__(self):
        lib = ctypes.util.find_library("X11")
        if not lib:
            raise RuntimeError("libX11 não encontrada")
        self.x = ctypes.CDLL(lib)
        self.x.XOpenDisplay.restype = ctypes.c_void_p
        self.d = self.x.XOpenDisplay(None)
        if not self.d:
            raise RuntimeError("sem display X11")
        self.d = ctypes.c_void_p(self.d)
        self.x.XDefaultRootWindow.restype = ctypes.c_ulong
        self.root = self.x.XDefaultRootWindow(self.d)
        self._wire()

    def _wire(self):
        x = self.x
        x.XFetchName.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_char_p)]
        x.XFetchName.restype = ctypes.c_int
        x.XQueryTree.argtypes = [ctypes.c_void_p, ctypes.c_ulong,
                                 ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
                                 ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)), ctypes.POINTER(ctypes.c_uint)]
        x.XQueryTree.restype = ctypes.c_int
        x.XFree.argtypes = [ctypes.c_void_p]
        x.XMapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x.XUnmapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x.XRaiseWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x.XSetInputFocus.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        x.XFlush.argtypes = [ctypes.c_void_p]
        x.XGrabKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_ulong,
                               ctypes.c_int, ctypes.c_int, ctypes.c_int]
        x.XUngrabKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_ulong]
        x.XPending.argtypes = [ctypes.c_void_p]
        x.XPending.restype = ctypes.c_int
        x.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        x.XLookupKeysym.restype = ctypes.c_ulong
        x.XMoveWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int]
        x.XGetGeometry.argtypes = [ctypes.c_void_p, ctypes.c_ulong] + [ctypes.c_void_p] * 7

    def _cname(self, win):
        buf = ctypes.c_char_p()
        if self.x.XFetchName(self.d, win, ctypes.byref(buf)) and buf.value:
            return buf.value.decode("utf-8", "replace")
        return ""

    def find(self, wanted):
        found = []
        stack = [self.root]
        while stack:
            cur = stack.pop()
            if self._cname(cur) == wanted:
                found.append(cur)
            root = ctypes.c_ulong()
            parent = ctypes.c_ulong()
            children = ctypes.POINTER(ctypes.c_ulong)()
            n = ctypes.c_uint()
            if self.x.XQueryTree(self.d, cur, ctypes.byref(root), ctypes.byref(parent),
                                 ctypes.byref(children), ctypes.byref(n)):
                for i in range(n.value):
                    stack.append(children[i])
                if children:
                    self.x.XFree(children)
        return found

    def visible(self, win):
        class XWindowAttributes(ctypes.Structure):
            _fields_ = [
                ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("width", ctypes.c_int), ("height", ctypes.c_int),
                ("border_width", ctypes.c_int), ("depth", ctypes.c_int),
                ("visual", ctypes.c_void_p), ("root", ctypes.c_ulong),
                ("_class", ctypes.c_int), ("bit_gravity", ctypes.c_int),
                ("win_gravity", ctypes.c_int), ("backing_store", ctypes.c_int),
                ("backing_planes", ctypes.c_ulong), ("backing_pixel", ctypes.c_ulong),
                ("save_under", ctypes.c_int), ("colormap", ctypes.c_ulong),
                ("map_installed", ctypes.c_int), ("map_state", ctypes.c_int),
                ("all_event_masks", ctypes.c_long), ("your_event_mask", ctypes.c_long),
                ("do_not_propagate_mask", ctypes.c_long),
                ("override_redirect", ctypes.c_int), ("screen", ctypes.c_void_p),
            ]
        self.x.XGetWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
        a = XWindowAttributes()
        if self.x.XGetWindowAttributes(self.d, win, ctypes.byref(a)):
            return a.map_state == 2  # IsViewable
        return False

    def show(self, win):
        self.x.XMapWindow(self.d, win)
        self.x.XFlush(self.d)
        for _ in range(50):
            if self.visible(win):
                break
            time.sleep(0.01)
        self.center(win)
        self.x.XRaiseWindow(self.d, win)
        self.x.XFlush(self.d)
        if self.visible(win):
            self.x.XSetInputFocus(self.d, win, 1, CurrentTime)
            self.x.XFlush(self.d)

    def hide(self, win):
        self.x.XUnmapWindow(self.d, win)
        self.x.XFlush(self.d)

    def size(self, win):
        root = ctypes.c_ulong()
        x = ctypes.c_int()
        y = ctypes.c_int()
        width = ctypes.c_uint()
        height = ctypes.c_uint()
        bw = ctypes.c_uint()
        depth = ctypes.c_uint()
        if self.x.XGetGeometry(self.d, win, ctypes.byref(root), ctypes.byref(x), ctypes.byref(y),
                               ctypes.byref(width), ctypes.byref(height), ctypes.byref(bw), ctypes.byref(depth)):
            return width.value, height.value
        return 0, 0

    def center(self, win):
        sw, sh = self.size(self.root)
        ww, wh = self.size(win)
        x = max(0, (sw - ww) // 2)
        y = max(0, (sh - wh) // 2)
        self.x.XMoveWindow(self.d, win, x, y)
        self.x.XFlush(self.d)

    def grab_esc(self, win, on=True):
        if on:
            self.x.XGrabKey(self.d, XK_Escape, 0, self.root, 1, GrabModeAsync, GrabModeAsync)
            self.x.XGrabKey(self.d, XK_Escape, ShiftMask, self.root, 1, GrabModeAsync, GrabModeAsync)
            self.x.XGrabKey(self.d, XK_Escape, ControlMask, self.root, 1, GrabModeAsync, GrabModeAsync)
            self.x.XGrabKey(self.d, XK_Escape, ShiftMask | ControlMask, self.root, 1, GrabModeAsync, GrabModeAsync)
        else:
            for mod in (0, ShiftMask, ControlMask, ShiftMask | ControlMask):
                self.x.XUngrabKey(self.d, XK_Escape, mod, self.root)
        self.x.XFlush(self.d)


class Event(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("window", ctypes.c_ulong),
        ("root", ctypes.c_ulong),
        ("subwindow", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("x_root", ctypes.c_int),
        ("y_root", ctypes.c_int),
        ("state", ctypes.c_uint),
        ("button", ctypes.c_uint),
        ("same_screen", ctypes.c_int),
    ]


@ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
def _silence_error(display, error):
    return 0


def _ensure_widget(x11):
    """Se o conky não estiver com a janela no ar, sobe o widget e aguarda."""
    if x11.find(TITLE):
        return True
    try:
        import subprocess
        subprocess.Popen(
            ["setsid", "nohup", "bash", START],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        return False
    for _ in range(50):
        time.sleep(0.1)
        if x11.find(TITLE):
            return True
    return False


def run_daemon():
    x11 = X11()
    x11.x.XSetErrorHandler(_silence_error)
    # Inicia com o widget oculto: assim que a janela do conky aparecer, desmapeia.
    for _ in range(80):
        wins = x11.find(TITLE)
        if wins:
            x11.hide(wins[0])
            break
        time.sleep(0.1)
    try:
        os.remove(SOCK)
    except OSError:
        pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(SOCK)
    srv.listen(4)
    os.chmod(SOCK, 0o600)
    srv.setblocking(False)

    ev = Event()
    while True:
        try:
            conn, _ = srv.accept()
            data = conn.recv(32).decode().strip()
            conn.close()
            if data in ("toggle", "show") and not _ensure_widget(x11):
                continue
            wins = x11.find(TITLE)
            if not wins:
                continue
            win = wins[0]
            if data == "toggle":
                if x11.visible(win):
                    x11.hide(win)
                    x11.grab_esc(win, False)
                else:
                    x11.show(win)
                    x11.grab_esc(win, True)
            elif data == "show":
                x11.show(win)
                x11.grab_esc(win, True)
            elif data == "hide":
                x11.hide(win)
                x11.grab_esc(win, False)
        except (BlockingIOError, socket.timeout):
            pass

        while x11.x.XPending(x11.d):
            x11.x.XNextEvent(x11.d, ctypes.byref(ev))
            if ev.type == KeyPress:
                key = ctypes.c_ulong()
                x11.x.XLookupKeysym(ctypes.byref(ev), 0, ctypes.byref(key))
                if key.value == XK_Escape:
                    wins = x11.find(TITLE)
                    if wins:
                        x11.hide(wins[0])
                        x11.grab_esc(wins[0], False)
        time.sleep(0.01)


def client(cmd):
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(1.0)
        s.connect(SOCK)
        s.sendall(cmd.encode())
        s.close()
        return 0
    except OSError:
        return _start_and_send(cmd)


def _start_and_send(cmd):
    import subprocess
    try:
        subprocess.Popen(
            ["setsid", "nohup", "bash", START],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as e:
        sys.stderr.write(f"falha ao iniciar widget: {e}\n")
        return 1
    for _ in range(40):          # ~4s para conky+daemon subirem
        time.sleep(0.1)
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(0.3)
            s.connect(SOCK)
            s.sendall((cmd if cmd != "toggle" else "show").encode())
            s.close()
            return 0
        except OSError:
            continue
    return 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="daemon", choices=["daemon", "toggle", "show", "hide"])
    args = ap.parse_args()
    if args.cmd == "daemon":
        run_daemon()
    else:
        sys.exit(client(args.cmd))


if __name__ == "__main__":
    main()
