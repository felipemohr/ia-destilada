#!/usr/bin/env python3
"""Desenha o ícone da marca (as letras IA do logotipo) em SVG e PNG."""
import math
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src" / "icons"
BG, INK = (28, 28, 32), (246, 243, 236)
# Contornos de I e A, os mesmos do logotipo (Emblema One, licença OFL), em segmentos retos. Unidade: 1/1000 do corpo.
LETTERS = [
    [(262, 0), (35, 0), (66, -149), (93, -304), (114, -465), (130, -633), (131, -636), (134, -641), (139, -646),
     (146, -652), (154, -657), (161, -661), (167, -664), (173, -665), (400, -665), (369, -517), (343, -362),
     (321, -200), (305, -32), (304, -29), (301, -24), (296, -19), (289, -13), (282, -7), (275, -3), (268, -1),
     (262, 0)],
    [(962, 0), (735, 0), (715, -147), (692, -284), (666, -411), (639, -527), (652, -556), (665, -583), (676, -608),
     (687, -633), (689, -637), (693, -641), (698, -647), (705, -652), (712, -658), (718, -661), (724, -664),
     (729, -665), (885, -665), (896, -589), (908, -509), (923, -425), (939, -336), (956, -249), (972, -170),
     (989, -97), (1005, -32), (1004, -29), (1001, -24), (996, -19), (989, -13), (982, -7), (975, -3), (968, -1),
     (962, 0)],
    [(572, -86), (573, -32), (572, -29), (569, -24), (564, -19), (557, -13), (550, -7), (543, -3), (536, -1), (530,
     0), (374, 0), (418, -79), (473, -185), (538, -319), (614, -479), (616, -473), (617, -464), (618, -455),
     (618, -444), (618, -431), (616, -416), (614, -399), (612, -378), (608, -356), (604, -332), (600, -305),
     (595, -277), (590, -249), (586, -224), (582, -202), (580, -183), (612, -177), (640, -171), (663, -165),
     (682, -159), (681, -145), (679, -133), (676, -123), (672, -115), (647, -113), (621, -110), (596, -106),
     (572, -102)],
]
SCALE = 0.0763

# Coordenadas em uma grade de 100 x 100. Os contornos são pintados juntos, para os furos das letras ficarem vazados.
SHAPES = [(INK, [[(50 + (x - 520) * SCALE, 50 + (y + 332) * SCALE) for x, y in points] for points in LETTERS])]


def png(size, scale):
    """scale < 1 encolhe o desenho para a área segura dos ícones com máscara."""
    lines = 4                                   # sublinhas por pixel; na horizontal a cobertura é exata
    rows = bytearray()
    shapes = [(color, [[(((x - 50) * scale + 50) * size / 100, ((y - 50) * scale + 50) * size / 100) for x, y in points]
                       for points in outlines]) for color, outlines in SHAPES]
    for py in range(size):
        row = [list(BG) for _ in range(size)]
        for color, outlines in shapes:
            cover = [0.0] * size
            for sub in range(lines):
                y = py + (sub + .5) / lines
                cuts = sorted(ax + (y - ay) * (bx - ax) / (by - ay)
                              for points in outlines for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]) if (ay > y) != (by > y))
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
    for color, outlines in SHAPES:
        path = "".join("M" + " ".join(f"{x:.2f},{y:.2f}" for x, y in points) + "Z" for points in outlines)
        parts.append('<path fill-rule="evenodd" d="%s" fill="#%02x%02x%02x"/>' % (path, *color))
    return "".join(parts) + "</svg>\n"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "icone.svg").write_text(svg())
    for name, size, scale in (("icone-180", 180, 1), ("icone-192", 192, 1),
                              ("icone-512", 512, 1), ("icone-mascara-512", 512, 0.8)):
        (OUT / f"{name}.png").write_bytes(png(size, scale))
