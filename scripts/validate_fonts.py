import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from fontTools.pens.recordingPen import RecordingPen
from fontTools.ttLib import TTFont


STYLES = [
    (400, "Regular"),
    (500, "Medium"),
    (600, "Semibold"),
    (700, "Bold"),
]

ASCII = "#$%&()*+/<>@[\\]^{|}~"
CURRENCY = "€£¥₹¢©®°×±§¶"
UPPERCASE = "ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÑÒÓÔÕÖØÙÚÛÜÝ"
LOWERCASE = "àáâãäåæçèéêëìíîïñòóôõöøùúûüýÿ"
OTHER = "¬µ¹²³¼½¾¤"
REQUIRED_CHARACTERS = sorted(set(ASCII + CURRENCY + UPPERCASE + LOWERCASE + OTHER))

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

FLAG_NAMES = {
    0x2: "open contour",
    0x4: "self-intersection",
    0x8: "wrong direction",
    0x10: "flipped reference",
    0x20: "missing extrema",
    0x40: "missing reference",
    0x800: "path count",
    0x80000: "non-integral point",
}


def find_fontforge():
    candidates = [
        shutil.which("fontforge"),
        r"C:\Program Files\FontForgeBuilds\bin\fontforge.exe",
        r"C:\Program Files\FontForge\bin\fontforge.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate).resolve())
    raise RuntimeError("FontForge was not found.")


def fontforge_flags(fontforge, path):
    with tempfile.TemporaryDirectory(prefix="manex-validate-") as temporary:
        work_dir = Path(temporary)
        script = work_dir / "validate.py"
        output = work_dir / "flags.json"
        script.write_text(VALIDATE_SCRIPT, encoding="utf-8")
        subprocess.run(
            [fontforge, "-lang=py", "-script", str(script), str(path), str(output)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return json.loads(output.read_text(encoding="utf-8"))


def glyph_signature(font, name):
    glyph_set = font.getGlyphSet()
    pen = RecordingPen()
    glyph_set[name].draw(pen)
    return pen.value


def glyph_has_outline(font, name):
    glyph = font["glyf"][name]
    return glyph.numberOfContours > 0 or glyph.isComposite()


def name_value(font, name_id):
    return font["name"].getDebugName(name_id)


def describe_flags(flags):
    descriptions = []
    for bit, label in FLAG_NAMES.items():
        if flags & bit:
            descriptions.append(label)
    if flags & ~sum(FLAG_NAMES):
        descriptions.append("other")
    return ", ".join(descriptions) or "clean"


def check_metadata(font, weight_class, style, checks):
    expected_names = {
        1: "MANEX Sans",
        2: style,
        4: f"MANEX Sans {style}",
        6: f"MANEXSans-{style}",
        16: "MANEX Sans",
        17: style,
    }
    for name_id, expected in expected_names.items():
        actual = name_value(font, name_id)
        checks.append((actual == expected, f"name ID {name_id}: {actual!r}"))
    checks.append((name_value(font, 5) == "Version 1.000", "version name record"))
    checks.append(
        (
            name_value(font, 3) == f"MANEX Labs: MANEX Sans {style} 2026",
            "unique font identifier",
        )
    )

    os2 = font["OS/2"]
    checks.append((os2.usWeightClass == weight_class, f"OS/2 weight class {os2.usWeightClass}"))
    checks.append((os2.achVendID == "MNEX", f"vendor ID {os2.achVendID!r}"))
    expected_fs_selection = 0x80 | (0x40 if style == "Regular" else 0)
    if style == "Bold":
        expected_fs_selection |= 0x20
    checks.append(
        (os2.fsSelection == expected_fs_selection, f"fsSelection 0x{os2.fsSelection:02X}")
    )
    checks.append(
        (font["head"].macStyle == (1 if style == "Bold" else 0), "head.macStyle")
    )
    checks.append((font["head"].fontRevision == 1.0, "head.fontRevision"))
    checks.append(
        (
            (font["hhea"].ascent, font["hhea"].descent, font["hhea"].lineGap)
            == (870, -246, 0),
            "hhea vertical metrics",
        )
    )
    checks.append(
        (
            (os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap)
            == (870, -246, 0),
            "OS/2 typo metrics",
        )
    )
    checks.append(
        ((os2.usWinAscent, os2.usWinDescent) == (870, 246), "OS/2 Windows metrics")
    )


def write_coverage_report(path, source, fonts, required):
    lines = [
        "MANEX Sans Glyph Coverage",
        "=" * 72,
        f"Required characters: {len(required)}",
        f"Original source mappings: {len(source.getBestCmap() or {})}",
    ]
    for _, style in STYLES:
        font = fonts[style]
        lines.append(f"{style} mappings: {len(font.getBestCmap() or {})}")
    lines.extend(
        [
            "",
            "Codepoint  Character  Regular  Medium  Semibold  Bold  Status",
            "-" * 72,
        ]
    )
    missing_any = []
    for character in required:
        codepoint = ord(character)
        glyph_names = []
        for _, style in STYLES:
            cmap = fonts[style].getBestCmap() or {}
            glyph_names.append(cmap.get(codepoint))
        missing = [style for (_, style), name in zip(STYLES, glyph_names) if not name]
        status = "MISSING: " + ", ".join(missing) if missing else "OK"
        if missing:
            missing_any.append((character, missing))
        display = " " if character == " " else character
        lines.append(
            f"U+{codepoint:04X}    {display:^9}  "
            + "  ".join(f"{name or '-':<8}" for name in glyph_names)
            + f"  {status}"
        )
    lines.extend(["", "Missing-character summary", "-" * 72])
    if missing_any:
        for character, styles in missing_any:
            lines.append(f"U+{ord(character):04X} {character}: {', '.join(styles)}")
    else:
        lines.append("None. All required characters are mapped in all four weights.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_validation_report(path, source_path, checks, fontforge_results, visual_proof):
    failures = [message for passed, message in checks if not passed]
    lines = [
        "MANEX Sans Validation Report",
        "=" * 72,
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        f"Original source: {source_path}",
        "",
        "Structural and metadata checks",
        "-" * 72,
    ]
    for passed, message in checks:
        lines.append(f"[{'PASS' if passed else 'FAIL'}] {message}")
    lines.extend(["", "FontForge outline validation", "-" * 72])
    for style, result in fontforge_results.items():
        lines.append(f"{style}: {result['summary']}")
        for line in result["details"]:
            lines.append(f"  {line}")
    lines.extend(["", "Visual inspection", "-" * 72])
    if visual_proof and visual_proof.is_file():
        lines.append(f"Rendered proof available at: {visual_proof}")
        lines.append("Visual quality still requires human review; metadata validation is not a visual guarantee.")
    else:
        lines.append("No rendered proof was found. Visual quality has not been established by this script.")
    lines.extend(["", "Summary", "-" * 72])
    if failures:
        lines.append(f"FAIL: {len(failures)} check(s) failed.")
    else:
        lines.append("PASS: all automated checks passed.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Validate the complete MANEX Sans family.")
    parser.add_argument("source", type=Path, help="Original MANEX-Sans-Regular.ttf")
    parser.add_argument("project_dir", type=Path)
    arguments = parser.parse_args()

    source_path = arguments.source.resolve()
    project_dir = arguments.project_dir.resolve()
    ttf_dir = project_dir / "TTF"
    woff2_dir = project_dir / "WOFF2"
    reports_dir = project_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    checks = []
    fonts = {}
    woff2_fonts = {}
    source = TTFont(source_path)
    checks.append((source["head"].unitsPerEm == 1000, "original source uses 1000 UPM"))
    checks.append(
        (
            source_path != (ttf_dir / "MANEX-Sans-Regular.ttf").resolve(),
            "original Regular path is distinct from completed Regular",
        )
    )

    for weight_class, style in STYLES:
        ttf_path = ttf_dir / f"MANEX-Sans-{style}.ttf"
        woff2_path = woff2_dir / f"MANEX-Sans-{style}.woff2"
        try:
            font = TTFont(ttf_path)
            fonts[style] = font
            checks.append((True, f"{style} TTF opens"))
            checks.append((font["head"].unitsPerEm == 1000, f"{style} uses 1000 UPM"))
            check_metadata(font, weight_class, style, checks)
        except Exception as error:
            checks.append((False, f"{style} TTF opens: {error}"))
        try:
            woff2_font = TTFont(woff2_path)
            woff2_fonts[style] = woff2_font
            checks.append((True, f"{style} WOFF2 opens"))
            checks.append((woff2_font.flavor == "woff2", f"{style} WOFF2 flavor is correct"))
            checks.append((woff2_font["head"].unitsPerEm == 1000, f"{style} WOFF2 uses 1000 UPM"))
        except Exception as error:
            checks.append((False, f"{style} WOFF2 opens: {error}"))

    if len(fonts) == 4:
        regular = fonts["Regular"]
        regular_order = regular.getGlyphOrder()
        regular_cmap = regular.getBestCmap() or {}
        source_order = source.getGlyphOrder()
        source_cmap = source.getBestCmap() or {}

        for name in source_order:
            checks.append((name in regular_order, f"original glyph {name} retained in Regular"))
            if name not in regular_order:
                continue
            checks.append(
                (source["hmtx"][name] == regular["hmtx"][name], f"original metrics preserved for {name}")
            )
            checks.append(
                (
                    glyph_signature(source, name) == glyph_signature(regular, name),
                    f"original outline preserved for {name}",
                )
            )
        for codepoint, name in source_cmap.items():
            checks.append(
                (regular_cmap.get(codepoint) == name, f"original mapping U+{codepoint:04X} preserved")
            )

        for _, style in STYLES:
            font = fonts[style]
            checks.append(
                (font.getGlyphOrder() == regular_order, f"{style} glyph order matches Regular")
            )
            checks.append(
                ((font.getBestCmap() or {}) == regular_cmap, f"{style} coverage matches Regular")
            )
            for name in regular_order:
                checks.append(
                    (
                        font["hmtx"][name][0] == regular["hmtx"][name][0],
                        f"{style} advance width matches Regular for {name}",
                    )
                )
            for codepoint, name in regular_cmap.items():
                if unicodedata.category(chr(codepoint)) == "Zs":
                    continue
                checks.append(
                    (glyph_has_outline(font, name), f"{style} U+{codepoint:04X} has outlines")
                )
            for character in REQUIRED_CHARACTERS:
                checks.append(
                    (ord(character) in (font.getBestCmap() or {}), f"{style} maps {character!r}")
                )
            if style in woff2_fonts:
                woff2_font = woff2_fonts[style]
                checks.append(
                    (woff2_font.getGlyphOrder() == font.getGlyphOrder(), f"{style} WOFF2 glyph order matches TTF")
                )
                checks.append(
                    ((woff2_font.getBestCmap() or {}) == (font.getBestCmap() or {}), f"{style} WOFF2 coverage matches TTF")
                )

    fontforge = find_fontforge()
    original_names = set(source.getGlyphOrder())
    fontforge_results = {}
    for _, style in STYLES:
        if style not in fonts:
            continue
        try:
            flags = fontforge_flags(fontforge, ttf_dir / f"MANEX-Sans-{style}.ttf")
        except Exception as error:
            checks.append((False, f"{style} FontForge validation runs: {error}"))
            fontforge_results[style] = {"summary": f"FAIL ({error})", "details": []}
            continue
        failures = []
        inherited = []
        for name, value in sorted(flags.items()):
            if not value:
                continue
            if style == "Regular" and name in original_names and value == 0x20:
                inherited.append((name, value))
            else:
                failures.append((name, value))
        if failures:
            for name, value in failures:
                checks.append((False, f"{style} FontForge {name}: {describe_flags(value)}"))
            summary = f"FAIL ({len(failures)} issue(s))"
            details = [f"{name}: 0x{value:X} ({describe_flags(value)})" for name, value in failures]
        else:
            summary = "PASS (clean)"
            details = []
        if inherited:
            summary += f"; {len(inherited)} inherited source missing-extrema warning(s) preserved"
            details.append(
                f"{len(inherited)} original-source glyphs retain missing-extrema warnings to avoid altering original outlines."
            )
        fontforge_results[style] = {"summary": summary, "details": details}

    if len(fonts) == 4:
        write_coverage_report(
            reports_dir / "glyph-coverage.txt",
            source,
            fonts,
            REQUIRED_CHARACTERS,
        )
    visual_proof = project_dir.parent / ".work" / "weights-proof.png"
    write_validation_report(
        reports_dir / "validation-report.txt",
        source_path,
        checks,
        fontforge_results,
        visual_proof,
    )

    failures = [message for passed, message in checks if not passed]
    print(f"Validation checks: {len(checks)}")
    print(f"Failures: {len(failures)}")
    print(f"Report: {reports_dir / 'validation-report.txt'}")
    print(f"Coverage: {reports_dir / 'glyph-coverage.txt'}")
    if failures:
        for message in failures:
            print(f"FAIL: {message}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
