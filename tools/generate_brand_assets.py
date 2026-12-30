#!/usr/bin/env python3
"""용돈 미션판 브랜드 이미지 생성 스크립트 (PIL).

생성물:
  webapp/icon-512.png              512x512  (PWA / Play 스토어 아이콘 원본)
  webapp/icon-192.png              192x192
  webapp/icon-maskable-512.png     512x512  (Android 적응형 아이콘용 여백 버전)
  store/icon-512x512.png           512x512  (Play Console 등록용 복사본)
  store/feature-graphic-1024x500.png  1024x500 (Play 스토어 그래픽 이미지)

디자인: 노란 배경(#FFD43B) + 귀여운 분홍 돼지저금통 + 동전(₩)
사용법: python3 tools/generate_brand_assets.py
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WEBAPP = os.path.join(ROOT, "webapp")
STORE = os.path.join(ROOT, "store")

YELLOW = (255, 212, 59)       # #FFD43B
YELLOW_LIGHT = (255, 231, 122)  # #FFE77A
YELLOW_DEEP = (245, 184, 0)   # #F5B800
BROWN = (61, 38, 0)           # #3D2600
BROWN_SOFT = (122, 90, 30)    # #7A5A1E
PIG = (255, 179, 199)         # #FFB3C7
PIG_DEEP = (255, 143, 177)    # #FF8FB1
PIG_SHADOW = (255, 158, 189)  # #FF9EBD
OUTLINE = (107, 45, 70)       # #6B2D46
COIN = (255, 201, 60)         # #FFC93C
COIN_DEEP = (227, 160, 8)     # #E3A008
COIN_TEXT = (122, 74, 0)      # #7A4A00
CREAM = (255, 251, 240)       # #FFFBF0

FONT_CANDIDATES = [
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
]


def font(size):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                f = ImageFont.truetype(path, size)
                if f.getmask("가").size[0] > 0:
                    return f
            except Exception:
                continue
    return ImageFont.load_default()


def gradient_bg(w, h, center=None, inner=YELLOW_LIGHT, outer=YELLOW):
    """노란 방사형 그라데이션 배경 (RGBA)."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = center if center else (w * 0.5, h * 0.42)
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    maxd = math.sqrt(max(cx, w - cx) ** 2 + max(cy, h - cy) ** 2)
    t = np.clip(dist / maxd, 0, 1) ** 0.85
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    for i in range(3):
        arr[..., i] = (inner[i] * (1 - t) + outer[i] * t).astype(np.uint8)
    arr[..., 3] = 255
    return Image.fromarray(arr, "RGBA")


def draw_sparkle(d, cx, cy, r, fill=(255, 255, 255, 235)):
    """반짝이 4각 별."""
    pts = []
    for i in range(8):
        ang = math.pi / 4 * i - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.28
        pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
    d.polygon(pts, fill=fill)


def render_pig_layer(size=2048):
    """512 좌표계로 그린 돼지저금통을 size x size 투명 레이어에 렌더링."""
    S = size / 512.0
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ov = Image.new("RGBA", (size, size), (0, 0, 0, 0))   # 반투명 그림자/광택용
    d = ImageDraw.Draw(img)
    od = ImageDraw.Draw(ov)

    def sc(*vals):
        return tuple(v * S for v in vals)

    def ell(box, fill=None, outline=None, width=0):
        d.ellipse(sc(*box), fill=fill, outline=outline, width=int(width * S))

    def rrect(box, radius, fill=None, outline=None, width=0):
        d.rounded_rectangle(sc(*box), radius=radius * S, fill=fill, outline=outline, width=int(width * S))

    # 바닥 그림자
    od.ellipse(sc(78, 432, 434, 484), fill=(120, 66, 0, 70))

    # 동전 (몸통 뒤 → 슬롯으로 들어가는 모습)
    coin_cx, coin_cy, coin_r = 256, 106, 54
    ell((coin_cx - coin_r, coin_cy - coin_r, coin_cx + coin_r, coin_cy + coin_r), fill=COIN_DEEP)
    ell((coin_cx - coin_r + 7, coin_cy - coin_r + 7, coin_cx + coin_r - 7, coin_cy + coin_r - 7), fill=COIN)
    d.arc(sc(coin_cx - coin_r + 15, coin_cy - coin_r + 15, coin_cx + coin_r - 15, coin_cy + coin_r - 15),
          start=200, end=340, fill=(255, 240, 170), width=int(4 * S))
    won_font = font(int(50 * S))
    d.text(sc(coin_cx, coin_cy + 2), "₩", font=won_font, fill=COIN_TEXT, anchor="mm",
           stroke_width=max(1, int(1.2 * S)), stroke_fill=COIN_TEXT)

    # 귀
    d.polygon([sc(116, 202), (150 * S, 108 * S), (208 * S, 168 * S)], fill=PIG_DEEP, outline=OUTLINE, width=int(7 * S))
    d.polygon([sc(396, 202), (362 * S, 108 * S), (304 * S, 168 * S)], fill=PIG_DEEP, outline=OUTLINE, width=int(7 * S))
    d.polygon([sc(138, 190), (156 * S, 132 * S), (190 * S, 168 * S)], fill=(255, 190, 210))
    d.polygon([sc(374, 190), (356 * S, 132 * S), (322 * S, 168 * S)], fill=(255, 190, 210))

    # 발
    rrect((136, 378, 208, 452), 24, fill=PIG_DEEP, outline=OUTLINE, width=7)
    rrect((304, 378, 376, 452), 24, fill=PIG_DEEP, outline=OUTLINE, width=7)

    # 몸통
    ell((70, 148, 442, 438), fill=PIG, outline=OUTLINE, width=8)

    # 몸통 유리 광택 (반투명 레이어)
    od.ellipse(sc(112, 178, 300, 246), fill=(255, 255, 255, 95))
    od.ellipse(sc(150, 190, 250, 222), fill=(255, 255, 255, 110))
    od.ellipse(sc(340, 360, 400, 412), fill=(255, 255, 255, 45))

    # 동전 슬롯
    rrect((204, 146, 308, 170), 12, fill=OUTLINE)

    # 볼터치
    od.ellipse(sc(104, 316, 180, 362), fill=(255, 110, 155, 120))
    od.ellipse(sc(332, 316, 408, 362), fill=(255, 110, 155, 120))

    # 눈
    ell((168, 258, 208, 298), fill=(59, 30, 43))
    ell((304, 258, 344, 298), fill=(59, 30, 43))
    ell((176, 264, 192, 280), fill=(255, 255, 255))
    ell((312, 264, 328, 280), fill=(255, 255, 255))

    # 주둥이
    ell((184, 300, 328, 396), fill=PIG_SHADOW, outline=OUTLINE, width=7)
    ell((220, 328, 244, 366), fill=OUTLINE)
    ell((268, 328, 292, 366), fill=OUTLINE)
    od.ellipse(sc(206, 310, 268, 326), fill=(255, 255, 255, 70))

    # 반짝이
    draw_sparkle(d, 62 * S, 76 * S, 22 * S)
    draw_sparkle(d, 452 * S, 300 * S, 15 * S)
    draw_sparkle(d, 440 * S, 72 * S, 10 * S)

    img = Image.alpha_composite(img, ov)
    return img


def make_icon(size, pig_scale=1.0, maskable=False):
    """노란 배경 + 돼지 아이콘."""
    base = gradient_bg(size, size, center=(size * 0.5, size * 0.36))
    pig = render_pig_layer(2048)
    target = int(round(size * pig_scale))
    pig = pig.resize((target, target), Image.LANCZOS)
    off = (size - target) // 2
    if maskable:
        # 마스커블: 안전 영역(가운데 80%) 안에 들어오도록 살짝 위로
        off_y = off - int(size * 0.01)
    else:
        off_y = off
    base.alpha_composite(pig, (off, off_y))
    return base.convert("RGB")


def faux_text(d, xy, text, fnt, fill, anchor="la", stroke=0, stroke_fill=None):
    d.text(xy, text, font=fnt, fill=fill, anchor=anchor,
           stroke_width=stroke, stroke_fill=stroke_fill if stroke_fill else fill)


def make_feature_graphic():
    W, H = 1024, 500
    S = 2  # 2배로 그린 뒤 줄여서 깔끔하게
    w, h = W * S, H * S
    bg = gradient_bg(w, h, center=(w * 0.28, h * 0.35))

    d = ImageDraw.Draw(bg)

    # 장식 원
    for cx, cy, r, col in [
        (0.86, 0.10, 130, (255, 236, 150, 120)),
        (0.03, 0.95, 170, (255, 236, 150, 110)),
        (0.62, 1.02, 90, (255, 226, 110, 130)),
    ]:
        d.ellipse((cx * w - r * S, cy * h - r * S, cx * w + r * S, cy * h + r * S), fill=col)

    # 왼쪽 돼지 아이콘 (둥근 카드 위)
    card = 400 * S
    card_x, card_y = 54 * S, (H - 400) // 2 * S
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (card_x + 4 * S, card_y + 12 * S, card_x + card + 4 * S, card_y + card + 12 * S),
        radius=84 * S, fill=(120, 66, 0, 70))
    shadow = shadow.filter(ImageFilter.GaussianBlur(8 * S))
    bg = Image.alpha_composite(bg, shadow)
    d = ImageDraw.Draw(bg)
    d.rounded_rectangle((card_x, card_y, card_x + card, card_y + card), radius=84 * S,
                        fill=YELLOW, outline=(255, 255, 255, 230), width=int(8 * S))
    d.rounded_rectangle((card_x + 8 * S, card_y + 8 * S, card_x + card - 8 * S, card_y + card - 8 * S),
                        radius=78 * S, fill=None, outline=(255, 232, 120, 255), width=int(3 * S))
    pig = render_pig_layer(2048).resize((card, card), Image.LANCZOS)
    bg.alpha_composite(pig, (card_x, card_y))

    d = ImageDraw.Draw(bg)

    # 반짝이
    draw_sparkle(d, 476 * S, 96 * S, 20 * S, fill=(255, 255, 255, 220))
    draw_sparkle(d, 984 * S, 432 * S, 14 * S, fill=(255, 255, 255, 210))

    # 제목
    title_font = font(98 * S)
    faux_text(d, (486 * S, 118 * S), "용돈 미션판", title_font, BROWN, anchor="la",
              stroke=int(2.2 * S), stroke_fill=BROWN)

    # 부제
    sub_font = font(33 * S)
    faux_text(d, (490 * S, 258 * S), "우리 아이 칭찬·습관·용돈 관리", sub_font, BROWN_SOFT,
              anchor="la", stroke=int(0.8 * S), stroke_fill=BROWN_SOFT)

    # 하단 배지
    pill = (490 * S, 346 * S, 980 * S, 424 * S)
    d.rounded_rectangle(pill, radius=39 * S, fill=CREAM, outline=(240, 198, 74), width=int(3 * S))
    pill_font = font(27 * S)
    faux_text(d, ((pill[0] + pill[2]) / 2, (pill[1] + pill[3]) / 2 + 1 * S),
              "미션 체크 → 부모 승인 → 용돈 적립", pill_font, (91, 58, 0), anchor="mm",
              stroke=int(0.9 * S), stroke_fill=(91, 58, 0))

    out = bg.convert("RGB").resize((W, H), Image.LANCZOS)
    return out


def main():
    os.makedirs(WEBAPP, exist_ok=True)
    os.makedirs(STORE, exist_ok=True)

    icon512 = make_icon(512)
    icon512.save(os.path.join(WEBAPP, "icon-512.png"), "PNG", optimize=True)
    icon512.save(os.path.join(STORE, "icon-512x512.png"), "PNG", optimize=True)
    make_icon(192).save(os.path.join(WEBAPP, "icon-192.png"), "PNG", optimize=True)
    make_icon(512, pig_scale=0.78, maskable=True).save(
        os.path.join(WEBAPP, "icon-maskable-512.png"), "PNG", optimize=True)

    fg = make_feature_graphic()
    fg.save(os.path.join(STORE, "feature-graphic-1024x500.png"), "PNG", optimize=True)

    print("생성 완료:")
    for rel in [
        "webapp/icon-512.png", "webapp/icon-192.png", "webapp/icon-maskable-512.png",
        "store/icon-512x512.png", "store/feature-graphic-1024x500.png",
    ]:
        p = os.path.join(ROOT, rel)
        print("  ", rel, Image.open(p).size, os.path.getsize(p), "bytes")


if __name__ == "__main__":
    main()
