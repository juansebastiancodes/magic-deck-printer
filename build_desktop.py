"""Build dist/Magic Deck Printer.exe on Windows using requirements-desktop.txt."""
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
NAME = "Magic Deck Printer"
# Keep the user's deck list, saved decks, downloads and exports out of the executable.
ASSETS = (
    ("static", "static"),
    ("config.yml", "."),
    ("resources/back.jpg", "resources"),
    ("resources/alternative-back-images/back.jpg", "resources/alternative-back-images"),
)


def write_icon(destination):
    """Render the three rotated cards and relative star polygon in static/mark.svg."""
    svg = ElementTree.parse(ROOT / "static" / "mark.svg").getroot()
    size = 1024
    scale = size / float(svg.attrib["viewBox"].split()[2])
    icon = Image.new("RGBA", (size, size))

    for group in svg:
        layer = Image.new("RGBA", icon.size)
        draw = ImageDraw.Draw(layer)
        for shape in list(group) or [group]:
            attrs = shape.attrib
            if shape.tag.endswith("rect"):
                x, y, w, h, radius = (float(attrs[key]) * scale for key in ("x", "y", "width", "height", "rx"))
                stroke = round(float(attrs.get("stroke-width", 0)) * scale)
                half = stroke / 2
                draw.rounded_rectangle(
                    (x - half, y - half, x + w + half, y + h + half),
                    radius + half, fill=attrs["fill"], outline=attrs.get("stroke"), width=stroke,
                )
            elif shape.tag.endswith("path"):
                # The mark uses a relative moveto followed by implicit relative lines.
                coords = iter(map(float, re.findall(r"-?\d+(?:\.\d+)?", attrs["d"])))
                x = y = 0
                points = []
                for dx, dy in zip(coords, coords):
                    x += dx * scale
                    y += dy * scale
                    points.append((x, y))
                draw.polygon(points, fill=attrs["fill"])
        if "transform" in group.attrib:
            angle, cx, cy = map(float, group.attrib["transform"].removeprefix("rotate(").rstrip(")").split())
            layer = layer.rotate(-angle, center=(cx * scale, cy * scale), resample=Image.Resampling.BICUBIC)
        icon.alpha_composite(layer)

    sizes = [(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)]
    icon.save(destination, format="ICO", sizes=sizes)


def main():
    if sys.platform != "win32":
        raise SystemExit("Ejecutá este script en Windows para generar el .exe.")
    BUILD.mkdir(exist_ok=True)
    icon = BUILD / "mark.ico"
    write_icon(icon)
    command = [
        sys.executable, "-m", "PyInstaller", "--onefile", "--windowed", "--noconfirm", "--noupx",
        "--name", NAME, "--icon", str(icon), "--workpath", str(BUILD),
        "--specpath", str(BUILD), "--distpath", str(ROOT / "dist"),
    ]
    for source, target in ASSETS:
        command.extend(["--add-data", f"{ROOT / source}:{target}"])
    subprocess.run([*command, str(ROOT / "desktop.py")], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
