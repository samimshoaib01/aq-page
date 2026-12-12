import sys
import os
from getpass import getpass
import ssl
import time
import asyncio
import json
import threading
from pathlib import Path

from PyQt5.QtWidgets import (QApplication, QWidget, QVBoxLayout, QTextEdit,
                             QSystemTrayIcon, QMenu, QAction)
from PyQt5.QtCore import Qt, QObject, pyqtSignal
from PyQt5.QtGui import QTextOption, QIcon, QPixmap, QPainter, QColor

import objc
from Cocoa import (
    NSWindow, NSWindowSharingNone,
    NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorStationary,
    NSWindowCollectionBehaviorFullScreenAuxiliary,
)
from pynput import keyboard

import websockets

CONFIG_PATH = Path(__file__).parent / "overlay_config.json"

# ------------------------------------------------------------------
# Mac-native hotkeys (⌘ = Command, ⌥ = Option, ⇧ = Shift)
# Customize here if anything conflicts with another app.
# ------------------------------------------------------------------
HOTKEYS = {
    "toggle":       "<cmd>+<shift>+<space>",
    "scroll_up":    "<cmd>+<shift>+<up>",
    "scroll_down":  "<cmd>+<shift>+<down>",
    "move_left":    "<ctrl>+<alt>+<left>",
    "move_right":   "<ctrl>+<alt>+<right>",
    "move_up":      "<ctrl>+<alt>+<up>",
    "move_down":    "<ctrl>+<alt>+<down>",
    "grow_wider":   "<ctrl>+<alt>+<shift>+<right>",
    "shrink_wider": "<ctrl>+<alt>+<shift>+<left>",
    "grow_taller":  "<ctrl>+<alt>+<shift>+<down>",
    "shrink_taller":"<ctrl>+<alt>+<shift>+<up>",
    "center":       "<cmd>+<alt>+c",
    "edit":         "<cmd>+<alt>+e",
}
# Why Ctrl+Option for move/resize instead of Cmd+Option?
# ⌘⌥←/→ switches browser tabs and ⌘⇧↑/↓ selects text in editors.
# Ctrl+Option avoids those collisions. Toggle/scroll/edit/center are
# safe on ⌘.

SERVER_URI = os.environ.get("AQ_SERVER_URI", "wss://aq.shoaib.com.np")


# ---------- macOS Window Helpers ----------
def get_ns_window(widget):
    try:
        ns_view = objc.objc_object(c_void_p=int(widget.winId()))
        ns_window = ns_view.window()
        return ns_window if isinstance(ns_window, NSWindow) else None
    except Exception as e:
        print("[WARN] get_ns_window failed:", e)
        return None


def protect_window(widget):
    ns_window = get_ns_window(widget)
    if ns_window:
        ns_window.setSharingType_(NSWindowSharingNone)
        print("[OK] Screen capture protection enabled (best-effort).")
    else:
        print("[WARN] No NSWindow yet — protection skipped.")


def set_click_through(widget, enabled):
    ns_window = get_ns_window(widget)
    if ns_window:
        ns_window.setIgnoresMouseEvents_(enabled)
        print(f"[OK] Click-through {'ON' if enabled else 'OFF'}.")


# ---------- Overlay Window ----------
class OverlayWindow(QWidget):

    MIN_W, MIN_H       = 260, 100
    MAX_W, MAX_H       = 1400, 900
    MARGIN             = 20
    PADDING            = 20
    SCROLL_STEP        = 40
    MOVE_STEP          = 20
    RESIZE_STEP        = 30
    RESIZE_GRIP        = 24

    def __init__(self):
        super().__init__()

        self._edit_mode   = False
        self._drag_anchor = None
        self._drag_geom   = None
        self._drag_op     = None

        self._build_flags()
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, not self._edit_mode)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)
        self.setCursor(Qt.ArrowCursor)

        self.text = QTextEdit(self)
        self.text.setReadOnly(True)
        self.text.setFrameShape(QTextEdit.NoFrame)
        self.text.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.text.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.text.setTextInteractionFlags(Qt.NoTextInteraction)
        self.text.setCursor(Qt.ArrowCursor)
        self.text.viewport().setCursor(Qt.ArrowCursor)
        self.text.setFocusPolicy(Qt.NoFocus)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.text)
        self.setLayout(layout)

        self._apply_stylesheet()

        if not self._load_config():
            self._center_on_screen()

        self._native_applied = False

    def showEvent(self, event):
        super().showEvent(event)
        if not self._native_applied:
            self._native_applied = True
            protect_window(self)
            set_click_through(self, not self._edit_mode)
            self._configure_macos_window()

    def _configure_macos_window(self):
        """Make the overlay float above everything on every Space, including
        full-screen apps, and never hide when the app loses focus."""
        ns_window = get_ns_window(self)
        if not ns_window:
            print("[WARN] Could not configure NSWindow.")
            return
        try:
            ns_window.setHidesOnDeactivate_(False)
            ns_window.setLevel_(3)  # NSFloatingWindowLevel
            ns_window.setCollectionBehavior_(
                NSWindowCollectionBehaviorCanJoinAllSpaces
                | NSWindowCollectionBehaviorStationary
                | NSWindowCollectionBehaviorFullScreenAuxiliary
            )
            print("[OK] NSWindow: floating, all-Spaces, full-screen-aware")
        except Exception as e:
            print("[WARN] NSWindow config failed:", e)

    def _build_flags(self):
        flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        if self._edit_mode:
            flags |= Qt.WindowDoesNotAcceptFocus
        else:
            flags |= Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
        self.setWindowFlags(flags)

    def _apply_stylesheet(self):
        border = "3px solid #ff3366" if self._edit_mode else "none"
        self.text.setStyleSheet(f"""
            QTextEdit {{
                color: #00ff88;
                background-color: rgba(0, 0, 0, 200);
                font-family: 'Menlo', 'Monaco', 'Courier New', monospace;
                font-size: 18px;
                padding: {self.PADDING}px;
                border-radius: 10px;
                border: {border};
            }}
        """)

    def _screen(self):
        return QApplication.primaryScreen().geometry()

    def _center_on_screen(self):
        s = self._screen()
        w, h = 700, 150
        self.setGeometry((s.width() - w) // 2, (s.height() - h) // 2, w, h)

    def _resize_to_fit(self):
        if self._edit_mode:
            return
        s = self._screen()
        w = self.width()
        viewport_w = max(1, w - 2 * self.PADDING)
        doc = self.text.document()
        doc.setTextWidth(viewport_w)
        text_h = doc.size().height()
        needed = int(text_h) + 2 * self.PADDING + 8
        h = max(self.MIN_H, min(needed, self.MAX_H))
        h = min(h, s.height() - self.MARGIN * 2)
        self.setGeometry(self.x(), self.y(), w, h)

    def update_text(self, new_text):
        self.text.setPlainText(new_text)
        self.text.verticalScrollBar().setValue(0)
        self._resize_to_fit()

    def scroll_up(self):
        b = self.text.verticalScrollBar()
        b.setValue(b.value() - self.SCROLL_STEP)

    def scroll_down(self):
        b = self.text.verticalScrollBar()
        b.setValue(b.value() + self.SCROLL_STEP)

    def move_by(self, dx, dy):
        g = self.geometry()
        s = self._screen()
        nx = max(0, min(g.x() + dx, s.width()  - g.width()))
        ny = max(0, min(g.y() + dy, s.height() - g.height()))
        self.setGeometry(nx, ny, g.width(), g.height())
        self._save_config()

    def resize_by(self, dw, dh):
        g = self.geometry()
        w = max(self.MIN_W, min(g.width()  + dw, self.MAX_W))
        h = max(self.MIN_H, min(g.height() + dh, self.MAX_H))
        self.setGeometry(g.x(), g.y(), w, h)
        self._save_config()

    def center(self):
        self._center_on_screen()
        self._save_config()

    def toggle_edit_mode(self):
        self._edit_mode = not self._edit_mode
        self.hide()
        self._build_flags()
        self.setAttribute(Qt.WA_TransparentForMouseEvents, not self._edit_mode)
        self._apply_stylesheet()
        self.show()
        self.raise_()
        protect_window(self)
        if self._edit_mode:
            set_click_through(self, False)
        else:
            set_click_through(self, True)
            self._save_config()
        self._configure_macos_window()
        print(f"[EDIT] {'ON (drag me!)' if self._edit_mode else 'OFF'}")

    def mousePressEvent(self, e):
        if not self._edit_mode or e.button() != Qt.LeftButton:
            return
        pos = e.pos()
        near_br = (pos.x() > self.width()  - self.RESIZE_GRIP and
                   pos.y() > self.height() - self.RESIZE_GRIP)
        self._drag_op     = "resize" if near_br else "move"
        self._drag_anchor = e.globalPos()
        self._drag_geom   = self.geometry()
        self.setCursor(Qt.SizeFDiagCursor if near_br else Qt.SizeAllCursor)

    def mouseMoveEvent(self, e):
        if not self._edit_mode:
            return
        if self._drag_anchor is None:
            pos = e.pos()
            near_br = (pos.x() > self.width()  - self.RESIZE_GRIP and
                       pos.y() > self.height() - self.RESIZE_GRIP)
            self.setCursor(Qt.SizeFDiagCursor if near_br else Qt.ArrowCursor)
            return
        delta = e.globalPos() - self._drag_anchor
        g = self._drag_geom
        if self._drag_op == "move":
            self.setGeometry(g.x() + delta.x(), g.y() + delta.y(),
                             g.width(), g.height())
        else:
            w = max(self.MIN_W, min(g.width()  + delta.x(), self.MAX_W))
            h = max(self.MIN_H, min(g.height() + delta.y(), self.MAX_H))
            self.setGeometry(g.x(), g.y(), w, h)

    def mouseReleaseEvent(self, e):
        self._drag_anchor = None
        self._drag_geom   = None
        self._drag_op     = None
        self.setCursor(Qt.ArrowCursor)
        self._save_config()

    def _save_config(self):
        try:
            data = {"x": self.x(), "y": self.y(),
                    "w": self.width(), "h": self.height()}
            CONFIG_PATH.write_text(json.dumps(data, indent=2))
        except Exception as e:
            print("[CFG] save failed:", e)

    def _load_config(self):
        try:
            data = json.loads(CONFIG_PATH.read_text())
            self.setGeometry(data["x"], data["y"], data["w"], data["h"])
            print(f"[CFG] loaded: {data}")
            return True
        except Exception:
            return False


# ---------- Hotkey Manager ----------
class HotkeyManager(QObject):
    sig_toggle      = pyqtSignal()
    sig_scroll_up   = pyqtSignal()
    sig_scroll_down = pyqtSignal()
    sig_move_left   = pyqtSignal()
    sig_move_right  = pyqtSignal()
    sig_move_up     = pyqtSignal()
    sig_move_down   = pyqtSignal()
    sig_grow_wider  = pyqtSignal()
    sig_shrink_wider= pyqtSignal()
    sig_grow_taller = pyqtSignal()
    sig_shrink_taller=pyqtSignal()
    sig_center      = pyqtSignal()
    sig_edit        = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._listener = None

    def start(self):
        hotkey_map = {
            HOTKEYS["toggle"]:        self.sig_toggle.emit,
            HOTKEYS["scroll_up"]:     self.sig_scroll_up.emit,
            HOTKEYS["scroll_down"]:   self.sig_scroll_down.emit,
            HOTKEYS["move_left"]:     self.sig_move_left.emit,
            HOTKEYS["move_right"]:    self.sig_move_right.emit,
            HOTKEYS["move_up"]:       self.sig_move_up.emit,
            HOTKEYS["move_down"]:     self.sig_move_down.emit,
            HOTKEYS["grow_wider"]:    self.sig_grow_wider.emit,
            HOTKEYS["shrink_wider"]:  self.sig_shrink_wider.emit,
            HOTKEYS["grow_taller"]:   self.sig_grow_taller.emit,
            HOTKEYS["shrink_taller"]: self.sig_shrink_taller.emit,
            HOTKEYS["center"]:        self.sig_center.emit,
            HOTKEYS["edit"]:          self.sig_edit.emit,
        }
        self._listener = keyboard.GlobalHotKeys(hotkey_map)
        self._listener.start()
        print("[HOTKEY] Global hotkeys active.")

    def stop(self):
        if self._listener:
            self._listener.stop()


# ---------- Controller ----------
class OverlayController(QObject):
    sig_text = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.window = OverlayWindow()
        self.hotkeys = HotkeyManager()
        self._last_toggle = 0.0
        self._tray = None
        self._app = None

        self.hotkeys.sig_toggle.connect(self._on_toggle)
        self.hotkeys.sig_scroll_up.connect(self.window.scroll_up)
        self.hotkeys.sig_scroll_down.connect(self.window.scroll_down)
        self.hotkeys.sig_move_left.connect(lambda: self.window.move_by(-self.window.MOVE_STEP, 0))
        self.hotkeys.sig_move_right.connect(lambda: self.window.move_by(self.window.MOVE_STEP, 0))
        self.hotkeys.sig_move_up.connect(lambda: self.window.move_by(0, -self.window.MOVE_STEP))
        self.hotkeys.sig_move_down.connect(lambda: self.window.move_by(0, self.window.MOVE_STEP))
        self.hotkeys.sig_grow_wider.connect(lambda: self.window.resize_by(self.window.RESIZE_STEP, 0))
        self.hotkeys.sig_shrink_wider.connect(lambda: self.window.resize_by(-self.window.RESIZE_STEP, 0))
        self.hotkeys.sig_grow_taller.connect(lambda: self.window.resize_by(0, self.window.RESIZE_STEP))
        self.hotkeys.sig_shrink_taller.connect(lambda: self.window.resize_by(0, -self.window.RESIZE_STEP))
        self.hotkeys.sig_center.connect(self.window.center)
        self.hotkeys.sig_edit.connect(self.window.toggle_edit_mode)

        self.sig_text.connect(self.window.update_text)

    # ---- menu bar icon ----
    def _make_tray_icon(self):
        pix = QPixmap(22, 22)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#00ff88"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(3, 3, 16, 16)
        p.end()
        return QIcon(pix)

    def _setup_tray(self, app):
        self._app = app
        self._tray = QSystemTrayIcon(self._make_tray_icon(), self)
        self._tray.setToolTip("AQ Overlay")

        menu = QMenu()
        menu.addAction("Show / Hide overlay", self._on_toggle)
        menu.addAction("Edit mode", self.window.toggle_edit_mode)
        menu.addAction("Re-center", self.window.center)
        menu.addSeparator()
        menu.addAction("Quit", app.quit)
        self._tray.setContextMenu(menu)
        self._tray.show()

    def _on_toggle(self):
        now = time.monotonic()
        if now - self._last_toggle < 0.4:
            return
        self._last_toggle = now
        if self.window.isVisible():
            self.window.hide()
            print("[HIDDEN]")
        else:
            self.window.show()
            self.window.raise_()
            print("[SHOWN]")

    async def websocket_listener(self, uri, access_key):
        ssl_ctx = None
        if uri.startswith("wss://"):
            ssl_ctx = ssl.create_default_context()

        while True:
            try:
                async with websockets.connect(uri, ssl=ssl_ctx) as ws:
                    await ws.send(json.dumps({"action": "authenticate", "key": access_key}))
                    print(f"[WS] Connected to {uri}")
                    async for msg in ws:
                        data = json.loads(msg)
                        if data.get("action") == "authRejected":
                            print("[WS] Access rejected. Restart the overlay with the AQ access key.")
                            return
                        if data.get("action") == "clear":
                            self.sig_text.emit("")
                        elif data.get("action") == "update":
                            self.sig_text.emit(data["text"])
            except websockets.exceptions.ConnectionClosedError as error:
                if error.code == 1008:
                    print("[WS] Access rejected. Restart the overlay with the AQ access key.")
                    return
                await asyncio.sleep(3)
            except (websockets.exceptions.ConnectionClosed, OSError) as e:
                print(f"[WS] lost: {e!r}. Reconnect in 3s.")
                await asyncio.sleep(3)
            except ssl.SSLError as e:
                print(f"[WS] SSL error: {e!r}. Retry in 5s.")
                await asyncio.sleep(5)
            except Exception as e:
                print(f"[WS] err: {type(e).__name__}: {e!r}. Retry in 5s.")
                await asyncio.sleep(5)

    def start_websocket(self, uri, access_key):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(self.websocket_listener(uri, access_key))

    def run(self, app, server_uri, access_key):
        self._setup_tray(app)
        self.hotkeys.start()

        threading.Thread(target=self.start_websocket, args=(server_uri, access_key), daemon=True).start()

        self.window.show()
        self.window.raise_()
        print(f"""
[RUNNING]   target = {server_uri}
  ⌘⇧Space        toggle overlay
  ⌘⇧↑ / ↓        scroll text
  ⌃⌥↑↓←→         move overlay
  ⌃⌥⇧↑↓←→        resize overlay
  ⌘⌥E            edit mode (pink border = draggable)
  ⌘⌥C            re-center
""")


if __name__ == "__main__":
    access_key = (os.environ.get("AQ_ACCESS_KEY") or getpass("AQ access key: ")).strip()
    if not access_key:
        raise SystemExit("An AQ access key is required.")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)   # keep running when overlay hidden
    ctrl = OverlayController()
    ctrl.run(app, SERVER_URI, access_key)
    sys.exit(app.exec_())
