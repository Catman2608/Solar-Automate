# Imports
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
# Misc
import webbrowser
import sys
import os
import glob
import re
import traceback
import math
import threading
import time
import subprocess
import shutil
import mss
from pathlib import Path
# Keyboard and Mouse clicks (platform-specific)
import pyautogui
pyautogui.PAUSE = 0.0
pyautogui.MINIMUM_DURATION = 0.0
pyautogui.MINIMUM_SLEEP = 0.0
pyautogui.FAILSAFE = False
from pynput.keyboard import Listener as KeyListener, Key
from pynput import keyboard, mouse
from pynput.keyboard import Controller as KeyboardController
from pynput.mouse import Controller as MouseController
from pynput.mouse import Button
import darkdetect
import json
import numpy as np
import ctypes
if sys.platform == "win32":
    import pygetwindow as gw
    from ctypes import wintypes
elif sys.platform == "darwin":
    import Quartz
    import AppKit
    from AppKit import NSScreen
elif sys.platform == "linux":
    from Xlib import X, XK, display as Xdisplay
    from Xlib.ext import xtest
# Define platform-specific constants
# All platforms
keyboard_controller = KeyboardController()
mouse_controller = MouseController()
APP_VERSION = 3.0
BETA_VERSION = 0
if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
    playback_path = os.path.abspath(sys.argv[1])
    open_mode = "Playback"
else:
    open_mode = "Main Menu"
    playback_path = os.getcwd()
# Other functions and classes
def open_link(url):
    webbrowser.open(url)
# Config Management
def get_base_path():
    # 1. check if the application is bundled/frozen
    if getattr(sys, 'frozen', False):
        # Detect if it's a macos application bundle (.app)
        # In macos bundles, the executable runs inside contents/macos/
        if sys.platform == 'darwin' and '.app/Contents/MacOS' in sys.executable:
            return Path(sys.executable).parent.resolve(), True

        # Detect if it's a linux packaged environment (like appimage)
        # Linux appimages extract to a mount point, keeping assets inside the binary environment
        elif sys.platform.startswith('linux') and 'AppRun' in sys.executable:
            return Path(sys.executable).parent.resolve(), True

        # 2. windows exe (onefile) or standard local folder deployment
        # Returns the directory containing the actual .exe file, not the temporary _meipass folder
        else:
            return Path(sys.executable).parent.resolve(), True

    # 3. running from raw source code (.py file)
    else:
        return Path(__file__).parent.resolve(), False

BASE_PATH, IS_COMPILED = get_base_path()
IMAGES_PATH = os.path.join(BASE_PATH, "images")
RESOURCES_PATH = os.path.join(BASE_PATH, "resources")
# Module-level Regex
CONTROL_KEYWORDS = {
    "if", "else", "while", "loop",
    "for", "switch", "catch", "try"
}
SEND_MOUSE_TOKENS = {
    "lbutton":   ("left",   "button"),
    "rbutton":   ("right",  "button"),
    "mbutton":   ("middle", "button"),
    "xbutton1":  ("x1",     "button"),
    "xbutton2":  ("x2",     "button"),
    "wheelup":   (None,     "wheelup"),
    "wheeldown": (None,     "wheeldown"),
    "wheelleft": (None,     "wheelleft"),
    "wheelright":(None,     "wheelright"),
}
_VAR_RE = re.compile(r"%([A-Za-z_][A-Za-z0-9_]*)%")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_INT_RE = re.compile(r"-?\d+")
_FLOAT_RE = re.compile(r"-?\d+\.\d+")
_CALL_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*\(([^()]*)\)")
_FULL_CALL_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)\s*$", re.DOTALL)
_MATH_OP_RE = re.compile(
    r"^\s*(%?[A-Za-z_][A-Za-z0-9_]*%?|-?\d+(?:\.\d+)?)"
    r"\s*([+\-*/])\s*"
    r"(%?[A-Za-z_][A-Za-z0-9_]*%?|-?\d+(?:\.\d+)?)\s*$"
)
_MATH_SAFE_RE = re.compile(r"[\d.+\-*/()]+")
_IF_OPS = ("==", "!=", ">=", "<=", ">", "<", "=")
# Windows (Transparency and Ctypes WinDLL)
if sys.platform == "win32":
    windll = ctypes.windll.user32
    MOUSEEVENTF_MOVE = 0x0001
    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    MOUSEEVENTF_RIGHTDOWN = 0x0008
    MOUSEEVENTF_RIGHTUP = 0x0010
    MOUSEEVENTF_MIDDLEDOWN = 0x0020
    MOUSEEVENTF_MIDDLEUP = 0x0040
    VK_LBUTTON = 0x01
    # Ctypes GUI constants
    SW_MAXIMIZE = 3
    user32 = ctypes.windll.user32
    user32.GetWindowLongW.restype = wintypes.LONG
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowLongW.restype = wintypes.LONG
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
    user32.SetLayeredWindowAttributes.restype = wintypes.BOOL
    user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, ctypes.c_byte, wintypes.DWORD]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [
        wintypes.HWND,
        ctypes.c_int
    ]
    # Set DPI awareness early to ensure consistent coordinate handling
    try:
        windll.shcore.SetProcessDpiAwareness(1)  # PROCESS_PER_MONITOR_DPI_AWARE
        # DPI awareness successfully set
    except:
        try:
            windll.user32.SetProcessDPIAware()  # Fallback for older Windows
            # DPI awareness set (fallback method)
        except:
            pass  # DPI awareness could not be set - coordinates may be inconsistent

    # Windows API related functions
    def get_scale_factor():
        return 1

    def send_key(key, delay=0.05, click_type=0):
        """
        Send a keyboard event using the Windows SendInput API.
        click_type:
            0 = click (press + release)   [default]
            1 = hold (press only)
            2 = release (release only)
        """
        import ctypes
        import time
        user32 = ctypes.windll.user32
        INPUT_KEYBOARD = 1
        KEYEVENTF_KEYUP = 0x0002
        KEY_MAP = { "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "return": 0x0D, "shift": 0x10, "ctrl": 0x11, "control": 0x11, "alt": 0x12, "pause": 0x13, 
                   "capslock": 0x14, "escape": 0x1B, "esc": 0x1B, "space": 0x20, "pageup": 0x21, "pgup": 0x21, "pagedown": 0x22, "pgdn": 0x22, "end": 0x23, 
                   "home": 0x24, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "insert": 0x2D, "delete": 0x2E, "win": 0x5B, "lwin": 0x5B, "rwin": 0x5C, 
                   "apps": 0x5D, "numlock": 0x90, "scrolllock": 0x91, "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74, "f6": 0x75, "f7": 0x76, 
                   "f8": 0x77, "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B, "f13": 0x7C, "f14": 0x7D, "f15": 0x7E, "f16": 0x7F, "f17": 0x80, "f18": 0x81, 
                   "f19": 0x82, "f20": 0x83, "f21": 0x84, "f22": 0x85, "f23": 0x86, "f24": 0x87,}
        key_string = str(key).lower()
        # Resolve the virtual-key code.
        if key_string in KEY_MAP:
            vk = KEY_MAP[key_string]
        elif len(key_string) == 1:
            vk = user32.VkKeyScanW(ord(key_string))
            if vk == -1:
                return

            vk &= 0xFF
        else:
            return

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ("wVk", ctypes.c_ushort),
                ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
            ]
        class INPUT(ctypes.Structure):
            _fields_ = [
                ("type", ctypes.c_ulong),
                ("ki", KEYBDINPUT),
            ]
        extra = ctypes.c_ulong(0)
        def key_event(is_key_up):
            flags = KEYEVENTF_KEYUP if is_key_up else 0
            inp = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=ctypes.pointer(extra),),
            )
            user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        if click_type == 0:
            key_event(False)
            time.sleep(delay)
            key_event(True)
        elif click_type == 1:
            key_event(False)
        elif click_type == 2:
            key_event(True)
        else:
            key_event(False)
            time.sleep(delay)
            key_event(True)
    def _get_hwnd(window):
        """Return a Windows HWND int from a pywebview window/native object."""
        native = getattr(window, "native", window)
        candidates = (
            native,
            getattr(native, "Handle", None),# WinForms BrowserForm -> System.IntPtr
            getattr(window, "Handle", None),
            getattr(window, "hwnd", None),
        )
        for candidate in candidates:
            if not candidate:
                continue

            if isinstance(candidate, int):
                return candidate

            if hasattr(candidate, "value") and candidate.value:
                return int(candidate.value)

            if hasattr(candidate, "ToInt64"):
                value = int(candidate.ToInt64())
                if value:
                    return value

            if hasattr(candidate, "ToInt32"):
                value = int(candidate.ToInt32())
                if value:
                    return value

            try:
                value = int(candidate)
            except (TypeError, ValueError):
                continue

            if value:
                return value

        return None

# macOS (Keyboard, Scale Factor, Mouse Button, ScreenCaptureKit)
elif sys.platform == "darwin":
    _scale_cache = None
    MAC_KEY_MAP = {
        "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9,
        "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20,
        "4": 21, "6": 22, "5": 23, "equal": 24, "9": 25, "7": 26, "minus": 27, "-": 27, "8": 28, "0": 29, "o": 31,
        "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "'": 39, "quote": 39, "apostrophe": 39, "k": 40, "semicolon": 41, "comma": 43, "slash": 44, "n": 45,
        "m": 46, "period": 47, "space": 49, "return": 36, "enter": 76, "tab": 48, "backspace": 51, "delete": 51, "escape": 53,
        "command": 55, "cmd": 55, "shift": 56, "option": 58, "alt": 58, "control": 59, "ctrl": 59,
    }
    _QUARTZ_KEY_SOURCE = None
    def get_taskbar_height():
        return 0

    def _get_quartz_key_source():
        # Private Source So Posted Keys Do Not Inherit Hardware Command/Fn/Globe State
        global _QUARTZ_KEY_SOURCE
        if _QUARTZ_KEY_SOURCE is None:
            _QUARTZ_KEY_SOURCE = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStatePrivate)
            try:
                Quartz.CGEventSourceSetLocalEventsSuppressionInterval(_QUARTZ_KEY_SOURCE, 0.0)
            except Exception:
                print(traceback.format_exc())
        return _QUARTZ_KEY_SOURCE

    def get_scale_factor():
        global _scale_cache
        if _scale_cache is not None:
            return _scale_cache

        try:
            _scale_cache = float(AppKit.NSScreen.mainScreen().backingScaleFactor())
        except Exception:
            _scale_cache = 1.0
        return _scale_cache

    def get_mouse_position():
        event = Quartz.CGEventCreate(None)
        loc = Quartz.CGEventGetLocation(event)
        return loc.x, loc.y

    def _move_mouse(x, y):
        """Expects logical points."""
        point = Quartz.CGPointMake(x, y)
        Quartz.CGWarpMouseCursorPosition(point)
        Quartz.CGAssociateMouseAndMouseCursorPosition(True)
    def _warp_mouse(x, y):
        """
        Instantly warps the mouse cursor to the given (x, y) coordinates
        without generating mouse-motion events.
        """
        # Define the target point
        point = Quartz.CGPointMake(float(x), float(y))
        event = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, point, Quartz.kCGMouseButtonLeft)
        # Warp the cursor
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
    def _mouse_event(button="left", press=True, x=None, y=None):
        """Unified cross-platform mouse event.
        button: 'left'/'right'/'middle' or 1/2/3
        press=True → down, False → up
        """
        if x is None or y is None:
            x, y = get_mouse_position()
        # Map Button → (Quartz Button Constant, Down Event, Up Event)
        button_map = {
            "left":   (Quartz.kCGMouseButtonLeft, Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp),
            1:        (Quartz.kCGMouseButtonLeft, Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp),
            "right":  (Quartz.kCGMouseButtonRight,Quartz.kCGEventRightMouseDown,Quartz.kCGEventRightMouseUp),
            3:        (Quartz.kCGMouseButtonRight,Quartz.kCGEventRightMouseDown,Quartz.kCGEventRightMouseUp),
            "middle": (Quartz.kCGMouseButtonCenter, Quartz.kCGEventOtherMouseDown,Quartz.kCGEventOtherMouseUp),
            2:        (Quartz.kCGMouseButtonCenter, Quartz.kCGEventOtherMouseDown,Quartz.kCGEventOtherMouseUp),
        }
        key = button.lower() if isinstance(button, str) else button
        if key not in button_map:
            key = "left"
        btn, down_evt, up_evt = button_map[key]
        event_type = down_evt if press else up_evt
        event = Quartz.CGEventCreateMouseEvent(None, event_type, Quartz.CGPointMake(float(x), float(y)), btn)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
    def send_key(key, delay=0.05, click_type=0, flags=0):
        """
        Send a keyboard event.
        click_type:
            0 = click (press + release)   [default]
            1 = hold (press only)
            2 = release (release only)
        flags: Quartz modifier mask. Default 0 so Globe/Fn is never inherited.
        """
        keycode = MAC_KEY_MAP.get(str(key).lower())
        if keycode is None:
            return

        source = _get_quartz_key_source()
        def _post_key(down):
            event = Quartz.CGEventCreateKeyboardEvent(source, keycode, down)
            if event is None:
                return

            # Explicit Flags Only. A Null Source Inherits Combined Session Flags,
            # Often Including Globe/Fn. Two Letters Then Look Like A Double
            # Globe Tap And macOS Opens Siri / Type To Siri / Dictation.
            Quartz.CGEventSetFlags(event, flags or 0)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
        if click_type == 1:           # Hold (press only)
            _post_key(True)
        elif click_type == 2:         # Release only
            _post_key(False)
        else:                         # Click (press + release)
            _post_key(True)
            time.sleep(delay)
            _post_key(False)
    def send_hotkey(modifier, key, delay=0.05):
        """Modifier Down, Key Click With That Flag, Modifier Up."""
        flag_map = {
            "command": Quartz.kCGEventFlagMaskCommand,
            "cmd": Quartz.kCGEventFlagMaskCommand,
            "shift": Quartz.kCGEventFlagMaskShift,
            "option": Quartz.kCGEventFlagMaskAlternate,
            "alt": Quartz.kCGEventFlagMaskAlternate,
            "control": Quartz.kCGEventFlagMaskControl,
            "ctrl": Quartz.kCGEventFlagMaskControl,
        }
        flag = flag_map.get(str(modifier).lower(), 0)
        send_key(modifier, click_type=1, flags=flag)
        time.sleep(0.02)
        send_key(key, delay=delay, flags=flag)
        time.sleep(0.02)
        send_key(modifier, click_type=2, flags=0)
# Linux (Mouse positions and Xdisplay)
elif sys.platform.startswith("linux"):
    _xdisplay = None
    def _get_xdisplay():
        global _xdisplay
        if _xdisplay is None:
            _xdisplay = Xdisplay.Display()
        return _xdisplay

    def get_scale_factor():
        """
        X11 normally works in physical pixels.
        Return 1.0 unless you implement desktop-specific scaling detection.
        """
        return 1.0

    def get_mouse_position():
        d = _get_xdisplay()
        root = d.screen().root
        pointer = root.query_pointer()
        return pointer.root_x, pointer.root_y

    def _move_mouse(x, y):
        d = _get_xdisplay()
        root = d.screen().root
        root.warp_pointer(int(x), int(y))
        d.sync()
    def _mouse_event(button="left", press=True, x=None, y=None):
        """Unified cross-platform mouse event.
        button: 'left'/'right'/'middle' or 1/2/3
        press=True → down, False → up
        """
        d = _get_xdisplay()
        if x is not None and y is not None:
            _move_mouse(x, y)   # move first so the click happens at the desired location
        button_map = {
            "left": 1, 1: 1,
            "middle": 2, 2: 2,
            "right": 3, 3: 3,
        }
        key = button.lower() if isinstance(button, str) else button
        btn = button_map.get(key, 1)
        xtest.fake_input(d, X.ButtonPress if press else X.ButtonRelease, btn)
        d.sync()
    def send_key(key, delay=0.05, click_type=0):
        d = _get_xdisplay()
        keysym = XK.string_to_keysym(str(key))
        if keysym == 0:
            keysym = XK.string_to_keysym(str(key).lower())
        if keysym == 0:
            return

        keycode = d.keysym_to_keycode(keysym)
        if keycode == 0:
            return

        if click_type == 0:
            xtest.fake_input(d, X.KeyPress, keycode)
            d.sync()
            time.sleep(delay)
            xtest.fake_input(d, X.KeyRelease, keycode)
            d.sync()
        elif click_type == 1:
            xtest.fake_input(d, X.KeyPress, keycode)
            d.sync()
        elif click_type == 2:
            xtest.fake_input(d, X.KeyRelease, keycode)
            d.sync()
        else:
            xtest.fake_input(d, X.KeyPress, keycode)
            d.sync()
            time.sleep(delay)
            xtest.fake_input(d, X.KeyRelease, keycode)
            d.sync()
    try:
        X11 = ctypes.cdll.LoadLibrary(find_library("X11"))
    except Exception:
        X11 = None
# Screen dimensions via mss — use monitor[1] (primary) not monitor[0] (virtual combined).
# On Windows with DPI scaling, pywebview's x/y/width/height use physical pixels,
# so we must query the raw physical resolution, not the scaled logical resolution.
try:
    MSS = mss.MSS
except AttributeError:
    MSS = mss.mss
with MSS() as _sct:
    if len(_sct.monitors) > 1:
        _m = _sct.monitors[1]   # Primary monitor
    else:
        _m = _sct.monitors[0]   # Fallback: only one entry exists
    SCREEN_WIDTH  = _m["width"]
    SCREEN_HEIGHT = _m["height"]
    SCREEN_LEFT   = _m["left"]
    SCREEN_TOP    = _m["top"]
HALF_WIDTH = int(SCREEN_WIDTH / 2)
HALF_HEIGHT = int(SCREEN_HEIGHT / 2)
def cgimage_to_srgb_numpy(image):
    if sys.platform == "darwin":
        width = Quartz.CGImageGetWidth(image)
        height = Quartz.CGImageGetHeight(image)
        bytes_per_row = width * 4
        # Create sRGB color space
        color_space = Quartz.CGColorSpaceCreateWithName(Quartz.kCGColorSpaceSRGB)
        # Allocate buffer
        raw = np.empty((height, width, 4), dtype=np.uint8)
        # Create bitmap context targeting numpy buffer
        context = Quartz.CGBitmapContextCreate(raw, width, height, 8, bytes_per_row, color_space, Quartz.kCGImageAlphaPremultipliedLast | Quartz.kCGBitmapByteOrder32Big)
        # Draw image into sRGB context
        Quartz.CGContextDrawImage(context, Quartz.CGRectMake(0, 0, width, height), image)
        # RGBA -> BGR
        bgr = raw[:, :, :3][:, :, ::-1]
        return bgr.copy()

    else:
        return image

def is_native_ocr_installed(lang_code: str = "") -> bool:
    """Check if OCR is available or not. Usage: is_native_ocr_installed("en-US")"""
    if sys.platform == "win32":
        ps_command = (
            "Get-WindowsCapability -Online | "
            f"Where-Object {{ $_.Name -Like 'Language.OCR*{lang_code}*' }} | "
            "Select-Object Name, State | "
            "ConvertTo-Json"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_command],
            capture_output=True,
            text=True,
        )
        # Returns False if not run as Admin or if the command fails
        if result.returncode != 0 or not result.stdout.strip():
            return False

        data = json.loads(result.stdout)
        if isinstance(data, dict):
            data = [data]
        # Returns True if at least one matching capability has State == "Installed" (or 2)
        return any(str(item.get("State")) in ("2", "Installed") for item in data)

    elif sys.platform == "darwin":
        uid = os.getuid()
        service = f"gui/{uid}/com.apple.mediaanalysisd"
        # Check if the service is loaded/registered in launchd
        result = subprocess.run(
            ["launchctl", "print", service],
            capture_output=True,
            text=True
        )
        if result.returncode != 0:
            return False

        # Double-check it isn't explicitly flagged as disabled in the service state
        output = result.stdout.lower()
        if "state = disabled" in output or "disabled = true" in output:
            return False

        return True

    else:
        return False

# Main GUI
class MainGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.geometry("670x670")
        self.title("Solar Automate Main Menu")
        # Ahk2Py
        self.ahk_converter = Ahk2Py(self)
        self.ahk_editor = AhkEditor(self)
        self.window_spy = WindowSpy(self)
        # Other Settings
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook.Tab", padding=(0, 0, 0, 0))
        self.dark_detect = darkdetect.theme()
        if self.dark_detect == "Dark":
            self.background_color = "#181818"
            self.foreground_color = "#777777"
            self.text_color = "white"
        else:
            self.background_color = "white"
            self.foreground_color = "#777777"
            self.text_color = "black"
        # Check for OCR
        # self.ocr_check = is_native_ocr_installed("en-US")
        # if self.ocr_check == False:
        #     messagebox.showerror("OCR not found", "Tesseract is not installed on your computer. Please install Tesseract.")
        # TTK Notebook/TabView
        notebook = ttk.Notebook(self)
        notebook.place(x=10, y=5, width=650, height=650)
        self.overview_tab = ttk.Frame(notebook)
        self.compatibility_tab = ttk.Frame(notebook)
        notebook.add(self.overview_tab, text="Overview")
        notebook.add(self.compatibility_tab, text="Compatibility")
        # Build Tabs
        self.build_overview_tab()
        self.build_compatibility_tab()
        self.update_style()
    # Update Style
    def update_style(self):
        style = ttk.Style()
        style.configure("Emoji.TButton", font=("Segoe UI Emoji", 14), padding=10)
        style.configure("TNotebook", background=self.background_color)
        style.configure("TFrame", background=self.background_color, foreground=self.text_color)
        style.configure("TNotebook.Tab", background=self.background_color, foreground=self.text_color)
        style.map("TNotebook.Tab", background=[("selected", self.background_color), ("active", self.background_color)],
                foreground=[("selected", self.text_color), ("active", self.text_color)])
        style.configure("TCheckbutton", background=self.background_color, foreground=self.text_color)
        style.map("TCheckbutton", background=[("active", self.background_color)],
                foreground=[("active", self.text_color)])
        style.configure("TLabelframe",
                        background=self.background_color,
                        foreground=self.text_color,
                        bordercolor=self.text_color,
                        lightcolor=self.text_color,
                        darkcolor=self.text_color,
                        relief="solid",
                        borderwidth=1)
        style.configure("TLabelframe.Label",
                        background=self.background_color,
                        foreground=self.text_color)
        style.configure("Bordered.TFrame",
                        background=self.background_color,
                        bordercolor=self.text_color,   # black outline
                        lightcolor=self.text_color,
                        darkcolor=self.text_color,
                        relief="solid",
                        borderwidth=1)

    def build_overview_tab(self):
        tk.Label(self.overview_tab, text="Overview", font=("Segoe UI", 9, "bold")).place(x=10, y=10) # Compatibility Options 
        file_management = ttk.LabelFrame(self.overview_tab, text="File Management")
        file_management.place(x=10, y=30, width=300, height=150)
        tk.Button(file_management, text="Open AHK file", command=self.open_ahk).place(x=20, y=25, width=200)
        ahk_tools = ttk.LabelFrame(self.overview_tab, text="AHK Tools")
        ahk_tools.place(x=320, y=30, width=300, height=150)
        tk.Button(ahk_tools, text="AHK Visual Editor", command=self.ahk_editor.show).place(x=20, y=25, width=200)
        tk.Button(ahk_tools, text="AHK To Python", command=self.ahk_converter.show).place(x=20, y=60, width=200)
        tk.Button(ahk_tools, text="Window Spy", command=self.window_spy.show).place(x=20, y=95, width=200)
        # Solar Automate Links 
        solar_links = ttk.LabelFrame(self.overview_tab, text="Solar Automate Links")
        solar_links.place(x=10, y=190, width=300, height=120)
        tk.Button(solar_links, text="Join Solar Automate Discord", command=lambda: open_link("https://discord.com/invite/aMZY8yrF8r")
        ).place(x=20, y=25, width=240)
        tk.Button(solar_links, text="Upcoming Features", command=lambda: open_link("https://docs.google.com/document/d/1WwWWMR-eN-R-GO42IioToHpWTgiXkLoiNE_4NeE-GsU/")
        ).place(x=20, y=60, width=240)
        # AutoHotKey Links
        ahk_links = ttk.LabelFrame(self.overview_tab, text="AutoHotKey Links")
        ahk_links.place(x=320, y=190, width=300, height=120)
        tk.Button(ahk_links, text="Using the Program", command=lambda: open_link("https://www.autohotkey.com/docs/v2/Program.htm")
        ).place(x=20, y=25, width=240)
        tk.Button(ahk_links, text="How to Write Hotkeys", command=lambda: open_link("https://www.autohotkey.com/docs/v2/howto/WriteHotkeys.htm")
        ).place(x=20, y=60, width=240)
        # More AHK Documentation
        ahk_docs = ttk.LabelFrame(self.overview_tab, text="AutoHotKey Documentation")
        ahk_docs.place(x=10, y=320, width=610, height=150)
        tk.Button(ahk_docs, text="How to Send Keystrokes", command=lambda: open_link("https://www.autohotkey.com/docs/v2/howto/SendKeys.htm")
        ).place(x=20, y=25, width=240)
        tk.Button(ahk_docs, text="How to Run Programs", command=lambda: open_link("https://www.autohotkey.com/docs/v2/howto/RunPrograms.htm")
        ).place(x=320, y=25, width=240)
        tk.Button(ahk_docs, text="How to Manage Windows", command=lambda: open_link("https://www.autohotkey.com/docs/v2/howto/ManageWindows.htm")
        ).place(x=20, y=60, width=240)
        tk.Button(ahk_docs, text="Quick Reference", command=lambda: open_link("https://www.autohotkey.com/docs/v2/")
        ).place(x=320, y=60, width=240)
        # Help Files
        help_files = ttk.LabelFrame(self.overview_tab, text="Help")
        help_files.place(x=10, y=480, width=610, height=55)
        tk.Button(
            help_files,
            text="Help Files",
            command=lambda: open_link("https://www.autohotkey.com/docs/v1/")
        ).place(x=20, y=10, width=240)
    def build_compatibility_tab(self):
        tk.Label(self.compatibility_tab, text="Compatibility", font=("Segoe UI", 9, "bold")).place(x=10, y=10) # Compatibility Options 
        compatibility_options = ttk.LabelFrame(self.compatibility_tab, text="AHK Tools")
        compatibility_options.place(x=10, y=30, width=610, height=150)
        tk.Label(compatibility_options, text="$ in hotkeys").place(x=20, y=25)
        combo_var = tk.StringVar()
        combobox = ttk.Combobox(compatibility_options, state="readonly", values=("Allow", "Forbid"), textvariable=combo_var)
        combobox.place(x=160, y=25, width=100)
        tk.Label(compatibility_options, text="Allow =").place(x=20, y=55)
        combo_var = tk.StringVar()
        combobox2 = ttk.Combobox(compatibility_options, state="readonly", values=("Allow", "Forbid"), textvariable=combo_var)
        combobox2.place(x=160, y=55, width=100)
    def open_ahk(self):
        chosen_path = filedialog.askopenfilename(
            title="Open AHK",
            initialdir=".",
            filetypes=[
                ("AutoHotKey Script", "*.ahk"),
                ("Everything", "*.*")
            ],
        )

        if not chosen_path:
            return

        if sys.platform == "win32":
            # Wrap script path in quotes to prevent compilation issues
            args = [sys.executable, f'"{sys.argv[0]}"', chosen_path] + sys.argv[1:]
            os.execv(sys.executable, args)
        else:
            # Do not quote paths on macOS/Linux
            args = [sys.executable, sys.argv[0], chosen_path] + sys.argv[1:]
            os.execv(sys.executable, args)
# AHK Editor
class AhkEditor:
    def __init__(self, master):
        self.master = master
        self.window = tk.Toplevel(self.master)
        self.window.title("Script Editor")
        self.window.geometry("800x550")
        self.window.protocol("WM_DELETE_WINDOW", self.hide)
        # Other Settings
        self.editor_font = "Consolas" if sys.platform == "win32" else "Menlo"
        # Single-editor state
        self.editor = None
        self.editor_frame = None
        self.editor_path = None
        self.editor_encoding = "UTF-8 with BOM"
        self.editor_title = "Untitled"
        self.editor_hscroll = None
        self._zoom_size = 11
        self._word_wrap_var = tk.BooleanVar(value=True)
        # Recording State
        self.recording = False
        self.start_time = 0
        self.actions = []
        # Start Global Keyboard Listener
        self.keyboard_listener = None
        try:
            self.keyboard_listener = keyboard.Listener(
                on_press=self.on_press,
                on_release=self.on_release
            )
            self.keyboard_listener.daemon = True
            self.keyboard_listener.start()
        except Exception as e:
            print(f"Keyboard listener error: {e}")
        # Start Global Mouse Listener
        self.mouse_listener = None
        try:
            self.mouse_listener = mouse.Listener(
                on_move=self.on_move,
                on_click=self.on_click,
                on_scroll=self.on_scroll
            )
            self.mouse_listener.daemon = True
            self.mouse_listener.start()
        except Exception as e:
            print(f"Mouse listener error: {e}")
        # Other Controls
        self.build_main_content()
        self.build_menu()
        self.hide()
    # Show / hide
    def show(self):
        self.window.deiconify()
    def hide(self):
        self.window.withdraw()
    # Layout
    def build_main_content(self):
        # Find bar (hidden by default). Created but not packed until needed.
        self.find_bar = tk.Frame(self.window)
        # Do not force a fixed height; let the contents determine it
        # so the replace row can appear without clipping.
        # self.find_bar.pack_propagate(False)
        # self.find_bar.config(height=50)
        # Single editor frame fills the area.
        self.editor_frame = ttk.Frame(self.window)
        self.editor_frame.pack(side="top", fill="both", expand=True, padx=10, pady=5)
        # Status bar at the bottom: zoom amount and encoding.
        self.status_bar = tk.Frame(self.window, relief="sunken", bd=1)
        self.status_bar.pack(side="bottom", fill="x", padx=10, pady=(0, 5))
        self.zoom_label = tk.Label(self.status_bar, text="Zoom: 100%", anchor="w", padx=8)
        self.zoom_label.pack(side="left")
        self.encoding_label = tk.Label(self.status_bar, text="UTF-8 with BOM", anchor="e", padx=8)
        self.encoding_label.pack(side="right")
        self.build_find_bar()
        # Ensure find bar starts hidden.
        self.find_bar.pack_forget()
        self._create_editor()
        self._update_status_bar()
    def build_find_bar(self):
        # ---- Row 1: toggle, find entry, find next/prev, close ----
        find_row = tk.Frame(self.find_bar)
        find_row.pack(side="top", fill="x")
        self.toggle_replace_button = tk.Button(
            find_row, text="^", width=2, command=self.toggle_replace_row
        )
        self.toggle_replace_button.pack(side="left", padx=(0, 5))
        # Close / nav buttons packed first from the right so the entry
        # can expand into whatever space is left.
        self.find_close_button = tk.Button(
            find_row, text="x", width=2, command=self.hide_find_bar
        )
        self.find_close_button.pack(side="right", padx=(5, 0))
        self.find_previous_button = tk.Button(
            find_row, text="↑", width=2, command=self.find_previous
        )
        self.find_previous_button.pack(side="right")
        self.find_next_button = tk.Button(
            find_row, text="↓", width=2, command=self.find_next
        )
        self.find_next_button.pack(side="right")
        # Entry stretches to fill the gap between the buttons.
        self.find_entry = tk.Entry(find_row)
        self.find_entry.pack(side="left", fill="x", expand=True, padx=5)
        self.find_entry.bind("<Return>", lambda e: self.find_next())
        self.find_entry.bind("<Escape>", lambda e: self.hide_find_bar())
        # ---- Row 2: replace entry, replace, replace all ----
        self.replace_row = tk.Frame(self.find_bar)
        # Start hidden; shown only when Replace is requested or toggled.
        # self.replace_row.pack(side="top", fill="x", pady=(5, 0))
        # Spacer so the entry lines up with the find entry above it
        # (accounts for the toggle button + its padding).
        tk.Frame(self.replace_row, width=25).pack(side="left")
        self.replace_all_button = tk.Button(
            self.replace_row, text="Replace All", command=self.replace_all
        )
        self.replace_all_button.pack(side="right", padx=(5, 0))
        self.replace_button = tk.Button(
            self.replace_row, text="Replace", command=self.do_replace
        )
        self.replace_button.pack(side="right", padx=(5, 0))
        self.replace_entry = tk.Entry(self.replace_row)
        self.replace_entry.pack(side="left", fill="x", expand=True, padx=5)
        self.replace_entry.bind("<Return>", lambda e: self.do_replace())
    def _create_editor(self):
        """Create the single editor widget inside editor_frame."""
        # Vertical scrollbar (always present).
        vscroll = ttk.Scrollbar(self.editor_frame, orient="vertical")
        vscroll.pack(side="right", fill="y")
        # Horizontal scrollbar (shown only when word wrap is disabled).
        hscroll = ttk.Scrollbar(self.editor_frame, orient="horizontal")
        wrap_mode = tk.WORD if self._word_wrap_var.get() else tk.NONE
        editor = tk.Text(
            self.editor_frame,
            wrap=wrap_mode,
            yscrollcommand=vscroll.set,
            xscrollcommand=hscroll.set,
            bd=0,
            highlightthickness=0,
            relief="flat",
            undo=True,
            autoseparators=True,
            maxundo=-1,
        )
        editor.configure(font=(self.editor_font, self._zoom_size))
        vscroll.config(command=editor.yview)
        hscroll.config(command=editor.xview)
        if wrap_mode == tk.NONE:
            hscroll.pack(side="bottom", fill="x")
        editor.pack(side="left", fill="both", expand=True)
        self.editor = editor
        self.editor_hscroll = hscroll
        self.editor_path = None
        self.editor_encoding = "UTF-8 with BOM"
        self.editor_title = "Untitled"
        self._update_window_title()
        editor.focus_set()
    def _update_window_title(self):
        title = self.editor_title or "Untitled"
        self.window.title(f"Script Editor - {title}")
    # Compatibility helpers (single editor)
    def current_tab(self):
        """Return a dict describing the single editor (for remaining callers)."""
        if self.editor is None:
            return None

        return {

            "editor": self.editor,
            "path": self.editor_path,
            "title": self.editor_title,
            "encoding": self.editor_encoding,
            "hscroll": self.editor_hscroll,
        }
    @property
    def text_editor(self):
        """The single Text widget."""
        return self.editor

    def _set_tab_title(self, tab, title):
        self.editor_title = title
        self._update_window_title()
    # Menu
    def build_menu(self):
        menubar = tk.Menu(self.window)
        # ---------------- File ----------------
        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(label="New", command=self.new_file)
        file_menu.add_command(label="New window", command=self.new_window)
        file_menu.add_command(label="Open", command=self.open_file)
        file_menu.add_command(label="Open Recent", state="disabled")  # placeholder
        file_menu.add_separator()
        file_menu.add_command(label="Save", command=self.save_file)
        file_menu.add_command(label="Save as", command=self.save_file_as)
        file_menu.add_separator()
        file_menu.add_command(label="Start Recording", command=self.start_recording)
        file_menu.add_command(label="Stop Recording", command=self.stop_recording)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.hide)
        menubar.add_cascade(label="File", menu=file_menu)
        # ---------------- Edit ----------------
        edit_menu = tk.Menu(menubar, tearoff=False)
        edit_menu.add_command(label="Undo", command=self._undo)
        edit_menu.add_command(label="Redo", command=self._redo)
        edit_menu.add_separator()
        edit_menu.add_command(label="Cut", command=self._cut)
        edit_menu.add_command(label="Copy", command=self._copy)
        edit_menu.add_command(label="Paste", command=self._paste)
        edit_menu.add_command(label="Delete", command=self._delete)
        edit_menu.add_separator()
        edit_menu.add_command(label="Find", command=self.find_text)
        edit_menu.add_command(label="Find Next", command=self.find_next)
        edit_menu.add_command(label="Find Previous", command=self.find_previous)
        edit_menu.add_command(label="Replace", command=self.find_and_replace)
        edit_menu.add_separator()
        edit_menu.add_command(label="Select All", command=self._select_all)
        edit_menu.add_command(label="Advanced Settings", state="disabled")  # placeholder
        menubar.add_cascade(label="Edit", menu=edit_menu)
        # ---------------- View ----------------
        view_menu = tk.Menu(menubar, tearoff=False)
        view_menu.add_command(label="Zoom In", command=self.zoom_in)
        view_menu.add_command(label="Zoom Out", command=self.zoom_out)
        view_menu.add_command(label="Reset Zoom", command=self.reset_zoom)
        view_menu.add_separator()
        view_menu.add_checkbutton(label="Word Wrap", variable=self._word_wrap_var, command=self.toggle_word_wrap)
        menubar.add_cascade(label="View", menu=view_menu)
        # ---------------- Window ----------------
        window_menu = tk.Menu(menubar, tearoff=False)
        window_menu.add_command(label="New Window", command=self.new_window)
        menubar.add_cascade(label="Window", menu=window_menu)
        # ---------------- Help ----------------
        help_menu = tk.Menu(menubar, tearoff=False)
        help_menu.add_command(label="About", command=self._show_about)
        menubar.add_cascade(label="Help", menu=help_menu)
        self.window.config(menu=menubar)
    # File actions
    def new_file(self):
        """Clear the single editor for a new document."""
        if self.editor is None:
            return

        content = self.editor.get("1.0", "end-1c")
        if content.strip():
            if not messagebox.askyesno("New", "Discard current contents?", parent=self.window):
                return

        self.editor.delete("1.0", "end")
        self.editor_path = None
        self.editor_encoding = "UTF-8 with BOM"
        self.editor_title = "Untitled"
        self._update_window_title()
        self._update_status_bar()
        self.editor.focus_set()
    def new_window(self):
        # Opens another independent editor window on the same master.
        AhkEditor(self.master)
    def open_file(self):
        file_path = filedialog.askopenfilename(
            parent=self.window,
            title="Open AutoHotKey Script",
            filetypes=[("AutoHotKey Scripts", "*.ahk"), ("Text Files", "*.txt"), ("All Files", "*.*")],
        )
        if not file_path:
            return

        try:
            with open(file_path, "r", encoding="utf-8-sig") as file:
                content = file.read()
            encoding = "UTF-8 with BOM"
        except UnicodeDecodeError:
            try:
                with open(file_path, "r", encoding="cp1252") as file:
                    content = file.read()
                encoding = "CP1252"
            except Exception as e:
                messagebox.showerror("Open File", f"Could not open the file:\n\n{e}", parent=self.window)
                return

        except Exception as e:
            messagebox.showerror("Open File", f"Could not open the file:\n\n{e}", parent=self.window)
            return

        if self.editor is None:
            return

        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", content)
        self.editor_path = file_path
        self.editor_encoding = encoding
        self.editor_title = os.path.basename(file_path)
        self._update_window_title()
        self._update_status_bar()
        self.editor.focus_set()
    def _save_tab(self, tab, force_dialog=False):
        """Save the single editor. Returns True on success."""
        file_path = self.editor_path
        if not file_path or force_dialog:
            file_path = filedialog.asksaveasfilename(
                parent=self.window,
                title="Save AutoHotKey Script",
                defaultextension=".ahk",
                filetypes=[("AutoHotKey Scripts", "*.ahk"), ("Text Files", "*.txt"), ("All Files", "*.*")],
            )
            if not file_path:
                return False

        try:
            content = self.editor.get("1.0", "end-1c")
            with open(file_path, "w", encoding="utf-8-sig") as file:
                file.write(content)
        except Exception as e:
            messagebox.showerror("Save File", f"Could not save the file:\n\n{e}", parent=self.window)
            return False

        self.editor_path = file_path
        self.editor_title = os.path.basename(file_path)
        self.editor_encoding = "UTF-8 with BOM"
        self._update_window_title()
        self._update_status_bar()
        return True

    def save_file(self):
        if self.editor is not None:
            self._save_tab(None)
    def save_file_as(self):
        if self.editor is not None:
            self._save_tab(None, force_dialog=True)
    # Find / Replace bar
    def show_find_bar(self, replace=False):
        """Show the find bar (optionally with the replace row visible)."""
        if not self.find_bar.winfo_ismapped():
            self.find_bar.pack(side="top", fill="x", padx=10, pady=(5, 0), before=self.editor_frame)
        if replace:
            if not self.replace_row.winfo_ismapped():
                self.replace_row.pack(side="top", fill="x", pady=(5, 0))
            self.toggle_replace_button.config(text="v")
        else:
            self.replace_row.pack_forget()
            self.toggle_replace_button.config(text="^")
        self.find_entry.focus_set()
        self.find_entry.selection_range(0, tk.END)
        self.find_entry.icursor(tk.END)
    def hide_find_bar(self):
        self.find_bar.pack_forget()
        # Return focus to the editor if possible.
        e = self.text_editor
        if e:
            e.focus_set()
    def toggle_replace_row(self):
        if self.replace_row.winfo_ismapped():
            self.replace_row.pack_forget()
            self.toggle_replace_button.config(text="^")
        else:
            self.replace_row.pack(side="top", fill="x", pady=(5, 0))
            self.toggle_replace_button.config(text="v")
            self.replace_entry.focus_set()
    def find_next(self, event=None):
        editor = self.text_editor
        if not editor:
            return "break"

        query = self.find_entry.get()
        if not query:
            return "break"

        start = editor.index("insert")
        # Search forward from the current insert position.
        pos = editor.search(query, start, stopindex="end", nocase=True)
        if not pos:
            # Wrap around.
            pos = editor.search(query, "1.0", stopindex=start, nocase=True)
        if pos:
            end = f"{pos}+{len(query)}c"
            editor.tag_remove("sel", "1.0", "end")
            editor.tag_add("sel", pos, end)
            editor.mark_set("insert", end)
            editor.see(pos)
            editor.focus_set()
        else:
            messagebox.showinfo("Find", f"Cannot find \"{query}\"", parent=self.window)
        return "break"

    def find_previous(self, event=None):
        editor = self.text_editor
        if not editor:
            return "break"

        query = self.find_entry.get()
        if not query:
            return "break"

        start = editor.index("insert")
        # Search backward.
        pos = editor.search(query, start, stopindex="1.0", backwards=True, nocase=True)
        if not pos:
            # Wrap around.
            pos = editor.search(query, "end", stopindex=start, backwards=True, nocase=True)
        if pos:
            end = f"{pos}+{len(query)}c"
            editor.tag_remove("sel", "1.0", "end")
            editor.tag_add("sel", pos, end)
            editor.mark_set("insert", pos)
            editor.see(pos)
            editor.focus_set()
        else:
            messagebox.showinfo("Find", f"Cannot find \"{query}\"", parent=self.window)
        return "break"

    def do_replace(self, event=None):
        editor = self.text_editor
        if not editor:
            return

        query = self.find_entry.get()
        replacement = self.replace_entry.get()
        if not query:
            return

        # If the current selection matches the query, replace it.
        try:
            sel_start = editor.index("sel.first")
            sel_end = editor.index("sel.last")
            selected = editor.get(sel_start, sel_end)
            if selected.lower() == query.lower():  # nocase match
                editor.delete(sel_start, sel_end)
                editor.insert(sel_start, replacement)
                # Move insert after the replacement so find_next continues.
                editor.mark_set("insert", f"{sel_start}+{len(replacement)}c")
        except tk.TclError:
            pass  # no selection

        # Always advance to the next match.
        self.find_next()
    def replace_all(self):
        editor = self.text_editor
        if not editor:
            return

        query = self.find_entry.get()
        replacement = self.replace_entry.get()
        if not query:
            return

        content = editor.get("1.0", "end-1c")
        # Case-insensitive replace all.
        import re
        pattern = re.compile(re.escape(query), re.IGNORECASE)
        new_content, count = pattern.subn(replacement, content)
        if count:
            editor.delete("1.0", "end")
            editor.insert("1.0", new_content)
            messagebox.showinfo("Replace All", f"Replaced {count} occurrence(s).", parent=self.window)
        else:
            messagebox.showinfo("Replace All", f"Cannot find \"{query}\"", parent=self.window)
    # Edit menu actions for Find / Replace
    def find_text(self):
        self.show_find_bar(replace=False)
    def find_and_replace(self):
        self.show_find_bar(replace=True)
    def _undo(self):
        e = self.text_editor
        if e:
            try:
                e.edit_undo()
            except tk.TclError:
                pass

    def _redo(self):
        e = self.text_editor
        if e:
            try:
                e.edit_redo()
            except tk.TclError:
                pass

    def _cut(self):
        e = self.text_editor
        if e:
            e.event_generate("<<Cut>>")
    def _copy(self):
        e = self.text_editor
        if e:
            e.event_generate("<<Copy>>")
    def _paste(self):
        e = self.text_editor
        if e:
            e.event_generate("<<Paste>>")
    def _delete(self):
        e = self.text_editor
        if e:
            if e.tag_ranges("sel"):
                e.delete("sel.first", "sel.last")
    def _select_all(self):
        e = self.text_editor
        if e:
            e.tag_add("sel", "1.0", "end-1c")
            e.mark_set("insert", "1.0")
            e.see("insert")
    # View actions
    def toggle_word_wrap(self):
        wrap = tk.WORD if self._word_wrap_var.get() else tk.NONE
        if self.editor is None:
            return

        self.editor.configure(wrap=wrap)
        hscroll = self.editor_hscroll
        if hscroll is None:
            return

        if wrap == tk.NONE:
            if not hscroll.winfo_ismapped():
                hscroll.pack(side="bottom", fill="x", before=self.editor)
        else:
            hscroll.pack_forget()
    def _apply_font_size(self):
        if self.editor is not None:
            self.editor.configure(font=(self.editor_font, self._zoom_size))
        self._update_status_bar()
    def _update_status_bar(self):
        """Refresh the zoom and encoding labels in the status bar."""
        if not hasattr(self, "zoom_label"):
            return

        # Zoom as a percentage of the default 11pt size.
        pct = int(round(self._zoom_size / 11 * 100))
        self.zoom_label.config(text=f"Zoom: {pct}%")
        self.encoding_label.config(text=self.editor_encoding or "UTF-8 with BOM")
    def zoom_in(self):
        if self._zoom_size < 48:
            self._zoom_size += 1
            self._apply_font_size()
    def zoom_out(self):
        if self._zoom_size > 6:
            self._zoom_size -= 1
            self._apply_font_size()
    def reset_zoom(self):
        self._zoom_size = 11
        self._apply_font_size()
    def _show_about(self):
        messagebox.showinfo("About", "AutoHotKey Script Editor\nA lightweight tkinter-based editor.", parent=self.window)
    def start_recording(self):
        self.recording = True
        self.start_time = time.perf_counter()
        self.actions = []
        self.actions.append("CoordMode, ToolTip, Screen")
        self.actions.append("CoordMode, Pixel, Screen")
        self.actions.append("CoordMode, Mouse, Screen")
    def stop_recording(self):
        self.recording = False
        self.start_time = 0
        if self.actions:
            self._insert_recorded_actions(self.actions)
        self.actions = []
    def _insert_recorded_actions(self, actions):
        """Insert a completed recording into the Text widget."""
        if not actions:
            return

        current_text = self.text_editor.get("1.0", "end-1c")
        if current_text.strip():
            self.text_editor.insert("end-1c", "\n")
        self.text_editor.insert("end-1c", "\n".join(actions))
        self.text_editor.see("end")
        self.text_editor.focus_set()
    def on_press(self, key):
        if not self.recording:
            return

        current_time = time.perf_counter()
        elapsed_time = current_time - self.start_time
        self.start_time = time.perf_counter()
        self.actions.append(f"Sleep, {int(elapsed_time * 1000)}")
        self.actions.append(f"Send, {key} down")
    def on_release(self, key):
        if not self.recording:
            return

        current_time = time.perf_counter()
        elapsed_time = current_time - self.start_time
        self.start_time = time.perf_counter()
        self.actions.append(f"Sleep, {int(elapsed_time * 1000)}")
        self.actions.append(f"Send, {key} up")
    def on_move(self, x, y):
        if not self.recording:
            return

        current_time = time.perf_counter()
        elapsed_time = current_time - self.start_time
        if int(elapsed_time * 1000) < 30:
            return

        self.start_time = time.perf_counter()
        self.actions.append(f"Sleep, {int(elapsed_time * 1000)}")
        self.actions.append(f"MouseMove, {x}, {y}, 1")
    def on_click(self, x, y, button, pressed):
        if not self.recording:
            return

        current_time = time.perf_counter()
        elapsed_time = current_time - self.start_time
        self.start_time = time.perf_counter()
        button_name = str(button).replace("Button.", "").lower()
        button_map = {
            "left": "Left",
            "right": "Right",
            "middle": "Middle",
        }
        ahk_button = button_map.get(button_name)
        if ahk_button is None:
            return

        self.actions.append(f"Sleep, {int(elapsed_time * 1000)}")
        self.actions.append(f"Click, {x}, {y}, {'Down' if pressed else 'Up'}, {ahk_button}")
    def on_scroll(self, x, y, dx, dy):
        """Record mouse-wheel events."""
        if not self.recording:
            return

        current_time = time.perf_counter()
        elapsed_time = current_time - self.start_time
        self.start_time = time.perf_counter()
        # Ahk-Compatible Wheel Commands.
        self.actions.append(f"Sleep, {int(elapsed_time * 1000)}")
        if dy > 0:
            action = "Send, {WheelUp}"
        elif dy < 0:
            action = "Send, {WheelDown}"
        else:
            return

        self.actions.append(action)
# AHK to Python converter
class Ahk2Py:
    def __init__(self, master):
        self.master = master
        self.window = tk.Toplevel(self.master)
        self.window.title("Ahk2Py")
        self.window.geometry("500x400")
        self.window.protocol("WM_DELETE_WINDOW", self.hide)
        self.build_main_content()
        self.hide()
    def show(self):
        self.window.deiconify()
    def hide(self):
        self.window.withdraw()
    def build_main_content(self):
        tk.Label(self.window, text="Overview", font=("Segoe UI", 9, "bold")).place(x=10, y=10)
# AHK's Window Spy
class WindowSpy:
    def __init__(self, master):
        self.master = master
        self.window = tk.Toplevel(self.master)
        self.window.title("Window Spy")
        self.window.geometry("420x720")
        self.window.minsize(360, 560)
        self.window.protocol("WM_DELETE_WINDOW", self.hide)
        try:
            self.window.attributes("-topmost", True)
        except Exception:
            pass

        self.follow_mouse = tk.BooleanVar(value=True)
        self.slow_title_match = tk.BooleanVar(value=False)
        self.frozen = False
        self.update_job = None
        self._last_hwnd = 0
        self.build_main_content()
        self.hide()
    def show(self):
        self.window.deiconify()
        self.window.lift()
        if self.update_job is None:
            self.schedule_update()
    def hide(self):
        if self.update_job is not None:
            try:
                self.window.after_cancel(self.update_job)
            except Exception:
                pass

            self.update_job = None
        self.window.withdraw()
    def build_main_content(self):
        root = ttk.Frame(self.window, padding=6)
        root.pack(fill="both", expand=True)
        # --- Window Title, Class and Process ---
        win_frame = ttk.LabelFrame(root, text="Window Title, Class and Process:", padding=4)
        win_frame.pack(fill="x", pady=(0, 6))
        top_row = ttk.Frame(win_frame)
        top_row.pack(fill="x")
        ttk.Checkbutton(
            top_row, text="Follow Mouse", variable=self.follow_mouse
        ).pack(side="right")
        self.win_text = tk.Text(
            win_frame, height=6, wrap="word", font=("Consolas", 9),
            relief="sunken", borderwidth=1
        )
        self.win_text.pack(fill="both", expand=True, pady=(4, 0))
        self._make_readonly(self.win_text)
        # --- Mouse Position ---
        mouse_frame = ttk.LabelFrame(root, text="Mouse Position:", padding=4)
        mouse_frame.pack(fill="x", pady=(0, 6))
        self.mouse_text = self._make_readonly_text(mouse_frame, height=4)
        # --- Control Under Mouse Position ---
        ctrl_frame = ttk.LabelFrame(root, text="Control Under Mouse Position:", padding=4)
        ctrl_frame.pack(fill="x", pady=(0, 6))
        self.ctrl_text = self._make_readonly_text(ctrl_frame, height=5)
        # --- Active Window Position ---
        active_frame = ttk.LabelFrame(root, text="Active Window Position:", padding=4)
        active_frame.pack(fill="x", pady=(0, 6))
        self.active_text = self._make_readonly_text(active_frame, height=3)
        # --- Status Bar Text ---
        status_frame = ttk.LabelFrame(root, text="Status Bar Text:", padding=4)
        status_frame.pack(fill="x", pady=(0, 6))
        self.status_text = self._make_readonly_text(status_frame, height=2)
        # --- Options ---
        opts = ttk.Frame(root)
        opts.pack(fill="x", pady=(0, 4))
        ttk.Checkbutton(
            opts, text="Slow TitleMatchMode", variable=self.slow_title_match
        ).pack(side="left")
        # --- Visible Text ---
        vis_frame = ttk.LabelFrame(root, text="Visible Text:", padding=4)
        vis_frame.pack(fill="both", expand=True, pady=(0, 4))
        self.visible_text = self._make_readonly_text(vis_frame, height=3)
        # --- All Text ---
        all_frame = ttk.LabelFrame(root, text="All Text:", padding=4)
        all_frame.pack(fill="both", expand=True, pady=(0, 4))
        self.all_text = self._make_readonly_text(all_frame, height=3)
        # --- Bottom note ---
        ttk.Label(
            root,
            text="(Hold Ctrl or Shift to suspend updates)",
            font=("Segoe UI", 8),
            foreground="#666666"
        ).pack(anchor="w")
    def _make_readonly_text(self, parent, height=4):
        txt = tk.Text(
            parent, height=height, wrap="word", font=("Consolas", 9),
            relief="sunken", borderwidth=1
        )
        txt.pack(fill="both", expand=True)
        self._make_readonly(txt)
        return txt

    def _make_readonly(self, widget):
        """Allow selection and copy but block editing."""
        widget.bind("<Key>", lambda e: "break")
        widget.bind("<Button-1>", lambda e: None)  # allow selection
        widget.config(state="normal")
    def _set_text(self, widget, content):
        widget.config(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.mark_set("insert", "1.0")
        widget.see("1.0")
    def schedule_update(self):
        self.update_job = self.window.after(150, self.update_spy)
    def update_spy(self):
        if not self.window.winfo_exists() or not self.window.winfo_viewable():
            self.update_job = None
            return

        # Suspend updates while Ctrl or Shift is held
        if self._modifiers_held():
            self.schedule_update()
            return

        try:
            info = self._gather_info()
            self._render(info)
        except Exception:
            pass

        self.schedule_update()
    def _modifiers_held(self):
        if sys.platform == "win32":
            try:
                VK_SHIFT = 0x10
                VK_CONTROL = 0x11
                return bool(user32.GetAsyncKeyState(VK_SHIFT) & 0x8000) or bool(user32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
            except Exception:
                return False

        # Fallback: check via pynput (less reliable for "currently held")
        try:
            from pynput.keyboard import Key
            # We don't have a global listener here; approximate by checking recent state is hard.
            # For non-Windows, just never freeze automatically.
            return False

        except Exception:
            return False

    def _gather_info(self):
        if sys.platform == "win32":
            return self._gather_win32()

        elif sys.platform == "darwin":
            return self._gather_darwin()

        else:
            return self._gather_generic()

    def _gather_win32(self):
        if sys.platform != "win32":
            return {}

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        mx, my = pt.x, pt.y
        # Window under cursor (or active if not following mouse)
        if self.follow_mouse.get():
            hwnd = user32.WindowFromPoint(pt)
        else:
            hwnd = user32.GetForegroundWindow()
        if not hwnd:
            hwnd = user32.GetForegroundWindow()
        # Skip our own Spy window
        try:
            spy_hwnd = int(self.window.winfo_id())
            if hwnd == spy_hwnd:
                hwnd = self._last_hwnd or user32.GetForegroundWindow()
        except Exception:
            pass

        self._last_hwnd = hwnd
        # Window info
        title = self._get_window_text(hwnd)
        class_name = self._get_class_name(hwnd)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe = self._get_exe_from_pid(pid.value)
        # Rects
        win_rect = self._get_window_rect(hwnd)
        client_rect = self._get_client_rect(hwnd)
        # Client origin in screen coords
        client_origin = POINT()
        user32.ClientToScreen(hwnd, ctypes.byref(client_origin))
        # Mouse relative
        win_rel_x = mx - win_rect[0]
        win_rel_y = my - win_rect[1]
        client_rel_x = mx - client_origin.x
        client_rel_y = my - client_origin.y
        # Color at cursor
        color_hex = self._get_pixel_color(mx, my)
        # Control under mouse
        ctrl_hwnd = user32.RealChildWindowFromPoint(hwnd, pt) if hasattr(user32, "RealChildWindowFromPoint") else 0
        if not ctrl_hwnd or ctrl_hwnd == hwnd:
            ctrl_hwnd = user32.ChildWindowFromPoint(hwnd, pt)
        ctrl_info = ""
        if ctrl_hwnd and ctrl_hwnd != hwnd:
            ctrl_class = self._get_class_name(ctrl_hwnd)
            ctrl_text = self._get_window_text(ctrl_hwnd)
            # Rough ClassNN: just class for now (full NN requires enumeration)
            classnn = ctrl_class or "Unknown"
            ctrl_rect = self._get_window_rect(ctrl_hwnd)
            ctrl_client = self._get_client_rect(ctrl_hwnd)
            ctrl_info = (
                f"ClassNN:\t{classnn}\n"
                f"Text:\t{ctrl_text}\n"
                f"Screen:\tx: {ctrl_rect[0]}  y: {ctrl_rect[1]}  w: {ctrl_rect[2]-ctrl_rect[0]}  h: {ctrl_rect[3]-ctrl_rect[1]}\n"
                f"Client:\tx: {ctrl_client[0]}  y: {ctrl_client[1]}  w: {ctrl_client[2]}  h: {ctrl_client[3]}"
            )
        else:
            ctrl_info = "ClassNN:\t(none)\nText:\nScreen:\nClient:"
        # Active window position (foreground)
        fg = user32.GetForegroundWindow()
        fg_rect = self._get_window_rect(fg)
        fg_client = self._get_client_rect(fg)
        # Child texts
        visible, all_texts = self._enumerate_child_texts(hwnd)
        # Status bar (SB_GETTEXT on status bar controls is complex; leave empty for now)
        status_bar = ""
        return {

            "title": title,
            "class": class_name,
            "exe": exe,
            "pid": pid.value,
            "hwnd": hwnd,
            "mouse_screen": (mx, my),
            "mouse_window": (win_rel_x, win_rel_y),
            "mouse_client": (client_rel_x, client_rel_y),
            "color": color_hex,
            "control": ctrl_info,
            "active_screen": (fg_rect[0], fg_rect[1], fg_rect[2]-fg_rect[0], fg_rect[3]-fg_rect[1]),
            "active_client": (0, 0, fg_client[2], fg_client[3]),
            "status_bar": status_bar,
            "visible": visible,
            "all_text": all_texts,
        }
    def _get_window_text(self, hwnd):
        if sys.platform != "win32":
            return 0

        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""

        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value

    def _get_class_name(self, hwnd):
        if sys.platform != "win32":
            return 2

        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        return buf.value

    def _get_exe_from_pid(self, pid):
        if sys.platform != "win32":
            return ""

        if not pid:
            return ""

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return ""

        try:
            size = wintypes.DWORD(260)
            buf = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value) or ""

            return ""

        finally:
            kernel32.CloseHandle(handle)
    def _get_window_rect(self, hwnd):
        if sys.platform != "win32":
            return (0, 0, 0, 0)

        rect = wintypes.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return (rect.left, rect.top, rect.right, rect.bottom)

        return (0, 0, 0, 0)

    def _get_client_rect(self, hwnd):
        if sys.platform != "win32":
            return (0, 0, 0, 0)

        rect = wintypes.RECT()
        if user32.GetClientRect(hwnd, ctypes.byref(rect)):
            return (rect.left, rect.top, rect.right, rect.bottom)

        return (0, 0, 0, 0)

    def _get_pixel_color(self, x, y):
        if sys.platform != "win32":
            return

        hdc = user32.GetDC(0)
        try:
            color = user32.GetPixel(hdc, x, y)
            if color == 0xFFFFFFFF:
                return "N/A"

            r = color & 0xFF
            g = (color >> 8) & 0xFF
            b = (color >> 16) & 0xFF
            return f"{color:06X} (Red={r:X} Green={g:X} Blue={b:X})"

        finally:
            user32.ReleaseDC(0, hdc)
    def _enumerate_child_texts(self, parent_hwnd):
        if sys.platform != "win32":
            return

        visible = []
        all_texts = []
        def enum_proc(hwnd, _):
            text = self._get_window_text(hwnd)
            if text:
                all_texts.append(text)
                if user32.IsWindowVisible(hwnd):
                    visible.append(text)
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        user32.EnumChildWindows(parent_hwnd, WNDENUMPROC(enum_proc), 0)
        return "\n".join(visible[:50]), "\n".join(all_texts[:50])

    def _gather_darwin(self):
        # Basic macOS fallback using Quartz
        if sys.platform == "darwin":
            try:
                mouse_loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
                mx, my = int(mouse_loc.x), int(mouse_loc.y)
            except Exception:
                mx = my = 0
        else:
            mx = my = 0
        return {

            "title": "(macOS support limited)",
            "class": "",
            "exe": "",
            "pid": 0,
            "hwnd": 0,
            "mouse_screen": (mx, my),
            "mouse_window": (0, 0),
            "mouse_client": (0, 0),
            "color": "N/A",
            "control": "ClassNN:\t(n/a on macOS)\nText:\nScreen:\nClient:",
            "active_screen": (0, 0, 0, 0),
            "active_client": (0, 0, 0, 0),
            "status_bar": "",
            "visible": "",
            "all_text": "",
        }
    def _gather_generic(self):
        return {

            "title": "(Window Spy is best on Windows)",
            "class": "",
            "exe": "",
            "pid": 0,
            "hwnd": 0,
            "mouse_screen": (0, 0),
            "mouse_window": (0, 0),
            "mouse_client": (0, 0),
            "color": "N/A",
            "control": "",
            "active_screen": (0, 0, 0, 0),
            "active_client": (0, 0, 0, 0),
            "status_bar": "",
            "visible": "",
            "all_text": "",
        }
    def _render(self, info):
        win_lines = (
            f"{info['title']}\n"
            f"ahk_class {info['class']}\n"
            f"ahk_exe {info['exe']}\n"
            f"ahk_pid {info['pid']}\n"
            f"ahk_id {info['hwnd']}"
        )
        self._set_text(self.win_text, win_lines)
        mx, my = info["mouse_screen"]
        wx, wy = info["mouse_window"]
        cx, cy = info["mouse_client"]
        mouse_lines = (
            f"Screen:\t{mx}, {my}\n"
            f"Window:\t{wx}, {wy}\n"
            f"Client:\t{cx}, {cy} (default)\n"
            f"Color:\t{info['color']}"
        )
        self._set_text(self.mouse_text, mouse_lines)
        self._set_text(self.ctrl_text, info["control"])
        ax, ay, aw, ah = info["active_screen"]
        acx, acy, acw, ach = info["active_client"]
        active_lines = (
            f"Screen:\tx: {ax}  y: {ay}  w: {aw}  h: {ah}\n"
            f"Client:\tx: {acx}  y: {acy}  w: {acw}  h: {ach}"
        )
        self._set_text(self.active_text, active_lines)
        self._set_text(self.status_text, info["status_bar"] or "(none)")
        self._set_text(self.visible_text, info["visible"] or "(none)")
        self._set_text(self.all_text, info["all_text"] or "(none)")
# AHK playback
class Playback(tk.Tk):
    def __init__(self, playback_path):
        super().__init__()
        # 1. Window & Basic Geometry Setup
        script_full = os.path.abspath(playback_path)
        self.geometry("300x300")
        self.title(str(playback_path).replace(str(BASE_PATH), ""))
        try:
            style = ttk.Style()
            style.theme_use("clam")
            style.configure("TNotebook.Tab", padding=(0, 0, 0, 0))
        except Exception:
            pass

        # 2. File Loading & Script Parsing
        if IS_COMPILED == True:
            def open_document_handler(*args):
                # args is a tuple of str paths -> convert to list
                file_paths = list(args)
                # Only handle the first file (most common case), or loop if you
                # really want to process every dropped file:
                if file_paths:
                    playback_path = file_paths[0]
                    with open(playback_path, "r", encoding="utf-8-sig") as f:
                        self.script_text = f.read()
                    self.script = self.script_text.splitlines()
            self.createcommand("::tk::mac::OpenDocument", open_document_handler)
        else:
            with open(playback_path, "r", encoding="utf-8-sig") as f:
                self.script_text = f.read()
            self.script = self.script_text.splitlines()
        # 3. GUI State & Constants
        self.tabs = []
        self.tab_frames = []
        self.color = "Black"
        self.gui_color = "White"
        self.size = 9
        self.current_tab2 = self
        self.tab_offset_x = 0
        self.tab_offset_y = 0
        self.loop_end = 0
        self.key_delay = 100
        self.send_backend = "Event"
        self.use_click = ["LButton", "wheel"]
        # GetKeyState support state
        self._mac_ax_checked = False
        self._mac_ax_ok = False
        self._warned_keys = set()
        # GUI Registry Dictionaries
        self.gui_variables = {}
        self.gui_controls = {}
        self.gui_placements = {}
        self.gui_place_info = {}
        self.gui_objects = {}
        self.active_windows = {}
        # GUI Expansion & Performance Settings
        self.gui_expand = False
        self.gui_expansion_width = 300
        self.gui_expansion_height = 300
        self.scan_delay = 1
        self.font_bold = False
        # Save and Load Cache (optimization)
        self.load_cache = {}
        self.save_cache = []
        self.cached_file = ""
        # 4. Hotkey & Listener Setup
        # Unified Hotkey Registry: Normalized_Key -> Label_Name (Str) Or Body Lines (List)
        # Presence in the dict means the hotkey is enabled. Hotkey, ..., off deletes the entry.
        self.hotkeys = {}
        self._hotkey_threads = {}
        self._active_hotkey_modifiers = set()
        self.hotkey_listener = None  # Retained for compatibility (unused; unified key_listener is used)
        self._hotkey_listener_started = False
        self.max_hotkey_threads = 2  # AHK default
        # Start Unified Key Listener (Handles Both Recording Capture And Hotkey Dispatch)
        self.key_listener = KeyListener(on_press=self.on_key_press, on_release=self.on_key_release)
        self.key_listener.daemon = True
        self.key_listener.start()
        # 5. Environment & Built-in Variables
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        self.builtin_variables = {
            "A_ScreenWidth": screen_width,
            "A_ScreenHeight": screen_height,
            "A_ScreenDPI": self.get_screen_dpi(),
            "A_ScriptFullPath": script_full,
            "A_ScriptDir": os.path.dirname(script_full),
            "A_ScriptName": os.path.basename(script_full),
            "A_WorkingDir": os.getcwd(),
            "A_Space": " ",
            "A_Tab": "\t",
        }
        self.builtin_functions = {}
        self.functions_start = {}
        self.functions_end = {}
        self.labels_start = {}
        self.labels_end = {}
        self.local_variables = {}
        # Physical mouse button state tracked by our own Send/Click actions
        # (supplements OS queries; used as fallback and for Linux)
        self._mouse_buttons_down = set()
        self.skip_lines_start = []
        self.skip_lines_end = []
        self.flow = None
        # 6. Background Threads
        self.capture_frame = None
        self.capture_id = 0
        self.last_capture_id = self.capture_id
        if sys.platform == "darwin":
            self.capture_thread = threading.Thread(target=self.capture_loop_quartz, daemon=True)
        else:
            self.capture_thread = threading.Thread(target=self.capture_loop_mss, daemon=True)
        self.capture_thread.start()
        # 7. Script Compilation & Execution
        self.build_builtin_functions()
        self.find_functions()
        self.find_labels()
        for key, value in self.functions_start.items():
            self.skip_lines_start.append(value)
        for key, value in self.labels_start.items():
            self.skip_lines_start.append(value)
        for key, value in self.functions_end.items():
            self.skip_lines_end.append(value)
        for key, value in self.labels_end.items():
            self.skip_lines_end.append(value)
        # Main Execution & Window Loop
        self.execute_script(-1, len(self.script), _script=None, debug=False, skip_functions=True)
        self.mainloop()
    def execute_script(self, start_line, end_line, _script=None, debug=False, skip_functions=False):
        # Initialize Defaults
        if _script == None:
            _script = self.script
        # After a Loop runs, skip its body so this pass does not execute it again
        skip_until = -1
        # Convert start and end to integer
        start = int(start_line)
        end = int(end_line)
        # Skip functions counter
        skip_counter = 0
        last_skip_function_condition = False
        # Start Macro
        for line_count, current_line in enumerate(_script):
            if self.flow:
                break

            if line_count <= start or line_count <= skip_until:
                continue

            if line_count >= end:
                break

            processed_line = current_line.lower().lstrip()
            next_line = _script[line_count + 1] if line_count + 1 < len(_script) else ""
            if current_line.startswith(";") or current_line.strip() == "":
                continue

            flow = self._flow_command(processed_line)
            if flow:
                self.flow = flow
                break

            if skip_functions == True:
                if len(self.skip_lines_start) > 0:
                    skip_function_condition = int(self.skip_lines_start[skip_counter]) <= line_count <= int(self.skip_lines_end[skip_counter])
                    if skip_function_condition == False and last_skip_function_condition == True:
                        skip_counter += 1
                    if skip_function_condition:
                        time.sleep(0.001)
                        last_skip_function_condition = skip_function_condition
                        continue

            if debug == True:
                print("Processing: ", _script[line_count])
            # Hashtag commands
            if processed_line.startswith("#"):
                self._cmd_directives(current_line)
            # IfExist / IfNotExist — must precede the generic `if` handler.
            if processed_line.startswith("ifexist"):
                skip_until = self._cmd_ifexist(current_line, negate=False)
                if skip_until == -1:
                    # Condition true: run the body normally.
                    continue

                continue

            if processed_line.startswith("ifnotexist"):
                skip_until = self._cmd_ifexist(current_line, negate=True)
                if skip_until == -1:
                    continue

                continue

            # if (Condition)
            if_pattern = r'(?mi)^\s*if\s+(.+?)\s*$'
            is_if = re.match(if_pattern, current_line)
            if is_if:
                condition = is_if.group(1).strip()
                if condition.endswith("{"):
                    condition = condition[:-1].strip()
                result = self.evaluate_condition(condition, line_count)
                skip_until = self.cmd_if(line_count, result, _script)
                continue

            # Legacy if
            # if Condition
            if processed_line.startswith("if"):
                legacy_if_condition = current_line.lstrip("if").lstrip("(").rstrip(")")
                self.execute_script(line_count + 1, line_count + 1)
            # Loop, Files, Directory
            loop_files_pattern = r'(?mi)^\s*Loop\s*,\s*Files\s*,\s*(.*?)(?:\s*,\s*([^{]*?))?\s*\{'
            is_loop_files = re.match(loop_files_pattern, current_line)
            brace_next_line = False
            if not is_loop_files:
                is_loop_files = re.match(loop_files_pattern, f"{current_line} {next_line}")
                brace_next_line = bool(is_loop_files)
            if is_loop_files:
                file_pattern = is_loop_files.group(1).strip()
                mode = is_loop_files.group(2)
                skip_until = self.cmd_loop_files(line_count + brace_next_line, file_pattern, mode, _script)
                continue

            # Loop, Amount
            # Loop { ... } is infinite. Loop, N { ... } runs N times.
            # N may be a literal or a %Var% / identifier resolved at runtime.
            loop_pattern = r'(?mi)^\s*Loop(?:\s*,\s*(.+?))?\s*\{'
            is_loop = re.match(loop_pattern, current_line)
            if is_loop:
                raw_count = is_loop.group(1)
                if raw_count is None or str(raw_count).strip() == "":
                    loop_count = None
                else:
                    resolved = self.handle_variable(str(raw_count).strip(), line_count)
                    try:
                        loop_count = int(float(str(resolved).strip() or 0))
                    except (TypeError, ValueError):
                        loop_count = 0
                # cmd_loop already runs the body loop_count times (or until Break).
                # Jump past the matching } so the body is not run an extra time.
                skip_until = self.cmd_loop(line_count, loop_count, _script)
                continue

            # Loop, Read, FileName { ... }
            loop_read_pattern = r'(?mi)^\s*Loop\s*,\s*Read\s*,\s*([^{]+?)\s*\{'
            is_loop_read = re.match(loop_read_pattern, current_line)
            brace_next_line_read = False
            if not is_loop_read:
                is_loop_read = re.match(loop_read_pattern, f"{current_line} {next_line}")
                brace_next_line_read = bool(is_loop_read)
            if is_loop_read:
                file_path = is_loop_read.group(1).strip()
                skip_until = self.cmd_loop_read(line_count + brace_next_line_read, file_path, _script)
                continue

            # Loop, Parse, InputVar [, Delimiters, OmitChars] { ... }
            loop_parse_pattern = (
                r'(?mi)^\s*Loop\s*,\s*Parse\s*,\s*(.*?)\s*(?:,\s*(.*?))?\s*(?:,\s*(.*?))?\s*\{'
            )
            is_loop_parse = re.match(loop_parse_pattern, current_line)
            brace_next_line_parse = False
            if not is_loop_parse:
                is_loop_parse = re.match(loop_parse_pattern, f"{current_line} {next_line}")
                brace_next_line_parse = bool(is_loop_parse)
            if is_loop_parse:
                source = is_loop_parse.group(1).strip()
                delims = is_loop_parse.group(2)
                omit   = is_loop_parse.group(3)
                skip_until = self.cmd_loop_parse(
                    line_count + brace_next_line_parse, source, delims, omit, _script
                )
                continue

            # GoSub, LabelName
            if processed_line.startswith("gosub"):
                gosub = self.cmd_gosub(current_line)
                if gosub != 0:
                    messagebox.showerror(f"Error at line_count {line_count + 1}", f"Error at line_count {line_count + 1}\nMissing Label: {gosub}")
            # FunctionName(Parameters)
            function_pattern = r'(?mi)^\s*([A-Za-z_][A-Za-z0-9_]*)\s*\((.*?)\)\s*'
            is_function_call = re.match(function_pattern, current_line)
            if is_function_call:
                function_name = is_function_call.group(1)
                parameters = is_function_call.group(2)
                # print("Function:", function_name)
                # print("Parameters:", parameters)
                try:
                    start_line2 = self.functions_start[function_name]
                    end_line2 = self.functions_end[function_name]
                    self.execute_script(start_line2, end_line2)
                    if self.flow == "return":
                        self.flow = None
                except Exception as e:
                    if function_name in self.builtin_functions:
                        args = self.split_args(parameters)
                        result = self.builtin_functions[function_name](*args)
                    else:
                        print(traceback.format_exc())
                        messagebox.showerror(f"Error at line_count {line_count + 1}", f"Error at line_count {line_count + 1}\nMissing Function: {e}")
            # VariableName := Value
            # VariableName += Value
            # VariableName -= Value
            # VariableName *= Value
            # VariableName /= Value
            variable_assignment_pattern = (r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*' r'(:=|\+=|-=|\*=|/=)\s*(.*?)\s*$')
            match = re.match(variable_assignment_pattern, current_line)
            if match:
                variable_name = match.group(1)
                operator = match.group(2)
                raw_value = match.group(3)
                # Resolve functions, %Var%, and bare identifiers.
                variable_value = self.handle_variable(raw_value)
                if operator == ':=':
                    if isinstance(variable_value, bool):
                        self.local_variables[variable_name] = variable_value
                    else:
                        if variable_value != "":
                            try:
                                int(variable_value)
                            except (TypeError, ValueError):
                                variable_value = self.handle_math(variable_value)
                        self.local_variables[variable_name] = variable_value
                else:
                    # AHK v1: an unset variable is blank, and blank coerces to 0
                    # in numeric context. So `x += blank` behaves like `x += 0`.
                    # Do NOT raise here; just default missing / blank operands to 0.
                    def _ahk_num(v):
                        """Coerce an AHK operand to a number: blank/unset/non-numeric -> 0."""
                        if v is None:
                            return 0.0

                        if isinstance(v, bool):
                            return float(int(v))

                        if isinstance(v, (int, float)):
                            return float(v)

                        s = str(v).strip()
                        if s == "":
                            return 0.0

                        try:
                            return float(s)

                        except (TypeError, ValueError):
                            # AHK v1 numeric conversion of a non-numeric string
                            # yields 0, not an error.
                            return 0.0

                    current_value = self.local_variables.get(variable_name, "")
                    left = _ahk_num(current_value)
                    right = _ahk_num(variable_value)
                    if operator == '+=':
                        result = left + right
                    elif operator == '-=':
                        result = left - right
                    elif operator == '*=':
                        result = left * right
                    elif operator == '/=':
                        if right == 0:
                            # AHK v1: division by zero on integer division
                            # raises an error in expression mode; keep the
                            # original behavior so bad scripts still surface.
                            raise ZeroDivisionError(

                                f"Division by zero in {variable_name} /= {right}"
                            )
                        result = left / right
                    else:
                        raise RuntimeError(

                            f"Unsupported assignment operator: {operator}"
                        )
                    # Preserve integer results when both operands were integers
                    # (or integer-looking strings). `+= 1` on an int stays int,
                    # matching AHK v1's integer arithmetic.
                    left_is_int = (
                        isinstance(current_value, int)
                        and not isinstance(current_value, bool)
                    ) or (
                        isinstance(current_value, str)
                        and current_value.strip().lstrip("-").isdigit()
                    )
                    right_is_int = (
                        isinstance(variable_value, int)
                        and not isinstance(variable_value, bool)
                    ) or (
                        isinstance(variable_value, str)
                        and variable_value.strip().lstrip("-").isdigit()
                    )
                    if left_is_int and right_is_int and result.is_integer():
                        result = int(result)
                    self.local_variables[variable_name] = result
            # VariableName .= Value
            # AHK v1: same as Var := Var . Value (expression).
            # FileName "|"  ->  FileName . "|"
            variable_append_pattern = r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*\.\=\s*(.*?)\s*$'
            match = re.match(variable_append_pattern, current_line)
            if match:
                variable_name = match.group(1)
                variable_value = self.handle_concat(match.group(2))
                current_value = self.local_variables.get(variable_name, "")
                self.local_variables[variable_name] = (
                    str(current_value) + str(variable_value)
                )
            # SplitPath, InputVar, OutFileName, OutDir, OutExtension, OutNameNoExt, OutDrive
            if processed_line.startswith("splitpath"):
                self.cmd_splitpath(current_line)
            # Flow control / conditionals
            # IfMsgBox, Yes / IfMsgBox, No
            if processed_line.startswith("ifmsgbox"):
                arguments = [p.strip() for p in current_line.split(",")]
                expected_button = arguments[1].strip().lower() if len(arguments) > 1 else ""
                msgbox_result = self.builtin_variables.get("msgbox_result", False)
                # messagebox.askyesno returns True for Yes, False for No
                if isinstance(msgbox_result, bool):
                    actual_button = "yes" if msgbox_result else "no"
                else:
                    actual_button = str(msgbox_result).lower()
                result = (actual_button == expected_button)
                skip_until = self.cmd_if(line_count, result, _script)
                continue

            # Dialogs / MessageBox
            # MsgBox, Options, Title, Text
            if processed_line.startswith("msgbox"):
                arguments = [p.strip() for p in current_line.split(",", 3)]
                # Default values
                msgbox_options = ""
                msgbox_title = "MsgBox"
                msgbox_text = ""
                if len(arguments) > 1:
                    msgbox_options = arguments[1]
                if len(arguments) > 2:
                    msgbox_title = arguments[2]
                if len(arguments) > 3:
                    msgbox_text = arguments[3]
                # Handle Variable
                msgbox_text = self.handle_variable(msgbox_text)
                # Handle Math
                try:
                    int(float(msgbox_text))
                except (ValueError, TypeError):
                    msgbox_text = self.handle_math(msgbox_text)
                # Handle AHK newline_count escape
                msgbox_text = str(msgbox_text)
                msgbox_text = msgbox_text.replace("`n", "\n")
                # Display the message
                try:
                    options_int = int(msgbox_options) if msgbox_options else 0
                except (ValueError, TypeError):
                    options_int = 0
                # Low 4 bits are the button type: 4 = Yes/No (also 36 = Yes/No + question icon)
                if (options_int & 0xF) == 4:
                    self.builtin_variables["msgbox_result"] = messagebox.askyesno(msgbox_title, msgbox_text)
                else:
                    messagebox.showerror(msgbox_title, msgbox_text)
            # FileSelectFile, selectedFile, 3,, Import Config, Config Files (*.json; *.ini)
            if processed_line.startswith("fileselectfile"):
                arguments = [p.strip() for p in current_line.split(",")]
                # Pad so indexing is safe.
                arguments += [""] * (7 - len(arguments))
                out_var  = arguments[1]
                options  = arguments[2].upper()
                # arguments[3] is RootDir (unused here)
                file_hint = arguments[4] or "Select a file"
                file_type = arguments[5] or "All files (*.*)"
                # Parse "Hint (*.ext)" filter if a function-call-like form was supplied.
                is_function_call = re.match(function_pattern, file_type)
                if is_function_call:
                    file_hint = is_function_call.group(1)
                    file_type = is_function_call.group(2)
                filetypes = [(file_hint, file_type), ("All files", "*.*")]
                is_save = "S" in options
                if is_save:
                    file = filedialog.asksaveasfilename(
                        title=file_hint, filetypes=filetypes,
                        defaultextension=file_type.lstrip("*") if "*" in file_type else "",
                    )
                else:
                    file = filedialog.askopenfilename(title=file_hint, filetypes=filetypes)
                self.local_variables[out_var] = file
                self.local_variables["ErrorLevel"] = 1 if not file else 0
            # GUI
            # GuiControl, Subcommand, Control, Value
            if processed_line.startswith("guicontrol"):
                self.cmd_guicontrol(current_line)
            # Gui, Action
            if processed_line.startswith("gui") and not processed_line.startswith("guicontrol"):
                self.cmd_gui(current_line)
            # Window management
            # WinActivate, Window
            if processed_line.startswith("winactivate"):
                self.cmd_winactivate(current_line)
            # WinGetActiveTitle, OutputVar
            if processed_line.startswith("wingetactivetitle"):
                self.cmd_wingetactivetitle(current_line, line_count)
            # WinGetPos, OutX, OutY, OutWidth, OutHeight [, WinTitle]
            if processed_line.startswith("wingetpos"):
                self.cmd_wingetpos(current_line)
            # String Management
            if processed_line.startswith("stringgetpos"):
                self.cmd_stringgetpos(current_line, line_count)
            if processed_line.startswith("stringreplace"):
                self.cmd_stringreplace(current_line, line_count)
            if processed_line.startswith("stringtrimright"):
                self.cmd_stringtrimright(current_line, line_count)
            if processed_line.startswith("stringlower"):
                self.cmd_stringlower(current_line, line_count)
            if processed_line.startswith("stringupper"):
                self.cmd_stringupper(current_line, line_count)
            # File Management
            if processed_line.startswith("fileappend"):
                self.cmd_fileappend(current_line, line_count)
            if processed_line.startswith("filedelete"):
                self.cmd_filedelete(current_line, line_count)
            if processed_line.startswith("filecopy"):
                self.cmd_filecopy(current_line, line_count)
            if processed_line.startswith("filemove"):
                self.cmd_filemove(current_line, line_count)
            if processed_line.startswith("filecreatedir"):
                self.cmd_filecreatedir(current_line, line_count)
            # InputBox, OutputVar [, Title, Prompt, HIDE, Width, Height, ...]
            if processed_line.startswith("inputbox"):
                self._cmd_inputbox(current_line)
            # IniRead, OutputVar, Filename, Section, Key, Default=ERROR
            # IniWrite, Value, Filename, Section, Key
            elif processed_line.startswith("ini"):
                self.cmd_ini(current_line, next_line)
            # Keyboard / Mouse input
            if processed_line.startswith("send"):
                self._cmd_send(current_line)
            if processed_line.startswith("click"):
                self._cmd_click(current_line)
            if processed_line.startswith("mousemove"):
                self._cmd_mousemove(current_line)
            if processed_line.startswith("mousegetpos"):
                error = self._cmd_mousegetpos(current_line)
                if error != 0:
                    messagebox.showerror(f"Error at line_count {line_count + 1}", f"Error at line_count {line_count + 1}\nError in MouseGetPos: {error}")
            # SetKeyDelay, Delay
            if processed_line.startswith("setkeydelay"):
                parts = [x.strip() for x in current_line.split(",")]
                self.key_delay = int(parts[1])
            # Hotkeys
            # Hotkey, Hotkey, Label, Status
            if processed_line.startswith("hotkey"):
                self.cmd_hotkey(current_line)
            # Pixel / Color
            if processed_line.startswith("pixelsearch"):
                self.cmd_pixelsearch(current_line)
            if processed_line.startswith("pixelgetcolor"):
                self.cmd_pixelgetcolor(current_line)
            # Timing / Debug
            if processed_line.startswith("sleep"):
                error = self._cmd_sleep(current_line)
                if error != 0:
                    messagebox.showerror(f"Error at line_count {line_count + 1}", f"Error at line_count {line_count + 1}\n{error}")
            if processed_line.startswith("outputdebug"):
                print(self.handle_variable(current_line.strip("OutputDebug, ")) if "%" in processed_line else current_line)
            # App lifecycle
            # Reload
            if processed_line.startswith("reload"):
                if sys.platform == "win32":
                    # Wrap in quotes to prevent compilation issues
                    args = [sys.executable, f'"{sys.argv[0]}"'] + sys.argv[1:]
                    os.execv(sys.executable, args)
                else:
                    # os.execv does not use a shell, so do not wrap the script path in quotes.
                    # Extra quotes become part of the filename and fail on macOS/Linux.
                    args = [sys.executable] + list(sys.argv)
                    os.execv(sys.executable, args)
            # ExitApp
            if processed_line.startswith("exitapp"):
                self.destroy()
    def _resolve_file_command_arg(self, value, line=0):
        value = str(value).strip()
        if "%" in value or (len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'"):
            return self.handle_variable(value, line)

        return value

    def _resolve_file_command_path(self, value, line=0):
        path = self._resolve_file_command_arg(value, line)
        return str(path).replace("\\", os.sep)

    def cmd_fileappend(self, line, line_count=0):
        _, separator, raw_arguments = line.partition(",")
        arguments = self.split_args(raw_arguments) if separator else []
        if len(arguments) < 2 or len(arguments) > 3 or not arguments[1].strip():
            self.local_variables["ErrorLevel"] = 1
            return

        text = self._resolve_file_command_arg(arguments[0], line_count)
        path = self._resolve_file_command_path(arguments[1], line_count)
        encoding = "utf-8"
        if len(arguments) == 3 and arguments[2].strip():
            encoding = self._resolve_file_command_arg(arguments[2], line_count).strip()
            encoding = {
                "UTF-8-RAW": "utf-8",
                "UTF-16-RAW": "utf-16-le",
            }.get(encoding.upper(), encoding)
        text = str(text)
        escapes = {
            "n": "\n",
            "r": "\r",
            "t": "\t",
            "b": "\b",
            "v": "\v",
            "a": "\a",
            "f": "\f",
            "`": "`",
            '"': '"',
        }
        expanded_text = []
        i = 0
        while i < len(text):
            if text[i] == "`" and i + 1 < len(text) and text[i + 1] in escapes:
                expanded_text.append(escapes[text[i + 1]])
                i += 2
            else:
                expanded_text.append(text[i])
                i += 1
        try:
            with open(path, "a", encoding=encoding, newline="") as output_file:
                output_file.write("".join(expanded_text))
        except (OSError, LookupError, UnicodeError):
            self.local_variables["ErrorLevel"] = 1
        else:
            self.local_variables["ErrorLevel"] = 0
    def cmd_filedelete(self, line, line_count=0):
        _, separator, raw_arguments = line.partition(",")
        arguments = self.split_args(raw_arguments) if separator else []
        if len(arguments) != 1 or not arguments[0].strip():
            self.local_variables["ErrorLevel"] = 1
            return

        path = self._resolve_file_command_path(arguments[0], line_count)
        has_wildcards = "*" in path or "?" in path
        matches = glob.glob(path) if has_wildcards else ([path] if os.path.lexists(path) else [])
        self.local_variables["ErrorLevel"] = 0
        for match in matches:
            if os.path.isdir(match) and not os.path.islink(match):
                continue

            try:
                os.remove(match)
            except FileNotFoundError:
                continue

            self.local_variables["ErrorLevel"] += 1
    def _cmd_directives(self, line):
        processed_line = line.replace("#", "")
        #SingleInstance
        if processed_line.startswith("SingleInstance"):
            #SingleInstance Force
            pass

        #MaxThreadsPerHotkey
        if processed_line.startswith("MaxThreadsPerHotkey"):
            self.max_hotkey_threads = int(processed_line.replace("MaxThreadsPerHotkey", ""))
    def parse_gui_placement(self, placement, allow_register_gui_placement=False):
        """Defaults match cmd_gui so omitted x/y/w/h/v/g behave exactly like the
        inline parser in the October 10 beta (Labels etc. keep their size)."""
        try:
            x = 0
            y = 0
            w = 100
            h = 28 if sys.platform == "darwin" else 24
            v = ""
            g = ""
            saw_v = False
            for item in placement:
                if not isinstance(item, str) or not item:
                    continue

                if item.startswith("x"):
                    x = int(item[1:])
                elif item.startswith("y"):
                    y = int(item[1:])
                elif item.startswith("w"):
                    w = int(item[1:])
                elif item.startswith("h"):
                    h = int(item[1:])
                elif item.startswith("v"):
                    v = str(item[1:])
                    saw_v = True
                elif item.startswith("g"):
                    g = str(item[1:])
            if allow_register_gui_placement and saw_v and v:
                # Store the original token list so Show can tell which sizes were explicit
                self.gui_placements[v] = " ".join(item for item in placement if item)
            return x, y, w, h, v, g, 0

        except Exception as e:
            return 0, 0, 0, 0, 0, 0, e

    def cmd_gui(self, line):
        # Define defaults
        arguments = [p.strip() for p in line.split(",")]
        x = 0
        y = 0
        w = 100
        h = 28 if sys.platform == "darwin" else 24
        v = ""
        g = ""
        # Gui, Color
        if arguments[1] == "Color":
            self.gui_color = arguments[2].replace("c0x", "#")
            self.gui_color = self.gui_color.replace("0x", "#")
            self.configure(bg=self.gui_color)
        # Gui, Font
        if arguments[1] == "Font":
            color = None
            bold = False
            self.font_size = 9
            for token in arguments[2].split():
                # Color option
                if token.lower().startswith("c"):
                    color = token[1:]
                # Color option
                if token.lower().startswith("s"):
                    self.font_size = token[1:]
                # Style flags
                elif token.lower() == "bold":
                    bold = True
            # Default
            if not color:
                color = "white"
            # Hex color
            if color.startswith("0x"):
                color = "#" + color[2:]
            elif len(color) == 6:
                color = "#" + color
            self.color = color
            self.font_bold = bold
            self.update_style()
        # Gui, Tab
        if arguments[1] == "Tab":
            try:
                if arguments[2] == "":
                    fallback = True
                else:
                    fallback = False
            except:
                fallback = True
            if fallback == True:
                self.current_tab2 = self
            else:
                for tab_index in range(len(self.tabs)):
                    if arguments[2] == self.tabs[tab_index]:
                        self.current_tab2 = self.tab_frames[tab_index]
                        break

        font_style = "bold" if self.font_bold else "normal"
        # Gui, +Resize +MinSize
        if arguments[1] == "+Resize +MinSize":
            self.gui_expand = True
        # Gui, Add
        if arguments[1] == "Add":
            placement = arguments[3].split(" ")
            x, y, w, h, v, g, error = self.parse_gui_placement(placement, True)
            if error != 0:
                messagebox.showerror("Error", f"Error when placing {arguments[2]}: {error}")
            if v:
                self.gui_objects[v] = arguments[2]
            # Gui, Add, Tab2
            if arguments[2] == "Tab2":
                if w > self.gui_expansion_width:
                    self.gui_expansion_width = x + w + 18
                if h > self.gui_expansion_height:
                    self.gui_expansion_height = y + h + 11
                tab = ttk.Notebook(self, style="Dark.TNotebook")
                tab.place(x=x, y=y, width=w, height=h)
                self.tab_offset_x = x
                self.tab_offset_y = y + 30
                tabs = arguments[4].split("|")
                for tab_name in tabs:
                    frame = ttk.Frame(tab, style="Dark.TFrame")
                    self.tabs.append(tab_name)
                    self.tab_frames.append(frame)
                    tab.add(frame, text=tab_name)
            if self.current_tab2 == self:
                current_offset_x = 0
                current_offset_y = 0
            else:
                current_offset_x = self.tab_offset_x
                current_offset_y = self.tab_offset_y
            # Gui, Add, Text
            if arguments[2] == "Text":
                label = tk.Label(self.current_tab2, text=arguments[4], fg=self.color, bg=self.gui_color, font=("Segoe UI", self.font_size, font_style))
                place_x = x - current_offset_x
                place_y = y - current_offset_y
                label.place(x=place_x, y=place_y)
                if v and v != 0:
                    self.gui_controls[v] = label
                    self.gui_place_info[v] = {"x": place_x, "y": place_y}
            # Gui, Add, Link
            elif arguments[2] == "Link":
                link = arguments[4].replace('<a href="', "")
                link = link.replace("</a>", "")
                url, text = link.split('">')
                label = tk.Label(self.current_tab2, text=text, bg=self.gui_color, font=("Segoe UI", self.font_size, font_style), fg="#0093ff", cursor="hand2")
                label.bind(
                    "<Button-1>",
                    lambda e, u=url: open_link(u)()
                )
                place_x = x - current_offset_x
                place_y = y - current_offset_y
                label.place(x=place_x, y=place_y)
                if v and v != 0:
                    self.gui_controls[v] = label
                    self.gui_place_info[v] = {"x": place_x, "y": place_y}
            # Gui, Add, Image
            if any(word in arguments[2] for word in ("Image", "Picture")):
                try:
                    image_file = self.handle_concat(arguments[4]).strip("%").replace("\\", "/")
                    photo_image = tk.PhotoImage(file=image_file)
                    place_x = x - current_offset_x
                    place_y = y - current_offset_y
                    label.place(x=place_x, y=place_y)
                    if v and v != 0:
                        self.gui_controls[v] = label
                        self.gui_place_info[v] = {"x": place_x, "y": place_y}
                except tk.TclError:
                    pass

            # Gui, Add, Edit
            if arguments[2] == "Edit":
                entry_var = tk.StringVar(value="")
                self.gui_variables[v] = entry_var
                entry = tk.Entry(self.current_tab2, bg="white", fg="black", textvariable=entry_var, insertbackground="black", disabledbackground="white", disabledforeground="black", highlightbackground=self.gui_color)
                place_x = x - current_offset_x
                place_y = y - current_offset_y - 5
                entry.place(x=place_x, y=place_y, width=w, height=h)
                self.gui_controls[v] = entry
                if v:
                    self.gui_place_info[v] = {"x": place_x, "y": place_y, "width": w, "height": h}
            # Gui, Add, GroupBox
            if arguments[2] == "GroupBox":
                if w > self.gui_expansion_width:
                    self.gui_expansion_width = x + w + 18
                if h > self.gui_expansion_height:
                    self.gui_expansion_height = y + h + 11
                group = tk.LabelFrame(self.current_tab2, text=arguments[4], borderwidth=3, bg=self.gui_color, fg=self.color, font=("Segoe UI", self.font_size, font_style))
                place_x = x - current_offset_x
                place_y = y - current_offset_y
                group.place(x=place_x, y=place_y, width=w, height=h)
                self.gui_controls[v] = group
                if v:
                    self.gui_place_info[v] = {"x": place_x, "y": place_y, "width": w, "height": h}
            # Gui, Add, Checkbox
            if arguments[2] == "Checkbox":
                if v:
                    self.gui_variables[v] = tk.StringVar(value=0)
                else:
                    self.gui_variables[f"_anon_checkbox_{len(self.gui_variables)}"] = tk.StringVar(value=0)
                checkbox = ttk.Checkbutton(self.current_tab2, text=arguments[4], variable=self.gui_variables[v], onvalue="1", offvalue="0",
                                           command=lambda label=g: self.cmd_gosub(f"GoSub, {label}") if label else None, style="Dark.TCheckbutton")
                place_x = x - current_offset_x
                place_y = y - current_offset_y
                checkbox.place(x=place_x, y=place_y)
                self.gui_controls[v] = checkbox
                if v:
                    self.gui_place_info[v] = {"x": place_x, "y": place_y}
            # Gui, Add, Button
            if arguments[2] == "Button":
                button = tk.Button(
                    self.current_tab2,
                    text=arguments[4],
                    command=lambda label=g: self.cmd_gosub(f"GoSub, {label}") if label else None
                )
                place_x = x - current_offset_x
                place_y = y - current_offset_y
                button.place(x=place_x, y=place_y, width=w, height=h)
                if v and v != 0:
                    self.gui_controls[v] = button
                    self.gui_place_info[v] = {"x": place_x, "y": place_y, "width": w, "height": h}
            # Gui, Add, DropDownList
            if arguments[2] == "DropDownList":
                values2 = self.handle_variable(arguments[4])
                values = values2.split("|")
                combo_var = tk.StringVar()
                if values and values[0] != "":
                    combo_var.set(values[0])
                combobox = ttk.Combobox(self.current_tab2, state="readonly", values=values, textvariable=combo_var)
                place_x = x - current_offset_x
                place_y = y - current_offset_y
                combobox.place(x=place_x, y=place_y, width=w) # Do not use height
                self.gui_controls[v] = combobox
                if v:
                    self.gui_place_info[v] = {"x": place_x, "y": place_y, "width": w}
                    self.gui_variables[v] = combo_var
                    self.local_variables[v] = combo_var.get()
                if g:
                    def _on_dropdown_selected(event, label=g, var_name=v, tvar=combo_var):
                        if var_name:
                            self.local_variables[var_name] = tvar.get()
                        self.cmd_gosub(f"GoSub, {label}")
                    combobox.bind("<<ComboboxSelected>>", _on_dropdown_selected)
        # Gui, Submit, NoHide
        if arguments[1].lower() == "submit":
            for key, value in self.gui_variables.items():
                self.local_variables[key] = self.gui_variables[key].get()
        # Gui, Show
        if arguments[1] == "Show":
            if self.gui_expand == True:
                self.geometry(f"{self.gui_expansion_width}x{self.gui_expansion_height}")
            self.deiconify()
        # Gui, Hide
        elif arguments[1] == "Hide":
            self.withdraw()
    # Update Style
    def update_style(self):
        style = ttk.Style()
        style.configure("Dark.TNotebook", background=self.gui_color)
        style.configure("Dark.TFrame", background=self.gui_color)
        style.configure("Dark.TNotebook.Tab", background=self.gui_color, foreground=self.color)
        style.map("Dark.TNotebook.Tab", background=[ ("selected", self.gui_color), ("active", self.gui_color) ], foreground=[ ("selected", self.color), ("active", self.color) ])
        style.configure("Dark.TCheckbutton", background=self.gui_color, foreground=self.color)
        style.map("Dark.TCheckbutton", background=[ ("active", self.gui_color) ], foreground=[ ("active", self.color) ])
    def _collect_settings_data(self):
        data = {}
        for key, var in self.gui_variables.items():
            if hasattr(var, "get") and var is not None:
                try:
                    data[key] = var.get()
                except Exception as e:
                    # print(f"Skipping {key}: {e}")
                    pass

        # Save editor script directly into config
        if hasattr(self, "editor_textbox"):
            data["ahk_script"] = self.editor_textbox.get("1.0", "end").strip()
        return data

    def split_args(self, s):
        args, buf, depth, quote = [], [], 0, None
        for ch in s:
            if quote:
                buf.append(ch)
                if ch == quote:
                    quote = None
            elif ch in "\"'":
                quote = ch
                buf.append(ch)
            elif ch == ',' and depth == 0:
                args.append(''.join(buf))
                buf = []
            else:
                if ch in '([': depth += 1
                elif ch in ')]': depth -= 1
                buf.append(ch)
        if buf:
            args.append(''.join(buf))
        return args

    def _show_dialog(self, title, message, buttons=("OK",), default_button="OK", warn=True):
        """
        Show a modal Tkinter dialog from any thread and return the button pressed.

        - title, message: strings shown in the dialog.
        - buttons: tuple of button labels; the first one is the "primary" button.
        - default_button: which button is bound to Return.
        - warn: if True, prefix the message with a warning icon glyph.

        Returns the label of the pressed button (or None if the dialog was closed
        via the window manager without pressing a button).
        """
        result = {"value": None}
        done = threading.Event()

        def _show():
            dialog = tk.Toplevel(self)
            dialog.title(title)
            dialog.resizable(False, False)
            dialog.transient(self)
            dialog.grab_set()

            dialog.geometry(f"650x250")

            body = tk.Frame(dialog)
            body.pack(fill="both", expand=True, padx=14, pady=(12, 6))

            if warn:
                tk.Label(body, text="⚠", font=("Segoe UI Emoji", 18),
                        fg="#d18b00").pack(side="left", padx=(0, 10), anchor="n")
            tk.Label(body, text=message, justify="left", anchor="w",
                    wraplength=max(240, 800 - 80)).pack(
                side="left", fill="both", expand=True)

            btn_row = tk.Frame(dialog)
            btn_row.pack(fill="x", padx=14, pady=(4, 12))

            def _make_handler(label):
                def _handler(_event=None):
                    result["value"] = label
                    dialog.destroy()
                return _handler

            for label in reversed(buttons):
                tk.Button(btn_row, text=label, width=12,
                        command=_make_handler(label)).pack(side="right", padx=(6, 0))

            # Enter triggers the default button, Escape closes without a choice.
            for label in buttons:
                if label == default_button:
                    dialog.bind("<Return>", _make_handler(label))
                    break
            dialog.bind("<Escape>", lambda _e: dialog.destroy())
            dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)

            dialog.wait_window()
            done.set()

        try:
            if threading.current_thread() is threading.main_thread():
                _show()
            else:
                self.after(0, _show)
                done.wait()
        except Exception:
            traceback.print_exc()
            return None

        return result["value"]

    def build_builtin_functions(self):
        def LTrim(string, trim=" "):
            return string.lstrip(trim)

        def RTrim(string, trim=" "):
            return string.rstrip(trim)

        def StrLen(string):
            return len(str(string))

        def InStr(haystack, needle, case_sensitive=False, starting_pos=1, occurrence=1):
            starting_pos = int(starting_pos)
            haystack = str(haystack)
            needle = str(needle)
            if not case_sensitive:
                haystack = haystack.lower()
                needle = needle.lower()
            start_idx = max(0, starting_pos - 1) if starting_pos > 0 else 0
            idx = haystack.find(needle, start_idx)
            return idx + 1 if idx != -1 else 0

        def SubStr(string, starting_pos, length=None):
            string = str(string)
            string_len = len(string)
            if starting_pos > 0:
                start = starting_pos - 1
            elif starting_pos < 0:
                start = string_len + starting_pos
            else:
                start = 0
            if length is None:
                return string[start:]

            elif length > 0:
                return string[start:start + length]

            else:
                return string[start:string_len + length]

        def WinExist(window=""):
            """
            AHK-compatible WinExist() expression function.
            Returns the matching window's HWND when a window is found,
            or 0 when no matching window exists.
            """
            info = self._find_window(self.handle_variable(str(window)))
            if info is None:
                return 0

            return info.get("hwnd", 0) or 0

        def GetKeyState(key, mode=""):
            """
            AHK-compatible GetKeyState(KeyName [, Mode]).
            Returns 1 if the key/button is down, 0 otherwise.
            Mode "P" requests physical state (identical to default here).
            Mode "T" is not supported (returns 0 like AHK when no hook is present).
            Supports mouse buttons (LButton/RButton/MButton) and the
            modifier keys (Shift/Ctrl/Alt/Win) on all three platforms.
            """
            key_l = str(key).strip().lower()
            # --- Resolve the key to a canonical name -----------------------------
            mouse_map = {
                "lbutton": "left",  "left":  "left",  "lb": "left",
                "rbutton": "right", "right": "right", "rb": "right",
                "mbutton": "middle","middle":"middle","mb": "middle",
            }
            # Physical VKs for modifiers (Win32). L/R variants so we can tell them apart.
            keyboard_vk = {
                "shift":   (0x10, 0xA0, 0xA1),   # VK_SHIFT, VK_LSHIFT, VK_RSHIFT
                "lshift":  (0xA0,),
                "rshift":  (0xA1,),
                "ctrl":    (0x11, 0xA2, 0xA3),   # VK_CONTROL, VK_LCONTROL, VK_RCONTROL
                "control": (0x11, 0xA2, 0xA3),
                "lctrl":   (0xA2,),
                "rctrl":   (0xA3,),
                "alt":     (0x12, 0xA4, 0xA5),   # VK_MENU, VK_LMENU, VK_RMENU
                "lalt":    (0xA4,),
                "ralt":    (0xA5,),
                "lwin":    (0x5B,),
                "rwin":    (0x5C,),
                "win":     (0x5B, 0x5C),
            }
            # macOS virtual keycodes for modifiers (kVK_Shift, etc.)
            mac_kc = {
                "shift":  (56,), "lshift": (56,), "rshift": (60,),
                "ctrl":   (59,), "control":(59,), "lctrl":  (59,), "rctrl": (62,),
                "alt":    (58,), "lalt":   (58,), "ralt":   (61,),
                "option": (58,),
                "cmd":    (55,), "lwin":   (55,), "rwin":   (54,),
                "win":    (55, 54), "command": (55,),
            }
            # Linux keysym names for modifiers (queried via XQueryKeymap)
            linux_keysyms = {
                "shift":  ("Shift_L", "Shift_R"), "lshift": ("Shift_L",), "rshift": ("Shift_R",),
                "ctrl":   ("Control_L", "Control_R"), "control": ("Control_L", "Control_R"),
                "lctrl":  ("Control_L",), "rctrl": ("Control_R",),
                "alt":    ("Alt_L", "Alt_R"), "lalt": ("Alt_L",), "ralt": ("Alt_R",),
                "win":    ("Super_L", "Super_R"), "lwin": ("Super_L",), "rwin": ("Super_R",),
            }
            is_mouse = key_l in mouse_map
            is_kb    = key_l in keyboard_vk
            if not (is_mouse or is_kb):
                # Unknown key: match AHK by returning 0 rather than raising.
                return 0

            btn = mouse_map.get(key_l)
            # --- 1. Trust our own tracked mouse state first ----------------------
            # This avoids the OS-query race between press and release of a
            # bot-injected click, and works even where OS queries are unavailable.
            if is_mouse and btn in self._mouse_buttons_down:
                return 1

            # --- 2. Query the OS ------------------------------------------------
            try:
                if sys.platform == "win32":
                    user32 = ctypes.windll.user32
                    if is_mouse:
                        vk_map = {"left": 0x01, "right": 0x02, "middle": 0x04}
                        vk = vk_map[btn]
                    else:
                        vks = keyboard_vk[key_l]
                        # Prefer the L/R-specific VK when available: the combined
                        # VK_SHIFT (0x10) etc. work too, but L/R is more precise.
                        vk = vks[-1]
                    state = user32.GetAsyncKeyState(vk)
                    return 1 if (state & 0x8000) else 0

                elif sys.platform == "darwin":
                    # Accessibility permission is required for CGEventSource*State.
                    # Detect once, warn once, and fall back to our tracked state.
                    if not self._mac_ax_checked:
                        self._mac_ax_checked = True
                        try:
                            self._mac_ax_ok = bool(Quartz.AXIsProcessTrusted())
                        except Exception:
                            self._mac_ax_ok = True
                        if not self._mac_ax_ok:
                            self._warn_once(
                                "macos_ax",
                                "GetKeyState: macOS Accessibility permission is not "
                                "granted. User-held keys cannot be detected. "
                                "Grant access in System Settings > Privacy & Security "
                                "> Accessibility, then restart Solar Automate."
                            )
                    if not self._mac_ax_ok:
                        # We only know about our own held buttons (checked above).
                        return 0

                    if is_mouse:
                        btn_map = {"left": 0, "right": 1, "middle": 2}
                        qbtn = btn_map[btn]
                        pressed = Quartz.CGEventSourceButtonState(
                            Quartz.kCGEventSourceStateCombinedSessionState, qbtn
                        )
                        return 1 if pressed else 0

                    else:
                        for kc in mac_kc.get(key_l, ()):
                            if Quartz.CGEventSourceKeyState(
                                Quartz.kCGEventSourceStateCombinedSessionState, kc
                            ):
                                return 1

                        return 0

                elif sys.platform.startswith("linux"):
                    d = _get_xdisplay()
                    root = d.screen().root
                    pointer = root.query_pointer()
                    if is_mouse:
                        mask_map = {
                            "left":   X.Button1Mask,
                            "middle": X.Button2Mask,
                            "right":  X.Button3Mask,
                        }
                        return 1 if (pointer.mask & mask_map[btn]) else 0

                    else:
                        # XQueryKeymap returns a bitmap of all keycodes currently down.
                        # Map keysym -> keycode, then test the corresponding bit.
                        keymap = d.query_keymap()  # 32-byte bytes object
                        for ks_name in linux_keysyms.get(key_l, ()):
                            keysym = XK.string_to_keysym(ks_name)
                            if keysym == 0:
                                continue

                            keycode = d.keysym_to_keycode(keysym)
                            if keycode == 0:
                                continue

                            byte_i, bit_i = divmod(keycode, 8)
                            if keymap[byte_i] & (1 << bit_i):
                                return 1

                        return 0

                return 0

            except Exception:
                # Never let a platform quirk crash the macro; log once.
                self._warn_once(
                    f"getkeystate_{sys.platform}",
                    f"GetKeyState({key!r}) failed on {sys.platform}; "
                    f"returning 0.\n{traceback.format_exc()}"
                )
                return 0

        def DllCall(*args):
            if len(args) < 1:
                raise ValueError("DllCall requires a function name")

            # Non-Windows: DllCall is Windows-only for now.
            # A Windows -> macOS/Linux translation layer is planned.
            if sys.platform != "win32":
                discord = "https://discord.com/invite/aMZY8yrF8r"
                msg = (
                    f"DllCall{args} is not yet supported on this platform.\n\n"
                    "Solar Automate currently implements DllCall for Windows only.\n"
                    "A Windows-to-macOS/Linux translation layer is planned for the future.\n\n"
                    "Please submit a bug report or feature request:\n"
                    f"• Discord: {discord}\n"
                    "• Or open a GitHub issue (if you have the repository link)\n\n"
                    "Include the DllCall you tried to use so we can prioritize the translation."
                )
                try:
                    self._show_dialog("DllCall Not Supported", msg, buttons=("OK",), warn=True)
                except Exception:
                    print(msg)
                # AHK-style failure
                self.local_variables["ErrorLevel"] = -3
                return 0

            # Parse DLL and function name
            function_path = str(args[0]).replace("/", "\\")
            if "\\" in function_path:
                dll_name, function_name = function_path.rsplit("\\", 1)
            else:
                # AHK: DllFile may be omitted for User32, Kernel32, ComCtl32, Gdi32
                function_name = function_path
                dll_name = "user32"  # temporary default; resolved below
            if not dll_name.lower().endswith(".dll"):
                dll_name += ".dll"
            # Restrict DLL loading to approved system libraries (Windows).
            allowed_dlls = {
                "user32.dll",
                "gdiplus.dll",
                "kernel32.dll",
                "gdi32.dll",
                "shell32.dll",
                "comctl32.dll",
            }
            if dll_name.lower() not in allowed_dlls:
                # Treat as "DLL not found" the same way AHK does (ErrorLevel = -3)
                self.local_variables["ErrorLevel"] = -3
                return 0

            # AHK argument type -> ctypes type
            type_map = {
                "int": ctypes.c_int,
                "uint": ctypes.c_uint,
                "short": ctypes.c_short,
                "ushort": ctypes.c_ushort,
                "char": ctypes.c_byte,
                "uchar": ctypes.c_ubyte,
                "int64": ctypes.c_int64,
                "uint64": ctypes.c_uint64,
                "ptr": ctypes.c_void_p,
                "uptr": ctypes.c_size_t,
                "float": ctypes.c_float,
                "double": ctypes.c_double,
                "str": ctypes.c_char_p,
                "wstr": ctypes.c_wchar_p,
                # Pointer variants (AHK "UIntP", "UInt*", etc.)
                "intp": ctypes.POINTER(ctypes.c_int),
                "uintp": ctypes.POINTER(ctypes.c_uint),
                "ptrp": ctypes.POINTER(ctypes.c_void_p),
            }
            # Separate argument declarations from return type.
            params = list(args[1:])
            return_type = ctypes.c_int

            if len(params) % 2 == 1:
                return_name = str(params.pop()).lower()

                if return_name not in type_map:
                    # Invalid type -> AHK ErrorLevel -2
                    self.local_variables["ErrorLevel"] = -2
                    return 0

                return_type = type_map[return_name]

            if len(params) % 2 != 0:
                self.local_variables["ErrorLevel"] = -2
                return 0

            # Load DLL (with AHK-style standard DLL search for unqualified names)
            if not hasattr(self, "_dll_cache"):
                self._dll_cache = {}
            # If no DLL was specified, probe standard libraries
            if "\\" not in function_path:
                found_dll = None
                for std in ["user32.dll", "kernel32.dll", "gdi32.dll", "comctl32.dll"]:
                    try:
                        if std not in self._dll_cache:
                            self._dll_cache[std] = ctypes.WinDLL(std)
                        dll_try = self._dll_cache[std]
                        # Check if the function exists (also try W suffix)
                        if hasattr(dll_try, function_name) or hasattr(dll_try, function_name + "W"):
                            found_dll = std
                            if hasattr(dll_try, function_name + "W") and not hasattr(dll_try, function_name):
                                function_name = function_name + "W"
                            break

                    except Exception:
                        continue

                if found_dll:
                    dll_name = found_dll
                else:
                    # Fall back to user32
                    dll_name = "user32.dll"
            # Attempt to load the DLL; AHK sets ErrorLevel = -3 on failure
            try:
                if dll_name.lower() not in self._dll_cache:
                    self._dll_cache[dll_name.lower()] = ctypes.WinDLL(dll_name)
                dll = self._dll_cache[dll_name.lower()]
            except Exception:
                self.local_variables["ErrorLevel"] = -3
                return 0

            # Resolve exported function; AHK sets ErrorLevel = -4 if not found
            try:
                function = getattr(dll, function_name)
            except AttributeError:
                # Try W suffix one more time
                try:
                    function = getattr(dll, function_name + "W")
                except AttributeError:
                    self.local_variables["ErrorLevel"] = -4
                    return 0

            # Parse arguments
            argtypes = []
            values = []
            for i in range(0, len(params), 2):
                type_name = str(params[i]).lower()
                value = params[i + 1]
                # Normalize pointer suffixes
                is_ptr = False
                if type_name.endswith("p") or type_name.endswith("*"):
                    is_ptr = True
                    base = type_name.rstrip("p*").lower()
                    if base in type_map:
                        type_name = base + "p" if base + "p" in type_map else "ptr"
                if type_name not in type_map:
                    self.local_variables["ErrorLevel"] = -2
                    return 0

                ctype = type_map[type_name]
                argtypes.append(ctype)
                if type_name == "str" and isinstance(value, str):
                    value = value.encode("mbcs")
                # For pointer types, allocate a local buffer so the call doesn't crash
                # (output values are not written back to AHK variables in this implementation)
                if is_ptr and isinstance(value, (int, float)):
                    if type_name.startswith("uint"):
                        local = ctypes.c_uint(int(value))
                        values.append(ctypes.pointer(local))
                    elif type_name.startswith("int"):
                        local = ctypes.c_int(int(value))
                        values.append(ctypes.pointer(local))
                    else:
                        values.append(ctypes.c_void_p(int(value) if value else 0))
                else:
                    values.append(value)
            # Configure and invoke
            try:
                function.argtypes = argtypes
                function.restype = return_type
                result = function(*values)
                self.local_variables["ErrorLevel"] = 0
                return result

            except Exception:
                # Fatal exception during call (AHK would set a positive ErrorLevel)
                self.local_variables["ErrorLevel"] = 1
                return 0

        def FileExist(file_name):
            file_name = file_name.replace("\\", "/")
            return os.path.exists(file_name)

        def RegExMatch(haystack, pattern, output_var=None, starting_pos=1):
            """
            AHK v1 RegExMatch(Haystack, NeedleRegEx [, OutputVar, StartingPos]).
            Returns the 1-based position of the first match, or 0 if no match.
            When OutputVar is given, stores the matched substring in it.
            """
            haystack = str(haystack)
            pattern  = str(pattern)
            try:
                start = int(float(starting_pos)) - 1
            except (TypeError, ValueError):
                start = 0
            if start < 0:
                start = 0
            try:
                m = re.search(pattern, haystack[start:])
            except re.error as e:
                raise ValueError(f"RegExMatch: invalid pattern {pattern!r}: {e}")

            if not m:
                return 0

            if output_var:
                # Store the full matched substring.
                try:
                    self.local_variables[str(output_var).strip()] = m.group(0)
                except Exception:
                    pass

            return start + m.start() + 1

        self.builtin_functions = {
            "A_TickCount": int(time.monotonic() * 1000),
            # Basic Functions
            "LTrim": LTrim,
            "RTrim": RTrim,
            "InStr": InStr,
            "SubStr": SubStr,
            "StrLen": StrLen,
            "Round": round,
            "Abs": lambda x: abs(self._to_number(x)),
            "Min": min,
            "Max": max,
            "Ceil": lambda x: math.ceil(float(x)),
            "Floor": lambda x: math.floor(float(x)),
            "Sqrt": lambda x: math.sqrt(float(x)),
            "Mod": lambda x, y: float(x) % float(y),
            "StrReplace": lambda s, t, r="": str(s).replace(str(t), str(r)),
            "Trim": lambda s: str(s).strip(),
            "Chr": lambda n: chr(int(n)),
            "Ord": lambda c: ord(str(c)[0]) if c else 0,
            "IsInteger": lambda v: (isinstance(v, int) or (isinstance(v, str) and v.isdigit())),
            "IsNumber": lambda v: (str(v).replace(".", "", 1).isdigit()),
            "RegExMatch": RegExMatch,
            # Window Management
            "WinExist": WinExist,
            "GetKeyState": GetKeyState,
            # DllCall
            "DllCall": DllCall,
            # File Management
            "FileExist": FileExist,
        }
    def find_labels(self, script=None):
        # Initialize Defaults
        if script == None:
            _script = self.script
        else:
            _script = script
        # Name:  (single colon). Hotkeys use :: and are handled below.
        label_pattern = r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(?:;.*)?$'
        # Hotkey labels: F1::, ^!c::, $*#n::, F1 up::
        # Not hotstrings (::btw:: / :*:btw::), which start with ':'.
        hotkey_pattern = r'^\s*([^\s:;][^:;]*?)\s*::\s*(?:;.*)?$'
        function_pattern = r'(?mi)^\s*([A-Za-z_][A-Za-z0-9_]*)\s*\((.*?)\)\s*\{'
        def is_function_declaration(text):
            match = re.match(function_pattern, text)
            if not match:
                return False

            # Don't treat control-flow as a function (if, while, loop, for, ...)
            return match.group(1).lower() not in CONTROL_KEYWORDS

        def is_label_line(text):
            return re.match(label_pattern, text) is not None

        def is_hotkey_line(text):
            return re.match(hotkey_pattern, text) is not None

        def next_boundary(from_line):
            # A subroutine ends at the next label, hotkey label, or real function.
            end_line = len(_script)
            for i in range(from_line + 1, len(_script)):
                if (is_function_declaration(_script[i]) or is_label_line(_script[i]) or is_hotkey_line(_script[i])):
                    end_line = i
                    break

            return end_line

        def hotkey_trigger(name):
            """Strip AHK hook/side prefixes so the key matches cmd_hotkey normalization."""
            text = name.strip()
            is_up = re.search(r'\s+up$', text, flags=re.IGNORECASE) is not None
            if is_up:
                text = re.sub(r'\s+up$', '', text, flags=re.IGNORECASE).strip()
            # <> are left/right modifier marks; * $ ~ are hook/wildcard prefixes.
            text = text.replace("<", "").replace(">", "")
            text = re.sub(r'^[*~$]+', '', text)
            return text, is_up

        for start_line, line in enumerate(_script):
            match = re.match(label_pattern, line)
            if match:
                label_name = match.group(1)
                self.labels_start[label_name] = start_line
                self.labels_end[label_name] = next_boundary(start_line)
                continue

            hot = re.match(hotkey_pattern, line)
            if not hot:
                continue

            hotkey_name = hot.group(1).strip()
            if not hotkey_name:
                continue

            # Stacked hotkeys (F1:: then F2::) share the body after the last one.
            # labels_start is that last hotkey line so execute_script skips it
            # and does not try to run the other hotkey headers.
            body_anchor = start_line
            j = start_line + 1
            while j < len(_script):
                nxt = _script[j].strip()
                if nxt == "" or nxt.startswith(";"):
                    j += 1
                    continue

                if is_hotkey_line(_script[j]):
                    body_anchor = j
                    j += 1
                    continue

                break

            # Label name is the hotkey text (F1, ^!c). Dispatch looks this up
            # the same way cmd_hotkey stores a label name in self.hotkeys.
            label_name = hotkey_name
            self.labels_start[label_name] = body_anchor
            self.labels_end[label_name] = next_boundary(body_anchor)
            key_for_norm, is_up = hotkey_trigger(hotkey_name)
            normalized_key = self._normalize_hotkey_name(key_for_norm)
            if not normalized_key:
                continue

            # Key-up labels are stored, but not on the press combo. on_key_press
            # only looks up the press form, same as cmd_hotkey On.
            if is_up:
                self.hotkeys[normalized_key + " UP"] = label_name
            else:
                self.hotkeys[normalized_key] = label_name
    def find_functions(self, script=None):
        # Initialize Defaults
        if script == None:
            _script = self.script
        else:
            _script = script
        function_name = ""
        parameters = ""
        function_line = -1
        command = "none"
        braces = 0
        pattern = r'(?mi)^\s*([A-Za-z_][A-Za-z0-9_]*)\s*\((.*?)\)\s*\{'
        for line in range(len(_script)):
            match = re.search(pattern, _script[line], re.DOTALL)
            if not match:
                continue

            function_name = match.group(1)
            parameters = match.group(2).strip()
            # Don't treat control-flow statements as functions
            if function_name.lower() in CONTROL_KEYWORDS:
                continue

            function_line = line
            self.functions_start[function_name] = f"{function_line}"
            # Start counting braces from the function declaration
            braces = 0
            # Scan from the function declaration until all braces are closed
            for function_scan_line in range(function_line, len(_script)):
                braces += _script[function_scan_line].count("{")
                braces -= _script[function_scan_line].count("}")
                if braces == 0:
                    self.functions_end[function_name] = f"{function_scan_line}"
                    break

    def evaluate_condition(self, text, line=0):
        """
        Evaluate an AHK v1 IF condition and return a bool.
        Grammar (matches AHK v1 `if`):
            cond    := "not" cond | "!" cond | "(" cond ")" | comparison | truthy
            comparison := operand OP operand
            operand := quoted-string (with %Var%) | Func(...) | variable | literal
        OP is one of == != >= <= > < =, found outside quotes and function parens.
        AHK v1 semantics:
        - '=' and '==' are case-insensitive string equality in v1
        - '!=' is case-insensitive inequality
        - relational ops are numeric when both sides are numeric, else
            lexicographic and case-insensitive
        - truthiness: "" and 0 are false, everything else true
        """
        s = self._if_strip_parens("" if text is None else str(text).strip())
        split = self._if_split_logical(s, ("||", "or"))
        if split is not None:
            left, right = split
            return self.evaluate_condition(left, line) or self.evaluate_condition(right, line)

        split = self._if_split_logical(s, ("&&", "and"))
        if split is not None:
            left, right = split
            return self.evaluate_condition(left, line) and self.evaluate_condition(right, line)

        negate = False
        while True:
            before = s
            while True:
                if s.lower().startswith("not "):
                    negate = not negate
                    s = s[4:].lstrip()
                    continue

                if s.startswith("!"):
                    negate = not negate
                    s = s[1:].lstrip()
                    continue

                break

            s = self._if_strip_parens(s)
            if s == before:
                break

        split = self._if_split_logical(s, ("||", "or"))
        if split is not None:
            left, right = split
            result = self.evaluate_condition(left, line) or self.evaluate_condition(right, line)
            return (not result) if negate else result

        split = self._if_split_logical(s, ("&&", "and"))
        if split is not None:
            left, right = split
            result = self.evaluate_condition(left, line) and self.evaluate_condition(right, line)
            return (not result) if negate else result

        # ---- 3. Try comparison ----
        split = self._if_split_comparison(s)
        if split is not None:
            left_raw, op, right_raw = split
            left = self._if_resolve_operand(left_raw, line)
            right = self._if_resolve_operand(right_raw, line)
            result = self._if_compare(left, right, op)
        else:
            # ---- 4. Bare value -> AHK truthiness ----
            value = self.handle_variable(s, line)
            result = self._if_truthy(value)
        return (not result) if negate else result

    # ---- internal helpers used only by evaluate_condition ---------------------
    def _if_split_logical(self, s, operators):
        """Split at the first logical operator outside strings and parentheses."""
        quote = None
        depth = 0
        i = 0
        while i < len(s):
            ch = s[i]
            if quote:
                if ch == quote:
                    quote = None
                i += 1
                continue

            if ch in "\"'":
                quote = ch
                i += 1
                continue

            if ch == "(":
                depth += 1
                i += 1
                continue

            if ch == ")":
                depth -= 1
                i += 1
                continue

            if depth == 0:
                for operator in operators:
                    if s[i:i + len(operator)].lower() != operator:
                        continue

                    if operator.isalpha():
                        before = s[i - 1] if i > 0 else ""
                        after_index = i + len(operator)
                        after = s[after_index] if after_index < len(s) else ""
                        if (before.isalnum() or before == "_") or (after.isalnum() or after == "_"):
                            continue

                    left = s[:i].strip()
                    right = s[i + len(operator):].strip()
                    if left and right:
                        return left, right

            i += 1
        return None

    def _if_strip_parens(self, s):
        """Strip wrapping ( ... ) pairs that enclose the whole string."""
        while len(s) >= 2 and s.startswith("(") and s.endswith(")"):
            depth = 0
            quote = None
            wraps = True
            for i, ch in enumerate(s):
                if quote:
                    if ch == quote:
                        quote = None
                    continue

                if ch in "\"'":
                    quote = ch
                    continue

                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0 and i != len(s) - 1:
                        wraps = False
                        break

                    if depth < 0:
                        wraps = False
                        break

            if not wraps or depth != 0:
                break

            s = s[1:-1].strip()
        return s

    def _if_split_comparison(self, s):
        """
        Find the first comparison operator at depth 0 (outside quotes and
        function-call parentheses). Returns (left, op, right) or None.
        """
        depth = 0
        quote = None
        i = 0
        while i < len(s):
            ch = s[i]
            if quote:
                if ch == quote:
                    quote = None
                i += 1
                continue

            if ch in "\"'":
                quote = ch
                i += 1
                continue

            if ch == "(":
                depth += 1
                i += 1
                continue

            if ch == ")":
                depth -= 1
                i += 1
                continue

            if depth == 0:
                for op in _IF_OPS:  # ordered longest-first so "==" beats "="
                    if s.startswith(op, i):
                        left = s[:i].strip()
                        right = s[i + len(op):].strip()
                        if left != "" and right != "":
                            return left, op, right

                        break

            i += 1
        return None

    def _if_resolve_operand(self, token, line=0):
        """
        Resolve one side of a comparison the same way := does.
        Quoted literals stay literal (only %Var% inside expands);
        everything else goes through handle_variable.
        """
        raw = "" if token is None else str(token).strip()
        if raw == "":
            return ""

        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
            inner = raw[1:-1]
            return _VAR_RE.sub(lambda m: self._var_string(m.group(1)), inner)

        return self.handle_variable(raw, line)

    def _if_truthy(self, value):
        """AHK v1: blank and 0 are false; everything else true."""
        if value is None or value is False:
            return False

        if value is True:
            return True

        if isinstance(value, (int, float)):
            return value != 0

        text = str(value).strip()
        if text == "" or text == "0":
            return False

        try:
            return float(text) != 0

        except (TypeError, ValueError):
            return True

    def _if_coerce(self, value):
        """Normalize for comparison: booleans -> 0/1, numeric strings -> numbers."""
        if value is None:
            return ""

        if isinstance(value, bool):
            return int(value)

        if isinstance(value, (int, float)):
            return value

        text = str(value).strip()
        if text == "":
            return ""

        lowered = text.lower()
        if lowered == "true":
            return 1

        if lowered == "false":
            return 0

        try:
            return int(text)

        except (TypeError, ValueError):
            pass

        try:
            return float(text)

        except (TypeError, ValueError):
            pass

        return text

    def _if_compare(self, left, right, operator):
        """AHK v1: numeric when both sides are numeric, else case-insensitive string."""
        left = self._if_coerce(left)
        right = self._if_coerce(right)
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            if operator in ("=", "=="):
                return left == right

            if operator == "!=":
                return left != right

            if operator == ">":
                return left > right

            if operator == "<":
                return left < right

            if operator == ">=":
                return left >= right

            if operator == "<=":
                return left <= right

            raise ValueError(f"Unsupported operator: {operator}")

        ls, rs = str(left).lower(), str(right).lower()
        if operator in ("=", "=="):
            return ls == rs

        if operator == "!=":
            return ls != rs

        if operator == ">":
            return ls > rs

        if operator == "<":
            return ls < rs

        if operator == ">=":
            return ls >= rs

        if operator == "<=":
            return ls <= rs

        raise ValueError(f"Unsupported operator: {operator}")

    def cmd_if(self, start_line, condition, script=None):
        # Initialize Defaults
        if script == None:
            _script = self.script
        else:
            _script = script
        # Single-statement if (no braces on the if line): body is the next statement.
        # AHK: IfMsgBox, No\n    return   applies only to the following line.
        if_line = _script[start_line] if 0 <= start_line < len(_script) else ""
        if "{" not in if_line:
            # Find the next non-blank, non-comment line as the body.
            body_line = None
            for scan in range(start_line + 1, len(_script)):
                stripped = _script[scan].strip()
                if stripped and not stripped.startswith(";"):
                    body_line = scan
                    break

            if body_line is None:
                return start_line

            if condition:
                # Execute just the body line.
                self.execute_script(body_line - 1, body_line + 1, _script)
            # Skip past the body whether we executed it or not.
            return body_line

        # Find the end of the IF block.
        braces = 0
        if_end = start_line
        same_line_else = False
        for scan_line in range(start_line, len(_script)):
            line = _script[scan_line]
            # Check for "} else {" on the same line.
            if scan_line > start_line and re.search(r'}\s*else\s*{', line):
                if_end = scan_line
                same_line_else = True
                break

            braces += line.count("{")
            braces -= line.count("}")
            if braces <= 0 and scan_line > start_line:
                if_end = scan_line
                break

        # Find the ELSE block.
        else_start = None
        else_end = None
        if same_line_else:
            # The ELSE starts on the same line as the IF's closing brace.
            else_start = if_end
            # The "{" belonging to ELSE is on this same line.
            braces = 1
            for else_scan_line in range(if_end + 1, len(_script)):
                line = _script[else_scan_line]
                braces += line.count("{")
                braces -= line.count("}")
                if braces <= 0:
                    else_end = else_scan_line
                    break

        else:
            # Check for an ELSE on the following line.
            for scan_line in range(if_end + 1, len(_script)):
                line = _script[scan_line].strip()
                # Ignore blank lines between IF and ELSE.
                if not line:
                    continue

                if re.match(r'(?mi)^else\b', line):
                    else_start = scan_line
                    # Find the end of the ELSE block.
                    braces = 0
                    for else_scan_line in range(else_start, len(_script)):
                        line = _script[else_scan_line]
                        braces += line.count("{")
                        braces -= line.count("}")
                        if braces <= 0 and else_scan_line > else_start:
                            else_end = else_scan_line
                            break

                break

        # Execute the correct block.
        if condition:
            self.execute_script(start_line, if_end, _script)
            # Skip the ELSE block.
            if else_end is not None:
                return else_end

            return if_end

        else:
            # Execute ELSE block if it exists.
            if else_start is not None and else_end is not None:
                self.execute_script(else_start, else_end, _script)
                return else_end

            return if_end

    def _cmd_ifexist(self, line, negate=False):
        """
        IfExist, FileOrDir   /   IfNotExist, FileOrDir
        Returns the line index of the `}` to skip to (like cmd_if), or -1 if the
        condition is true and the body should run normally.
        """
        _, separator, raw_arguments = line.partition(",")
        arguments = self.split_args(raw_arguments) if separator else []
        if not arguments:
            return -1

        target = str(self.handle_variable(arguments[0])).strip()
        target = target.replace("\\", os.sep)
        exists = False
        try:
            if "*" in target or "?" in target:
                exists = bool(glob.glob(target))
            else:
                exists = os.path.exists(target)
        except OSError:
            exists = False
        if negate:
            exists = not exists
        return -1 if exists else self._skip_block(line)

    def _skip_block(self, line_index):
        """
        Find the closing } of a `{ ... }` block that began on the given line.
        Returns the line index of that `}`.
        """
        depth = 0
        opened = False
        for i in range(line_index, len(self.script)):
            stripped = self.script[i].strip()
            if stripped.startswith(";"):
                continue

            opens = stripped.count("{")
            closes = stripped.count("}")
            if opens:
                opened = True
            depth += opens - closes
            if opened and depth <= 0:
                return i

        return len(self.script)

    def cmd_filecopy(self, line, line_count=0):
        """FileCopy, SourcePattern, DestPattern [, Overwrite]"""
        _, separator, raw_arguments = line.partition(",")
        arguments = self.split_args(raw_arguments) if separator else []
        if len(arguments) < 2:
            self.local_variables["ErrorLevel"] = 1
            return

        src = str(self.handle_variable(arguments[0])).replace("\\", os.sep)
        dst = str(self.handle_variable(arguments[1])).replace("\\", os.sep)
        overwrite = False
        if len(arguments) >= 3:
            ow = str(self.handle_variable(arguments[2])).strip().lower()
            overwrite = ow not in ("", "0", "false")
        # Wildcard source: copy every match.
        sources = glob.glob(src) if ("*" in src or "?" in src) else [src]
        if not sources:
            self.local_variables["ErrorLevel"] = 1
            return

        dst_is_dir = dst.endswith(os.sep) or os.path.isdir(dst)
        copied = 0
        for s in sources:
            try:
                target = os.path.join(dst, os.path.basename(s)) if dst_is_dir else dst
                if os.path.exists(target) and not overwrite:
                    continue

                os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
                shutil.copy2(s, target)
                copied += 1
            except OSError:
                pass

        self.local_variables["ErrorLevel"] = 0 if copied else 1
    def cmd_filemove(self, line, line_count=0):
        """FileMove, SourcePattern, DestPattern [, Overwrite]"""
        _, separator, raw_arguments = line.partition(",")
        arguments = self.split_args(raw_arguments) if separator else []
        if len(arguments) < 2:
            self.local_variables["ErrorLevel"] = 1
            return

        src = str(self.handle_variable(arguments[0])).replace("\\", os.sep)
        dst = str(self.handle_variable(arguments[1])).replace("\\", os.sep)
        overwrite = False
        if len(arguments) >= 3:
            ow = str(self.handle_variable(arguments[2])).strip().lower()
            overwrite = ow not in ("", "0", "false")
        sources = glob.glob(src) if ("*" in src or "?" in src) else [src]
        if not sources:
            self.local_variables["ErrorLevel"] = 1
            return

        dst_is_dir = dst.endswith(os.sep) or os.path.isdir(dst)
        moved = 0
        for s in sources:
            try:
                target = os.path.join(dst, os.path.basename(s)) if dst_is_dir else dst
                if os.path.exists(target) and not overwrite:
                    continue

                os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
                # shutil.move handles cross-device moves where os.rename cannot.
                if os.path.exists(target) and overwrite:
                    os.remove(target)
                shutil.move(s, target)
                moved += 1
            except OSError:
                pass

        self.local_variables["ErrorLevel"] = 0 if moved else 1
    def cmd_filecreatedir(self, line, line_count=0):
        """FileCreateDir, DirName"""
        _, separator, raw_arguments = line.partition(",")
        arguments = self.split_args(raw_arguments) if separator else []
        if not arguments:
            self.local_variables["ErrorLevel"] = 1
            return

        target = str(self.handle_variable(arguments[0])).replace("\\", os.sep)
        try:
            os.makedirs(target, exist_ok=True)
            self.local_variables["ErrorLevel"] = 0
        except OSError:
            self.local_variables["ErrorLevel"] = 1
    def _flow_command(self, processed_line2):
        """
        Detect AHK flow commands: Break, Continue, Return.
        Trailing comments and an optional comma argument are ignored.
        """
        text = processed_line2.strip()
        if not text or text.startswith(";"):
            return None

        if ";" in text:
            text = text.split(";", 1)[0].strip()
        if not text:
            return None

        name = text.split(",", 1)[0].split(None, 1)[0].lower()
        if name in ("break", "continue", "return"):
            return name

        return None

    def cmd_loop(self, start_line, loop_count, script=None):
        # Initialize Defaults
        if script == None:
            _script = self.script
        else:
            _script = script
        # Find the matching closing brace for this Loop block.
        # Use a local end index so nested loops cannot overwrite it mid-run.
        braces = 0
        loop_end = start_line
        for scan_line in range(start_line, len(_script)):
            braces += _script[scan_line].count("{")
            braces -= _script[scan_line].count("}")
            if braces <= 0:
                loop_end = scan_line
                break

        self.loop_end = loop_end
        # execute_script skips start_line and stops at end_line, so the body
        # is start_line+1 .. loop_end-1 (the lines inside the braces).
        # loop_count is None for an infinite Loop { ... }.
        old_a_index = self.local_variables.get("A_Index")
        i = 0
        while True:
            if loop_count is not None and i >= int(loop_count):
                break

            i += 1
            self.local_variables["A_Index"] = i
            self.execute_script(start_line, loop_end, _script)
            flow = self.flow
            if flow == "continue":
                self.flow = None
                continue

            if flow == "break":
                self.flow = None
                break

            if flow == "return":
                break

        if old_a_index is not None:
            self.local_variables["A_Index"] = old_a_index
        else:
            self.local_variables.pop("A_Index", None)
        return loop_end

    def _set_file_loop_variables(self, filepath):
        """
        Sets AHK v1 style A_LoopFile* variables for the current iteration.
        Cross-platform compatible.
        """
        if not filepath:
            return

        try:
            if not os.path.exists(filepath):
                return

            abspath = os.path.abspath(filepath)
            basename = os.path.basename(abspath)
            dirname = os.path.dirname(abspath)
            name_part, ext_part = os.path.splitext(basename)
            self.builtin_variables["A_LoopFileName"] = basename
            self.builtin_variables["A_LoopFileFullPath"] = abspath
            self.builtin_variables["A_LoopFileLongPath"] = abspath
            self.builtin_variables["A_LoopFileDir"] = dirname
            self.builtin_variables["A_LoopFileExt"] = ext_part[1:] if ext_part.startswith(".") else ext_part
            stat = os.stat(filepath)
            self.builtin_variables["A_LoopFileSize"] = stat.st_size
            self.builtin_variables["A_LoopFileSizeKB"] = int(stat.st_size / 1024) if stat.st_size > 0 else 0
            self.builtin_variables["A_LoopFileSizeMB"] = int(stat.st_size / (1024 * 1024)) if stat.st_size > 0 else 0
            # AHK datetime format: YYYYMMDDHH24MISS
            def _format_ahk_time(ts):
                try:
                    return time.strftime("%Y%m%d%H%M%S", time.localtime(ts))

                except Exception:
                    return ""

            self.builtin_variables["A_LoopFileTimeModified"] = _format_ahk_time(stat.st_mtime)
            # st_birthtime may not exist on all platforms (Linux), fallback to ctime
            birth_ts = getattr(stat, "st_birthtime", stat.st_ctime)
            self.builtin_variables["A_LoopFileTimeCreated"] = _format_ahk_time(birth_ts)
            self.builtin_variables["A_LoopFileTimeAccessed"] = _format_ahk_time(stat.st_atime)
            # Basic attrib
            if os.path.isdir(filepath):
                self.builtin_variables["A_LoopFileAttrib"] = "D"
            else:
                self.builtin_variables["A_LoopFileAttrib"] = "A"
        except Exception as e:
            # Non-fatal: continue execution even if stat fails for one file
            messagebox.showwarning("Warning", f"Warning setting A_LoopFile* for {filepath}:\n{e}")
    def cmd_splitpath(self, line):
        parts = [p.strip() for p in line.split(",")]
        parts = parts[1:]
        # Pad Missing Parameters
        while len(parts) < 6:
            parts.append("")
        input_path, out_file, out_dir, out_ext, out_name, out_drive = parts[:6]
        # Remove Surrounding Quotes If Present
        input_path2 = input_path.strip('"').strip("'")
        if input_path2 == input_path:
            input_path = f"%{input_path}%"
        # Resolve Variables Like %A_LoopFileName%
        input_path = self.handle_variable(input_path)
        directory = os.path.dirname(input_path)
        filename = os.path.basename(input_path)
        name_no_ext, extension = os.path.splitext(filename)
        extension = extension.lstrip(".")
        drive, _ = os.path.splitdrive(input_path)
        # Assign Only Requested Outputs
        if out_file:
            self.local_variables[out_file] = filename
        if out_dir:
            self.local_variables[out_dir] = directory
        if out_ext:
            self.local_variables[out_ext] = extension
        if out_name:
            self.local_variables[out_name] = name_no_ext
        if out_drive:
            self.local_variables[out_drive] = drive
    def cmd_loop_files(self, start_line, file_pattern, mode=None, script=None):
        # Initialize Defaults
        if script == None:
            _script = self.script
        else:
            _script = script
        # Find the matching closing brace for this Loop block.
        braces = 0
        loop_end = start_line
        for scan_line in range(start_line, len(_script)):
            braces += _script[scan_line].count("{")
            braces -= _script[scan_line].count("}")
            if braces <= 0:
                loop_end = scan_line
                break

        self.loop_end = loop_end
        # Resolve variables in the file pattern
        file_pattern = self.handle_variable(file_pattern)
        # Normalize Windows-style paths for cross-platform support
        file_pattern = file_pattern.replace("\\", "/")
        # R = Recursive
        recursive = bool(mode and "r" in mode.lower())
        # Find matching files
        try:
            if recursive:
                matches = glob.glob(file_pattern, recursive=True)
            else:
                matches = glob.glob(file_pattern)
        except Exception as glob_err:
            matches = []
            try:
                messagebox.showerror("Error", f"Error expanding Loop, Files pattern:\n" f"{file_pattern}\n\n{glob_err}")
            except:
                pass

        # Keep file order deterministic
        matches = sorted(matches)
        # Preserve A_Index for nested loops
        old_a_index = self.local_variables.get("A_Index")
        for idx, filepath in enumerate(matches, 1):
            self.local_variables["A_Index"] = idx
            # Set AHK Loop, Files variables
            self._set_file_loop_variables(filepath)
            # Execute the body
            self.execute_script(start_line, loop_end, _script)
            flow = self.flow
            if flow == "continue":
                self.flow = None
                continue

            if flow == "break":
                self.flow = None
                break

            if flow == "return":
                break

        # Restore A_Index
        if old_a_index is not None:
            self.local_variables["A_Index"] = old_a_index
        else:
            self.local_variables.pop("A_Index", None)
        return loop_end

    def cmd_loop_read(self, line_count, file_path, _script):
        """
        Loop, Read, FileName
        Iterates the body (between the opening { and its matching }) once per
        line in FileName. Sets A_LoopReadLine and A_Index.
        Returns the line index of the closing brace so execute_script skips it.
        """
        file_path = str(self.handle_variable(file_path)).strip()
        file_path = file_path.replace("\\", os.sep)
        # Find the matching closing brace for the loop.
        body_start, body_end = self._find_loop_body(line_count, _script)
        if body_start is None:
            return line_count

        try:
            with open(file_path, "r", encoding="utf-8-sig", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            self.local_variables["ErrorLevel"] = 1
            return body_end

        for idx, raw in enumerate(lines, start=1):
            self.local_variables["A_LoopReadLine"] = raw
            self.local_variables["A_Index"] = idx
            self.execute_script(body_start, body_end)
            if self.flow in ("break",):
                self.flow = None
                break

            if self.flow in ("continue",):
                self.flow = None
                continue

        return body_end

    def cmd_loop_parse(self, line_count, source, delimiters, omit_chars, _script):
        """
        Loop, Parse, InputVar [, Delimiters, OmitChars]
        Iterates the body once per token of source split by delimiters.
        Sets A_LoopField and A_Index.
        """
        source = str(self.handle_variable(source))
        if delimiters is None or str(delimiters).strip() == "":
            # AHK default: each character is its own field.
            fields = list(source)
        else:
            delims = str(self.handle_variable(delimiters))
            if delims == "`n":
                delims = "\n"
            elif delims == "`r":
                delims = "\r"
            elif delims == "`t":
                delims = "\t"
            # Split on any of the delimiter characters.
            pattern = "[" + re.escape(delims) + "]"
            fields = re.split(pattern, source)
        omit = ""
        if omit_chars:
            omit = str(self.handle_variable(omit_chars))
        body_start, body_end = self._find_loop_body(line_count, _script)
        if body_start is None:
            return line_count

        idx = 0
        for field in fields:
            if omit:
                field = field.strip(omit)
                if field == "":
                    continue

            idx += 1
            self.local_variables["A_LoopField"] = field
            self.local_variables["A_Index"] = idx
            self.execute_script(body_start, body_end)
            if self.flow == "break":
                self.flow = None
                break

            if self.flow == "continue":
                self.flow = None
                continue

        return body_end

    def _find_loop_body(self, open_line, _script):
        """
        Given the index of the `Loop ... {` line, return
        (first_body_line, closing_brace_line). Returns (None, open_line) if the
        body cannot be located.
        """
        depth = 1
        body_start = None
        for i in range(open_line + 1, len(_script)):
            stripped = _script[i].strip()
            # Count braces outside of strings/comments (best-effort).
            if stripped.startswith(";"):
                continue

            opens = stripped.count("{")
            closes = stripped.count("}")
            if body_start is None and opens == 0 and closes == 0:
                body_start = i
            depth += opens - closes
            if depth <= 0:
                return (body_start if body_start is not None else open_line + 1), i

        return None, open_line

    def cmd_gosub(self, line):
        try:
            arguments = [p.strip() for p in line.split(",")]
            function_name = arguments[1]
            start = self.labels_start[function_name]
            end = self.labels_end[function_name]
            self.execute_script(start, end, self.script)
            # Return inside a GoSub ends the subroutine, not the caller.
            if self.flow == "return":
                self.flow = None
            return 0

        except KeyError as e:
            return e

    def _has_unquoted_math_operator(self, expr):
        return bool(re.search(r"(?<![\"'])[+\-*/](?![\"'])", str(expr or "")))

    def handle_math(self, value, mode="auto"):
        """
        Unified math evaluator. `mode` selects behavior:
        "auto"     -> try single-op fast path, then expression eval (old handle_math)
        "number"   -> coerce to a number; unset/blank -> 0 (old _ahk_float / _to_number)
        "int"      -> same as "number" but return int (old _to_number(as_int=True))
        "expr"     -> full expression eval only (old _eval_math)
        Returns a float/int on success, or the original value unchanged if the
        expression is not safely evaluable (matches old handle_math behavior).
        """
        raw = "" if value is None else str(value).strip()
        if mode == "number":
            return self._to_number(raw, as_int=False)

        if mode == "int":
            return self._to_number(raw, as_int=True)

        if mode == "expr":
            return self._eval_math_expr(raw)

        # mode == "auto"
        if raw == "":
            return 0.0

        m = _MATH_OP_RE.match(raw)
        if m:
            left = self._to_number(m.group(1))
            right = self._to_number(m.group(3))
            op = m.group(2)
            if op == "+":
                return left + right

            if op == "-":
                return left - right

            if op == "*":
                return left * right

            if op == "/":
                return left / right

        return self._eval_math_expr(raw)

    def _to_number(self, token, as_int=False, _depth=0):
        """Coerce one operand to float/int. Unset/blank/non-numeric -> 0.
        _depth bounds recursive variable/expression expansion so a variable whose
        value refers to itself (directly or indirectly) cannot recurse forever.
        """
        if _depth > 20:
            return 0 if as_int else 0.0

        raw = "" if token is None else str(token).strip()
        if raw == "":
            return 0 if as_int else 0.0

        # Direct literal.
        try:
            n = float(raw)
            return int(n) if as_int else n

        except (TypeError, ValueError):
            pass

        # Variable or %Var%.
        resolved = self.handle_variable(raw)
        if resolved is None or resolved == "":
            return 0 if as_int else 0.0

        try:
            n = float(resolved)
            return int(n) if as_int else n

        except (TypeError, ValueError):
            pass

        # Last resort: expression eval.
        result = self._eval_math_expr(str(resolved), _depth=_depth + 1)
        try:
            n = float(result)
            return int(n) if as_int else n

        except (TypeError, ValueError):
            return 0 if as_int else 0.0

    def _eval_math_expr(self, expr, _depth=0):
        """
        Evaluate a math expression after substituting known variables.
        Unset identifiers become 0 (AHK v1 expression semantics).
        Returns the original expression unchanged if it is not safely evaluable,
        or if it contains no math operators (so plain strings / bare names stay strings).
        """
        original = "" if expr is None else str(expr)
        if _depth > 20:
            return original

        expr = original
        # Plain strings or bare identifiers (no operators / parens) must not be
        # coerced to 0. Only real expressions are evaluated.
        if not self._has_unquoted_math_operator(expr) and "(" not in expr and ")" not in expr:
            return original

        # Expand %Var% to numeric values.
        expr = _VAR_RE.sub(
            lambda m: str(self._to_number(m.group(1), _depth=_depth + 1)), expr
        )
        # Replace bare identifiers: known var -> its numeric value, else 0.
        def repl_ident(m):
            found = self.local_variables.get(
                m.group(0), self.builtin_variables.get(m.group(0))
            )
            return str(self._to_number(found, _depth=_depth + 1)) if found is not None else "0"

        expr = _IDENT_RE.sub(repl_ident, expr)
        expr = expr.replace(" ", "")
        # Safety: only digits, operators, parentheses; no call-like "x(".
        if not _MATH_SAFE_RE.fullmatch(expr) or re.search(r"[\d)]\(", expr):
            return original  # return original unchanged (not the substituted form)

        try:
            return eval(expr, {"__builtins__": {}}, {})

        except Exception:
            return original

    def handle_concat(self, value):
        """
        Evaluate an AHK v1 string expression (used by .=).
        Quoted literals stay literal. Bare identifiers and %Var% resolve
        (missing -> ""). Space and '.' concatenate terms.
        Example: FileName "|"  ->  <FileName> + "|"
        """
        s = "" if value is None else str(value)
        n = len(s)
        i = 0
        parts = []
        escapes = {"n": "\n", "t": "\t", "r": "\r", "s": " ", "`": "`"}
        while i < n:
            ch = s[i]
            if ch.isspace() or ch == ".":
                i += 1
                continue

            if ch in "\"'":
                quote = ch
                i += 1
                buf = []
                while i < n and s[i] != quote:
                    if s[i] == "`" and i + 1 < n:
                        nxt = s[i + 1]
                        buf.append(escapes.get(nxt, nxt))
                        i += 2
                        continue

                    buf.append(s[i])
                    i += 1
                if i < n:
                    i += 1
                parts.append("".join(buf))
                continue

            pct = re.match(r"%([A-Za-z_][A-Za-z0-9_]*)%", s[i:])
            if pct:
                found = self.local_variables.get(pct.group(1), self.builtin_variables.get(pct.group(1), None))
                parts.append("" if found is None else str(found))
                i += pct.end()
                continue

            ident = re.match(r"[A-Za-z_][A-Za-z0-9_]*", s[i:])
            if ident:
                found = self.local_variables.get(ident.group(0), self.builtin_variables.get(ident.group(0), None))
                parts.append("" if found is None else str(found))
                i += ident.end()
                continue

            num = re.match(r"\d+(?:\.\d+)?", s[i:])
            if num:
                parts.append(num.group(0))
                i += num.end()
                continue

            parts.append(ch)
            i += 1
        return "".join(parts)

    def handle_variable(self, value, line=0, scan_functions=True):
        """
        Single entry point for variable/string resolution.
        Modes (inferred from `value`):
        - Full function call "Func(args)"        -> handle_function (returns raw)
        - Pure "%Var%" or "%Var%..." string      -> expand, return string
        - Whole-token identifier "Name"          -> lookup; "" if missing
        - Whole-token literal "42" / "3.14"      -> int/float
        - Quoted string "\"abc\""                -> inner text (with %Var% expanded)
        - Literals "true"/"false"                -> bool
        - Anything else                          -> returned unchanged
        `scan_functions=False` skips the leading full-call check (used internally
        when the caller already knows `value` is not a bare call).
        """
        if value is None:
            return ""

        raw = str(value)
        # Keep A_TickCount fresh (pre-existing behavior).
        if "A_TickCount" in raw:
            self.builtin_variables["A_TickCount"] = int(time.perf_counter() * 1000)
        stripped = raw.strip()
        # 1. Whole value is a function call -> evaluate it (result kept as-is).
        if scan_functions:
            m = _FULL_CALL_RE.match(stripped)
            if m:
                fn, kind = self._lookup_function(m.group(1))
                if fn is not None:
                    if kind == "builtin":
                        return self.handle_function(fn, m.group(2), line=line)

                    start = self.functions_start[fn]
                    end = self.functions_end[fn]
                    self.execute_script(start, end)
                    if self.flow == "return":
                        self.flow = None
                    return raw

        # 2. Pure "%Var%" -> single lookup (fast path, avoids regex overhead).
        if _VAR_RE.fullmatch(stripped):
            return self._var_string(_VAR_RE.fullmatch(stripped).group(1))

        # 3. Percent expansion anywhere in the string (the old _expand_percents /
        #    handle_string_variables behavior).
        if "%" in raw:
            return _VAR_RE.sub(

                lambda m: self._var_string(m.group(1)), raw
            )
        # 4. Boolean literals (AHK v1 expression form).
        lowered = stripped.lower()
        if lowered == "true":
            return True

        if lowered == "false":
            return False

        # 5. Whole-token identifier -> variable lookup.
        if _IDENT_RE.fullmatch(stripped):
            return self._var_string(stripped)

        # 6. Quoted string -> strip quotes, expand %Var% inside.
        if len(stripped) >= 2 and stripped[0] == stripped[-1] and stripped[0] in "\"'":
            inner = stripped[1:-1]
            return _VAR_RE.sub(

                lambda m: self._var_string(m.group(1)), inner
            )
        # 7. Numeric literal -> keep as string (callers coerce when needed).
        #    Matches the old behavior: handle_variable did not convert bare numbers.
        return raw

    def _var_string(self, name):
        """Internal helper: return variable value as str ("" if unset)."""
        found = self.local_variables.get(name, self.builtin_variables.get(name))
        return "" if found is None else str(found)

    def _lookup_function(self, name):
        """
        Return (resolved_name_or_callable, kind) where kind is "builtin"|"user".
        Returns (None, None) if unknown. Case-insensitive.
        """
        if name in self.builtin_functions and callable(self.builtin_functions[name]):
            return self.builtin_functions[name], "builtin"

        if name in self.functions_start and name in self.functions_end:
            return name, "user"

        lowered = str(name).lower()
        for key, fn in self.builtin_functions.items():
            if key.lower() == lowered and callable(fn):
                return fn, "builtin"

        for key in self.functions_start:
            if key.lower() == lowered and key in self.functions_end:
                return key, "user"

        return None, None

    def handle_function(self, fn_or_callable, params_or_args, line=0):
        """
        Two calling conventions to support both old call sites:
        handle_function(func_name_str, params_str)   -> looks up + resolves args
        handle_function(callable, args_list)         -> coerces args + calls
        handle_function(callable, params_str)        -> resolves then calls
        Built-in calls are fully evaluated and the result is returned.
        User-function calls execute the body and return the raw expression text
        (preserving the old behavior where return values were not captured).
        """
        # Always treat a string second argument as a raw params string to split.
        if isinstance(params_or_args, str):
            if isinstance(fn_or_callable, str):
                name = fn_or_callable
                found, kind = self._lookup_function(name)
                if found is None:
                    return None

                if kind == "user":
                    start = self.functions_start[found]
                    end = self.functions_end[found]
                    self.execute_script(start, end)
                    if self.flow == "return":
                        self.flow = None
                    return f"{name}({params_or_args})"

                args = self._resolve_call_args(params_or_args, line)
                return found(*args)

            # callable + params string
            args = self._resolve_call_args(params_or_args, line)
            return fn_or_callable(*args)

        # Convention B: already-split args list
        args = self._coerce_call_args(params_or_args, line)
        return fn_or_callable(*args)

    def _resolve_call_args(self, params_str, line):
        """Split a comma-separated arg string and resolve each argument."""
        return self._coerce_call_args(self.split_args(params_str), line)

    def _coerce_call_args(self, args, line):
        """Resolve each argument: quoted literals stay literal (with %Var%),
        bare args get embedded calls resolved first, then variable lookup,
        then numeric coercion, then math."""
        out = []
        for arg in args:
            arg = "" if arg is None else str(arg).strip()
            # Quoted literal: keep inner text, expand %Var% only.
            if len(arg) >= 2 and arg[0] == arg[-1] and arg[0] in "\"'":
                inner = arg[1:-1]
                out.append(_VAR_RE.sub(lambda m: self._var_string(m.group(1)), inner))
                continue

            # Resolve embedded Func(...) calls anywhere inside the arg.
            arg = self._resolve_embedded_calls(arg, line)
            # Then normal variable/literal handling (skip the full-call branch:
            # we just flattened it).
            resolved = self.handle_variable(arg, line, scan_functions=False)
            # Numeric coercion (previous behavior). Only try math on a
            # non-empty string: handle_math("") returns 0.0, which would
            # silently turn an unresolved identifier into a numeric zero.
            if isinstance(resolved, str):
                s = resolved.strip()
                if s == "":
                    pass  # keep "" — unset variable stays an empty string

                elif _INT_RE.fullmatch(s):
                    resolved = int(s)
                elif _FLOAT_RE.fullmatch(s):
                    resolved = float(s)
                else:
                    math_result = self.handle_math(s)
                    if math_result != resolved:
                        resolved = math_result
            out.append(resolved)
        return out

    def _resolve_embedded_calls(self, expr, line=0):
        """
        Replace Func(args) substrings with their computed values.
        Built-ins are substituted; user functions stop substitution (their return
        value cannot be captured from here), matching the old behavior.
        """
        expr = "" if expr is None else str(expr)
        while True:
            m = _CALL_RE.search(expr)
            if not m:
                break

            name, params = m.group(1), m.group(2)
            found, kind = self._lookup_function(name)
            if found is None:
                break  # unknown -> leave alone, avoid infinite loop

            if kind == "user":
                break  # cannot substitute a user-function return value

            args = self._resolve_call_args(params, line)
            expr = expr[:m.start()] + str(found(*args)) + expr[m.end():]
        return expr

    def read_ini(self, filename):
        for encoding in ("utf-8-sig", "utf-8", "utf-16", "cp1252"):
            try:
                with open(filename, "r", encoding=encoding) as f:
                    return f.readlines()

            except UnicodeError:
                pass

        raise UnicodeError(f"Unable to read {filename}")

    def cmd_ini(self, current_line, next_line):
        parts = [x.strip() for x in current_line.split(",")]
        command = parts[0].lower()
        next_line_processed = next_line.replace(" ", "")
        next_cmd = (next_line_processed or "").lower()
        # IniRead, OutputVar, Filename, Section, Key, Default=ERROR
        if command == "iniread":
            if len(parts) < 5:
                raise SyntaxError(f"{current_line}, IniRead requires OutputVar, Filename, Section, Key")

            output_var, filename, section, key = parts[1:5]
            default = parts[5] if len(parts) > 5 else "ERROR"
            # Handle Variable
            filename = self.handle_variable(filename)
            if section.startswith("%"):
                section = self.handle_variable(section)
            if key.startswith("%"):
                key = self.handle_variable(key)
            if default.startswith("%"):
                default = self.handle_variable(default)
            # Handle Concatenation
            # Same guard as handle_variable: a bare name like Settings is a
            # literal section/key, not a variable. handle_concat would look it
            # up and turn a missing name into "".
            filename = self.handle_concat(filename)
            if section.startswith("%"):
                section = self.handle_concat(section)
            if key.startswith("%"):
                key = self.handle_concat(key)
            if default.startswith("%"):
                default = self.handle_concat(default)
            # Strip Surrounding Quotes If Present
            filename = filename.strip('"').strip("'")
            section = section.strip('"').strip("'")
            key = key.strip('"').strip("'")
            default = default.strip('"').strip("'")
            # Fix macOS bugs with \
            if sys.platform != "win32":
                filename = filename.replace("\\", "/")
            # Start With The Default; Only Overwrite If The Key Is Actually Found
            value = default
            # Load Settings (Use Cache)
            if filename != self.cached_file:
                # Flush any pending write for the previous file
                if self.save_cache and self.cached_file:
                    try:
                        with open(self.cached_file, "w", encoding="utf-16") as f:
                            f.writelines(self.save_cache)
                    except Exception as e:
                        print(f"Failed to flush INI cache for '{self.cached_file}': {e}")
                    self.save_cache = []
                self.load_cache = {}  # Clear cache if file changes
            self.cached_file = filename
            if filename in self.load_cache:
                # print(f"[Load] Cache hit: {filename}")
                lines = self.load_cache[filename]
            else:
                # print(f"[Load] Cache miss: {filename}")
                if os.path.exists(filename):
                    try:
                        lines = self.read_ini(filename)
                    except Exception:
                        lines = []
                else:
                    lines = []
                self.load_cache[filename] = lines
            current_section = None
            for line in lines:
                stripped = line.strip()
                if stripped.startswith("[") and stripped.endswith("]"):
                    current_section = stripped[1:-1]
                    continue

                if current_section != section:
                    continue

                if "=" in stripped:
                    k, v = stripped.split("=", 1)
                    if k.strip() == key:
                        value = v.rstrip("\r\n")
                        break

            self.local_variables[output_var] = value
            if next_cmd.startswith("iniread"):
                pass

            else:
                self.load_cache = {}
            return

        # IniWrite, Value, Filename, Section, Key
        elif command == "iniwrite":
            if len(parts) < 5:
                raise SyntaxError( f"{current_line}: IniWrite requires Value, Filename, Section, Key")

            value, filename, section, key = parts[1:5]
            # Resolve %Var% References
            value = self.handle_variable(value)
            filename = self.handle_variable(filename)
            if section.startswith("%"):
                section = self.handle_variable(section)
            if key.startswith("%"):
                key = self.handle_variable(key)
            filename = self.handle_concat(filename)
            if section.startswith("%"):
                section = self.handle_concat(section)
            if key.startswith("%"):
                key = self.handle_concat(key)
            filename = filename.strip('"').strip("'")
            section = section.strip('"').strip("'")
            key = key.strip('"').strip("'")
            # Fix macOS paths
            if sys.platform != "win32":
                filename = filename.replace("\\", "/")
            # Load Settings (Use Cache)
            if filename != self.cached_file:
                # Flush any pending write for the previous file
                if self.save_cache and self.cached_file:
                    try:
                        with open(self.cached_file, "w", encoding="utf-16") as f:
                            f.writelines(self.save_cache)
                    except Exception as e:
                        print(f"Failed to flush INI cache for '{self.cached_file}': {e}")
                    self.save_cache = []
                self.load_cache = {}  # Clear cache if file changes
            self.cached_file = filename
            if filename in self.load_cache:
                lines = self.load_cache[filename]
            else:
                if os.path.exists(filename):
                    try:
                        lines = self.read_ini(filename)
                    except Exception as e:
                        print(f"[IniWrite] read failed for {filename}: {e}")
                        lines = []
                else:
                    lines = []
                self.load_cache[filename] = lines
            found_section = False
            written = False
            output = []
            for line in lines:
                stripped = line.strip()
                # Section header
                if stripped.startswith("[") and stripped.endswith("]"):
                    # We reached the next section without finding the key.
                    if found_section and not written:
                        output.append(f"{key}={value}\n")
                        written = True
                    current_section = stripped[1:-1]
                    found_section = (current_section == section)
                    output.append(line)
                    continue

                # Existing key
                if found_section and "=" in stripped:
                    k, _ = stripped.split("=", 1)
                    if k.strip() == key:
                        output.append(f"{key}={value}\n")
                        written = True
                        continue

                output.append(line)
            # Section does not exist
            if not found_section:
                if output and not output[-1].endswith("\n"):
                    output.append("\n")
                output.append(f"[{section}]\n")
                output.append(f"{key}={value}\n")
            # Section exists but key does not
            elif not written:
                output.append(f"{key}={value}\n")
            # Update in-memory cache so later commands see the change immediately
            self.load_cache[filename] = output
            # Defer disk write if the next command is also IniWrite (batch consecutive writes)
            if next_cmd.startswith("iniwrite"):
                # print(f"[Save] Cache update: {filename}")
                self.save_cache = output
            else:
                # print(f"[Save] Cache reset: {filename}")
                try:
                    with open(filename, "w", encoding="utf-16") as f:
                        f.writelines(output)
                except Exception as e:
                    print(f"Failed to write INI file '{filename}': {e}")
                self.save_cache = []
            return

    def cmd_guicontrol(self, current_line):
        parts = [x.strip() for x in current_line.split(",", 3)]
        # GuiControl, Subcommand, Control, Value
        while len(parts) < 4:
            parts.append("")
        _, subcommand, control, value = parts
        widget = self.gui_controls.get(control)
        if widget is None:
            return

        if "%" in value:
            value = self.handle_variable(value)
        subcommand = subcommand.lower()
        if subcommand == "":
            if value == "":
                return

            # Set Text/Value (Or Image File For Picture/Image Controls)
            if isinstance(widget, tk.Entry):
                widget.delete(0, tk.END)
                widget.insert(0, value)
            elif isinstance(widget, ttk.Combobox):
                widget.set(value)
            elif isinstance(widget, ttk.Checkbutton):
                widget.invoke() if bool(value) != bool(widget.instate(["selected"])) else None
            elif getattr(widget, "_is_gui_image", False):
                pass

            elif isinstance(widget, tk.Label):
                widget.config(text=value)
            elif isinstance(widget, tk.Button):
                widget.config(text=value)
        elif subcommand == "enable":
            widget.configure(state="normal")
        elif subcommand == "disable":
            widget.configure(state="disabled")
        elif subcommand == "hide":
            widget.place_forget()
        elif subcommand == "show":
            if control not in self.gui_place_info or widget is None:
                return

            info = self.gui_place_info[control]
            place_kwargs = {
                "x": info["x"],
                "y": info["y"],
            }
            if "width" in info and info["width"] is not None:
                place_kwargs["width"] = info["width"]
            if "height" in info and info["height"] is not None:
                place_kwargs["height"] = info["height"]
            widget.place(**place_kwargs)
    def _cmd_inputbox(self, line):
        """
        InputBox, OutputVar [, Title, Prompt, HIDE, Width, Height, X, Y, Font, Timeout, Default]
        Shows a modal Tkinter dialog with a text entry. The typed text is stored
        in OutputVar. ErrorLevel is set to 1 if the user cancelled (or the dialog
        was closed), 0 otherwise — matching AHK v1 semantics.
        """
        _, separator, raw_arguments = line.partition(",")
        arguments = [p.strip() for p in (self.split_args(raw_arguments) if separator else [])]
        # Pad to 12 so indexing is safe.
        arguments += [""] * (12 - len(arguments))
        output_var = arguments[0]
        title      = arguments[1] or "InputBox"
        prompt     = arguments[2] or ""
        hide       = arguments[3]
        width      = arguments[4]
        height     = arguments[5]
        default    = arguments[11]
        # Resolve variables / escapes in user-visible strings
        title  = str(self.handle_variable(title))
        prompt = str(self.handle_variable(prompt)).replace("`n", "\n").replace("`r", "\r")
        default = str(self.handle_variable(default))
        try:
            w = int(float(self.handle_variable(width))) if width else 0
        except (TypeError, ValueError):
            w = 0
        try:
            h = int(float(self.handle_variable(height))) if height else 0
        except (TypeError, ValueError):
            h = 0
        # Build the dialog on the Tk main thread.
        result = {"value": None, "cancelled": True}
        done = threading.Event()
        def _show_dialog():
            dialog = tk.Toplevel(self)
            dialog.title(title)
            dialog.resizable(False, False)
            dialog.transient(self)
            dialog.grab_set()
            # Geometry: use AHK defaults when width/height are 0.
            dlg_w = w if w > 0 else 380
            dlg_h = h if h > 0 else 140
            try:
                x = self.winfo_rootx() + (self.winfo_width()  - dlg_w) // 2
                y = self.winfo_rooty() + (self.winfo_height() - dlg_h) // 2
                dialog.geometry(f"{dlg_w}x{dlg_h}+{x}+{y}")
            except Exception:
                dialog.geometry(f"{dlg_w}x{dlg_h}")
            tk.Label(dialog, text=prompt, justify="left", anchor="w",
                    wraplength=max(200, dlg_w - 40)).pack(
                fill="x", padx=12, pady=(10, 4))
            entry = tk.Entry(dialog, show="*" if str(hide).strip() not in ("", "0") else "")
            entry.insert(0, default)
            entry.pack(fill="x", padx=12, pady=4)
            entry.focus_set()
            entry.select_range(0, tk.END)
            btn_row = tk.Frame(dialog)
            btn_row.pack(fill="x", padx=12, pady=(6, 10))
            def _ok(_event=None):
                result["value"] = entry.get()
                result["cancelled"] = False
                dialog.destroy()
            def _cancel(_event=None):
                result["value"] = default
                result["cancelled"] = True
                dialog.destroy()
            tk.Button(btn_row, text="OK",     width=10, command=_ok).pack(side="right", padx=(6, 0))
            tk.Button(btn_row, text="Cancel", width=10, command=_cancel).pack(side="right")
            dialog.bind("<Return>", _ok)
            dialog.bind("<Escape>", _cancel)
            dialog.protocol("WM_DELETE_WINDOW", _cancel)
            dialog.wait_window()
            done.set()
        # Tk is not thread-safe; schedule on the main thread if we're not on it.
        try:
            if threading.current_thread() is threading.main_thread():
                _show_dialog()
            else:
                self.after(0, _show_dialog)
                done.wait()
        except Exception:
            traceback.print_exc()
            self.local_variables[output_var] = default
            self.local_variables["ErrorLevel"] = 1
            return

        self.local_variables[output_var] = result["value"] if result["value"] is not None else default
        self.local_variables["ErrorLevel"] = 1 if result["cancelled"] else 0
    def cmd_stringgetpos(self, line, line_count=0):
        """StringGetPos, OutputVar, InputVar, SearchText [, L|R, Offset]"""
        _, separator, raw_arguments = line.partition(",")
        arguments = self.split_args(raw_arguments) if separator else []
        if len(arguments) < 3:
            self.local_variables["ErrorLevel"] = 1
            return

        out_var  = arguments[0].strip()
        text     = str(self.handle_variable(arguments[1]))
        needle   = str(self.handle_variable(arguments[2]))
        direction = "L"
        offset = 0
        if len(arguments) >= 4 and arguments[3].strip():
            direction = str(self.handle_variable(arguments[3])).strip().upper() or "L"
        if len(arguments) >= 5 and arguments[4].strip():
            try:
                offset = int(float(self.handle_variable(arguments[4])))
            except (TypeError, ValueError):
                offset = 0
        if direction.startswith("R"):
            # Search from the right; offset counts from the right end.
            if offset > 0:
                end = len(text) - offset
                idx = text.rfind(needle, 0, end)
            else:
                idx = text.rfind(needle)
        else:
            start = max(0, offset)
            idx = text.find(needle, start)
        if idx == -1:
            self.local_variables[out_var] = -1
            self.local_variables["ErrorLevel"] = 1
        else:
            self.local_variables[out_var] = idx
            self.local_variables["ErrorLevel"] = 0
    def cmd_stringreplace(self, line, line_count=0):
        """StringReplace, OutputVar, InputVar, SearchText [, ReplaceText, All]"""
        _, separator, raw_arguments = line.partition(",")
        arguments = self.split_args(raw_arguments) if separator else []
        if len(arguments) < 3:
            self.local_variables["ErrorLevel"] = 1
            return

        out_var  = arguments[0].strip()
        text     = str(self.handle_variable(arguments[1]))
        search   = str(self.handle_variable(arguments[2]))
        replace  = str(self.handle_variable(arguments[3])) if len(arguments) >= 4 and arguments[3].strip() else ""
        mode     = str(self.handle_variable(arguments[4])).strip().lower() if len(arguments) >= 5 else ""
        if mode == "all":
            new_text = text.replace(search, replace)
        else:
            new_text = text.replace(search, replace, 1)
        self.local_variables[out_var] = new_text
        self.local_variables["ErrorLevel"] = 0 if new_text != text else 1
    def cmd_stringtrimright(self, line, line_count=0):
        """StringTrimRight, OutputVar, InputVar, Count"""
        _, separator, raw_arguments = line.partition(",")
        arguments = self.split_args(raw_arguments) if separator else []
        if len(arguments) < 3:
            self.local_variables["ErrorLevel"] = 1
            return

        out_var = arguments[0].strip()
        text    = str(self.handle_variable(arguments[1]))
        try:
            count = int(float(self.handle_variable(arguments[2])))
        except (TypeError, ValueError):
            count = 0
        self.local_variables[out_var] = text[:-count] if count > 0 else text
        self.local_variables["ErrorLevel"] = 0
    def cmd_stringlower(self, line, line_count=0):
        """StringLower, OutputVar, InputVar [, T]"""
        _, separator, raw_arguments = line.partition(",")
        arguments = self.split_args(raw_arguments) if separator else []
        if len(arguments) < 2:
            self.local_variables["ErrorLevel"] = 1
            return

        out_var = arguments[0].strip()
        text    = str(self.handle_variable(arguments[1]))
        self.local_variables[out_var] = text.lower()
        self.local_variables["ErrorLevel"] = 0
    def cmd_stringupper(self, line, line_count=0):
        """StringUpper, OutputVar, InputVar [, T]"""
        _, separator, raw_arguments = line.partition(",")
        arguments = self.split_args(raw_arguments) if separator else []
        if len(arguments) < 2:
            self.local_variables["ErrorLevel"] = 1
            return

        out_var = arguments[0].strip()
        text    = str(self.handle_variable(arguments[1]))
        self.local_variables[out_var] = text.upper()
        self.local_variables["ErrorLevel"] = 0
    def refresh_windows(self):
        """
        Rebuild the window cache. active_windows stays owner -> title.
        window_list holds the richer records _find_window / WinActivate need
        (hwnd, title, exe, class_name, geometry) without a second enumeration.
        """
        self.active_windows = {}
        self.window_list = []
        if sys.platform == "win32":
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            kernel32 = ctypes.windll.kernel32
            user32 = ctypes.windll.user32
            def win_owner(hwnd):
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
                if not handle:
                    return "Unknown", ""

                try:
                    size = wintypes.DWORD(260)
                    buf = ctypes.create_unicode_buffer(size.value)
                    if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                        exe = os.path.basename(buf.value) or ""
                        owner = os.path.splitext(exe)[0] or "Unknown"
                        return owner, exe

                    return "Unknown", ""

                finally:
                    kernel32.CloseHandle(handle)
            for window in gw.getAllWindows():
                title = window.title or "<no title>"
                hwnd = getattr(window, "_hWnd", None) or getattr(window, "_hwnd", None)
                owner, exe = win_owner(hwnd) if hwnd else ("Unknown", "")
                class_name = ""
                if hwnd:
                    try:
                        class_buf = ctypes.create_unicode_buffer(256)
                        user32.GetClassNameW(hwnd, class_buf, 256)
                        class_name = class_buf.value or ""
                    except Exception:
                        class_name = ""
                self.active_windows[owner] = title
                self.window_list.append({ "hwnd": int(hwnd) if hwnd else 0, "title": title, "exe": exe, "class_name": class_name, "left": int(getattr(window, "left", 0) or 0), "top": int(getattr(window, "top", 0) or 0), "width": int(getattr(window, "width", 0) or 0), "height": int(getattr(window, "height", 0) or 0), })
        elif sys.platform == "darwin":
            # Get a list of on-screen windows (excluding desktop elements)
            window_list = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListExcludeDesktopElements | Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID)
            for window in window_list:
                owner = window.get(Quartz.kCGWindowOwnerName, "Unknown") or "Unknown"
                title = window.get(Quartz.kCGWindowName, "<no title>") or "<no title>"
                bounds = window.get(Quartz.kCGWindowBounds, {}) or {}
                hwnd = window.get(Quartz.kCGWindowNumber, 0) or 0
                self.active_windows[owner] = title
                self.window_list.append({ "hwnd": int(hwnd) if hwnd else 0, "title": title, "exe": owner if owner != "Unknown" else "", "class_name": "", "left": int(bounds.get("X", 0) or 0), "top": int(bounds.get("Y", 0) or 0), "width": int(bounds.get("Width", 0) or 0), "height": int(bounds.get("Height", 0) or 0), })
        elif sys.platform.startswith("linux"):
            # Import is `display as Xdisplay`; reuse the shared connection.
            disp = _get_xdisplay()
            root = disp.screen().root
            NET_CLIENT_LIST = disp.intern_atom("_NET_CLIENT_LIST")
            NET_WM_NAME = disp.intern_atom("_NET_WM_NAME")
            NET_WM_PID = disp.intern_atom("_NET_WM_PID")
            UTF8_STRING = disp.intern_atom("UTF8_STRING")
            prop = root.get_full_property(NET_CLIENT_LIST, X.AnyPropertyType)
            if not prop:
                return

            for win_id in prop.value:
                try:
                    window = disp.create_resource_object("window", win_id)
                except Exception:
                    continue

                title = None
                try:
                    net_name = window.get_full_property(NET_WM_NAME, UTF8_STRING)
                    if net_name and net_name.value:
                        raw = net_name.value
                        title = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
                except Exception:
                    pass

                if not title:
                    try:
                        wm_name = window.get_wm_name()
                        if wm_name:
                            title = wm_name if isinstance(wm_name, str) else str(wm_name)
                    except Exception:
                        pass

                if not title:
                    title = "<no title>"
                owner = "Unknown"
                try:
                    pid_prop = window.get_full_property(NET_WM_PID, X.AnyPropertyType)
                    if pid_prop and pid_prop.value:
                        comm_path = f"/proc/{int(pid_prop.value[0])}/comm"
                        with open(comm_path, "r", encoding="utf-8") as comm:
                            owner = comm.read().strip() or owner
                except Exception:
                    pass

                class_name = ""
                class_instance = ""
                try:
                    wm_class = window.get_wm_class()
                    if wm_class:
                        class_instance = wm_class[0] if wm_class else ""
                        class_name = wm_class[1] if len(wm_class) > 1 else wm_class[0]
                        if owner == "Unknown":
                            owner = class_name or class_instance or owner
                except Exception:
                    pass

                left, top, width, height = 0, 0, 0, 0
                try:
                    geom = window.get_geometry()
                    width, height = geom.width, geom.height
                    try:
                        abs_coords = root.translate_coords(window, 0, 0)
                        left, top = abs_coords.x, abs_coords.y
                    except Exception:
                        left, top = geom.x, geom.y
                except Exception:
                    pass

                self.active_windows[owner] = title
                self.window_list.append({ "hwnd": int(win_id), "title": title, "exe": owner if owner != "Unknown" else (class_instance or ""), "class_name": class_name, "left": left, "top": top, "width": width, "height": height, })
    def _parse_window_criteria(self, criteria):
        """
        Parse AHK-style window matching criteria.
        Returns dict with keys: title, exe, class_name, hwnd
        Examples:
            "Roblox"
            "ahk_exe RobloxPlayerBeta.exe"
            "My Title ahk_exe notepad.exe"
            "ahk_class Notepad"
        """
        criteria = str(criteria or "").strip().strip('"').strip("'")
        result = {
            "title": None,
            "exe": None,
            "class_name": None,
            "hwnd": None,
        }
        if not criteria:
            return result

        remaining = criteria
        m = re.search(r"\bahk_exe\s+([^\s]+)", remaining, re.IGNORECASE)
        if m:
            result["exe"] = m.group(1)
            remaining = remaining[:m.start()] + remaining[m.end():]
        m = re.search(r"\bahk_class\s+([^\s]+)", remaining, re.IGNORECASE)
        if m:
            result["class_name"] = m.group(1)
            remaining = remaining[:m.start()] + remaining[m.end():]
        m = re.search(r"\bahk_id\s+([^\s]+)", remaining, re.IGNORECASE)
        if m:
            try:
                result["hwnd"] = int(m.group(1), 0)
            except ValueError:
                pass

            remaining = remaining[:m.start()] + remaining[m.end():]
        title = remaining.strip()
        if title:
            result["title"] = title
        return result

    def _window_matches(self, info, criteria):
        """
        info: dict with at least title, exe, class_name, hwnd (platform normalised)
        criteria: from _parse_window_criteria
        """
        if criteria.get("hwnd") is not None:
            if info.get("hwnd") != criteria["hwnd"]:
                return False

        if criteria.get("exe"):
            want = criteria["exe"].lower()
            want_base = want[:-4] if want.endswith(".exe") else want
            have = (info.get("exe") or "").lower()
            have_base = have[:-4] if have.endswith(".exe") else have
            if want not in have and want_base not in have_base and have_base not in want_base:
                return False

        if criteria.get("class_name"):
            if (info.get("class_name") or "").lower() != criteria["class_name"].lower():
                return False

        if criteria.get("title"):
            title = (info.get("title") or "")
            if criteria["title"].lower() not in title.lower():
                return False

        if not any([criteria.get("title"), criteria.get("exe"),
                    criteria.get("class_name"), criteria.get("hwnd") is not None]):
            return False

        return True

    def _find_window(self, criteria_str):
        """Find the first matching window. Returns info dict or None."""
        self.refresh_windows()
        criteria = self._parse_window_criteria(criteria_str)
        for info in self.window_list:
            if self._window_matches(info, criteria):
                return info

        return None

    def win_exist(self, criteria=""):
        """AHK-compatible WinExist. Returns True if a matching window is found."""
        return self._find_window(criteria) is not None

    def cmd_wingetactivetitle(self, line, line_count=0):
        """
        WinGetActiveTitle, OutputVar
        Stores the title of the active (foreground) window in OutputVar.
        Also sets ErrorLevel to 0 on success and 1 if no title could be obtained.
        Platform support:
        - Windows: GetForegroundWindow + GetWindowTextW
        - macOS:   NSWorkspace frontmostApplication -> localizedName
        - Linux:   Xlib _NET_ACTIVE_WINDOW -> _NET_WM_NAME
        """
        _, separator, raw_arguments = line.partition(",")
        arguments = self.split_args(raw_arguments) if separator else []
        if not arguments or not arguments[0].strip():
            self.local_variables["ErrorLevel"] = 1
            return

        output_var = arguments[0].strip()
        title = ""
        try:
            if sys.platform == "win32":
                # Foreground window -> window text
                fg_hwnd = user32.GetForegroundWindow()
                if fg_hwnd:
                    length = user32.GetWindowTextLengthW(fg_hwnd)
                    if length > 0:
                        buf = ctypes.create_unicode_buffer(length + 1)
                        user32.GetWindowTextW(fg_hwnd, buf, length + 1)
                        title = buf.value
            elif sys.platform == "darwin":
                # Frontmost app's localized name
                ws = AppKit.NSWorkspace.sharedWorkspace()
                app = ws.frontmostApplication()
                if app is not None:
                    name = app.localizedName()
                    title = str(name) if name is not None else ""
            elif sys.platform.startswith("linux"):
                d = _get_xdisplay()
                root = d.screen().root
                NET_ACTIVE_WINDOW = d.intern_atom("_NET_ACTIVE_WINDOW")
                NET_WM_NAME = d.intern_atom("_NET_WM_NAME")
                UTF8_STRING = d.intern_atom("UTF8_STRING")
                active = root.get_full_property(NET_ACTIVE_WINDOW, X.AnyPropertyType)
                if active and active.value:
                    win_id = active.value[0]
                    win = d.create_resource_object("window", win_id)
                    name_prop = win.get_full_property(NET_WM_NAME, UTF8_STRING)
                    if name_prop and name_prop.value:
                        raw = name_prop.value
                        title = raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
                    else:
                        # Fallback to WM_NAME
                        wm_name = win.get_wm_name()
                        if wm_name:
                            title = wm_name
        except Exception:
            # Never crash the macro over a title lookup failure.
            title = ""
        self.local_variables[output_var] = title
        self.local_variables["ErrorLevel"] = 0 if title else 1
    def cmd_winactivate(self, action):
        """
        WinActivate [, WinTitle]
        Brings the matching window to the foreground.
        """
        # Parse: Winactivate, Title   Or   Winactivate Title
        if "," in action:
            _, rest = action.split(",", 1)
            criteria = rest.strip()
        else:
            parts = action.split(None, 1)
            criteria = parts[1] if len(parts) > 1 else ""
        criteria = self.handle_variable(criteria)
        info = self._find_window(criteria)
        if info is None:
            return

        if sys.platform == "win32":
            try:
                user32 = ctypes.windll.user32
                hwnd = info["hwnd"]
                # Restore If Minimized
                if user32.IsIconic(hwnd):
                    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
            except Exception:
                print(traceback.format_exc())
        elif sys.platform == "darwin":
            try:
                # Prefer Process Name (Exe) For Activation
                process_name = info.get("exe") or ""
                title = info.get("title") or ""
                if process_name:
                    script = f'''
                    tell application "System Events"
                        set frontmost of process "{process_name}" to true
                    end tell
                    '''
                else:
                    # Fallback By Title (Less Reliable)
                    script = f'''
                    tell application "System Events"
                        set procs to every process whose name contains "{title}"
                        if (count of procs) > 0 then
                            set frontmost of item 1 of procs to true
                        end if
                    end tell
                    '''
                subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=3)
            except Exception:
                print(traceback.format_exc())
        elif sys.platform.startswith("linux"):
            try:
                d = Xdisplay.Display()
                win = d.create_resource_object("window", info["hwnd"])
                win.set_input_focus(X.RevertToParent, X.CurrentTime)
                win.configure(stack_mode=X.Above)
                d.sync()
                d.close()
            except Exception:
                print(traceback.format_exc())
    def cmd_wingetpos(self, action):
        """
        WinGetPos, OutX, OutY, OutWidth, OutHeight [, WinTitle]
        Retrieves the position and size of the matching window.
        """
        if "," not in action:
            return

        _, rest = action.split(",", 1)
        parts = [p.strip() for p in rest.split(",")]
        while len(parts) < 5:
            parts.append("")
        out_x, out_y, out_w, out_h, criteria = parts[:5]
        criteria = self.handle_variable(criteria)
        info = self._find_window(criteria)
        if info is None:
            # AHK leaves the variables unchanged if not found; set to 0 for safety.
            if out_x:
                self.local_variables[out_x] = 0
            if out_y:
                self.local_variables[out_y] = 0
            if out_w:
                self.local_variables[out_w] = 0
            if out_h:
                self.local_variables[out_h] = 0
            return

        if out_x:
            self.local_variables[out_x] = info["left"]
        if out_y:
            self.local_variables[out_y] = info["top"]
        if out_w:
            self.local_variables[out_w] = info["width"]
        if out_h:
            self.local_variables[out_h] = info["height"]
    def get_screen_dpi(self):
        if sys.platform == "win32":
            try:
                user32 = ctypes.windll.user32
                if hasattr(user32, "GetDpiForSystem"):
                    screen_dpi = user32.GetDpiForSystem()
                else:
                    LOGPIXELSX = 88
                    hdc = user32.GetDC(0)
                    gdi32 = ctypes.windll.gdi32
                    screen_dpi = gdi32.GetDeviceCaps(hdc, LOGPIXELSX)
                    user32.ReleaseDC(0, hdc)
            except Exception:
                screen_dpi = 96
        else:
            screen_dpi = 96
        return screen_dpi

    def cmd_hotkey(self, action):
        """
        Emulate AHK Hotkey command (basic On/Off support):
            Hotkey, %StartKey%, StartMacro, On
            Hotkey, %StopKey%, StopMacro, Off
        Syntax supported:
            Hotkey, KeyName, LabelName, On|Off
            Hotkey, KeyName, LabelName  (defaults to On)
        """
        if "," not in action:
            return

        _, rest = action.split(",", 1)
        parts = [p.strip() for p in rest.split(",")]
        while len(parts) < 3:
            parts.append("")
        key_name = parts[0]
        label_name = parts[1]
        state = parts[2].lower() if parts[2] else "on"
        # Resolve %Var% in the key (Hotkey, %StartKey%, StartMacro, On).
        # Do not run a bare label through handle_variable — missing names become "".
        if "%" in str(key_name):
            key_name = self.handle_variable(key_name)
        if "%" in str(label_name):
            label_name = self.handle_variable(label_name)
        key_name = str(key_name).strip().upper()
        label_name = str(label_name).strip()
        if not key_name:
            return

        normalized_key = self._normalize_hotkey_name(key_name)
        if not normalized_key:
            return

        if state in ("on", "1", "true", "toggle"):
            self.hotkeys[normalized_key] = label_name
            # print(f"{normalized_key}:: {label_name}")
        elif state in ("off", "0", "false"):
            self.hotkeys.pop(normalized_key, None)
            # print(f"{normalized_key}:: None")
    def _normalize_pynput_key(self, key):
        """Convert a pynput key event to an AHK-style uppercase key name (F1, A, SPACE, etc.)."""
        try:
            if key is None:
                return None

            if hasattr(key, "char") and key.char is not None:
                char = key.char
                if char in {"\r", "\n"}:
                    return "ENTER"

                if char == " ":
                    return "SPACE"

                return char.upper()

            name = str(key).replace("Key.", "").upper()
            aliases = {
                "SPACE": "SPACE",
                "ENTER": "ENTER",
                "RETURN": "ENTER",
                "ESC": "ESCAPE",
                "ESCAPE": "ESCAPE",
                "BACKSPACE": "BACKSPACE",
                "TAB": "TAB",
                "SHIFT": "SHIFT",
                "CTRL": "CTRL",
                "CONTROL": "CTRL",
                "CTRL_L": "CTRL",
                "CTRL_R": "CTRL",
                "ALT": "ALT",
                "ALT_L": "ALT",
                "ALT_R": "ALT",
                "CMD": "LWIN",
                "CMD_L": "LWIN",
                "CMD_R": "RWIN",
                "SUPER": "LWIN",
                "SUPER_L": "LWIN",
                "SUPER_R": "RWIN",
                "LEFT": "LEFT",
                "RIGHT": "RIGHT",
                "UP": "UP",
                "DOWN": "DOWN",
                "PAGEUP": "PGUP",
                "PAGEDOWN": "PGDN",
                "HOME": "HOME",
                "END": "END",
                "INSERT": "INSERT",
                "DELETE": "DELETE",
                "CAPSLOCK": "CAPSLOCK",
            }
            return aliases.get(name, name)

        except Exception:
            return None

    def _normalize_hotkey_name(self, key_name):
        """Normalize AHK-style hotkey names so they can be compared with pynput events."""
        if key_name is None:
            return ""

        raw = str(key_name).strip().replace(" ", "")
        if not raw:
            return ""

        modifiers = []
        main_parts = []
        i = 0
        while i < len(raw):
            ch = raw[i]
            if ch == "^":
                modifiers.append("CTRL")
                i += 1
            elif ch == "!":
                modifiers.append("ALT")
                i += 1
            elif ch == "+":
                modifiers.append("SHIFT")
                i += 1
            elif ch == "#":
                modifiers.append("LWIN")
                i += 1
            else:
                j = i
                while j < len(raw) and raw[j] not in "^!+#":
                    j += 1
                token = raw[i:j].upper()
                if token in {"CTRL", "CONTROL", "CTL"}:
                    modifiers.append("CTRL")
                elif token in {"ALT"}:
                    modifiers.append("ALT")
                elif token in {"SHIFT"}:
                    modifiers.append("SHIFT")
                elif token in {"WIN", "LWIN", "RWIN", "SUPER", "LSUPER", "RSUPER"}:
                    modifiers.append("LWIN")
                else:
                    main_parts.append(token)
                i = j
        if not main_parts:
            return self.find_hotkey_combo(modifiers)

        main = "".join(main_parts)
        return self.find_hotkey_combo(modifiers, main)

    _MODIFIER_KEYS = {"CTRL", "ALT", "SHIFT", "LWIN", "RWIN"}
    _MODIFIER_ORDER = ("CTRL", "ALT", "SHIFT", "LWIN", "RWIN")
    def find_hotkey_combo(self, modifiers, main=""):
        """Build a stable CTRL+ALT+SHIFT+LWIN+KEY string for lookup."""
        present = {str(m).upper() for m in modifiers if m}
        # Treat either Windows/Command key as the same modifier for matching.
        if "RWIN" in present:
            present.add("LWIN")
        mods = [m for m in self._MODIFIER_ORDER if m in present and m != "RWIN"]
        main = str(main).upper().strip() if main else ""
        if not main:
            return "+".join(mods)

        if not mods:
            return main

        return "+".join(mods + [main])

    def _lookup_label(self, label_name):
        """Find a label by exact name, then case-insensitive name."""
        if not label_name:
            return None

        if label_name in self.labels_start:
            return label_name

        wanted = str(label_name).lower()
        for name in self.labels_start:
            if name.lower() == wanted:
                return name

        return None

    def _dispatch_hotkey(self, combo, target):
        """Run a hotkey target in its own thread. Ignore the hotkey if it is already running."""
        if target is None or target == "":
            return

        # Do not start another thread if this hotkey is already running.
        existing_thread = self._hotkey_threads.get(combo)
        if existing_thread is not None and existing_thread.is_alive():
            return

        def run():
            try:
                if isinstance(target, list):
                    self.execute_script(0, len(target), target, False)
                else:
                    label = self._lookup_label(str(target).strip())
                    if label is None:
                        return

                    start = self.labels_start[label]
                    end = self.labels_end[label]
                    self.execute_script(start, end, self.script, False)
                if self.flow == "return":
                    self.flow = None
            except Exception:
                print(traceback.format_exc())
            finally:
                # Only remove this hotkey's thread if it is still the
                # thread registered for this combo.
                current_thread = threading.current_thread()
                if self._hotkey_threads.get(combo) is current_thread:
                    self._hotkey_threads.pop(combo, None)
        thread = threading.Thread(target=run, daemon=True)
        self._hotkey_threads[combo] = thread
        thread.start()
    def on_key_press(self, key):
        """Dispatch a registered hotkey when a pynput key press matches a known binding."""
        normalized = self._normalize_pynput_key(key)
        if normalized is None:
            return

        if normalized in self._MODIFIER_KEYS:
            self._active_hotkey_modifiers.add(normalized)
            return

        combo = self.find_hotkey_combo(self._active_hotkey_modifiers, normalized)
        # A key press without a registered hotkey is normal; avoid KeyError.
        target = self.hotkeys.get(combo, None)
        if target is None:
            return

        self._dispatch_hotkey(combo, target)
    def on_key_release(self, key):
        """Clear active modifiers when a modifier key is released."""
        normalized = self._normalize_pynput_key(key)
        if normalized is None:
            return

        if normalized in self._MODIFIER_KEYS:
            self._active_hotkey_modifiers.discard(normalized)
    def capture_single_frame(self):
        """
        Capture a single full-screen frame.
        Used as a fallback when capture_loop_* returns no frame.
        """
        if sys.platform == "darwin":
            image = Quartz.CGWindowListCreateImage(
                Quartz.CGRectInfinite,
                Quartz.kCGWindowListOptionOnScreenOnly,
                Quartz.kCGNullWindowID,
                Quartz.kCGWindowImageDefault
            )
            if image is None:
                return None

            return cgimage_to_srgb_numpy(image)

        else:
            scale = self._get_scale_factor()
            with MSS() as sct:
                monitor = {
                    "top": 0,
                    "left": 0,
                    "width": int(SCREEN_WIDTH * scale),
                    "height": int(SCREEN_HEIGHT * scale),
                }
                return np.asarray(sct.grab(monitor))[:, :, :3]

    def capture_loop_mss(self):
        """Continuous capture loop for the macro."""
        self.capture_id = 0
        scale = get_scale_factor()
        with MSS() as sct:
            monitor = {
                "top": 0,
                "left": 0,
                "width": int(SCREEN_WIDTH * scale),
                "height": int(SCREEN_HEIGHT * scale),
            }
            while True:
                if self.scan_delay < 1.0:
                    self.scan_delay += 0.01
                    self.capture_frame = np.asarray(sct.grab(monitor))[:, :, :3]
                    self.capture_id += 1
                time.sleep(self.scan_delay)
    def capture_loop_quartz(self):
        """Continuous capture loop for the macro (macOS)."""
        self.capture_id = 0
        while True:
            if self.scan_delay < 1.0:
                if sys.platform == "darwin":
                    image = Quartz.CGWindowListCreateImage(Quartz.CGRectInfinite, Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID, Quartz.kCGWindowImageDefault)
                else:
                    image = None
                if image is None:
                    time.sleep(0.01)
                    continue

                frame = cgimage_to_srgb_numpy(image)
                if frame is None:
                    time.sleep(0.01)
                    continue

                self.scan_delay += 0.01
                self.capture_frame = frame
                self.capture_id += 1
            time.sleep(self.scan_delay)
    def ahk_hex_to_python(self, bgr_str):
        # Remove '0x' or '0X' prefix and clean spaces
        clean_str = re.sub(r'^0[xX]', '', bgr_str.strip()).strip()
        # Extract BB, GG, RR parts
        blue = clean_str[0:2]
        green = clean_str[2:4]
        red = clean_str[4:6]
        # Reorder to RRGGBB with '#'
        return f"#{red.upper()}{green.upper()}{blue.upper()}"

    def bgr_to_hex(self, color_str):
        """
        Convert AHK color string to #RRGGBB for pixel_search.
        If mode is 'Fast', treats input as 0xBBGGRR and converts to #RRGGBB.
        Otherwise (RGB mode), treats input as 0xRRGGBB and converts to #RRGGBB.
        """
        if not color_str:
            return None

        clean = str(color_str).lstrip("0x").lstrip("0X").strip()
        if len(clean) != 6:
            return None

        # Default to Fast mode (BGR input) if color_mode is not set
        mode = getattr(self, "color_mode", "Fast")
        if mode == "Fast":
            # 0xBBGGRR -> #RRGGBB
            blue = clean[0:2]
            green = clean[2:4]
            red = clean[4:6]
            return f"#{red.upper()}{green.upper()}{blue.upper()}"

        else:
            # RGB mode: 0xRRGGBB -> #RRGGBB
            return f"#{clean.upper()}"

    def _hex_to_bgr(self, hex_str):
        """Convert #RRGGBB hex string to (b, g, r) tuple for BGR frame matching."""
        if not hex_str:
            return 0, 0, 0

        clean = str(hex_str).lstrip("#").strip()
        if len(clean) != 6:
            return 0, 0, 0

        try:
            r = int(clean[0:2], 16)
            g = int(clean[2:4], 16)
            b = int(clean[4:6], 16)
            return b, g, r

        except ValueError:
            return 0, 0, 0

    def bgr_to_python(self, b, g, r):
        return f"#{r:02X}{g:02X}{b:02X}"

    def pixel_search(self, frame, hex, tolerance, mode=0):
        """
        Searches for the first or last pixel based on mode.
        Mode 0: First pixel; Mode 1: Last pixel
        """
        if frame is None or frame.size == 0:
            return None, None

        if mode not in (0, 1):
            raise RuntimeError("Invalid detection mode")

        # Convert Tolerance To Int First, Handling String Inputs
        try:
            tolerance = int(tolerance)
        except (ValueError, TypeError):
            tolerance = 0  # or some default value
        # Failsafe: None Hex
        if hex is None:
            return None, None

        try:
            tolerance = int(np.clip(tolerance, 0, 255))
            b, g, r = self._hex_to_bgr(hex)
            target = np.array([b, g, r], dtype=np.int32)
            frame_i = frame.astype(np.int32)
            diff = frame_i - target
            mask = np.sqrt(np.sum(diff ** 2, axis=-1)) <= tolerance
            coords = np.argwhere(mask)
            if coords.size > 0:
                if mode == 0:
                    y, x = coords[0]
                else:
                    y, x = coords[-1]
                return int(x), int(y)

        except Exception:
            print(traceback.format_exc())
            return None, None

        return None, None

    def pixel_get_color(self, frame, x, y):
        """
        Returns the color at the specified pixel coordinates.
        Args:
            frame: The image/frame to read from (numpy array)
            x: X coordinate (column)
            y: Y coordinate (row)
        Returns:
            Tuple of (b, g, r) values if successful, None otherwise
        """
        if frame is None or frame.size == 0:
            return None, None, None

        try:
            x = int(x)
            y = int(y)
            # Get frame dimensions
            height, width = frame.shape[:2]
            # Bounds check
            if x < 0 or x >= width or y < 0 or y >= height:
                return None, None, None

            # Extract pixel color (BGR format)
            pixel = frame[y, x]
            # Handle both color and grayscale images
            if len(pixel.shape) == 0:  # Grayscale
                b = g = r = int(pixel)
            else:
                b, g, r = int(pixel[0]), int(pixel[1]), int(pixel[2])
            return b, g, r

        except (ValueError, TypeError, IndexError):
            print(traceback.format_exc())
            return None, None, None

    def cmd_pixelsearch(self, line):
        # Process Line
        # PixelSearch, OutputVarX, OutputVarY, X1, Y1, X2, Y2, ColorID [, Variation, Mode]
        # Output vars stay as names. Coordinates, color, and variation
        # accept literals, %Var%, and bare identifiers (FishBarLeft, etc.).
        try:
            self.scan_delay = 0.01
            self.last_capture_id = self.capture_id
            _, args = line.split(",", 1)
            arguments = [p.strip() for p in args.split(",")]
            # 1. Resolve coordinate arguments (literals, %Var%, bare names, simple math)
            x1 = self._to_number(arguments[2], as_int=True)
            y1 = self._to_number(arguments[3], as_int=True)
            x2 = self._to_number(arguments[4], as_int=True)
            y2 = self._to_number(arguments[5], as_int=True)
            # 2. Handle search mode properly (keeping it within 0 or 1 as pixel_search expects)
            search_mode = 0
            if x1 > x2 or y1 > y2:
                search_mode = 1  # Last pixel mode
            # 3. Use the integer coordinates for slicing
            left = min(x1, x2)
            top = min(y1, y2)
            right = max(x1, x2)
            bottom = max(y1, y2)
            if self.capture_frame is None:
                self.capture_frame = self.capture_single_frame()
            img = self.capture_frame[top:bottom, left:right]
            color_raw = self.handle_variable(arguments[6]) if len(arguments) > 6 else ""
            color = self.bgr_to_hex(color_raw)
            tolerance = self._to_number(arguments[7], as_int=True) if len(arguments) > 7 else 0
            x, y = self.pixel_search(img, color, tolerance, search_mode)
            # Adjust x, y back to global frame coordinates if needed,
            # depending on whether pixel_search returns local or global offsets.
            # Only assign when a match was found (pixel_search returns None, None otherwise).
            # AHK: ErrorLevel = 0 if found, 1 if not found.
            if x is not None and y is not None:
                self.local_variables[arguments[0]] = x + left
                self.local_variables[arguments[1]] = y + top
                self.local_variables["ErrorLevel"] = 0
            else:
                self.local_variables["ErrorLevel"] = 1
        except Exception:
            print(traceback.format_exc())
            self.local_variables["ErrorLevel"] = 1
    def cmd_pixelgetcolor(self, line):
        # Process Line
        # PixelGetColor, OutputVar, X, Y [, Mode]
        try:
            self.scan_delay = 0.01
            self.last_capture_id = self.capture_id
            _, args = line.split(",", 1)
            arguments = [p.strip() for p in args.split(",")]
            x = self._to_number(arguments[1], as_int=True)
            y = self._to_number(arguments[2], as_int=True)
            if self.capture_frame is None:
                self.capture_frame = self.capture_single_frame()
            b, g, r = self.pixel_get_color(self.capture_frame, x, y)
            if b is None:
                self.local_variables["ErrorLevel"] = 1
                return

            hex = self.bgr_to_python(b, g, r)
            self.local_variables[arguments[0]] = hex
            self.local_variables["ErrorLevel"] = 0
        except Exception:
            print(traceback.format_exc())
            self.local_variables["ErrorLevel"] = 1
    def _send_key(self, key2, backend2, delay2=0.05, click_type=0):
        """
        Send a keyboard event.
        delay2: Delay between press and release, in milliseconds (AHK SetKeyDelay style).
                Converted to seconds for the sleep calls.
        click_type:
            0 = click (press + release)   [default]
            1 = hold (press only)
            2 = release (release only)
        """
        key = str(key2)
        backend = str(backend2).lower()
        try:
            delay = abs(float(delay2)) / 1000.0
        except (ValueError, TypeError):
            delay = 0.1
        # Mouse buttons requested via Send (AHK {LButton}/{RButton}/{MButton}/etc.)
        # Use the shared SEND_MOUSE_TOKENS so the mapping lives in one place.
        key_lower = key.lower()
        if key_lower in SEND_MOUSE_TOKENS:
            button, kind = SEND_MOUSE_TOKENS[key_lower]
            if kind.startswith("wheel"):
                # Discrete wheel tick; down/up click_type is ignored.
                direction = kind[len("wheel"):]
                self._click_at(None, None, backend2, button=None,
                               action=f"wheel{direction}", click_count=1)
                return

            if click_type == 1:
                action = "down"
            elif click_type == 2:
                action = "up"
            else:
                action = "click"
            # Track physical button state for GetKeyState
            if button in ("left", "right", "middle"):
                if action == "down":
                    self._mouse_buttons_down.add(button)
                elif action == "up":
                    self._mouse_buttons_down.discard(button)
                elif action == "click":
                    # Track the button for the duration of the click so a concurrent
                    # GetKeyState call (e.g. from a hotkey thread on MaxThreadsPerHotkey 2)
                    # observes the button as down instead of racing the OS input queue.
                    self._mouse_buttons_down.add(button)
                    try:
                        self._click_at(None, None, backend2, button=button, action=action)
                    finally:
                        self._mouse_buttons_down.discard(button)
                    return

            # Pass original backend so _click_at receives the same value used by Click.
            self._click_at(None, None, backend2, button=button, action=action)
            return

        # Known multi-character special key names (case-insensitive).
        # Plain multi-character strings that do not match these (e.g. "10", "abc")
        # are sent as individual character keystrokes, matching AHK Send behavior.
        special_names = {
            "lbutton", "rbutton", "mbutton", "xbutton1", "xbutton2",
            "wheelup", "wheeldown", "wheelleft", "wheelright",
            "enter", "return", "tab", "space", "esc", "escape", "backspace", "delete",
            "up", "down", "left", "right", "shift", "ctrl", "control", "alt",
            "pause", "capslock", "pageup", "pgup", "pagedown", "pgdn", "end", "home",
            "insert", "win", "lwin", "rwin", "apps", "numlock", "scrolllock",
            "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12",
            "f13", "f14", "f15", "f16", "f17", "f18", "f19", "f20", "f21", "f22", "f23", "f24",
        }
        # Sequence of plain characters (not a named special key)
        if (click_type == 0 and len(key) > 1 and key.lower() not in special_names):
            for char in key:
                self._send_key(char, backend2, delay2, click_type)
            return

        if backend == "input":
            send_key(key, delay=delay, click_type=click_type)
        elif backend == "event":
            # Convert Special Key Names
            special_keys = {
                "enter": Key.enter,
                "return": Key.enter,
                "tab": Key.tab,
                "space": Key.space,
                "esc": Key.esc,
                "escape": Key.esc,
                "backspace": Key.backspace,
                "delete": Key.delete,
                "up": Key.up,
                "down": Key.down,
                "left": Key.left,
                "right": Key.right,
            }
            key_obj = special_keys.get(key.lower(), key)
            try:
                if click_type == 0:
                    keyboard_controller.press(key_obj)
                    time.sleep(delay)
                    keyboard_controller.release(key_obj)
                elif click_type == 1:
                    keyboard_controller.press(key_obj)
                elif click_type == 2:
                    keyboard_controller.release(key_obj)
            except Exception as e:
                full_error = traceback.format_exc()
                print(full_error)
        elif backend == "play":
            try:
                if click_type == 0:
                    pyautogui.keyDown(key)
                    time.sleep(delay)
                    pyautogui.keyUp(key)
                elif click_type == 1:
                    pyautogui.keyDown(key)
                elif click_type == 2:
                    pyautogui.keyUp(key)
            except Exception as e:
                full_error = traceback.format_exc()
                print(full_error)
    def _click_at(self, x, y, backend, button="left", action="click", click_count=1):
        # Convert Coordinates If Needed (Retina Scaling)
        if x is not None and y is not None:
            if sys.platform == "darwin":
                scale = get_scale_factor()
                x = int(x / scale)
                y = int(y / scale)
        # --- Wheel events (no button, discrete direction) -------------------
        wheel_map = {
            "wheelup":   "up",
            "wheeldown": "down",
            "wheelleft": "left",
            "wheelright":"right",
        }
        if action in wheel_map:
            direction = wheel_map[action]
            backend_l = str(backend).lower() if backend else ""
            if backend_l == "input":
                if sys.platform == "win32":
                    # MOUSEEVENTF_WHEEL / HWHEEL. Windows convention: positive = up/right.
                    MOUSEEVENTF_WHEEL  = 0x0800
                    MOUSEEVENTF_HWHEEL = 0x1000
                    WHEEL_DELTA = 120
                    if direction == "up":
                        windll.mouse_event(MOUSEEVENTF_WHEEL, 0, 0,  WHEEL_DELTA, 0)
                    elif direction == "down":
                        windll.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, -WHEEL_DELTA, 0)
                    elif direction == "right":
                        windll.mouse_event(MOUSEEVENTF_HWHEEL, 0, 0,  WHEEL_DELTA, 0)
                    elif direction == "left":
                        windll.mouse_event(MOUSEEVENTF_HWHEEL, 0, 0, -WHEEL_DELTA, 0)
                else:
                    # macOS / Linux: synthesize via pynput's mouse_controller.
                    # pynput does not expose horizontal scroll portably; approximate
                    # left/right with horizontal scroll on Windows only (handled
                    # above), and fall through to vertical for macOS/Linux.
                    if direction == "up":
                        mouse_controller.scroll(0, 1)
                    elif direction == "down":
                        mouse_controller.scroll(0, -1)
                    # left/right: not portable here — no-op on macOS/Linux.
            elif backend_l == "event":
                if direction == "up":
                    mouse_controller.scroll(0, 1)
                elif direction == "down":
                    mouse_controller.scroll(0, -1)
                # horizontal wheel is not portable via pynput; no-op.
            elif backend_l == "play":
                if direction == "up":
                    pyautogui.scroll(1)
                elif direction == "down":
                    pyautogui.scroll(-1)
                elif direction == "right":
                    pyautogui.hscroll(1)
                elif direction == "left":
                    pyautogui.hscroll(-1)
            return

        # Resolve Backend-Specific Button Names.
        backend = str(backend).lower() if backend else ""
        if backend == "input":
            # Separate Branches For Windows And macOS/Linux Mouse Events.
            if sys.platform == "win32":
                if x is not None and y is not None:
                    windll.SetCursorPos(x, y)
                    windll.mouse_event(MOUSEEVENTF_MOVE, 0, 1, 0, 0)
                button_flags = {
                    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
                    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
                    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
                }
                # X1 / X2 use MOUSEEVENTF_XDOWN / XUP with a per-button data value.
                MOUSEEVENTF_XDOWN = 0x0080
                MOUSEEVENTF_XUP   = 0x0100
                XBUTTON1 = 0x0001
                XBUTTON2 = 0x0002
                if button in ("x1", "x2"):
                    xdata = XBUTTON1 if button == "x1" else XBUTTON2
                    if action == "down":
                        windll.mouse_event(MOUSEEVENTF_XDOWN, 0, 0, xdata, 0)
                    elif action == "up":
                        windll.mouse_event(MOUSEEVENTF_XUP, 0, 0, xdata, 0)
                    else:
                        for i in range(click_count):
                            windll.mouse_event(MOUSEEVENTF_XDOWN, 0, 0, xdata, 0)
                            windll.mouse_event(MOUSEEVENTF_XUP,   0, 0, xdata, 0)
                            if i < click_count - 1:
                                time.sleep(0.03)
                    return

                down_flag, up_flag = button_flags.get(button, button_flags["left"])
                if action == "down":
                    windll.mouse_event(down_flag, 0, 0, 0, 0)
                elif action == "up":
                    windll.mouse_event(up_flag, 0, 0, 0, 0)
                else:
                    for i in range(click_count):
                        windll.mouse_event(down_flag, 0, 0, 0, 0)
                        windll.mouse_event(up_flag, 0, 0, 0, 0)
                        if i < click_count - 1:
                            time.sleep(0.03)
            else:
                if button in ("x1", "x2"):
                    # pynput / Xlib do not expose X-buttons portably; no-op.
                    return

                if x is not None and y is not None:
                    _move_mouse(x, y)
                    _move_mouse(x + 2, y + 2)
                    _move_mouse(x, y)
                if action == "down":
                    _mouse_event(button=button, press=True)
                elif action == "up":
                    _mouse_event(button=button, press=False)
                else:
                    for i in range(click_count):
                        _mouse_event(button=button, press=True)
                        _mouse_event(button=button, press=False)
                        if i < click_count - 1:
                            time.sleep(0.03)
        elif backend == "event":
            button_map = {
                "left": mouse.Button.left,
                "right": mouse.Button.right,
                "middle": mouse.Button.middle,
            }
            mouse_button = button_map.get(button)
            if mouse_button is None:
                return   # x1/x2 not supported via pynput

            if x is not None and y is not None:
                mouse_controller.position = (x, y)
            if action == "down":
                mouse_controller.press(mouse_button)
            elif action == "up":
                mouse_controller.release(mouse_button)
            else:
                for i in range(click_count):
                    mouse_controller.click(mouse_button)
                    if i < click_count - 1:
                        time.sleep(0.03)
        elif backend == "play":
            button_map = {
                "left": "left",
                "right": "right",
                "middle": "middle",
            }
            mouse_button = button_map.get(button)
            if mouse_button is None:
                return   # x1/x2 not supported via pyautogui in this path

            if x is not None and y is not None:
                pyautogui.moveTo(x, y)
            if action == "down":
                pyautogui.mouseDown(button=mouse_button)
            elif action == "up":
                pyautogui.mouseUp(button=mouse_button)
            else:
                for i in range(click_count):
                    pyautogui.click(button=mouse_button)
                    if i < click_count - 1:
                        time.sleep(0.03)
    def _cmd_send(self, action):
        """
        Parse AHK "Send" format into key, delay, and click type
        Supports:
        Send, 67
        Send, D
        Send, {Down}
        Send, {W down}
        Send, %Key%
        SendMode, Event
        """
        try:
            raw = "" if action is None else str(action).strip()
            if "," in raw:
                command, args = raw.split(",", 1)
            else:
                command, args = raw, ""
            command = command.strip()
            keys = args.strip()
            cmd_lower = command.lower()
            if cmd_lower == "sendmode":
                backend = keys.split(",", 1)[0].strip()
                backend = self.handle_variable(backend)
                if backend:
                    self.send_backend = backend
                return

            if cmd_lower == "sendinput":
                backend = "Input"
            elif cmd_lower == "sendevent":
                backend = "Event"
            elif cmd_lower == "sendplay":
                backend = "Play"
            else:
                backend = getattr(self, "send_backend", "Event")
            # Traditional Send: expand %Var%. A whole-token known variable
            # (including a numeric one) is also resolved; a missing name such
            # as D in "Send, D" stays the literal key.
            keys = self.handle_variable(keys)
            stripped = keys.strip()
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", stripped):
                found = self.local_variables.get(stripped, self.builtin_variables.get(stripped, None))
                if found is not None:
                    keys = str(found)
            click_type = 0
            brace = re.match(r"^\{(.+)\}$", str(keys).strip())
            if brace:
                inner = brace.group(1).strip()
                inner_parts = inner.split()
                if len(inner_parts) >= 2 and inner_parts[-1].lower() in ("down", "up"):
                    click_type = 1 if inner_parts[-1].lower() == "down" else 2
                    keys = " ".join(inner_parts[:-1])
                else:
                    keys = inner
            # AHK mouse tokens that Send can emit. Use the shared SEND_MOUSE_TOKENS.
            # Actions: down / up / click / wheelup / wheeldown / wheelleft / wheelright
            token_lower = str(keys).strip().lower()
            if token_lower in SEND_MOUSE_TOKENS:
                button, kind = SEND_MOUSE_TOKENS[token_lower]
                # Wheel events ignore the down/up click_type — they are discrete ticks.
                if kind.startswith("wheel"):
                    direction = kind[len("wheel"):]  # up / down / left / right
                    self._click_at(None, None, backend, button=None,
                                action=f"wheel{direction}", click_count=1)
                else:
                    # Honor an explicit {X down} / {X up} wrapper.
                    if click_type == 1:
                        action = "down"
                    elif click_type == 2:
                        action = "up"
                    else:
                        action = "click"
                    # Update our own tracked state so GetKeyState sees the change.
                    if button in ("left", "right", "middle"):
                        if action == "down":
                            self._mouse_buttons_down.add(button)
                        elif action == "up":
                            self._mouse_buttons_down.discard(button)
                        elif action == "click":
                            self._mouse_buttons_down.add(button)
                            try:
                                self._click_at(None, None, backend, button=button,
                                            action="click", click_count=1)
                            finally:
                                self._mouse_buttons_down.discard(button)
                            return

                    self._click_at(None, None, backend, button=button, action=action)
                return

            self._send_key(keys, backend, self.key_delay, click_type)
        except Exception as e:
            error = traceback.format_exc()
            print(error)
            return

        return

    def _cmd_click(self, action):
        """
        Parse AHK Click syntax and pass the resolved values to _click_at().
        Supported forms:
          Click
          Click, X, Y
          Click, X, Y, Down
          Click, X, Y, Up
          Click, X, Y, Right
          Click, X, Y, Down Right
          Click, Down Right
          Click, X, Y, Middle
        """
        try:
            # Split Off The Command Name; Args May Be Empty
            if "," in action:
                _, args = action.split(",", 1)
                parts = [p.strip() for p in args.split(",")]
            else:
                parts = []
            coords = []
            modifiers = []
            click_modifiers = {
                "right", "r", "left", "l", "middle", "m",
                "down", "up", "rel", "relative",
            }
            # Extract Coordinates And Modifier Words.
            # Resolve %Var% / identifiers / math before int() so
            # Click, %X%, %Y% and Click, X, Y do not become modifiers.
            for p in parts:
                if not p:
                    continue

                words = p.split()
                if words and all(word.lower() in click_modifiers for word in words):
                    for word in words:
                        modifiers.append(word.lower())
                    continue

                try:
                    coords.append(self._to_number(p, as_int=True))
                except (TypeError, ValueError):
                    for word in p.split():
                        modifiers.append(word.lower())
            # Resolve X/Y.
            if len(coords) >= 2:
                x, y = coords[0], coords[1]
            else:
                x, y = None, None
            # Resolve Button.
            button = "left"
            for word in modifiers:
                if word in {"right", "r"}:
                    button = "right"
                elif word in {"middle", "m"}:
                    button = "middle"
                elif word in {"left", "l"}:
                    button = "left"
            # Resolve Action.
            click_action = "click"
            for word in modifiers:
                if word == "down":
                    click_action = "down"
                elif word == "up":
                    click_action = "up"
            # Sendmode Determines The Backend Used By Click.
            backend = self.send_backend
            self._click_at(x, y, backend, button=button, action=click_action)
        except Exception as e:
            error = traceback.format_exc()
            print(error)
            return

    def _cmd_sleep(self, action):
        try:
            _, value = action.split(",", 1)
            ms = self._to_number(value, as_int=True)
            sleep_time = float(ms / 1000)
            # print(f"{action}\nValue: {value}\nms: {ms}, sleep time: {sleep_time}")
            time.sleep(sleep_time)
            return 0

        except Exception as e:
            return e

    def _cmd_mousemove(self, action):
        _, args = action.split(",", 1)
        parts = [p.strip() for p in args.split(",")]
        x = self._to_number(parts[0], as_int=True)
        y = self._to_number(parts[1], as_int=True)
        mouse_controller.position = (x, y)
    def _cmd_mousegetpos(self, action):
        # Ahk: Mousegetpos [, Outx, Outy]
        try:
            parts = []
            if "," in action:
                _, args = action.split(",", 1)
                parts = [p.strip() for p in args.split(",")]
            out_x = parts[0] if len(parts) > 0 else "MouseX"
            out_y = parts[1] if len(parts) > 1 else "MouseY"
            pos = mouse_controller.position
            self.local_variables[out_x] = int(pos[0])
            self.local_variables[out_y] = int(pos[1])
            return 0

        except Exception as e:
            return e

    def _warn_once(self, tag, message):
        """Print a diagnostic message at most once per tag."""
        if tag in self._warned_keys:
            return

        self._warned_keys.add(tag)
        try:
            print(f"[GetKeyState] {message}")
        except Exception:
            pass

if __name__ == "__main__":
    if open_mode == "Main Menu":
        app = MainGUI()
        app.mainloop()
    elif open_mode == "Playback":
        playback = Playback(playback_path)
