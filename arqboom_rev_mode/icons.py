# SPDX-FileCopyrightText: 2026 ArqBoom
# SPDX-License-Identifier: GPL-3.0-or-later
"""The ribbon icons that Bonsai does not have, drawn with flat triangles in Bonsai's colours.

Each icon is a list of shapes in a square of 256 x 256, with the origin at the lower left:
("line", colour, width, point, point, ...) or ("fill", colour, point, point, ...) for a convex polygon.
"""
from math import cos, hypot, pi, sin

import bpy

DARK, GREEN, LIGHT = (0, 154, 95, 255), (0, 210, 123, 255), (117, 255, 175, 255)
WHITE, GREY = (240, 240, 240, 255), (170, 170, 170, 255)


def box(colour, x0, y0, x1, y1):
    return "fill", colour, (x0, y0), (x1, y0), (x1, y1), (x0, y1)


def arc(cx, cy, r, start, end, steps=14):
    return [(cx + r * cos(a), cy + r * sin(a)) for a in (pi / 180 * (start + (end - start) * i / steps) for i in range(steps + 1))]


HOUSE = ("line", WHITE, 12, (62, 70), (62, 140), (128, 192), (194, 140), (194, 70), (62, 70))
SHAPES = {
    "select": [("fill", GREEN, (84, 214), (84, 76), (122, 112)), ("fill", LIGHT, (84, 214), (122, 112), (178, 116)),
               ("line", GREEN, 20, (118, 118), (142, 66))],
    "move": [("line", GREEN, 16, (128, 74), (128, 182)), ("line", GREEN, 16, (74, 128), (182, 128)),
             ("fill", LIGHT, (128, 214), (104, 178), (152, 178)), ("fill", LIGHT, (128, 42), (104, 78), (152, 78)),
             ("fill", LIGHT, (42, 128), (78, 104), (78, 152)), ("fill", LIGHT, (214, 128), (178, 104), (178, 152))],
    "copy": [box(DARK, 56, 92, 150, 206), box(LIGHT, 100, 50, 200, 164), box(GREEN, 112, 62, 188, 152)],
    "rotate": [("line", GREEN, 18, *arc(128, 122, 66, 60, 330)), ("fill", LIGHT, (150, 214), (152, 150), (206, 176))],
    "array": [box(DARK, 44, 96, 92, 160), box(GREEN, 104, 96, 152, 160), box(LIGHT, 164, 96, 212, 160), ("line", WHITE, 8, (68, 66), (188, 66)),
              ("line", WHITE, 8, (68, 54), (68, 78)), ("line", WHITE, 8, (188, 54), (188, 78))],
    "mirror": [("line", WHITE, 10, (128, 44), (128, 78)), ("line", WHITE, 10, (128, 111), (128, 145)), ("line", WHITE, 10, (128, 178), (128, 212)),
               box(GREEN, 48, 74, 106, 182), box(LIGHT, 150, 74, 208, 182)],
    "offset": [box(GREEN, 48, 150, 208, 184), box(LIGHT, 48, 66, 208, 100), ("line", WHITE, 8, (128, 144), (128, 118)), ("fill", WHITE, (128, 104), (114, 124), (142, 124))],
    "split": [box(GREEN, 40, 108, 108, 148), box(LIGHT, 148, 108, 216, 148), ("line", WHITE, 10, (128, 66), (128, 190))],
    "merge": [box(GREEN, 40, 108, 128, 148), box(LIGHT, 128, 108, 216, 148), ("fill", WHITE, (122, 92), (98, 74), (98, 110)), ("fill", WHITE, (134, 92), (158, 74), (158, 110))],
    "attach": [("line", LIGHT, 18, (44, 142), (128, 200), (212, 142)), box(GREEN, 100, 48, 156, 126), ("fill", WHITE, (128, 176), (108, 148), (148, 148))],
    "new_level": [("line", WHITE, 10, (44, 80), (212, 80)), ("line", GREEN, 12, (44, 170), (170, 170)), ("line", LIGHT, 8, *arc(192, 170, 22, 0, 360)),
                  ("line", GREEN, 8, (90, 92), (90, 140)), ("fill", GREEN, (90, 160), (76, 136), (104, 136))],
    "new_grid": [*[("line", WHITE, 8, (x, 48), (x, 168)) for x in (92, 164)], *[("line", GREEN, 8, (60, y), (204, y)) for y in (84, 140)],
                 *[("line", LIGHT, 8, *arc(x, 190, 20, 0, 360)) for x in (92, 164)]],
    "delete": [("line", LIGHT, 26, (70, 70), (186, 186)), ("line", GREEN, 26, (70, 186), (186, 70))],
    "trim": [box(GREEN, 62, 62, 98, 206), box(LIGHT, 62, 62, 206, 98), ("line", WHITE, 8, (140, 150), (170, 150)), ("line", WHITE, 8, (155, 135), (155, 165))],
    "extend": [box(LIGHT, 180, 50, 208, 206), box(GREEN, 48, 114, 112, 142), ("line", WHITE, 12, (112, 128), (150, 128)), ("fill", WHITE, (172, 128), (144, 106), (144, 150))],
    "align": [("line", WHITE, 10, (70, 44), (70, 212)), box(GREEN, 80, 146, 200, 184), box(LIGHT, 80, 76, 160, 114)],
    "flip": [("line", WHITE, 10, (128, 44), (128, 212)), ("fill", GREEN, (110, 70), (110, 186), (44, 70)), ("fill", LIGHT, (146, 70), (212, 70), (146, 186))],
    "measure": [("fill", GREEN, (44, 92), (84, 52), (212, 166), (172, 206)), *[("line", WHITE, 8, (172 - 32 * i, 206 - 28.5 * i), (156 - 32 * i, 188 - 28.5 * i)) for i in range(1, 4)],
                ("line", LIGHT, 8, (44, 92), (172, 206))],
    "dimension": [("line", WHITE, 10, (52, 70), (52, 190)), ("line", WHITE, 10, (204, 70), (204, 190)), ("line", GREEN, 12, (52, 128), (204, 128)),
                  ("fill", LIGHT, (58, 128), (92, 108), (92, 148)), ("fill", LIGHT, (198, 128), (164, 108), (164, 148))],
    "text": [box(LIGHT, 62, 172, 194, 204), box(GREEN, 112, 56, 144, 172)],
    "leader": [("line", WHITE, 12, (66, 74), (128, 160), (150, 160)), ("fill", LIGHT, (50, 50), (58, 98), (92, 74)), box(GREEN, 154, 132, 212, 188)],
    "tag": [("line", WHITE, 10, (56, 60), (104, 108)), ("fill", GREEN, (92, 128), (128, 92), (212, 92), (212, 164), (128, 164)), box(LIGHT, 146, 120, 192, 136)],
    "tag_all": [("fill", GREEN, (44, 172), (72, 144), (136, 144), (136, 200), (72, 200)), ("fill", LIGHT, (100, 124), (128, 96), (212, 96), (212, 152), (128, 152)),
                ("fill", GREEN, (44, 76), (72, 48), (136, 48), (136, 104), (72, 104))],
    "level": [("line", WHITE, 10, (44, 88), (212, 88)), ("fill", GREEN, (100, 92), (100, 156), (58, 156)), ("fill", LIGHT, (100, 92), (142, 156), (100, 156)),
              ("line", WHITE, 10, (100, 156), (206, 156))],
    "line": [("line", GREEN, 14, (62, 70), (194, 190)), box(LIGHT, 46, 54, 78, 86), box(LIGHT, 178, 174, 210, 206)],
    "plan_drawing": [("line", WHITE, 12, (52, 60), (52, 200), (204, 200), (204, 60), (52, 60)), ("line", GREEN, 14, (128, 200), (128, 140)),
                     ("line", GREEN, 14, (52, 116), (110, 116)), ("line", LIGHT, 8, *arc(110, 116, 46, 0, -90, 8)), ("line", LIGHT, 8, (110, 116), (156, 116))],
    "section_drawing": [HOUSE, ("line", GREEN, 14, (62, 126), (194, 126)), ("line", LIGHT, 8, (40, 44), (216, 44)), ("fill", LIGHT, (40, 40), (70, 26), (70, 62))],
    "elevation_drawing": [HOUSE, box(GREEN, 112, 70, 144, 124), box(LIGHT, 78, 104, 100, 130), box(LIGHT, 156, 104, 178, 130)],
    "quantities": [box(DARK, 64, 44, 192, 212), box(LIGHT, 82, 164, 174, 194), *[box(WHITE, x, y, x + 20, y + 20) for x in (82, 118, 154) for y in (62, 94, 126)]],
    "schedule": [box(GREEN, 48, 164, 208, 200), *[box(c, 48, y, 208, y + 28) for y, c in ((128, WHITE), (92, GREY), (56, WHITE))], ("line", DARK, 8, (104, 56), (104, 200)),
                 ("line", DARK, 8, (156, 56), (156, 200))],
    "spreadsheet": [box(WHITE, 48, 92, 176, 212), box(GREEN, 48, 180, 176, 212), ("line", GREY, 8, (90, 92), (90, 180)), ("line", GREY, 8, (48, 136), (176, 136)),
                    ("line", LIGHT, 18, (172, 124), (172, 72)), ("fill", LIGHT, (172, 36), (140, 78), (204, 78))],
}


def triangles(shape):
    """[(colour, point, point, point)] of a shape."""
    if shape[0] == "fill":
        colour, points = shape[1], shape[2:]
        return [(colour, points[0], points[i], points[i + 1]) for i in range(1, len(points) - 1)]
    colour, half, points = shape[1], shape[2] / 2, shape[3:]
    found = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        length = hypot(x1 - x0, y1 - y0)
        x, y = half * (x1 - x0) / length, half * (y1 - y0) / length      # half the width, along the line
        a, b = (x0 - x - y, y0 - y + x), (x0 - x + y, y0 - y - x)        # each stretch goes on past its ends, which closes the corners
        c, d = (x1 + x + y, y1 + y - x), (x1 + x - y, y1 + y + x)
        found += [(colour, a, b, c), (colour, a, c, d)]
    return found


def load(name):
    """Give the icon to Blender. Returns its number, to draw and to release."""
    parts = [t for shape in SHAPES[name] for t in triangles(shape)]
    limit = lambda v: min(255, max(0, round(v)))
    coords = bytes(limit(v) for _, *points in parts for point in points for v in point)
    colours = b"".join(bytes(colour) * 3 for colour, *_ in parts)
    return bpy.app.icons.new_triangles((255, 255), coords, colours)
