#!/usr/bin/env python3
"""Draw the sticky-note icon into the hicolor folders. No third-party deps."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "sticky_todo" / "icons" / "hicolor"
SIZES = (22, 24, 32, 48, 64)


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def _dist_to_segment(px: float, py: float, x0: float, y0: float, x1: float, y1: float) -> float:
    vx, vy = x1 - x0, y1 - y0
    length2 = vx * vx + vy * vy
    if length2 <= 0:
        return ((px - x0) ** 2 + (py - y0) ** 2) ** 0.5
    t = max(0.0, min(1.0, ((px - x0) * vx + (py - y0) * vy) / length2))
    return ((px - (x0 + t * vx)) ** 2 + (py - (y0 + t * vy)) ** 2) ** 0.5


def _inside_round_rect(x: float, y: float, left: float, top: float, right: float, bottom: float, radius: float) -> bool:
    if x < left or y < top or x > right or y > bottom:
        return False
    radius = min(radius, (right - left) / 2, (bottom - top) / 2)
    if x < left + radius and y < top + radius:
        return (x - (left + radius)) ** 2 + (y - (top + radius)) ** 2 <= radius ** 2
    if x > right - radius and y < top + radius:
        return (x - (right - radius)) ** 2 + (y - (top + radius)) ** 2 <= radius ** 2
    if x < left + radius and y > bottom - radius:
        return (x - (left + radius)) ** 2 + (y - (bottom - radius)) ** 2 <= radius ** 2
    if x > right - radius and y > bottom - radius:
        return (x - (right - radius)) ** 2 + (y - (bottom - radius)) ** 2 <= radius ** 2
    return True


def _sample(x: float, y: float, size: int) -> tuple[int, int, int, int]:
    margin = size * (0.08 if size > 32 else 0.06)
    left, top = margin, margin
    right, bottom = size - margin, size - margin
    radius = size * 0.18
    if not _inside_round_rect(x, y, left, top, right, bottom, radius):
        return (0, 0, 0, 0)
    border = max(1.0, size * 0.035)
    inner = _inside_round_rect(x, y, left + border, top + border, right - border, bottom - border, max(0.0, radius - border))
    if not inner:
        return (226, 176, 74, 255)
    if y < top + size * 0.18:
        color = (243, 208, 110, 255)
    else:
        color = (255, 227, 138, 255)
    thickness = max(1.15, size * 0.075)
    start = (size * 0.30, size * 0.54)
    mid = (size * 0.44, size * 0.68)
    end = (size * 0.73, size * 0.38)
    distance = min(
        _dist_to_segment(x, y, *start, *mid),
        _dist_to_segment(x, y, *mid, *end),
    )
    if distance <= thickness / 2:
        return (176, 72, 28, 255)
    return color


def render(size: int) -> bytes:
    samples = 4
    raw = bytearray()
    for py in range(size):
        raw.append(0)
        for px in range(size):
            acc_r = acc_g = acc_b = acc_a = 0.0
            for sy in range(samples):
                for sx in range(samples):
                    x = px + (sx + 0.5) / samples
                    y = py + (sy + 0.5) / samples
                    red, green, blue, alpha = _sample(x, y, size)
                    weight = alpha / 255.0
                    acc_r += red * weight
                    acc_g += green * weight
                    acc_b += blue * weight
                    acc_a += weight
            count = samples * samples
            alpha = acc_a / count
            if alpha <= 0:
                raw.extend((0, 0, 0, 0))
            else:
                raw.extend(
                    (
                        max(0, min(255, round(acc_r / acc_a))),
                        max(0, min(255, round(acc_g / acc_a))),
                        max(0, min(255, round(acc_b / acc_a))),
                        max(0, min(255, round(alpha * 255))),
                    )
                )
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + _chunk(b"IEND", b"")


def main() -> None:
    for size in SIZES:
        path = ROOT / f"{size}x{size}" / "apps" / "sticky-todo.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(render(size))
        print(path)


if __name__ == "__main__":
    main()
