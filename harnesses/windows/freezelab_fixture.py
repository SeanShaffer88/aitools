"""Private subprocess fixture for FreezeLab; no window is displayed."""

import ctypes as C
from ctypes import wintypes as W
import sys
import threading
from time import perf_counter_ns, sleep


def run(blocking):
    user = C.WinDLL("user32", use_last_error=True)
    user.PeekMessageW.argtypes = [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT]
    user.GetMessageW.argtypes = [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT]
    user.PostThreadMessageW.argtypes = [W.DWORD, W.UINT, W.WPARAM, W.LPARAM]
    user.SetTimer.argtypes = [W.HWND, C.c_size_t, W.UINT, C.c_void_p]
    user.SetTimer.restype = C.c_size_t
    user.KillTimer.argtypes = [W.HWND, C.c_size_t]
    user.DispatchMessageW.argtypes = [C.POINTER(W.MSG)]
    switch_message, finish_message = 0x8001, 0x8002
    ui_thread = threading.get_native_id()
    message = W.MSG()
    user.PeekMessageW(C.byref(message), None, 0, 0, 0)
    start = perf_counter_ns()

    def elapsed():
        return (perf_counter_ns() - start) // 1_000_000

    def record(event, timestamp=None):
        print(f"{event}:{elapsed() if timestamp is None else timestamp}", flush=True)

    def post(kind):
        if not user.PostThreadMessageW(ui_thread, kind, elapsed(), 0):
            raise C.WinError(C.get_last_error())

    def preview():
        sleep(0.100)
        post(switch_message)
        if not blocking:
            # Model uninterruptible background work that still posts a late result.
            sleep(0.650)
            post(finish_message)

    worker = threading.Thread(target=preview, daemon=True)
    generation = 0
    initial_generation = generation
    cancelled = False
    timer = user.SetTimer(None, 0, 25, None)
    if not timer:
        raise C.WinError(C.get_last_error())
    try:
        record("started", 0)
        worker.start()
        if blocking:
            sleep(0.750)
            post(finish_message)
        while True:
            result = user.GetMessageW(C.byref(message), None, 0, 0)
            if result <= 0:
                raise RuntimeError(f"UI message loop ended before preview completion ({result})")
            if message.message == switch_message:
                record("switch_requested", message.wParam)
                generation += 1
                record("switch_applied")
                cancelled = True
                record("cancel_applied")
            elif message.message == finish_message:
                record("preview_finished")
                record("stale_preview_discarded" if cancelled and generation != initial_generation
                       else "stale_preview_applied")
                break
            elif message.message == 0x0113:  # WM_TIMER
                record("heartbeat")
            else:
                user.DispatchMessageW(C.byref(message))
    finally:
        user.KillTimer(None, timer)


if __name__ == "__main__":
    run(sys.argv[1] == "blocking")
