import argparse
import subprocess
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

from build_weights import find_fontforge, normalize_metadata


STYLES = [
    (400, "Regular"),
    (500, "Medium"),
    (600, "Semibold"),
    (700, "Bold"),
]


def export_woff2(ttf_path, woff2_path):
    font = TTFont(ttf_path)
    font.flavor = "woff2"
    font.save(woff2_path)
    font.close()


def main():
    parser = argparse.ArgumentParser(
        description="Build the complete MANEX Sans family from the original Regular TTF."
    )
    parser.add_argument("source", type=Path, help="Original MANEX-Sans-Regular.ttf")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="MANEX-Sans project directory",
    )
    arguments = parser.parse_args()

    source = arguments.source.resolve()
    project_dir = arguments.output.resolve()
    scripts_dir = Path(__file__).resolve().parent
    ttf_dir = project_dir / "TTF"
    woff2_dir = project_dir / "WOFF2"
    reports_dir = project_dir / "reports"
    completed_regular = ttf_dir / "MANEX-Sans-Regular.ttf"

    if not source.is_file():
        raise SystemExit(f"Original Regular font not found: {source}")
    if source == completed_regular:
        raise SystemExit("Refusing to overwrite the original Regular font.")

    for directory in (ttf_dir, woff2_dir, reports_dir):
        directory.mkdir(parents=True, exist_ok=True)

    fontforge = find_fontforge()
    subprocess.run(
        [
            fontforge,
            "-lang=py",
            "-script",
            str(scripts_dir / "complete_glyphs.py"),
            str(source),
            str(completed_regular),
        ],
        check=True,
    )

    normalized_regular = ttf_dir / ".MANEX-Sans-Regular.normalized.ttf"
    normalize_metadata(completed_regular, normalized_regular, 400, "Regular")
    normalized_regular.replace(completed_regular)

    subprocess.run(
        [
            sys.executable,
            str(scripts_dir / "build_weights.py"),
            str(completed_regular),
            str(ttf_dir),
        ],
        check=True,
    )

    for _, style in STYLES:
        ttf_path = ttf_dir / f"MANEX-Sans-{style}.ttf"
        woff2_path = woff2_dir / f"MANEX-Sans-{style}.woff2"
        export_woff2(ttf_path, woff2_path)
        print(f"Exported {woff2_path}")

    subprocess.run(
        [
            sys.executable,
            str(scripts_dir / "validate_fonts.py"),
            str(source),
            str(project_dir),
        ],
        check=True,
    )


if __name__ == "__main__":
    main()
