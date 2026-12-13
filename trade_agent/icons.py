"""رسم أيقونات التطبيق (لوجو Nexus Innovations على خلفية داكنة) بـ Pillow.

بنرسمها وقت التشغيل لو مش موجودة، عشان الريبو يفضل كله ملفات نصية.
الرسم مطابق لـ trade_agent/static/logo.svg (viewBox 262 170 226 240).
"""

from pathlib import Path

from PIL import Image, ImageDraw

STATIC = Path(__file__).resolve().parent.parent / "static"
BG = (11, 14, 17, 255)        # #0B0E11
CREAM = (243, 239, 232, 255)  # #F3EFE8
GOLD = (200, 169, 106, 255)   # #C8A96A

# اسم الملف: (المقاس، نسبة اللوجو من الأيقونة)
FILES = {
    "icon-192.png": (192, 0.78),
    "icon-512.png": (512, 0.78),
    "icon-maskable-192.png": (192, 0.62),
    "icon-maskable-512.png": (512, 0.62),
    "apple-touch-icon.png": (180, 0.78),
}


def draw(size: int, ratio: float) -> Image.Image:
    ss = 4  # رسم بدقة أعلى وبعدين تصغير عشان الحواف تبقى ناعمة
    S = size * ss
    k = S * ratio / 240
    ox, oy = S / 2 - 375 * k, S / 2 - 290 * k

    def P(x, y):
        return (ox + x * k, oy + y * k)

    img = Image.new("RGBA", (S, S), BG)
    d = ImageDraw.Draw(img)

    def circle(cx, cy, r, fill=None, outline=None, width=0):
        (x0, y0), (x1, y1) = P(cx - r, cy - r), P(cx + r, cy + r)
        d.ellipse([x0, y0, x1, y1], fill=fill, outline=outline, width=round(width * k))

    def line(pts, color, width):
        d.line([P(*p) for p in pts], fill=color, width=round(width * k), joint="curve")

    # الدايرة المفتوحة (فيها فتحة فوق يمين)
    r = 105
    (x0, y0), (x1, y1) = P(375 - r - 2.25, 296 - r - 2.25), P(375 + r + 2.25, 296 + r + 2.25)
    d.arc([x0, y0, x1, y1], start=-61, end=-61 + 588 / 659.73 * 360, fill=CREAM, width=round(4.5 * k))
    # الأعمدة الثلاثة
    for x, y, w, h in [(339, 281.7, 12.6, 72), (367.8, 245.7, 12.6, 108), (396.6, 296.1, 12.6, 57.6)]:
        d.rectangle([P(x, y), P(x + w, y + h)], fill=CREAM)
    line([(345.3, 281.7), (345.3, 270.9)], CREAM, 2.9)
    line([(402.9, 296.1), (402.9, 285.3)], CREAM, 2.9)
    circle(345.3, 265.9, 5 + 1.45, outline=CREAM, width=2.9)
    circle(402.9, 280.3, 5 + 1.45, outline=CREAM, width=2.9)
    # الخط الذهبي والنقطة
    line([(374.1, 245.7), (374.1, 222.3), (391.9, 201.1)], GOLD, 2.9)
    circle(391.9, 189.6, 12.6, fill=GOLD)
    return img.resize((size, size), Image.LANCZOS)


def ensure(folder: Path = STATIC) -> None:
    folder.mkdir(exist_ok=True)
    for name, (size, ratio) in FILES.items():
        path = folder / name
        if not path.exists():
            try:
                draw(size, ratio).save(path)
            except OSError:
                pass  # لو السيرفر مش بيسمح بالكتابة، المتصفح هيستخدم icon.svg
