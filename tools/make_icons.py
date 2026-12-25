#!/usr/bin/env python3
"""Desenha o ícone da marca (as letras IA do logotipo) em SVG e PNG."""
import math
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src" / "icons"
BG, INK = (28, 28, 32), (246, 243, 236)
# Contornos de I e A, os mesmos do logotipo (Bricolage Grotesque, licença OFL). Unidade: 1/1000 do corpo.
LETTERS = [[(40, 0), (40, -660), (203, -660), (203, 0)],
           [(233, 0), (454, -660), (664, -660), (884, 0), (709, 0), (561, -529), (555, -529), (406, 0)],
           [(358, -117), (358, -231), (779, -231), (779, -117)]]
SCALE = 0.076

# Coordenadas em uma grade de 100 x 100
SHAPES = [(INK, [(50 + (x - 462) * SCALE, 50 + (y + 330) * SCALE) for x, y in points]) for points in LETTERS]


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
