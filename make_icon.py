"""Generate the application icon (PNG sizes + SVG) into ./assets."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

BASE = 1024
ASSETS = Path(__file__).resolve().parent / "assets"
SIZES = [16, 24, 32, 48, 64, 128, 256, 512]
APP_ID = "com.mahakan.PdfFlattener"


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def draw_master() -> Image.Image:
    img = Image.new("RGBA", (BASE, BASE), (0, 0, 0, 0))

    # Diagonal blue gradient background
    grad = Image.new("RGBA", (BASE, BASE))
    gd = ImageDraw.Draw(grad)
    top_left = (59, 130, 246)      # #3b82f6
    bottom_right = (29, 78, 216)   # #1d4ed8
    for y in range(BASE):
        t = y / (BASE - 1)
        # Blend horizontally too for a soft diagonal feel
        row = Image.new("RGBA", (BASE, 1))
        rd = ImageDraw.Draw(row)
        for x in range(0, BASE, 8):
            tx = x / (BASE - 1)
            tt = (t * 0.65 + tx * 0.35)
            color = lerp(top_left, bottom_right, tt)
            rd.rectangle((x, 0, x + 7, 0), fill=color + (255,))
        grad.paste(row, (0, y))
    img.paste(grad, (0, 0), rounded_mask(BASE, 216))

    d = ImageDraw.Draw(img)

    # Soft drop shadow for the sheets
    shadow = Image.new("RGBA", (BASE, BASE), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((292, 232, 776, 856), radius=44, fill=(8, 25, 80, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(26))
    img.alpha_composite(shadow)

    # Back sheet (slightly offset, translucent white)
    d.rounded_rectangle((258, 214, 722, 812), radius=40, fill=(219, 234, 254, 235))

    # Front page
    page_l, page_t, page_r, page_b = 300, 196, 768, 832
    fold = 136
    page_color = (255, 255, 255, 255)
    d.polygon(
        [
            (page_l + 32, page_t),
            (page_r - fold, page_t),
            (page_r, page_t + fold),
            (page_r, page_b - 32),
            (page_r - 32, page_b),
            (page_l + 32, page_b),
            (page_l, page_b - 32),
            (page_l, page_t + 32),
        ],
        fill=page_color,
    )
    # Folded corner
    d.polygon(
        [(page_r - fold, page_t), (page_r - fold, page_t + fold), (page_r, page_t + fold)],
        fill=(191, 219, 254, 255),
    )
    d.line(
        [(page_r - fold, page_t), (page_r - fold, page_t + fold), (page_r, page_t + fold)],
        fill=(147, 197, 253, 255),
        width=10,
    )

    # Picture inside the page: sky panel, sun, mountains
    px0, py0, px1, py1 = 366, 380, 702, 706
    d.rounded_rectangle((px0, py0, px1, py1), radius=28, fill=(224, 242, 254, 255))
    # Sun
    sun_cx, sun_cy, sun_r = 634, 462, 46
    d.ellipse((sun_cx - sun_r, sun_cy - sun_r, sun_cx + sun_r, sun_cy + sun_r), fill=(251, 191, 36, 255))

    # Mountains clipped to the picture panel
    panel = Image.new("RGBA", (BASE, BASE), (0, 0, 0, 0))
    pd = ImageDraw.Draw(panel)
    pd.polygon([(340, 730), (500, 520), (618, 660), (676, 592), (760, 730)], fill=(37, 99, 235, 255))
    pd.polygon([(410, 730), (560, 590), (700, 730)], fill=(96, 165, 250, 255))
    clip = Image.new("L", (BASE, BASE), 0)
    ImageDraw.Draw(clip).rounded_rectangle((px0, py0, px1, py1), radius=28, fill=255)
    img.paste(panel, (0, 0), Image.composite(panel.getchannel("A"), Image.new("L", (BASE, BASE), 0), clip))
    d = ImageDraw.Draw(img)

    # A few "text lines" below the picture to hint at a document
    line_color = (203, 213, 225, 255)
    d.rounded_rectangle((380, 742, 660, 762), radius=10, fill=line_color)

    # Finish: anti-aliased rounded corners cleanly applied
    final_mask = rounded_mask(BASE, 216)
    out = Image.new("RGBA", (BASE, BASE), (0, 0, 0, 0))
    out.paste(img, (0, 0), final_mask)
    return out


SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#3b82f6"/>
      <stop offset="1" stop-color="#1d4ed8"/>
    </linearGradient>
    <clipPath id="pic"><rect x="366" y="380" width="336" height="326" rx="28"/></clipPath>
  </defs>
  <rect width="1024" height="1024" rx="216" fill="url(#bg)"/>
  <rect x="258" y="214" width="464" height="598" rx="40" fill="#dbeafe" fill-opacity="0.92"/>
  <path d="M332 196 H632 L768 332 V800 Q768 832 736 832 H332 Q300 832 300 800 V228 Q300 196 332 196 Z" fill="#ffffff"/>
  <path d="M632 196 V332 H768 Z" fill="#bfdbfe" stroke="#93c5fd" stroke-width="10" stroke-linejoin="round"/>
  <rect x="366" y="380" width="336" height="326" rx="28" fill="#e0f2fe"/>
  <circle cx="634" cy="462" r="46" fill="#fbbf24"/>
  <g clip-path="url(#pic)">
    <path d="M340 730 L500 520 L618 660 L676 592 L760 730 Z" fill="#2563eb"/>
    <path d="M410 730 L560 590 L700 730 Z" fill="#60a5fa"/>
  </g>
  <rect x="380" y="742" width="280" height="20" rx="10" fill="#cbd5e1"/>
</svg>
"""


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    master = draw_master()
    master.save(ASSETS / "icon-1024.png")
    for size in SIZES:
        master.resize((size, size), Image.LANCZOS).save(ASSETS / f"icon-{size}.png")
    (ASSETS / "icon.svg").write_text(SVG, encoding="utf-8")
    print(f"Icons written to {ASSETS}")


if __name__ == "__main__":
    main()
