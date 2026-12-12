"""يرسم أيقونة NEXUS (windows/nexus.ico). بيشتغل مرة واحدة وقت التسطيب."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

out = Path(__file__).with_name("nexus.ico")
size = 256
img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle([8, 8, 248, 248], radius=56, fill=(15, 23, 42, 255))
pts = [(40, 190), (85, 150), (120, 165), (160, 105), (215, 60)]
d.line(pts, fill=(34, 197, 94, 255), width=16, joint="curve")
for x, y in pts:
    d.ellipse([x - 10, y - 10, x + 10, y + 10], fill=(34, 197, 94, 255))
font = None
for f in ["C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
    try:
        font = ImageFont.truetype(f, 96)
        break
    except OSError:
        pass
d.text((40, 22), "N", font=font or ImageFont.load_default(), fill=(250, 204, 21, 255))
img.save(out, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon:", out)
