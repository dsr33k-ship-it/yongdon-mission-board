#!/usr/bin/env python3
"""용돈 미션판 안드로이드 프로젝트용 이미지 리소스 생성 스크립트.

원본: ../webapp/icon-512.png, ../webapp/icon-maskable-512.png (tools/generate_brand_assets.py 로 생성)
생성물:
  - res/drawable-nodpi/ic_splash_pig.png            (스플래시 큰 돼지, 432px)
  - res/drawable-*/ic_launcher_foreground.png       (적응형 아이콘 앞면, 108dp)
  - res/mipmap-*/ic_launcher.png, ic_launcher_round.png (구버전 런처 아이콘)
  - res/drawable-nodpi/widget_preview.png           (위젯 선택 화면 미리보기 640x260)

사용법:  python3 tools/generate_android_assets.py
"""
import os
import sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                      # android/
PROJECT = os.path.dirname(ROOT)                   # yongdon-mission-board/
ICON_SRC = os.path.join(PROJECT, "webapp", "icon-512.png")
MASKABLE_SRC = os.path.join(PROJECT, "webapp", "icon-maskable-512.png")

BRAND = (255, 212, 59)        # #FFD43B
CREAM = (255, 251, 240)       # #FFFBF0
BORDER = (243, 212, 107)      # #F3D46B
BROWN = (61, 38, 0)           # #3D2600
BROWN_SOFT = (122, 90, 30)    # #7A5A1E
ORANGE = (217, 72, 15)        # #D9480F

DENSITIES = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}
FONT_CANDIDATES = [
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
]


def res(*parts):
    path = os.path.join(ROOT, "app", "src", "main", "res", *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def font(size, bold=False):
    for c in FONT_CANDIDATES:
        if os.path.exists(c):
            try:
                f = ImageFont.truetype(c, size)
                if f.getmask("가").size[0] > 0:
                    return f
            except Exception:
                continue
    return ImageFont.load_default()


def text(d, xy, s, fnt, fill, anchor="la", bold=0):
    d.text(xy, s, font=fnt, fill=fill, anchor=anchor, stroke_width=bold, stroke_fill=fill)


def main():
    if not os.path.exists(ICON_SRC):
        raise SystemExit("원본 아이콘이 없습니다. 먼저 tools/generate_brand_assets.py 를 실행하세요: " + ICON_SRC)
    src = Image.open(ICON_SRC).convert("RGBA")
    if src.size != (512, 512):
        src = src.resize((512, 512), Image.LANCZOS)

    maskable = Image.open(MASKABLE_SRC).convert("RGBA") if os.path.exists(MASKABLE_SRC) else src
    if maskable.size != (512, 512):
        maskable = maskable.resize((512, 512), Image.LANCZOS)

    # 1) 스플래시 아이콘 (432px)
    src.resize((432, 432), Image.LANCZOS).save(res("drawable-nodpi", "ic_splash_pig.png"))

    # 2) 적응형 아이콘 앞면 + 구버전 런처 아이콘
    for name, scale in DENSITIES.items():
        canvas = int(round(108 * scale))
        fg = maskable.resize((canvas, canvas), Image.LANCZOS)
        fg.save(res(f"drawable-{name}", "ic_launcher_foreground.png"))

        icon_px = int(round(48 * scale))
        square = src.resize((icon_px, icon_px), Image.LANCZOS)
        square.save(res(f"mipmap-{name}", "ic_launcher.png"))

        mask = Image.new("L", (icon_px * 4, icon_px * 4), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, icon_px * 4 - 1, icon_px * 4 - 1), fill=255)
        mask = mask.resize((icon_px, icon_px), Image.LANCZOS)
        round_icon = Image.new("RGBA", (icon_px, icon_px), (0, 0, 0, 0))
        round_icon.paste(square, (0, 0), mask)
        round_icon.save(res(f"mipmap-{name}", "ic_launcher_round.png"))

    # 3) 위젯 선택 화면 미리보기 (320x130dp @2x = 640x260)
    W, H = 640, 260
    S = 2
    radius = 20 * S
    header_h = 36 * S
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    card_mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(card_mask).rounded_rectangle((0, 0, W - 1, H - 1), radius=radius, fill=255)
    card = Image.new("RGBA", (W, H), CREAM)
    d = ImageDraw.Draw(card)
    d.rectangle((0, 0, W, header_h), fill=BRAND)
    img.paste(card, (0, 0), card_mask)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=radius, outline=BORDER, width=S)
    d.line((0, header_h, W, header_h), fill=(240, 210, 125, 255), width=S)

    pig = src.resize((26 * S, 26 * S), Image.LANCZOS)
    img.paste(pig, (8 * S, 5 * S), pig)

    text(d, (40 * S, 18 * S), "용돈 미션판", font(17 * S), BROWN, anchor="lm", bold=S)

    pill = (320 - 12 - 58, 8, 320 - 12, 28)
    d.rounded_rectangle(tuple(v * S for v in pill), radius=8 * S, fill=(255, 249, 224, 255))
    text(d, ((pill[0] + pill[2]) / 2 * S, (pill[1] + pill[3]) / 2 * S), "새로고침",
         font(12 * S), BROWN, anchor="mm", bold=S)

    text(d, (14 * S, 42 * S), "돼지저금통 잔액", font(11 * S), BROWN_SOFT, anchor="la")
    text(d, (14 * S, 55 * S), "1,200원", font(26 * S), BROWN, anchor="la", bold=S)
    text(d, ((320 - 14) * S, 46 * S), "확인 대기 1개 · 완료 2/6", font(13 * S), ORANGE, anchor="ra", bold=S)
    text(d, ((320 - 14) * S, 102 * S), "오전 9:05 업데이트", font(10 * S), BROWN_SOFT, anchor="rd")

    img.convert("RGB").save(res("drawable-nodpi", "widget_preview.png"))

    print("안드로이드 리소스 생성 완료")
    for base, _, files in os.walk(os.path.join(ROOT, "app", "src", "main", "res")):
        for f in sorted(files):
            if f.endswith(".png"):
                p = os.path.join(base, f)
                print("  ", os.path.relpath(p, ROOT), Image.open(p).size)


if __name__ == "__main__":
    main()
