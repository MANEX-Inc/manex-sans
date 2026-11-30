import math
import sys
from pathlib import Path

import fontforge


if len(sys.argv) != 3:
    raise SystemExit("Usage: complete_glyphs.py SOURCE.ttf OUTPUT.ttf")

SOURCE = Path(sys.argv[1]).resolve()
OUTPUT = Path(sys.argv[2]).resolve()

if SOURCE == OUTPUT:
    raise SystemExit("Refusing to overwrite the original Regular font.")

font = fontforge.open(str(SOURCE))
if font.em != 1000:
    raise SystemExit(f"Expected 1000 UPM, found {font.em}.")

new_glyph_names = []
component_names = []
glyph_widths = {}


def new_glyph(cp, name, width):
    glyph = font.createChar(cp, name)
    glyph.width = width
    new_glyph_names.append(name)
    glyph_widths[name] = width
    return glyph


def component(name):
    glyph = font.createChar(-1, name)
    glyph.width = 0
    component_names.append(name)
    return glyph


def polygon(glyph, points):
    pen = glyph.glyphPen()
    pen.moveTo(*points[0])
    for point in points[1:]:
        pen.lineTo(*point)
    pen.closePath()


def append_polygon(glyph, points):
    contour = fontforge.contour()
    contour.is_quadratic = True
    contour.moveTo(*points[0])
    for point in points[1:]:
        contour.lineTo(*point)
    contour.closed = True
    glyph.foreground += contour


def bar_points(x1, y1, x2, y2, width):
    dx = x2 - x1
    dy = y2 - y1
    length = math.hypot(dx, dy)
    ox = -dy / length * width / 2
    oy = dx / length * width / 2
    return [
        (x1 + ox, y1 + oy),
        (x2 + ox, y2 + oy),
        (x2 - ox, y2 - oy),
        (x1 - ox, y1 - oy),
    ]


def bar(glyph, x1, y1, x2, y2, width):
    polygon(glyph, bar_points(x1, y1, x2, y2, width))


def stroke_path(glyph, commands, width, cap="butt", join="round", removeoverlap="none"):
    pen = glyph.glyphPen()
    in_path = False
    for command in commands:
        op = command[0]
        if op == "M":
            if in_path:
                pen.endPath()
            pen.moveTo(command[1], command[2])
            in_path = True
        elif op == "L":
            pen.lineTo(command[1], command[2])
        elif op == "Q":
            pen.curveTo(command[1], command[2], command[3], command[4])
        else:
            raise ValueError(f"Unknown path command: {op}")
    if in_path:
        pen.endPath()
    glyph.stroke("circular", width, cap, join, removeoverlap=removeoverlap)


def filled_outline(glyph, commands):
    pen = glyph.glyphPen()
    in_path = False
    for command in commands:
        op = command[0]
        if op == "M":
            if in_path:
                pen.endPath()
            pen.moveTo(command[1], command[2])
            in_path = True
        elif op == "L":
            pen.lineTo(command[1], command[2])
        elif op == "Q":
            pen.curveTo(command[1], command[2], command[3], command[4])
        elif op == "Z":
            pen.closePath()
            in_path = False
        else:
            raise ValueError(f"Unknown path command: {op}")
    if in_path:
        pen.endPath()


def add_circle(glyph, cx, cy, radius):
    contour = fontforge.unitShape(0)
    contour.is_quadratic = True
    contour.transform((radius, 0, 0, radius, cx, cy))
    glyph.foreground += contour


def add_ring(glyph, cx, cy, outer_radius, inner_radius):
    add_circle(glyph, cx, cy, outer_radius)
    if inner_radius > 0:
        add_circle(glyph, cx, cy, inner_radius)


def add_reference(glyph, name, scale=1.0, dx=0.0, dy=0.0, flip_y=False):
    y_scale = -scale if flip_y else scale
    glyph.addReference(name, (scale, 0, 0, y_scale, dx, dy))


def ink_center_x(name):
    bounds = font[name].boundingBox()
    return (bounds[0] + bounds[2]) / 2


def accented(cp, name, base, accent, width, accent_y, accent_scale=1.0, cedilla=False):
    glyph = new_glyph(cp, name, width)
    add_reference(glyph, base)
    dx = ink_center_x(base)
    if cedilla:
        dx += 12
        dy = -12
    else:
        dy = accent_y
    add_reference(glyph, accent, accent_scale, dx, dy)
    return glyph


# Accent components are deliberately drawn as original MANEX geometry.
grave = component("grave.cap")
polygon(grave, [(-55, 70), (15, 70), (55, 0), (-15, 0)])

acute = component("acute.cap")
polygon(acute, [(-55, 0), (15, 0), (55, 70), (-15, 70)])

circumflex = component("circumflex.cap")
polygon(circumflex, [(-70, 0), (0, 70), (70, 0), (45, 0), (0, 40), (-45, 0)])

tilde = component("tilde.cap")
stroke_path(
    tilde,
    [
        ("M", -65, 30),
        ("Q", -35, 65, 0, 30),
        ("Q", 35, -5, 65, 30),
    ],
    26,
)

dieresis = component("dieresis.cap")
add_circle(dieresis, -35, 40, 18)
add_circle(dieresis, 35, 40, 18)

ring = component("ring.cap")
add_ring(ring, 0, 38, 38, 20)

cedilla = component("cedilla.cap")
stroke_path(
    cedilla,
    [
        ("M", -8, -12),
        ("Q", 18, -55, 42, -112),
        ("Q", 52, -137, 24, -148),
    ],
    28,
    cap="round",
)

# Dotless i preserves the source i stem while removing only its tittle.
dotlessi = component("dotlessi")
dotlessi.width = font["i"].width
glyph_widths["dotlessi"] = dotlessi.width
pen = dotlessi.glyphPen()
pen.moveTo(74, 471)
pen.curveTo(85, 474, 102, 472)
pen.curveTo(116, 470, 128, 465)
pen.lineTo(129, 231)
pen.curveTo(129, 120, 128, 2)
pen.curveTo(113, 1, 99, 0)
pen.curveTo(80, 1, 71, 3)
pen.curveTo(70, 235, 70, 428)
pen.curveTo(71, 465, 74, 471)
pen.closePath()
dotlessi.width = font["i"].width

# ASCII punctuation and symbols.
g = new_glyph(0x0023, "numbersign", 650)
stroke_path(
    g,
    [
        ("M", 205, 220), ("L", 165, 620),
        ("M", 405, 220), ("L", 365, 620),
        ("M", 105, 340), ("L", 475, 340),
        ("M", 85, 500), ("L", 455, 500),
    ],
    54,
    join="miter",
)

g = new_glyph(0x0024, "dollar", 700)
bar(g, 350, -70, 350, 720, 50)
add_reference(g, "S", 0.90, 45, 20)

g = new_glyph(0x0025, "percent", 680)
bar(g, 125, -25, 545, 725, 54)
add_ring(g, 165, 565, 88, 46)
add_ring(g, 505, 135, 88, 46)

g = new_glyph(0x0026, "ampersand", 690)
stroke_path(
    g,
    [
        ("M", 180, 650),
        ("Q", 100, 600, 140, 500),
        ("Q", 180, 400, 300, 390),
        ("Q", 420, 380, 470, 470),
        ("Q", 520, 560, 450, 630),
        ("Q", 380, 700, 280, 660),
        ("Q", 210, 635, 230, 560),
        ("Q", 250, 490, 350, 470),
        ("Q", 470, 445, 500, 330),
        ("Q", 530, 210, 420, 140),
        ("Q", 310, 70, 210, 160),
        ("Q", 150, 220, 190, 310),
        ("Q", 230, 390, 350, 350),
        ("Q", 450, 320, 470, 210),
        ("L", 620, -60),
    ],
    58,
    cap="round",
    join="round",
)
g.transform((1, 0, 0, 0.93, 0, 0))

g = new_glyph(0x0028, "parenleft", 520)
stroke_path(
    g,
    [
        ("M", 430, 720),
        ("Q", 175, 610, 175, 330),
        ("Q", 175, 50, 430, -60),
    ],
    54,
    cap="round",
)

g = new_glyph(0x0029, "parenright", 520)
stroke_path(
    g,
    [
        ("M", 90, 720),
        ("Q", 345, 610, 345, 330),
        ("Q", 345, 50, 90, -60),
    ],
    54,
    cap="round",
)

g = new_glyph(0x002A, "asterisk", 570)
asterisk_commands = []
for angle in (0, 60, 120):
    radians = math.radians(angle)
    dx = math.cos(radians) * 145
    dy = math.sin(radians) * 145
    asterisk_commands.extend([("M", 285 - dx, 430 - dy), ("L", 285 + dx, 430 + dy)])
stroke_path(g, asterisk_commands, 44, join="miter")

g = new_glyph(0x002B, "plus", 600)
stroke_path(g, [("M", 100, 330), ("L", 500, 330), ("M", 300, 130), ("L", 300, 530)], 56, join="miter")

g = new_glyph(0x002F, "slash", 520)
bar(g, 105, -50, 415, 720, 54)

g = new_glyph(0x003C, "less", 560)
stroke_path(g, [("M", 440, 590), ("L", 120, 330), ("L", 440, 70)], 56, join="miter")

g = new_glyph(0x003E, "greater", 560)
stroke_path(g, [("M", 120, 590), ("L", 440, 330), ("L", 120, 70)], 56, join="miter")

g = new_glyph(0x0040, "at", 760)
add_ring(g, 350, 340, 292, 238)
add_reference(g, "a", 0.64, 190, 180)

g = new_glyph(0x005B, "bracketleft", 330)
stroke_path(g, [("M", 270, 720), ("L", 100, 720), ("L", 100, -60), ("L", 270, -60)], 56, join="miter")

g = new_glyph(0x005C, "backslash", 520)
bar(g, 105, 720, 415, -50, 54)

g = new_glyph(0x005D, "bracketright", 330)
stroke_path(g, [("M", 60, 720), ("L", 230, 720), ("L", 230, -60), ("L", 60, -60)], 56, join="miter")

g = new_glyph(0x005E, "asciicircum", 600)
stroke_path(g, [("M", 100, 480), ("L", 300, 680), ("L", 500, 480)], 54, join="miter")

g = new_glyph(0x007B, "braceleft", 470)
stroke_path(
    g,
    [
        ("M", 390, 720),
        ("Q", 245, 720, 285, 535),
        ("Q", 305, 450, 175, 330),
        ("Q", 305, 210, 285, 125),
        ("Q", 245, -60, 390, -60),
    ],
    52,
    join="round",
)

g = new_glyph(0x007C, "bar", 220)
bar(g, 110, -100, 110, 740, 54)

g = new_glyph(0x007D, "braceright", 470)
stroke_path(
    g,
    [
        ("M", 80, 720),
        ("Q", 225, 720, 185, 535),
        ("Q", 165, 450, 295, 330),
        ("Q", 165, 210, 185, 125),
        ("Q", 225, -60, 80, -60),
    ],
    52,
    join="round",
)

g = new_glyph(0x007E, "asciitilde", 610)
stroke_path(
    g,
    [
        ("M", 85, 330),
        ("Q", 175, 440, 285, 330),
        ("Q", 395, 220, 525, 330),
    ],
    50,
)

# Currency and common symbols.
g = new_glyph(0x00A2, "cent", 590)
bar(g, 305, -70, 305, 650, 50)
add_reference(g, "c", 0.92, 25, 0)

g = new_glyph(0x00A3, "sterling", 590)
filled_outline(
    g,
    [
        ("M", 110, 630), ("L", 500, 630), ("L", 500, 560),
        ("L", 200, 560), ("L", 200, 460), ("L", 440, 460),
        ("L", 440, 390), ("L", 200, 390), ("L", 200, 90),
        ("Q", 200, 45, 160, 15), ("Q", 140, 5, 115, 15),
        ("Q", 90, 30, 90, 60), ("L", 90, 610),
        ("Q", 90, 630, 110, 630), ("Z",),
    ],
)

g = new_glyph(0x00A4, "currency", 660)
add_ring(g, 330, 340, 225, 175)
append_polygon(g, bar_points(330, 570, 330, 650, 50))
append_polygon(g, bar_points(330, 110, 330, 30, 50))
append_polygon(g, bar_points(100, 340, 10, 340, 50))
append_polygon(g, bar_points(560, 340, 650, 340, 50))

g = new_glyph(0x00A5, "yen", 640)
stroke_path(
    g,
    [
        ("M", 105, 660), ("L", 320, 300),
        ("M", 535, 660), ("L", 320, 300),
        ("M", 320, 300), ("L", 320, -30),
        ("M", 145, 430), ("L", 495, 430),
        ("M", 145, 325), ("L", 495, 325),
    ],
    56,
    join="round",
    removeoverlap="layer",
)

g = new_glyph(0x00A7, "section", 450)
add_reference(g, "S", 0.60, 55, 220)
add_reference(g, "S", 0.60, 55, 180, flip_y=True)

g = new_glyph(0x00A9, "copyright", 720)
add_ring(g, 350, 340, 305, 252)
add_reference(g, "C", 0.55, 137, 152)

g = new_glyph(0x00AC, "notsign", 620)
stroke_path(g, [("M", 100, 420), ("L", 520, 420), ("L", 520, 220)], 56, join="miter")

g = new_glyph(0x00AE, "registered", 720)
add_ring(g, 350, 340, 305, 252)
add_reference(g, "R", 0.52, 156, 165)

g = new_glyph(0x00B0, "degree", 340)
add_ring(g, 170, 650, 60, 29)

g = new_glyph(0x00B1, "plusminus", 620)
stroke_path(
    g,
    [
        ("M", 110, 450), ("L", 510, 450),
        ("M", 310, 250), ("L", 310, 650),
        ("M", 110, 130), ("L", 510, 130),
    ],
    56,
    join="miter",
)

g = new_glyph(0x00B5, "mu", 590)
bar(g, 98, 30, 98, -185, 50)
add_reference(g, "u")

g = new_glyph(0x00B6, "paragraph", 520)
filled_outline(
    g,
    [
        ("M", 90, -150), ("L", 90, 620), ("L", 420, 620),
        ("Q", 470, 620, 470, 570), ("L", 470, 380),
        ("Q", 470, 310, 400, 310), ("L", 340, 310),
        ("L", 340, 230), ("L", 300, 230),
        ("Q", 350, 190, 350, 125), ("Q", 350, 20, 270, 20),
        ("L", 150, 20), ("L", 150, -150), ("Z",),
        ("M", 160, 400), ("L", 390, 400),
        ("Q", 410, 400, 410, 420), ("L", 410, 520),
        ("Q", 410, 540, 390, 540), ("L", 160, 540), ("Z",),
        ("M", 160, 90), ("L", 280, 90),
        ("Q", 300, 90, 300, 110), ("L", 300, 160),
        ("Q", 300, 180, 280, 180), ("L", 160, 180), ("Z",),
    ],
)

g = new_glyph(0x00B9, "onesuperior", 320)
add_reference(g, "one", 0.55, 55, 340)

g = new_glyph(0x00B2, "twosuperior", 320)
add_reference(g, "two", 0.55, 40, 340)

g = new_glyph(0x00B3, "threesuperior", 320)
add_reference(g, "three", 0.55, 40, 340)

g = new_glyph(0x00BC, "onequarter", 760)
bar(g, 300, -165, 520, 710, 48)
add_reference(g, "one", 0.55, 60, 330)
add_reference(g, "four", 0.55, 390, -205)

g = new_glyph(0x00BD, "onehalf", 760)
bar(g, 300, -165, 520, 710, 48)
add_reference(g, "one", 0.55, 60, 330)
add_reference(g, "two", 0.55, 390, -205)

g = new_glyph(0x00BE, "threequarters", 760)
bar(g, 300, -165, 520, 710, 48)
add_reference(g, "three", 0.55, 60, 330)
add_reference(g, "four", 0.55, 390, -205)

g = new_glyph(0x00D7, "multiply", 600)
stroke_path(g, [("M", 150, 480), ("L", 450, 180), ("M", 450, 480), ("L", 150, 180)], 56, join="miter")

g = new_glyph(0x20AC, "Euro", 680)
append_polygon(g, bar_points(160, 300, 565, 300, 50))
append_polygon(g, bar_points(195, 425, 565, 425, 50))
add_reference(g, "C", 0.82, 45, 50)

g = new_glyph(0x20B9, "IndianRupee", 640)
stroke_path(
    g,
    [
        ("M", 155, 640), ("L", 155, 120),
        ("M", 120, 605), ("L", 510, 605),
        ("M", 120, 500), ("L", 475, 500),
        ("M", 190, 465),
        ("Q", 190, 330, 330, 330),
        ("Q", 470, 330, 500, 200),
        ("M", 330, 330), ("L", 500, -70),
    ],
    64,
    cap="butt",
    join="round",
)

# Extended Latin uppercase.
upper_accents = [
    (0x00C0, "Agrave", "A", "grave.cap"),
    (0x00C1, "Aacute", "A", "acute.cap"),
    (0x00C2, "Acircumflex", "A", "circumflex.cap"),
    (0x00C3, "Atilde", "A", "tilde.cap"),
    (0x00C4, "Adieresis", "A", "dieresis.cap"),
    (0x00C5, "Aring", "A", "ring.cap"),
    (0x00C7, "Ccedilla", "C", "cedilla.cap"),
    (0x00C8, "Egrave", "E", "grave.cap"),
    (0x00C9, "Eacute", "E", "acute.cap"),
    (0x00CA, "Ecircumflex", "E", "circumflex.cap"),
    (0x00CB, "Edieresis", "E", "dieresis.cap"),
    (0x00CC, "Igrave", "I", "grave.cap"),
    (0x00CD, "Iacute", "I", "acute.cap"),
    (0x00CE, "Icircumflex", "I", "circumflex.cap"),
    (0x00CF, "Idieresis", "I", "dieresis.cap"),
    (0x00D1, "Ntilde", "N", "tilde.cap"),
    (0x00D2, "Ograve", "O", "grave.cap"),
    (0x00D3, "Oacute", "O", "acute.cap"),
    (0x00D4, "Ocircumflex", "O", "circumflex.cap"),
    (0x00D5, "Otilde", "O", "tilde.cap"),
    (0x00D6, "Odieresis", "O", "dieresis.cap"),
    (0x00D9, "Ugrave", "U", "grave.cap"),
    (0x00DA, "Uacute", "U", "acute.cap"),
    (0x00DB, "Ucircumflex", "U", "circumflex.cap"),
    (0x00DC, "Udieresis", "U", "dieresis.cap"),
    (0x00DD, "Yacute", "Y", "acute.cap"),
]
for cp, name, base, accent in upper_accents:
    accented(
        cp,
        name,
        base,
        accent,
        font[base].width,
        720,
        accent_scale=1.0,
        cedilla=accent == "cedilla.cap",
    )

g = new_glyph(0x00C6, "AE", 980)
add_reference(g, "A", 0.75, 0, 0)
add_reference(g, "E", 0.75, 500, 0)

g = new_glyph(0x00D8, "Oslash", 800)
bar(g, 185, -45, 625, 730, 50)
add_reference(g, "O")

# Extended Latin lowercase.
lower_accents = [
    (0x00E0, "agrave", "a", "grave.cap"),
    (0x00E1, "aacute", "a", "acute.cap"),
    (0x00E2, "acircumflex", "a", "circumflex.cap"),
    (0x00E3, "atilde", "a", "tilde.cap"),
    (0x00E4, "adieresis", "a", "dieresis.cap"),
    (0x00E5, "aring", "a", "ring.cap"),
    (0x00E7, "ccedilla", "c", "cedilla.cap"),
    (0x00E8, "egrave", "e", "grave.cap"),
    (0x00E9, "eacute", "e", "acute.cap"),
    (0x00EA, "ecircumflex", "e", "circumflex.cap"),
    (0x00EB, "edieresis", "e", "dieresis.cap"),
    (0x00EC, "igrave", "dotlessi", "grave.cap"),
    (0x00ED, "iacute", "dotlessi", "acute.cap"),
    (0x00EE, "icircumflex", "dotlessi", "circumflex.cap"),
    (0x00EF, "idieresis", "dotlessi", "dieresis.cap"),
    (0x00F1, "ntilde", "n", "tilde.cap"),
    (0x00F2, "ograve", "o", "grave.cap"),
    (0x00F3, "oacute", "o", "acute.cap"),
    (0x00F4, "ocircumflex", "o", "circumflex.cap"),
    (0x00F5, "otilde", "o", "tilde.cap"),
    (0x00F6, "odieresis", "o", "dieresis.cap"),
    (0x00F9, "ugrave", "u", "grave.cap"),
    (0x00FA, "uacute", "u", "acute.cap"),
    (0x00FB, "ucircumflex", "u", "circumflex.cap"),
    (0x00FC, "udieresis", "u", "dieresis.cap"),
    (0x00FD, "yacute", "y", "acute.cap"),
    (0x00FF, "ydieresis", "y", "dieresis.cap"),
]
for cp, name, base, accent in lower_accents:
    accented(
        cp,
        name,
        base,
        accent,
        font[base].width,
        515,
        accent_scale=0.88,
        cedilla=accent == "cedilla.cap",
    )

g = new_glyph(0x00E6, "ae", 900)
add_reference(g, "a", 0.80, 0, 0)
add_reference(g, "e", 0.80, 440, 0)

g = new_glyph(0x00F8, "oslash", 600)
bar(g, 145, -35, 475, 535, 46)
add_reference(g, "o")

# Restore metrics after glyphPen/stroke operations, then validate new outlines.
for name, width in glyph_widths.items():
    font[name].width = width

validation_issues = []
for name in new_glyph_names + component_names:
    glyph = font[name]
    if glyph.references:
        glyph.unlinkRef()
    glyph.correctDirection()
    glyph.removeOverlap()
    if glyph.selfIntersects():
        glyph.removeOverlap()
    glyph.round()
    glyph.correctDirection()
    glyph.addExtrema("all")
    glyph.round()
    if glyph.selfIntersects():
        glyph.removeOverlap()
        glyph.round()
    glyph.correctDirection()
    if glyph.unicode >= 0 and glyph.unicode != 0x0020 and len(glyph.foreground) == 0 and not glyph.references:
        raise RuntimeError(f"New glyph {name} has no outlines.")
    issues = glyph.validate() & ~0x1
    if issues:
        validation_issues.append((name, issues))

for name, width in glyph_widths.items():
    font[name].width = width

font.familyname = "MANEX Sans"
font.fontname = "MANEXSans-Regular"
font.fullname = "MANEX Sans Regular"
font.weight = "Regular"
font.os2_weight = 400
font.os2_vendor = "MNEX"
font.version = "Version 1.000"
font.copyright = "Copyright 2026 MANEX Labs. All rights reserved."
font.hhea_ascent = 870
font.hhea_descent = -246
font.hhea_linegap = 0
font.os2_typoascent = 870
font.os2_typodescent = -246
font.os2_typolinegap = 0
font.os2_winascent = 870
font.os2_windescent = 246
font.os2_use_typo_metrics = True

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
encoded_new_count = sum(1 for name in new_glyph_names if font[name].unicode >= 0)
font.generate(str(OUTPUT))
font.close()

print(f"Completed Regular written to {OUTPUT}")
print(f"New encoded glyphs: {encoded_new_count}")
if validation_issues:
    print("FontForge validation flags:")
    for name, issues in validation_issues:
        print(f"  {name}: 0x{issues:X}")
else:
    print("FontForge validation: all new glyphs passed")
