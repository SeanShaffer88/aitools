"""Synthetic window for offscreen_win32.py --self-test."""
import ctypes as C
from ctypes import wintypes as W
import sys

if __name__ == "__main__":
    show = C.WinDLL("user32", use_last_error=True).MessageBoxW
    show.argtypes = [W.HWND, W.LPCWSTR, W.LPCWSTR, W.UINT]
    show.restype = C.c_int
    raise SystemExit(0 if show(None, "Synthetic test. No user data.", sys.argv[1], 0) in (1, 2) else 1)
