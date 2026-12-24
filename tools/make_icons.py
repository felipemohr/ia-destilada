#!/usr/bin/env python3
"""Desenha o ícone original (gota com linhas de texto: notícias destiladas) em SVG e PNG."""
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src" / "icons"
BG = (17, 27, 26)
# Coordenadas em uma grade de 100 x 100
INK = (17, 27, 26)
# A ordem importa: a primeira forma que cobre o ponto define a cor.
SHAPES = [
    ("rect", INK, (38, 56, 24, 6)),
    ("rect", INK, (42, 68, 16, 6)),
    ("circle", (0, 163, 131), (50, 60, 26)),
    ("poly", (0, 163, 131), [(50, 12), (72, 46), (28, 46)]),
]


def inside(kind, data, x, y):
    if kind == "rect":
        left, top, w, h = data
        return left <= x <= left + w and top <= y <= top + h
    if kind == "circle":
        cx, cy, r = data
        return (x - cx) ** 2 + (y - cy) ** 2 <= r * r
    hit = False
    for (ax, ay), (bx, by) in zip(data, data[1:] + data[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            hit = not hit
    return hit


def png(size, scale):
    """scale < 1 encolhe o desenho para a área segura dos ícones com máscara."""
    rows = bytearray()
    samples = (0.25, 0.75)
    for py in range(size):
        rows.append(0)
        for px in range(size):
            total = [0, 0, 0]
            for sx in samples:
                for sy in samples:
                    x = ((px + sx) / size * 100 - 50) / scale + 50
                    y = ((py + sy) / size * 100 - 50) / scale + 50
                    color = next((c for k, c, d in SHAPES if inside(k, d, x, y)), BG)
                    total = [t + c for t, c in zip(total, color)]
            rows.extend(t // 4 for t in total)

    def chunk(name, body):
        return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


def svg():
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">',
             '<rect width="100" height="100" rx="20" fill="#%02x%02x%02x"/>' % BG]
    for kind, color, data in reversed(SHAPES):   # no SVG, o último fica por cima
        fill = 'fill="#%02x%02x%02x"' % color
        if kind == "rect":
            parts.append('<rect x="%d" y="%d" width="%d" height="%d" %s/>' % (*data, fill))
        elif kind == "circle":
            parts.append('<circle cx="%d" cy="%d" r="%d" %s/>' % (*data, fill))
        else:
            parts.append('<polygon points="%s" %s/>' % (" ".join(f"{x},{y}" for x, y in data), fill))
    return "".join(parts) + "</svg>\n"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "icone.svg").write_text(svg())
    for name, size, scale in (("icone-180", 180, 1), ("icone-192", 192, 1),
                              ("icone-512", 512, 1), ("icone-mascara-512", 512, 0.78)):
        (OUT / f"{name}.png").write_bytes(png(size, scale))
