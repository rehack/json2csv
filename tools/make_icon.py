"""生成应用图标 assets/icon.ico（需要 Pillow，仅构建时使用）。"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "assets", "icon.ico")


def rounded_gradient(size: int) -> Image.Image:
    big = size * 4
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    grad = Image.new("RGBA", (big, big))
    top = (59, 130, 246)
    bottom = (29, 78, 216)
    px = grad.load()
    for y in range(big):
        t = y / max(1, big - 1)
        px_row = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(big):
            px[x, y] = px_row + (255,)
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, big - 1, big - 1],
                                           radius=int(big * 0.23), fill=255)
    base.paste(grad, (0, 0), mask)
    return base.resize((size, size), Image.LANCZOS)


def render(size: int) -> Image.Image:
    img = rounded_gradient(size)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", int(size * 0.34))
    except OSError:
        font = ImageFont.load_default()

    text = "CSV"
    box = draw.textbbox((0, 0), text, font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    draw.text(((size - tw) / 2 - box[0], (size - th) / 2 - box[1] + size * 0.07),
              text, font=font, fill=(255, 255, 255, 255))

    # 顶部两个小点，暗示“数据行”
    r = max(1, size * 0.035)
    for i, x in enumerate((size * 0.30, size * 0.40, size * 0.50)):
        draw.ellipse([x - r, size * 0.24 - r, x + r, size * 0.24 + r],
                     fill=(255, 255, 255, 210))
    return img


def main() -> None:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = [render(s) for s in sizes]
    frames[-1].save(OUT, format="ICO", sizes=[(s, s) for s in sizes])
    print("written", OUT)


if __name__ == "__main__":
    main()
