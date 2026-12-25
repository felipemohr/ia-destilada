#!/usr/bin/env python3
"""Desenha o ícone da marca (a letra i com uma gota no lugar do pingo) em SVG e PNG."""
import math
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src" / "icons"
BG, INK, DROP = (28, 28, 32), (246, 243, 236), (236, 148, 98)
# Contorno do i sem pingo, o mesmo do logotipo (Newsreader, licença OFL). Unidade: 1/1000 do corpo.
LETTER = [(219, -477), (217, -378), (217, -39), (280, -18), (280, 0), (25, 0), (25, -18), (88, -39), (88, -363),
          (85, -367), (81, -370), (77, -374), (72, -378), (67, -382), (61, -386), (55, -391), (49, -395), (42, -400),
          (36, -404), (29, -408), (22, -413), (22, -428), (206, -477)]
SCALE = 0.093


def bezier(a, b, c, d, steps=24):
    for n in range(steps + 1):
        t = n / steps
        yield tuple((1 - t) ** 3 * a[i] + 3 * t * (1 - t) ** 2 * b[i] + 3 * t * t * (1 - t) * c[i] + t ** 3 * d[i]
                    for i in (0, 1))


def drop(cx, top, bottom, width):
    r = width / 2
    cy, h = bottom - r, bottom - top
    right = list(bezier((cx, top), (cx + .18 * width, top + .3 * h), (cx + r, cy - .42 * r), (cx + r, cy)))
    base = [(cx + r * math.cos(math.pi * n / 48), cy + r * math.sin(math.pi * n / 48)) for n in range(1, 48)]
    return right + base + [(2 * cx - x, y) for x, y in reversed(right)]


# Coordenadas em uma grade de 100 x 100
SHAPES = [(INK, [(50 + (x - 151) * SCALE, 84 + y * SCALE) for x, y in LETTER]),
          (DROP, drop(50, 13, 35.5, 16.5))]


def png(size, scale):
    """scale < 1 encolhe o desenho para a área segura dos ícones com máscara."""
    lines = 4                                   # sublinhas por pixel; na horizontal a cobertura é exata
    rows = bytearray()
    shapes = [(color, [(((x - 50) * scale + 50) * size / 100, ((y - 50) * scale + 50) * size / 100) for x, y in points])
              for color, points in SHAPES]
    for py in range(size):
        row = [list(BG) for _ in range(size)]
        for color, points in shapes:
            cover = [0.0] * size
            for sub in range(lines):
                y = py + (sub + .5) / lines
                cuts = sorted(ax + (y - ay) * (bx - ax) / (by - ay)
                              for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]) if (ay > y) != (by > y))
                for left, right in zip(cuts[::2], cuts[1::2]):
                    for px in range(max(0, int(left)), min(size, math.ceil(right))):
                        cover[px] += max(0, min(right, px + 1) - max(left, px)) / lines
            for px, part in enumerate(cover):
                if part:
                    row[px] = [old + (new - old) * min(1, part) for old, new in zip(row[px], color)]
        rows.append(0)
        rows.extend(round(v) for pixel in row for v in pixel)

    def chunk(name, body):
        return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


def svg():
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">',
             '<rect width="100" height="100" rx="20" fill="#%02x%02x%02x"/>' % BG]
    for color, points in SHAPES:
        parts.append('<polygon points="%s" fill="#%02x%02x%02x"/>'
                     % (" ".join(f"{x:.2f},{y:.2f}" for x, y in points), *color))
    return "".join(parts) + "</svg>\n"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "icone.svg").write_text(svg())
    for name, size, scale in (("icone-180", 180, 1), ("icone-192", 192, 1),
                              ("icone-512", 512, 1), ("icone-mascara-512", 512, 0.8)):
        (OUT / f"{name}.png").write_bytes(png(size, scale))
