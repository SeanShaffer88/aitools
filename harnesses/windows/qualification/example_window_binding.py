"""An invented splash-to-window trace and reference check, not native evidence."""
from dataclasses import replace
import json

from window_binding import Geometry, ProcessProof, StartupBinder, WindowSample, reference_fit, verify_reference


def example():
    process = ProcessProof(42, 100, 1, "synthetic-user", "vol:synthetic-file", "b" * 64)
    initial = Geometry(144, 1020, 810, 1044, 858, 30, 30, 0, 0, 1600, 1200)
    splash = replace(initial, client_width=0, client_height=0)
    binder = StartupBinder(process, 144)
    for ms, handle, geometry in ((0, 10, splash), (500, 20, initial),
                                 (1500, 20, initial), (2500, 20, initial)):
        bound = binder.observe(WindowSample(ms, process, handle, 42, True, geometry))
    if bound is None:
        raise AssertionError("synthetic trace failed to bind")
    fit = reference_fit(640, 480, expected_dpi=144, actual_dpi=144,
                        work_width=1600, work_height=1200, frame_width=24, frame_height=48)
    actual = replace(initial, client_width=fit.client_width, client_height=fit.client_height,
                     outer_width=fit.outer_width, outer_height=fit.outer_height)
    checked = verify_reference(bound, WindowSample(3000, process, 20, 42, True, actual), fit)
    return {"kind": "synthetic-only", "bound_handle": bound.handle, "dpi": checked.dpi,
            "client_pixels": [checked.client_width, checked.client_height], "native_tested": False}


if __name__ == "__main__":
    print(json.dumps(example(), sort_keys=True, separators=(",", ":")))
