#!/usr/bin/env python3
"""WebP-Vorschaubilder und Bilderliste für Drechselstube Bujok erzeugen.

Einmalig installieren:  py -m pip install Pillow
Danach ausführen:       py generate_thumbnails.py
Alles neu erstellen:    py generate_thumbnails.py --force

Das Skript gehört neben index.html in den Projektordner.
Originalbilder werden ausschließlich gelesen, niemals verändert.
"""

import argparse
import json
import re
import sys
from pathlib import Path

try:
    from PIL import Image, ImageOps
except ImportError:
    print("Pillow fehlt. Bitte einmalig installieren: py -m pip install Pillow")
    sys.exit(1)

ROOT = Path(__file__).resolve().parent
PROJECTS = ROOT / "Images" / "Projects"
THUMBNAILS = ROOT / "Images" / "Thumbnails"
MAX_SIZE = 800
QUALITY = 80
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
# Bild 5 zeigt die Werkstatt und gehört nicht zur Projektgalerie.
EXCLUDED_NUMBERS = {5}


def image_order(path):
    """Bei doppelten Nummern dieselben JPG-Prioritäten wie bisher verwenden."""
    number = int(path.stem)
    preferred = ".jpg" if number < 13 else ".JPG"
    return number, path.suffix != preferred, path.name.casefold(), path.name


def list_projects():
    candidates = sorted(
        (
            path for path in PROJECTS.iterdir()
            if path.is_file()
            and re.fullmatch(r"[0-9]+", path.stem)
            and int(path.stem) > 0
            and int(path.stem) not in EXCLUDED_NUMBERS
            and path.suffix.lower() in EXTENSIONS
        ),
        key=image_order,
    )
    selected = {}
    for path in candidates:
        number = int(path.stem)
        if number in selected:
            print(f"Hinweis: Doppelte Nummer {number}; {path.name} wird übersprungen.")
            continue
        selected[number] = path
    return selected.items()


def thumbnail_for(source, target, force):
    """Vorschau erzeugen oder eine aktuelle vorhandene WebP-Datei verwenden."""
    if not force and target.is_file() and target.stat().st_mtime_ns >= source.stat().st_mtime_ns:
        try:
            with Image.open(target) as preview:
                size = preview.size
                if preview.format == "WEBP" and max(size) <= MAX_SIZE:
                    return size, False
        except OSError:
            pass

    # EXIF-Drehung berücksichtigen; keine Bilder hochskalieren oder zuschneiden.
    with Image.open(source) as image:
        image = ImageOps.exif_transpose(image)
        image.thumbnail((MAX_SIZE, MAX_SIZE), Image.Resampling.LANCZOS)
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA" if "transparency" in image.info else "RGB")
        size = image.size
        temp = target.with_suffix(".webp.tmp")
        try:
            options = {}
            if image.info.get("icc_profile"):
                options["icc_profile"] = image.info["icc_profile"]
            image.save(temp, format="WEBP", quality=QUALITY, method=6, **options)
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
    return size, True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Alle Vorschaubilder neu erstellen.")
    args = parser.parse_args()
    if not PROJECTS.is_dir():
        print(f"Projektordner nicht gefunden: {PROJECTS}")
        print("Lege dieses Skript neben index.html in deinen Webseitenordner.")
        return 1

    THUMBNAILS.mkdir(parents=True, exist_ok=True)
    entries = []
    created = 0
    original_bytes = 0
    preview_bytes = 0

    for number, source in list_projects():
        target = THUMBNAILS / f"{number}.webp"
        try:
            (width, height), is_new = thumbnail_for(source, target, args.force)
        except (OSError, ValueError) as error:
            print(f"Fehler bei {source.name}: {error}")
            print("Die Bilderliste wurde nicht überschrieben. Bitte den Fehler beheben und erneut ausführen.")
            return 1
        created += int(is_new)
        if is_new:
            print(f"Erstellt: {target.name} ({width} × {height})")
        original_bytes += source.stat().st_size
        preview_bytes += target.stat().st_size
        entries.append({
            "number": number,
            "url": source.relative_to(ROOT).as_posix(),
            "thumbnail": target.relative_to(ROOT).as_posix(),
            "width": width,
            "height": height,
        })

    # Eine JavaScript-Datei statt JSON/fetch: funktioniert auch per Doppelklick
    # auf index.html (file://) sowie auf statischen Hosts wie GitHub Pages.
    manifest = THUMBNAILS / "gallery.js"
    content = "// Automatisch erstellt – nicht von Hand bearbeiten.\nwindow.galleryPhotos = "
    content += json.dumps(entries, ensure_ascii=True, indent=2) + ";\n"
    try:
        # Unveränderte Bilderliste nicht neu schreiben (sauberer Git-Diff).
        if not manifest.is_file() or manifest.read_text(encoding="utf-8") != content:
            temp = manifest.with_suffix(".js.tmp")
            try:
                temp.write_text(content, encoding="utf-8")
                temp.replace(manifest)
            finally:
                temp.unlink(missing_ok=True)
    except OSError as error:
        print(f"Bilderliste konnte nicht gespeichert werden: {error}")
        return 1

    print(f"\nFertig: {len(entries)} Projektbilder, {created} neu, {len(entries) - created} wiederverwendet.")
    print(f"Originale: {original_bytes / 1_000_000:.2f} MB")
    print(f"Vorschaubilder: {preview_bytes / 1_000_000:.2f} MB")
    if original_bytes:
        print(f"Reduzierung: {(1 - preview_bytes / original_bytes) * 100:.1f} %")
    print("Bilderliste: Images/Thumbnails/gallery.js")
    return 0


if __name__ == "__main__":
    sys.exit(main())
