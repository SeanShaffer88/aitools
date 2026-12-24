"""Pure policy for reviewed, externally acquired native window measurements.

This module never discovers, authenticates, focuses, captures, resizes or closes
an actual window. All values are supplied by a trusted native test controller.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

_MAX_DIMENSION = 32768
_MAX_COORDINATE = 131072
_MAX_INT64 = (1 << 63) - 1


class WindowRefused(ValueError):
    """Do not perform the native operation; preserve the reason as evidence."""


def _integer(label: str, value: int, low: int, high: int) -> None:
    if type(value) is not int or not low <= value <= high:
        raise WindowRefused(f"{label} out of bounds")


def _token(label: str, value: str) -> None:
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value):
        raise WindowRefused(f"invalid {label} token")


@dataclass(frozen=True)
class ProcessProof:
    """Already verified unique process identity, not a process lookup result.

    owner and image_id are bounded opaque tokens for the independently verified
    account and ordinary local file identity. start_tick distinguishes PID reuse.
    """

    pid: int
    start_tick: int
    session: int
    owner: str
    image_id: str
    image_sha256: str

    def __post_init__(self) -> None:
        _integer("PID", self.pid, 1, (1 << 32) - 1)
        _integer("process start", self.start_tick, 1, _MAX_INT64)
        _integer("session", self.session, 0, (1 << 32) - 1)
        _token("owner", self.owner)
        _token("file identity", self.image_id)
        if type(self.image_sha256) is not str or not re.fullmatch(r"[a-f0-9]{64}", self.image_sha256):
            raise WindowRefused("invalid image SHA-256")


@dataclass(frozen=True)
class Geometry:
    """Physical pixels measured in one DPI-aware coordinate space."""

    dpi: int
    client_width: int
    client_height: int
    outer_width: int
    outer_height: int
    x: int
    y: int
    work_x: int
    work_y: int
    work_width: int
    work_height: int

    def __post_init__(self) -> None:
        _integer("DPI", self.dpi, 48, 768)
        for name in ("client_width", "client_height", "outer_width", "outer_height"):
            _integer(name, getattr(self, name), 0, _MAX_DIMENSION)
        for name in ("x", "y", "work_x", "work_y"):
            _integer(name, getattr(self, name), -_MAX_COORDINATE, _MAX_COORDINATE)
        for name in ("work_width", "work_height"):
            _integer(name, getattr(self, name), 1, _MAX_DIMENSION)

    @property
    def complete(self) -> bool:
        return (0 < self.client_width <= self.outer_width and
                0 < self.client_height <= self.outer_height)


@dataclass(frozen=True)
class WindowSample:
    """A continuous observation of one already scoped process; handle 0 is absent."""

    elapsed_ms: int
    process: ProcessProof
    handle: int
    owner_pid: int | None
    visible: bool
    geometry: Geometry | None

    def __post_init__(self) -> None:
        _integer("elapsed milliseconds", self.elapsed_ms, 0, _MAX_INT64)
        if type(self.process) is not ProcessProof:
            raise WindowRefused("missing unique process proof")
        _integer("window handle", self.handle, 0, _MAX_INT64)
        if type(self.visible) is not bool:
            raise WindowRefused("invalid visibility")
        if self.handle == 0:
            if self.owner_pid is not None or self.visible or self.geometry is not None:
                raise WindowRefused("absent window has contradictory evidence")
        else:
            _integer("window owner PID", self.owner_pid, 1, (1 << 32) - 1)
        if self.geometry is not None and type(self.geometry) is not Geometry:
            raise WindowRefused("invalid geometry")


def _check_identity(expected: ProcessProof, sample: WindowSample) -> None:
    if type(sample) is not WindowSample or sample.process != expected:
        raise WindowRefused("process identity changed or unavailable")
    if sample.handle and sample.owner_pid != expected.pid:
        raise WindowRefused("foreign window owner")


@dataclass(frozen=True)
class BoundWindow:
    """Retained handle after startup: any missing/replaced handle is a hold."""

    process: ProcessProof
    handle: int
    dpi: int
    startup_geometry: Geometry
    bound_ms: int

    def __post_init__(self) -> None:
        if type(self.process) is not ProcessProof:
            raise WindowRefused("missing bound process proof")
        _integer("bound window handle", self.handle, 1, _MAX_INT64)
        _integer("bound DPI", self.dpi, 48, 768)
        _integer("bound timestamp", self.bound_ms, 0, _MAX_INT64)
        if (type(self.startup_geometry) is not Geometry or not self.startup_geometry.complete or
                self.startup_geometry.dpi != self.dpi):
            raise WindowRefused("invalid bound startup geometry")

    def check(self, sample: WindowSample) -> Geometry:
        """Stateless retained-identity check; the controller must prove sample freshness."""
        _check_identity(self.process, sample)
        if sample.handle != self.handle or not sample.visible:
            raise WindowRefused("bound window missing, replaced or not visible")
        if sample.elapsed_ms < self.bound_ms:
            raise WindowRefused("stale post-binding observation")
        if sample.geometry is None or not sample.geometry.complete:
            raise WindowRefused("bound window geometry incomplete")
        if sample.geometry.dpi != self.dpi:
            raise WindowRefused("bound window DPI changed")
        return sample.geometry


@dataclass
class StartupBinder:
    """Accept same-process splash replacement only BEFORE binding.

    Require equal, complete samples at the expected DPI, with sufficient dwell
    and bounded observation gaps. A mismatch is terminal for this instance.
    An independent native controller must re-prove ownership just before acting.
    """

    expected: ProcessProof
    dpi: int
    dwell_ms: int = 2000
    min_samples: int = 3
    max_gap_ms: int = 1500
    timeout_ms: int = 90000
    max_samples: int = 256
    _last_time: int | None = field(default=None, init=False, repr=False)
    _seen: int = field(default=0, init=False, repr=False)
    _candidate: tuple[int, Geometry] | None = field(default=None, init=False, repr=False)
    _first_ms: int = field(default=0, init=False, repr=False)
    _matches: int = field(default=0, init=False, repr=False)
    _bound: BoundWindow | None = field(default=None, init=False, repr=False)
    _refused: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        if type(self.expected) is not ProcessProof:
            raise WindowRefused("missing expected process proof")
        _integer("DPI", self.dpi, 48, 768)
        _integer("dwell", self.dwell_ms, 1, 60000)
        _integer("minimum samples", self.min_samples, 2, 256)
        _integer("maximum sample gap", self.max_gap_ms, 1, 30000)
        _integer("timeout", self.timeout_ms, self.dwell_ms, 300000)
        _integer("maximum samples", self.max_samples, self.min_samples, 4096)

    def observe(self, sample: WindowSample) -> BoundWindow | None:
        if self._refused:
            raise WindowRefused("binding observation already refused")
        try:
            _check_identity(self.expected, sample)
            if self._last_time is not None and sample.elapsed_ms <= self._last_time:
                raise WindowRefused("non-increasing observation time")
            gap = (self._last_time is not None and
                   sample.elapsed_ms - self._last_time > self.max_gap_ms)
            self._last_time = sample.elapsed_ms
            self._seen += 1
            if sample.elapsed_ms > self.timeout_ms or self._seen > self.max_samples:
                raise WindowRefused("startup observation limit exceeded")
            if self._bound is not None:
                self._bound.check(sample)
                return self._bound
            g = sample.geometry
            if (sample.handle == 0 or not sample.visible or g is None or
                    not g.complete or g.dpi != self.dpi):
                self._candidate = None
                self._matches = 0
                return None
            current = (sample.handle, g)
            if gap or current != self._candidate:
                self._candidate = current
                self._matches = 1
                self._first_ms = sample.elapsed_ms
                return None
            self._matches += 1
            if (self._matches >= self.min_samples and
                    sample.elapsed_ms - self._first_ms >= self.dwell_ms):
                self._bound = BoundWindow(self.expected, sample.handle, self.dpi, g,
                                          sample.elapsed_ms)
                return self._bound
            return None
        except WindowRefused:
            self._refused = True
            raise


@dataclass(frozen=True)
class ReferenceFit:
    """Plan only, never a native resize or a qualification verdict."""

    dpi: int
    client_width: int
    client_height: int
    outer_width: int
    outer_height: int
    margin: int

    def __post_init__(self) -> None:
        _integer("fit DPI", self.dpi, 48, 768)
        _integer("fit client width", self.client_width, 1, _MAX_DIMENSION)
        _integer("fit client height", self.client_height, 1, _MAX_DIMENSION)
        _integer("fit outer width", self.outer_width, self.client_width, _MAX_DIMENSION)
        _integer("fit outer height", self.outer_height, self.client_height, _MAX_DIMENSION)
        _integer("fit margin", self.margin, 0, 4096)


def reference_fit(logical_width: int, logical_height: int, *, expected_dpi: int,
                  actual_dpi: int, work_width: int, work_height: int,
                  frame_width: int, frame_height: int, margin: int = 10) -> ReferenceFit:
    """Fit a logical client plus total measured/estimated frame in the work area.

    Round positive physical sizes to nearest pixel, ties upward (Windows MulDiv
    semantics). The caller supplies actual DPI and work area excluding taskbar;
    estimated frame is only admission, not the final measurement.
    """
    _integer("logical width", logical_width, 1, _MAX_DIMENSION)
    _integer("logical height", logical_height, 1, _MAX_DIMENSION)
    _integer("expected DPI", expected_dpi, 48, 768)
    _integer("actual DPI", actual_dpi, 48, 768)
    if expected_dpi != actual_dpi:
        raise WindowRefused("actual DPI does not match planned DPI")
    for name, value in (("work width", work_width), ("work height", work_height)):
        _integer(name, value, 1, _MAX_DIMENSION)
    for name, value in (("frame width", frame_width), ("frame height", frame_height),
                        ("margin", margin)):
        _integer(name, value, 0, 4096)
    client_w = (logical_width * actual_dpi + 48) // 96
    client_h = (logical_height * actual_dpi + 48) // 96
    if not 1 <= client_w <= _MAX_DIMENSION or not 1 <= client_h <= _MAX_DIMENSION:
        raise WindowRefused("physical client out of bounds")
    outer_w, outer_h = client_w + frame_width, client_h + frame_height
    if outer_w + 2 * margin > work_width or outer_h + 2 * margin > work_height:
        raise WindowRefused("monitor work area cannot fit reference client and frame")
    return ReferenceFit(actual_dpi, client_w, client_h, outer_w, outer_h, margin)


def verify_reference(bound: BoundWindow, sample: WindowSample, fit: ReferenceFit,
                     *, tolerance_pixels: int = 1) -> Geometry:
    """Check actual retained-window client and position after an external resize."""
    _integer("pixel tolerance", tolerance_pixels, 0, 1)
    if type(bound) is not BoundWindow or type(fit) is not ReferenceFit:
        raise WindowRefused("missing bound window or reference fit")
    g = bound.check(sample)
    if g.dpi != fit.dpi:
        raise WindowRefused("measured DPI does not match fit")
    if (abs(g.client_width - fit.client_width) > tolerance_pixels or
            abs(g.client_height - fit.client_height) > tolerance_pixels):
        raise WindowRefused("actual client size mismatches reference")
    if (g.x < g.work_x + fit.margin or g.y < g.work_y + fit.margin or
            g.x + g.outer_width > g.work_x + g.work_width - fit.margin or
            g.y + g.outer_height > g.work_y + g.work_height - fit.margin):
        raise WindowRefused("measured window outside admitted work area")
    return g
