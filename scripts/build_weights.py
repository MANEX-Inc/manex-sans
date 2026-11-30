import argparse
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import nullcontext
from pathlib import Path

import pathops
from fontTools.pens.recordingPen import DecomposingRecordingPen, RecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont


WEIGHTS = [
    (500, "Medium", 8),
    (600, "Semibold", 18),
    (700, "Bold", 30),
]

VALIDATED = 0x1
OPEN_CONTOUR = 0x2
SELF_INTERSECTION = 0x4
WRONG_DIRECTION = 0x8
FLIPPED_REFERENCE = 0x10
MISSING_EXTREMA = 0x20
MISSING_REFERENCE = 0x40
PATH_COUNT = 0x800
NON_INTEGRAL_POINT = 0x80000

FLAG_NAMES = {
    OPEN_CONTOUR: "open contour",
    SELF_INTERSECTION: "self-intersection",
    WRONG_DIRECTION: "wrong direction",
    FLIPPED_REFERENCE: "flipped reference",
    MISSING_EXTREMA: "missing extrema",
    MISSING_REFERENCE: "missing reference",
    PATH_COUNT: "path count",
    NON_INTEGRAL_POINT: "non-integral point",
}

RAW_WEIGHT_SCRIPT = r'''
import sys
import fontforge

source, destination, amount = sys.argv[1], sys.argv[2], float(sys.argv[3])
font = fontforge.open(source)
widths = {glyph.glyphname: glyph.width for glyph in font.glyphs()}
font.selection.all()
font.changeWeight(amount, "auto", 0, 0, "retain")
for glyph in font.glyphs():
    if glyph.references:
        glyph.unlinkRef()
    glyph.correctDirection()
    glyph.removeOverlap()
    glyph.round()
    glyph.addExtrema("all")
    glyph.round()
    if glyph.selfIntersects():
        glyph.removeOverlap()
        glyph.round()
    glyph.correctDirection()
    glyph.width = widths[glyph.glyphname]
font.round()
font.generate(destination)
font.close()
'''

STROKE_SCRIPT = r'''
import sys
import fontforge

source, destination, amount = sys.argv[1], sys.argv[2], float(sys.argv[3])
font = fontforge.open(source)
for glyph in font.glyphs():
    if not glyph.foreground and not glyph.references:
        continue
    if glyph.references:
        glyph.unlinkRef()
    glyph.stroke("circular", amount * 2, "round", "round", removeoverlap="none")
font.generate(destination)
font.close()
'''

ADD_EXTREMA_SCRIPT = r'''
import sys
import fontforge

source, destination = sys.argv[1], sys.argv[2]
font = fontforge.open(source)
for glyph in font.glyphs():
    if glyph.foreground:
        glyph.addExtrema("all")
        glyph.round()
font.generate(destination)
font.close()
'''

VALIDATE_SCRIPT = r'''
import json
import sys
import fontforge

source, destination = sys.argv[1], sys.argv[2]
font = fontforge.open(source)
flags = {}
for glyph in font.glyphs():
    flags[glyph.glyphname] = glyph.validate() & ~0x1
font.close()
with open(destination, "w", encoding="utf-8") as handle:
    json.dump(flags, handle, ensure_ascii=True, indent=2, sort_keys=True)
'''

REPAIR_SCRIPT = r'''
import json
import sys
import fontforge

source, destination, flags_path = sys.argv[1], sys.argv[2], sys.argv[3]
with open(flags_path, "r", encoding="utf-8") as handle:
    flags = json.load(handle)
font = fontforge.open(source)
for name, value in flags.items():
    repairable = 0x4 | 0x8 | 0x20 | 0x80000
    if value == 0 or value & ~repairable:
        continue
    glyph = font[name]
    if value & 0x4:
        glyph.removeOverlap()
    if value & 0x8:
        glyph.correctDirection()
    if value & 0x20:
        glyph.addExtrema("all")
    if value & 0x80000:
        glyph.round()
    glyph.round()
    if glyph.selfIntersects():
        glyph.removeOverlap()
        glyph.round()
    glyph.correctDirection()
font.generate(destination)
font.close()
'''


def find_fontforge():
    candidates = [
        os.environ.get("FONTFORGE_EXE"),
        shutil.which("fontforge"),
        r"C:\Program Files\FontForgeBuilds\bin\fontforge.exe",
        r"C:\Program Files\FontForge\bin\fontforge.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate).resolve())
    raise RuntimeError("FontForge was not found. Set FONTFORGE_EXE to fontforge.exe.")


def run_fontforge(fontforge, script_text, arguments, log_path):
    script_path = log_path.with_suffix(".py")
    script_path.write_text(script_text, encoding="utf-8")
    command = [fontforge, "-lang=py", "-script", str(script_path), *map(str, arguments)]
    with log_path.open("w", encoding="utf-8", errors="replace") as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=False)
    if result.returncode != 0:
        tail = log_path.read_text(encoding="utf-8", errors="replace")[-5000:]
        raise RuntimeError(f"FontForge failed with exit code {result.returncode}.\n{tail}")


def fontforge_output(fontforge, script_text, arguments, output_path, log_path):
    run_fontforge(fontforge, script_text, arguments, log_path)
    if not output_path.is_file():
        tail = log_path.read_text(encoding="utf-8", errors="replace")[-5000:]
        raise RuntimeError(f"FontForge did not create {output_path.name}.\n{tail}")


def validate_font(fontforge, source, work_dir, label):
    flags_path = work_dir / f"{label}-flags.json"
    log_path = work_dir / f"{label}-validate.log"
    fontforge_output(
        fontforge,
        VALIDATE_SCRIPT,
        [source, flags_path],
        flags_path,
        log_path,
    )
    return json.loads(flags_path.read_text(encoding="utf-8"))


def unique_points(points):
    result = []
    for point in points:
        if not result or point != result[-1]:
            result.append(point)
    return result


def self_union_candidate(source, destination):
    font = TTFont(source)
    glyph_set = font.getGlyphSet()
    glyf = font["glyf"]
    changed = 0

    for name in font.getGlyphOrder():
        recording = DecomposingRecordingPen(glyph_set)
        glyph_set[name].draw(recording)
        if not recording.value:
            continue
        path = pathops.Path()
        recording.replay(path.getPen())
        simplified = pathops.op(
            path,
            path,
            pathops.PathOp.UNION,
            fix_winding=True,
            keep_starting_points=False,
            clockwise=True,
        )
        pen = TTGlyphPen(None)
        simplified.draw(pen)
        glyf[name] = pen.glyph()
        changed += 1

    font.save(destination)
    font.close()
    return changed


def simplify_candidate(source, destination):
    font = TTFont(source)
    glyph_set = font.getGlyphSet()
    glyf = font["glyf"]
    changed = 0

    for name in font.getGlyphOrder():
        recording = DecomposingRecordingPen(glyph_set)
        glyph_set[name].draw(recording)
        if not recording.value:
            continue
        path = pathops.Path()
        recording.replay(path.getPen())
        path = pathops.simplify(
            path,
            fix_winding=True,
            keep_starting_points=False,
            clockwise=True,
        )

        cleaned = pathops.Path()
        for contour in path.contours:
            if abs(contour.area) < 10:
                continue
            min_x, min_y, max_x, max_y = contour.bounds
            if max_x - min_x < 1 or max_y - min_y < 1:
                continue
            if max_x - min_x < 12 and max_y - min_y < 12:
                continue
            segments = list(contour.segments)
            if any(point is None for _, points in segments for point in points):
                cleaned.addPath(contour)
                continue
            last = None
            for operation, points in segments:
                if operation == "moveTo":
                    point = points[0]
                    cleaned.moveTo(*point)
                    last = point
                elif operation == "lineTo":
                    point = points[0]
                    if point != last:
                        cleaned.lineTo(*point)
                        last = point
                elif operation == "qCurveTo":
                    pts = unique_points(points)
                    if len(pts) == 2:
                        cleaned.quadTo(pts[0][0], pts[0][1], pts[1][0], pts[1][1])
                        last = pts[1]
                    elif len(pts) > 2:
                        current = last
                        for index in range(len(pts) - 1):
                            control = pts[index]
                            endpoint = pts[index + 1] if index == len(pts) - 3 else (
                                (pts[index][0] + pts[index + 1][0]) / 2,
                                (pts[index][1] + pts[index + 1][1]) / 2,
                            )
                            cleaned.quadTo(control[0], control[1], endpoint[0], endpoint[1])
                            current = endpoint
                        last = current
                    elif len(pts) == 1 and pts[0] != last:
                        cleaned.lineTo(*pts[0])
                        last = pts[0]
                elif operation == "curveTo":
                    pts = unique_points(points)
                    if len(pts) >= 3:
                        cleaned.cubicTo(*[coordinate for point in pts for coordinate in point])
                        last = pts[-1]
                    elif len(pts) == 1 and pts[0] != last:
                        cleaned.lineTo(*pts[0])
                        last = pts[0]
                elif operation == "closePath":
                    cleaned.close()
                    last = None

        if not list(cleaned.segments):
            continue
        cleaned = pathops.simplify(
            cleaned,
            fix_winding=True,
            keep_starting_points=False,
            clockwise=True,
        )
        pen = TTGlyphPen(None)
        cleaned.draw(pen)
        glyf[name] = pen.glyph()
        changed += 1

    font.save(destination)
    font.close()
    return changed


def union_candidates(source, borders, destination):
    font = TTFont(source)
    border_font = TTFont(borders)
    glyph_set = font.getGlyphSet()
    border_set = border_font.getGlyphSet()
    glyf = font["glyf"]
    changed = 0

    for name in font.getGlyphOrder():
        original_recording = DecomposingRecordingPen(glyph_set)
        glyph_set[name].draw(original_recording)
        if not original_recording.value:
            continue
        border_recording = DecomposingRecordingPen(border_set)
        border_set[name].draw(border_recording)
        if not border_recording.value:
            continue
        original = pathops.Path()
        original_recording.replay(original.getPen())
        border = pathops.Path()
        border_recording.replay(border.getPen())
        expanded = pathops.op(
            original,
            border,
            pathops.PathOp.UNION,
            fix_winding=True,
            keep_starting_points=False,
            clockwise=True,
        )
        pen = TTGlyphPen(None)
        expanded.draw(pen)
        glyf[name] = pen.glyph()
        changed += 1

    font.save(destination)
    font.close()
    border_font.close()
    return changed


def refine_section_outline(source, destination):
    font = TTFont(source)
    glyph_set = font.getGlyphSet()
    recording = RecordingPen()
    glyph_set["S"].draw(recording)
    pen = TTGlyphPen(None)
    recording.replay(TransformPen(pen, (0.60, 0, 0, 0.60, 55, 235)))
    recording.replay(TransformPen(pen, (0.60, 0, 0, -0.60, 55, 165)))
    glyph = pen.glyph()
    path = pathops.Path()
    glyph.draw(path.getPen(), font["glyf"])
    path = pathops.op(
        path,
        path,
        pathops.PathOp.UNION,
        fix_winding=True,
        keep_starting_points=False,
        clockwise=True,
    )
    path = pathops.simplify(
        path,
        fix_winding=True,
        keep_starting_points=False,
        clockwise=True,
    )
    pen = TTGlyphPen(None)
    path.draw(pen)
    font["glyf"]["section"] = pen.glyph()
    advance = font["hmtx"]["section"][0]
    font["hmtx"]["section"] = (advance, int(round(path.bounds[0])))
    font.recalcBBoxes = True
    font.save(destination)
    font.close()


def flag_score(value):
    value &= ~VALIDATED
    score = 0
    if value & SELF_INTERSECTION:
        score += 10000
    if value & OPEN_CONTOUR:
        score += 5000
    if value & MISSING_REFERENCE:
        score += 4000
    if value & WRONG_DIRECTION:
        score += 3000
    if value & FLIPPED_REFERENCE:
        score += 2500
    if value & NON_INTEGRAL_POINT:
        score += 2000
    if value & PATH_COUNT:
        score += 1500
    if value & MISSING_EXTREMA:
        score += 100
    known = (
        OPEN_CONTOUR
        | SELF_INTERSECTION
        | WRONG_DIRECTION
        | FLIPPED_REFERENCE
        | MISSING_EXTREMA
        | MISSING_REFERENCE
        | PATH_COUNT
        | NON_INTEGRAL_POINT
    )
    if value & ~known:
        score += 10000
    return score


def merge_candidates(candidate_paths, labels, flag_sets, destination):
    fonts = [TTFont(path) for path in candidate_paths]
    font = fonts[0]
    glyf = font["glyf"]
    selections = {}
    counts = {label: 0 for label in labels}

    for name in font.getGlyphOrder():
        best_index = 0
        best_score = flag_score(flag_sets[0].get(name, 0))
        for index in range(1, len(fonts)):
            score = flag_score(flag_sets[index].get(name, 0))
            if score < best_score:
                best_index = index
                best_score = score
        if best_index:
            glyf[name] = copy.deepcopy(fonts[best_index]["glyf"][name])
        selections[name] = labels[best_index]
        counts[labels[best_index]] += 1

    font.save(destination)
    for opened_font in fonts:
        opened_font.close()
    return selections, counts


def replace_name_records(font, values):
    name = font["name"]
    removed_ids = set(values)
    name.names = [record for record in name.names if record.nameID not in removed_ids]
    encodings = [
        (3, 1, 0x409),
        (1, 0, 0),
    ]
    for name_id, value in values.items():
        for platform_id, encoding_id, language_id in encodings:
            name.setName(value, name_id, platform_id, encoding_id, language_id)


def normalize_metadata(source, destination, weight_class, style):
    font = TTFont(source)
    full_name = f"MANEX Sans {style}"
    postscript_name = f"MANEXSans-{style}"
    replace_name_records(
        font,
        {
            0: "Copyright 2026 MANEX Labs. All rights reserved.",
            1: "MANEX Sans",
            2: style,
            3: f"MANEX Labs: MANEX Sans {style} 2026",
            4: full_name,
            5: "Version 1.000",
            6: postscript_name,
            8: "MANEX Labs",
            9: "MANEX Labs",
            16: "MANEX Sans",
            17: style,
        },
    )

    os2 = font["OS/2"]
    os2.usWeightClass = weight_class
    os2.usWidthClass = 5
    os2.achVendID = "MNEX"
    os2.fsSelection = 0x80
    if style == "Regular":
        os2.fsSelection |= 0x40
    elif style == "Bold":
        os2.fsSelection |= 0x20
    unicode_characters = set()
    for record in font["cmap"].tables:
        if record.isUnicode():
            unicode_characters.update(record.cmap)
    if unicode_characters:
        os2.usFirstCharIndex = min(unicode_characters)
        os2.usLastCharIndex = max(unicode_characters)
    os2.recalcUnicodeRanges(font)
    os2.recalcCodePageRanges(font)
    os2.recalcAvgCharWidth(font)

    font["head"].macStyle = 1 if style == "Bold" else 0
    font["head"].fontRevision = 1.0
    font["hhea"].ascent = 870
    font["hhea"].descent = -246
    font["hhea"].lineGap = 0
    os2.sTypoAscender = 870
    os2.sTypoDescender = -246
    os2.sTypoLineGap = 0
    os2.usWinAscent = 870
    os2.usWinDescent = 246
    os2.fsSelection |= 0x80

    font["post"].underlinePosition = -100
    font["post"].underlineThickness = 50
    font.recalcBBoxes = True
    font.recalcTimestamp = False
    font.save(destination)
    font.close()


def format_flags(flags):
    lines = []
    for name, value in sorted(flags.items()):
        value &= ~VALIDATED
        if not value:
            continue
        descriptions = [label for bit, label in FLAG_NAMES.items() if value & bit]
        if value & ~sum(FLAG_NAMES):
            descriptions.append("other")
        lines.append(f"    {name}: 0x{value:X} ({', '.join(descriptions)})")
    return lines or ["    clean"]


def build_weight(fontforge, source, output_dir, weight_class, style, amount):
    print(f"[{style}] Generating candidates from completed Regular", flush=True)
    if os.environ.get("MANEX_KEEP_WORK"):
        work_root = output_dir.parent / ".work"
        work_root.mkdir(parents=True, exist_ok=True)
        work_dir = Path(tempfile.mkdtemp(prefix=f"manex-{style.lower()}-", dir=work_root))
        work_context = nullcontext(work_dir)
    else:
        work_context = tempfile.TemporaryDirectory(prefix=f"manex-{style.lower()}-")
    with work_context as work_dir:
        work_dir = Path(work_dir)
        raw_a = work_dir / f"{style}-raw-a.ttf"
        self_union = work_dir / f"{style}-self-union.ttf"
        borders = work_dir / f"{style}-borders.ttf"
        candidate_a0 = work_dir / f"{style}-candidate-a0.ttf"
        candidate_a1 = work_dir / f"{style}-candidate-a1.ttf"
        candidate_b0 = work_dir / f"{style}-candidate-b0.ttf"
        candidate_b1 = work_dir / f"{style}-candidate-b1.ttf"
        merged = work_dir / f"{style}-merged.ttf"
        repaired = work_dir / f"{style}-repaired.ttf"
        final = output_dir / f"MANEX-Sans-{style}.ttf"

        fontforge_output(
            fontforge,
            RAW_WEIGHT_SCRIPT,
            [source, raw_a, amount],
            raw_a,
            work_dir / f"{style}-raw-a.log",
        )
        print(f"[{style}] Building boundary-stroke candidate", flush=True)
        fontforge_output(
            fontforge,
            STROKE_SCRIPT,
            [source, borders, amount],
            borders,
            work_dir / f"{style}-borders.log",
        )

        print(f"[{style}] Repairing changeWeight candidate with PathOps", flush=True)
        self_union_candidate(raw_a, self_union)
        simplify_candidate(self_union, candidate_a0)
        print(f"[{style}] Unioning original outlines with boundary strokes", flush=True)
        union_candidates(source, borders, candidate_b0)
        fontforge_output(
            fontforge,
            ADD_EXTREMA_SCRIPT,
            [candidate_a0, candidate_a1],
            candidate_a1,
            work_dir / f"{style}-candidate-a1.log",
        )
        fontforge_output(
            fontforge,
            ADD_EXTREMA_SCRIPT,
            [candidate_b0, candidate_b1],
            candidate_b1,
            work_dir / f"{style}-candidate-b1.log",
        )

        candidate_paths = [candidate_a0, candidate_a1, candidate_b0, candidate_b1]
        labels = ["A0", "A1", "B0", "B1"]
        flag_sets = [
            validate_font(fontforge, candidate, work_dir, f"{style}-candidate-{label.lower()}")
            for candidate, label in zip(candidate_paths, labels)
        ]
        selections, counts = merge_candidates(
            candidate_paths,
            labels,
            flag_sets,
            merged,
        )
        print(
            f"[{style}] Selected "
            + ", ".join(f"{label}={counts[label]}" for label in labels),
            flush=True,
        )
        for label in labels[1:]:
            selected = [name for name, candidate in selections.items() if candidate == label]
            if selected:
                print(f"[{style}] {label}-selected glyphs: {', '.join(selected)}", flush=True)

        merged_flags = validate_font(fontforge, merged, work_dir, f"{style}-merged")
        repairable = {name: value for name, value in merged_flags.items() if value & ~VALIDATED}
        if repairable:
            repair_names = [name for name, value in repairable.items() if value & ~VALIDATED]
            print(f"[{style}] Applying targeted FontForge repairs: {', '.join(repair_names)}", flush=True)
            run_fontforge(
                fontforge,
                REPAIR_SCRIPT,
                [merged, repaired, work_dir / f"{style}-merged-flags.json"],
                work_dir / f"{style}-repair.log",
            )
        else:
            shutil.copy2(merged, repaired)

        section_refined = repaired
        if style in {"Semibold", "Bold"}:
            section_refined = work_dir / f"{style}-section-refined.ttf"
            print(f"[{style}] Rebuilding section symbol from weighted S", flush=True)
            refine_section_outline(repaired, section_refined)

        normalize_metadata(section_refined, final, weight_class, style)
        final_flags = validate_font(fontforge, final, work_dir, f"{style}-final")
        problems = {name: value for name, value in final_flags.items() if value & ~VALIDATED}
        if problems:
            details = "\n".join(format_flags(problems))
            raise RuntimeError(f"{style} failed final FontForge validation:\n{details}")

        size_kb = final.stat().st_size / 1024
        print(f"[{style}] Created {final} ({size_kb:.1f} KiB), validation clean", flush=True)


def main():
    parser = argparse.ArgumentParser(
        description="Generate Medium, Semibold, and Bold from completed MANEX Sans Regular."
    )
    parser.add_argument("regular", type=Path)
    parser.add_argument("output_dir", type=Path)
    arguments = parser.parse_args()

    source = arguments.regular.resolve()
    output_dir = arguments.output_dir.resolve()
    if not source.is_file():
        raise SystemExit(f"Completed Regular not found: {source}")
    output_dir.mkdir(parents=True, exist_ok=True)
    fontforge = find_fontforge()

    for weight_class, style, amount in WEIGHTS:
        build_weight(fontforge, source, output_dir, weight_class, style, amount)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise
