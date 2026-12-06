"""Small bounded PNG/BMP codec for offline game-art utilities (standard library only)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
import zlib

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_IMAGE_PIXELS = 8_000_000
MAX_IMAGE_BYTES = 64 * 1024 * 1024


@dataclass
class Image:
    width: int
    height: int
    pixels: bytearray  # tightly packed RGBA8

    def __post_init__(self):
        if self.width < 1 or self.height < 1 or len(self.pixels) != self.width * self.height * 4:
            raise ValueError("invalid RGBA image dimensions or pixel buffer")

    def pixel(self, x: int, y: int) -> tuple[int, int, int, int]:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError("pixel coordinate outside image")
        i = (y * self.width + x) * 4
        return tuple(self.pixels[i:i + 4])


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def _samples(row: bytearray, count: int, depth: int) -> list[int]:
    if depth == 8:
        return list(row[:count])
    if depth == 16:
        return [int.from_bytes(row[i:i + 2], "big") for i in range(0, count * 2, 2)]
    mask = (1 << depth) - 1
    per_byte = 8 // depth
    result = []
    for value in row:
        for shift in range(8 - depth, -1, -depth):
            result.append((value >> shift) & mask)
            if len(result) == count:
                return result
    raise ValueError("truncated packed PNG row")


def decode_png(data: bytes, max_pixels: int = MAX_IMAGE_PIXELS) -> Image:
    if len(data) > MAX_IMAGE_BYTES or not data.startswith(PNG_SIGNATURE):
        raise ValueError("not a supported PNG or compressed input exceeds the limit")
    pos = len(PNG_SIGNATURE)
    width = height = depth = color_type = None
    palette: list[tuple[int, int, int]] = []
    transparency = b""
    idat = bytearray()
    seen_ihdr = seen_iend = False
    chunks = 0
    while pos < len(data):
        if pos + 12 > len(data):
            raise ValueError("truncated PNG chunk")
        length = struct.unpack_from(">I", data, pos)[0]
        kind = data[pos + 4:pos + 8]
        end = pos + 8 + length
        if length > MAX_IMAGE_BYTES or end + 4 > len(data):
            raise ValueError("invalid or truncated PNG chunk length")
        payload = data[pos + 8:end]
        stored_crc = struct.unpack_from(">I", data, end)[0]
        if (zlib.crc32(kind + payload) & 0xFFFFFFFF) != stored_crc:
            raise ValueError("PNG chunk CRC mismatch")
        chunks += 1
        if chunks > 100_000:
            raise ValueError("PNG chunk count exceeds limit")
        if kind == b"IHDR":
            if seen_ihdr or length != 13:
                raise ValueError("invalid PNG IHDR")
            width, height, depth, color_type, compression, filtering, interlace = struct.unpack(">IIBBBBB", payload)
            if (not width or not height or width * height > max_pixels or compression != 0 or
                    filtering != 0 or interlace != 0):
                raise ValueError("unsupported PNG dimensions, compression, filter, or interlace mode")
            allowed_depths = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8},
                              4: {8, 16}, 6: {8, 16}}
            if color_type not in allowed_depths or depth not in allowed_depths[color_type]:
                raise ValueError("unsupported PNG color type or bit depth")
            seen_ihdr = True
        elif kind == b"PLTE":
            if not seen_ihdr or length == 0 or length % 3 or length > 768:
                raise ValueError("invalid PNG palette")
            palette = [tuple(payload[i:i + 3]) for i in range(0, length, 3)]
        elif kind == b"tRNS":
            transparency = payload
        elif kind == b"IDAT":
            if not seen_ihdr or len(idat) + length > MAX_IMAGE_BYTES:
                raise ValueError("invalid or oversized PNG image data")
            idat.extend(payload)
        elif kind == b"IEND":
            if length != 0:
                raise ValueError("invalid PNG IEND")
            seen_iend = True
            pos = end + 4
            break
        pos = end + 4
    if not seen_ihdr or not seen_iend or not idat:
        raise ValueError("PNG is missing required chunks")
    if pos != len(data):
        raise ValueError("unexpected bytes after PNG IEND")
    assert width is not None and height is not None and depth is not None and color_type is not None
    if color_type == 3 and not palette:
        raise ValueError("indexed PNG is missing PLTE")
    if color_type == 3 and len(transparency) > len(palette):
        raise ValueError("invalid indexed PNG transparency table")
    if (color_type == 0 and transparency and len(transparency) != 2) or (color_type == 2 and transparency and len(transparency) != 6):
        raise ValueError("invalid PNG transparency key")
    if color_type in (4, 6) and transparency:
        raise ValueError("PNG alpha color type cannot also have tRNS")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
    row_bytes = (width * channels * depth + 7) // 8
    filter_bpp = max(1, (channels * depth + 7) // 8)
    expected = height * (row_bytes + 1)
    if expected > MAX_IMAGE_BYTES:
        raise ValueError("decoded PNG exceeds byte limit")
    inflater = zlib.decompressobj()
    raw = inflater.decompress(bytes(idat), expected + 1)
    if len(raw) != expected or inflater.unconsumed_tail or not inflater.eof or inflater.unused_data:
        raise ValueError("PNG decompressed size does not match its dimensions")
    rgba = bytearray(width * height * 4)
    prior = bytearray(row_bytes)
    offset = 0
    out_offset = 0
    max_sample = (1 << depth) - 1
    for y in range(height):
        filter_type = raw[offset]
        offset += 1
        line = bytearray(raw[offset:offset + row_bytes])
        offset += row_bytes
        if filter_type == 1:
            for i in range(row_bytes):
                line[i] = (line[i] + (line[i - filter_bpp] if i >= filter_bpp else 0)) & 255
        elif filter_type == 2:
            for i in range(row_bytes):
                line[i] = (line[i] + prior[i]) & 255
        elif filter_type == 3:
            for i in range(row_bytes):
                left = line[i - filter_bpp] if i >= filter_bpp else 0
                line[i] = (line[i] + ((left + prior[i]) >> 1)) & 255
        elif filter_type == 4:
            for i in range(row_bytes):
                left = line[i - filter_bpp] if i >= filter_bpp else 0
                upper_left = prior[i - filter_bpp] if i >= filter_bpp else 0
                line[i] = (line[i] + _paeth(left, prior[i], upper_left)) & 255
        elif filter_type != 0:
            raise ValueError(f"unsupported PNG filter {filter_type}")
        prior = line
        samples = _samples(line, width * channels, depth)
        for x in range(width):
            si = x * channels
            oi = out_offset + x * 4
            values = samples[si:si + channels]
            # PNG 16-bit samples are reduced deterministically to their high byte.
            if depth == 16:
                values = [v >> 8 for v in values]
            elif depth < 8:
                values = [v * 255 // max_sample for v in values]
            if color_type == 6:
                rgba[oi:oi + 4] = bytes(values)
            elif color_type == 2:
                r, g, b = values
                alpha = 255
                if transparency and tuple(samples[si:si + 3]) == tuple(
                        int.from_bytes(transparency[i:i + 2], "big") for i in (0, 2, 4)):
                    alpha = 0
                rgba[oi:oi + 4] = bytes((r, g, b, alpha))
            elif color_type == 4:
                g, a = values
                rgba[oi:oi + 4] = bytes((g, g, g, a))
            elif color_type == 0:
                gray = values[0]
                alpha = 0 if transparency and int.from_bytes(transparency[:2], "big") == samples[si] else 255
                rgba[oi:oi + 4] = bytes((gray, gray, gray, alpha))
            else:  # indexed
                index = samples[si]
                if index >= len(palette):
                    raise ValueError("PNG palette index is out of range")
                r, g, b = palette[index]
                a = transparency[index] if index < len(transparency) else 255
                rgba[oi:oi + 4] = bytes((r, g, b, a))
        out_offset += width * 4
    return Image(width, height, rgba)


def decode_bmp(data: bytes, max_pixels: int = MAX_IMAGE_PIXELS) -> Image:
    if len(data) > MAX_IMAGE_BYTES or len(data) < 54 or data[:2] != b"BM":
        raise ValueError("not a supported BMP or input exceeds the limit")
    pixel_offset = struct.unpack_from("<I", data, 10)[0]
    dib_size = struct.unpack_from("<I", data, 14)[0]
    if dib_size < 40 or 14 + dib_size > len(data):
        raise ValueError("unsupported BMP DIB header")
    width, signed_height, planes, bits, compression = struct.unpack_from("<iiHHI", data, 18)
    height = abs(signed_height)
    if width <= 0 or height <= 0 or width * height > max_pixels or planes != 1 or bits not in (24, 32) or compression != 0:
        raise ValueError("only bounded uncompressed 24-bit/32-bit BMPs are supported")
    row_bytes = ((width * bits + 31) // 32) * 4
    if pixel_offset < 14 + dib_size or pixel_offset + row_bytes * height > len(data):
        raise ValueError("truncated BMP pixel data")
    alpha_mask = struct.unpack_from("<I", data, 14 + 52)[0] if bits == 32 and dib_size >= 56 else 0
    rgba = bytearray(width * height * 4)
    for y in range(height):
        source_y = y if signed_height < 0 else height - 1 - y
        row_start = pixel_offset + source_y * row_bytes
        for x in range(width):
            si = row_start + x * (bits // 8)
            oi = (y * width + x) * 4
            b, g, r = data[si:si + 3]
            alpha = data[si + 3] if bits == 32 and alpha_mask else 255
            rgba[oi:oi + 4] = bytes((r, g, b, alpha))
    return Image(width, height, rgba)


def load_image(path: Path, max_pixels: int = MAX_IMAGE_PIXELS) -> Image:
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("image input must be a regular non-symlink file")
    if path.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError("image file exceeds the 64 MiB compressed input limit")
    data = path.read_bytes()
    if data.startswith(PNG_SIGNATURE):
        return decode_png(data, max_pixels)
    if data.startswith(b"BM"):
        return decode_bmp(data, max_pixels)
    raise ValueError("supported input formats are PNG and uncompressed 24/32-bit BMP")


def encode_png(image: Image, compress_level: int = 6) -> bytes:
    def chunk(kind: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
    raw = bytearray()
    stride = image.width * 4
    for y in range(image.height):
        raw.append(0)
        raw.extend(image.pixels[y * stride:(y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", image.width, image.height, 8, 6, 0, 0, 0)
    return PNG_SIGNATURE + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), compress_level)) + chunk(b"IEND", b"")


def save_png(path: Path, image: Image) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encode_png(image))


def crop(image: Image, x: int, y: int, width: int, height: int) -> Image:
    if x < 0 or y < 0 or width < 1 or height < 1 or x + width > image.width or y + height > image.height:
        raise ValueError("crop rectangle is outside image")
    pixels = bytearray(width * height * 4)
    for row in range(height):
        src = ((y + row) * image.width + x) * 4
        dst = row * width * 4
        pixels[dst:dst + width * 4] = image.pixels[src:src + width * 4]
    return Image(width, height, pixels)


def blit(destination: Image, source: Image, x: int, y: int) -> None:
    if x < 0 or y < 0 or x + source.width > destination.width or y + source.height > destination.height:
        raise ValueError("blit rectangle is outside destination image")
    for row in range(source.height):
        src = row * source.width * 4
        dst = ((y + row) * destination.width + x) * 4
        destination.pixels[dst:dst + source.width * 4] = source.pixels[src:src + source.width * 4]


def luminance(r: int, g: int, b: int) -> int:
    """Integer Rec. 709 luma; an 8-bit value-space proxy, not linear-light Y."""
    return (2126 * r + 7152 * g + 722 * b + 5000) // 10000


def color_distance_sq(a: tuple[int, int, int], b: tuple[int, int, int]) -> int:
    return sum((a[i] - b[i]) ** 2 for i in range(3))


class PaletteIndex:
    """Deterministic 3D k-d tree for exact nearest-RGB palette matching."""
    def __init__(self, colors: list[tuple[int, int, int]]):
        if not colors:
            raise ValueError("palette must contain at least one color")
        self.colors = list(dict.fromkeys(colors))
        self.root = self._build(self.colors, 0)

    @classmethod
    def _build(cls, colors, depth):
        if not colors:
            return None
        axis = depth % 3
        ordered = sorted(colors, key=lambda color: (color[axis], color))
        mid = len(ordered) // 2
        color = ordered[mid]
        return (color, axis, cls._build(ordered[:mid], depth + 1), cls._build(ordered[mid + 1:], depth + 1))

    def nearest(self, target: tuple[int, int, int]) -> tuple[int, int, int]:
        best_color = self.colors[0]
        best_distance = color_distance_sq(target, best_color)
        def visit(node):
            nonlocal best_color, best_distance
            if node is None:
                return
            color, axis, low, high = node
            distance = color_distance_sq(target, color)
            if distance < best_distance or (distance == best_distance and color < best_color):
                best_color, best_distance = color, distance
            delta = target[axis] - color[axis]
            near, far = (low, high) if delta < 0 else (high, low)
            visit(near)
            if delta * delta <= best_distance:
                visit(far)
        visit(self.root)
        return best_color
