"""Render the original Oxytocin linked-ring glyph as Windows icon resources."""

from pathlib import Path

from PIL import Image, ImageDraw

root = Path(__file__).parent / "ui"
scale = 8
image = Image.new("RGBA", (64 * scale, 64 * scale))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((3 * scale, 3 * scale, 61 * scale, 61 * scale), radius=15 * scale, fill="#232325")
draw.ellipse((15 * scale, 16 * scale, 49 * scale, 50 * scale), outline="#ededed", width=round(4.5 * scale))
draw.line((44 * scale, 22 * scale, 50 * scale, 14 * scale), fill="#ededed", width=round(4.5 * scale))
for x, y in ((50, 14), (19, 43)):
    draw.ellipse(((x - 3.5) * scale, (y - 3.5) * scale, (x + 3.5) * scale, (y + 3.5) * scale), fill="#ededed")
image.resize((256, 256), Image.Resampling.LANCZOS).save(root / "icon.png")
image.save(root / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
