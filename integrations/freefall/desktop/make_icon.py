"""Render Oxytocin's custom ox monogram as matching SVG, PNG, and Windows ICO assets."""

from pathlib import Path

from PIL import Image, ImageDraw


def flatten(commands, scale):
    points = []
    current = (0, 0)
    for command, *values in commands:
        if command in {"M", "L"}:
            current = tuple(values)
            points.append(current)
        elif command == "C":
            start = current
            first, second, end = values[:2], values[2:4], values[4:]
            for step in range(1, 33):
                t = step / 32
                points.append(tuple((1-t)**3 * start[axis] + 3*(1-t)**2*t * first[axis]
                                    + 3*(1-t)*t*t * second[axis] + t**3 * end[axis] for axis in (0, 1)))
            current = tuple(end)
    return [(x * scale, y * scale) for x, y in points]


def main():
    root = Path(__file__).parent / "ui"
    outer = [("M", 17, 17), ("L", 27, 17), ("C", 32, 17, 34, 19, 37, 22),
             ("L", 42, 28), ("L", 50, 19), ("C", 51, 17.5, 52, 17, 54, 17),
             ("L", 58, 17), ("C", 60, 17, 60.5, 19, 59, 20.5),
             ("L", 48.5, 32), ("L", 59, 43.5), ("C", 60.5, 45, 60, 47, 58, 47),
             ("L", 54, 47), ("C", 52, 47, 51, 46.5, 50, 45), ("L", 42, 36),
             ("L", 37, 42), ("C", 34, 45, 32, 47, 27, 47), ("L", 17, 47),
             ("C", 9, 47, 5, 42, 5, 35), ("L", 5, 29), ("C", 5, 22, 9, 17, 17, 17)]
    inner = [("M", 17.5, 24), ("L", 26, 24), ("C", 29, 24, 30, 25, 32, 27),
             ("L", 36.5, 32), ("L", 32, 37), ("C", 30, 39, 29, 40, 26, 40),
             ("L", 17.5, 40), ("C", 14, 40, 12, 38, 12, 34.5),
             ("L", 12, 29.5), ("C", 12, 26, 14, 24, 17.5, 24)]
    paths = [" ".join(command + " " + " ".join(str(value) for value in values) for command, *values in shape) + " Z"
             for shape in (outer, inner)]
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
           '<rect x="1" y="1" width="62" height="62" rx="16" fill="#232325"/>'
           f'<path d="{" ".join(paths)}" fill="#f0efed" fill-rule="evenodd"/></svg>\n')
    (root / "icon.svg").write_text(svg, encoding="utf-8")
    scale = 16
    image = Image.new("RGBA", (64 * scale, 64 * scale))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((scale, scale, 63 * scale, 63 * scale), radius=16 * scale, fill="#232325")
    draw.polygon(flatten(outer, scale), fill="#f0efed")
    draw.polygon(flatten(inner, scale), fill="#232325")
    image.save(root / "icon-master.png")
    image.resize((256, 256), Image.Resampling.LANCZOS).save(root / "icon.png")
    image.save(root / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


if __name__ == "__main__":
    main()
