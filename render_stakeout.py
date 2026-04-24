import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / ".pillow_tmp"))

from PIL import Image, ImageDraw, ImageFont, ImageFilter


W, H = 1200, 1600
PHONE_X, PHONE_Y = 280, 244
PHONE_W, PHONE_H = 640, 1340
OUT = Path.cwd() / "stakeout-point-preview.png"

FONT_HEAD = "C:/Windows/Fonts/bahnschrift.ttf"
FONT_UI = "C:/Windows/Fonts/segoeui.ttf"
FONT_SEMI = "C:/Windows/Fonts/seguisb.ttf"


def font(path: str, size: int):
    return ImageFont.truetype(path, size)


F = {
    "chip": font(FONT_SEMI, 16),
    "title": font(FONT_HEAD, 64),
    "body": font(FONT_UI, 21),
    "tag": font(FONT_SEMI, 14),
    "tag_copy": font(FONT_UI, 15),
    "status": font(FONT_SEMI, 12),
    "header": font(FONT_HEAD, 36),
    "eyebrow": font(FONT_SEMI, 11),
    "big": font(FONT_HEAD, 34),
    "mid": font(FONT_HEAD, 29),
    "small": font(FONT_HEAD, 24),
    "sub": font(FONT_UI, 14),
    "field": font(FONT_SEMI, 18),
    "guide_small": font(FONT_SEMI, 12),
    "guide_big": font(FONT_HEAD, 30),
    "guide_copy": font(FONT_SEMI, 14),
    "banner_label": font(FONT_SEMI, 14),
    "banner_copy": font(FONT_SEMI, 16),
    "hint": font(FONT_SEMI, 15),
    "metric_label": font(FONT_SEMI, 16),
    "metric_value": font(FONT_SEMI, 20),
    "badge": font(FONT_SEMI, 12),
    "tool": font(FONT_SEMI, 12),
    "target": font(FONT_SEMI, 16),
}

COL = {
    "shell": (81, 70, 68, 255),
    "bg": (223, 228, 235, 255),
    "white": (255, 255, 255, 255),
    "text": (31, 37, 48, 255),
    "muted": (98, 112, 124, 255),
    "line": (214, 221, 230, 255),
    "blue": (34, 125, 255, 255),
    "blue_soft": (231, 241, 255, 255),
    "green": (19, 156, 72, 255),
    "green_soft": (230, 247, 238, 255),
    "orange": (198, 118, 0, 255),
    "orange_bg": (247, 229, 199, 255),
    "red": (216, 88, 88, 255),
    "red_soft": (255, 232, 232, 255),
    "dark": (7, 8, 12, 255),
}


img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)


def text_size(text, fnt):
    box = draw.textbbox((0, 0), text, font=fnt)
    return box[2] - box[0], box[3] - box[1]


def wrap_text(text, fnt, width):
    words = text.split()
    lines = []
    current = ""
    for word in words:
        candidate = word if not current else current + " " + word
        if text_size(candidate, fnt)[0] <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_wrapped(x, y, text, fnt, fill, width, gap=6):
    offset = 0
    for line in wrap_text(text, fnt, width):
        draw.text((x, y + offset), line, font=fnt, fill=fill)
        offset += text_size(line, fnt)[1] + gap
    return offset


def shadow_box(x1, y1, x2, y2, radius, fill, shadow=(15, 23, 42, 32), blur=16, offset=(0, 10), outline=None):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ox, oy = offset
    ld.rounded_rectangle((x1 + ox, y1 + oy, x2 + ox, y2 + oy), radius=radius, fill=shadow)
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))
    draw.rounded_rectangle((x1, y1, x2, y2), radius=radius, fill=fill, outline=outline)


def pill(x, y, text, fnt, fill, txt, pad_x=14, pad_y=8, outline=None):
    tw, th = text_size(text, fnt)
    w = tw + pad_x * 2
    h = th + pad_y * 2
    draw.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=fill, outline=outline)
    draw.text((x + pad_x, y + pad_y - 1), text, font=fnt, fill=txt)
    return w, h


def center_text(cx, cy, text, fnt, fill):
    tw, th = text_size(text, fnt)
    draw.text((cx - tw / 2, cy - th / 2), text, font=fnt, fill=fill)


def draw_solution_icon(x, y):
    draw.ellipse((x + 8, y + 8, x + 32, y + 32), outline=(115, 241, 167, 255), width=3)
    draw.ellipse((x + 15, y + 15, x + 25, y + 25), outline=(216, 255, 241, 255), width=3)
    draw.line((x + 20, y + 3, x + 20, y + 12), fill=(216, 255, 241, 255), width=3)
    draw.line((x + 20, y + 28, x + 20, y + 37), fill=(216, 255, 241, 255), width=3)
    draw.line((x + 3, y + 20, x + 12, y + 20), fill=(216, 255, 241, 255), width=3)
    draw.line((x + 28, y + 20, x + 37, y + 20), fill=(216, 255, 241, 255), width=3)
    draw.ellipse((x + 17, y + 17, x + 23, y + 23), fill=(115, 241, 167, 255))


def draw_tap_icon(x, y):
    draw.arc((x + 4, y + 3, x + 36, y + 35), start=212, end=24, fill=(255, 255, 255, 255), width=3)
    draw.rounded_rectangle((x + 10, y + 8, x + 30, y + 31), radius=11, outline=(159, 211, 255, 255), width=3)
    draw.polygon([(x + 20, y + 33), (x + 14, y + 24), (x + 26, y + 24)], outline=(159, 211, 255, 255))
    draw.ellipse((x + 17, y + 15, x + 23, y + 21), fill=(159, 211, 255, 255))


def draw_field(x, y, w, text, caret=False):
    draw.rounded_rectangle((x, y, x + w, y + 62), radius=18, fill=(255, 255, 255, 238), outline=(18, 24, 35, 18))
    draw.text((x + 14, y + 20), text, font=F["field"], fill=(43, 51, 65, 255) if text == "26" else (105, 117, 130, 255))
    if caret:
        draw.polygon([(x + w - 24, y + 24), (x + w - 8, y + 24), (x + w - 16, y + 38)], fill=(238, 162, 23, 255))


def draw_tool(x, y, label):
    shadow_box(x, y, x + 58, y + 58, 16, (255, 255, 255, 245), shadow=(15, 23, 42, 16), blur=10, offset=(0, 8), outline=(18, 24, 35, 18))
    center_text(x + 29, y + 29, label, F["tool"], (94, 105, 119, 255))


def background():
    pixels = img.load()
    for y in range(H):
        t = y / (H - 1)
        r = int(233 + (215 - 233) * t)
        g = int(238 + (222 - 238) * t)
        b = int(246 + (234 - 246) * t)
        for x in range(W):
            s = x / (W - 1)
            pixels[x, y] = (int(r + 6 * (1 - s)), int(g + 2 * s), int(b - 5 * s), 255)

    for cx, cy, radius, color in [
        (110, 120, 220, (255, 214, 156, 80)),
        (1060, 1420, 280, (139, 171, 149, 80)),
        (820, 180, 170, (255, 255, 255, 45)),
    ]:
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=color)
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(radius // 3)))

    for x in range(0, W, 40):
        draw.line((x, 0, x, 260), fill=(255, 255, 255, 42))
    for y in range(0, 260, 40):
        draw.line((0, y, W, y), fill=(255, 255, 255, 42))


def top_intro():
    pill(44, 46, "POINT STAKE OUT / ENGLISH CONCEPT", F["chip"], (255, 255, 255, 238), (42, 51, 66, 255), 16, 10, (24, 32, 45, 18))
    draw.text((44, 102), "Point Stake Out", font=F["title"], fill=(29, 36, 48, 255))
    copy = (
        "The status icons now follow your red-box placement reference, "
        "the field row matches the 26 / Code / Line Name shell, and the "
        "blue guidance card is inserted above the map."
    )
    draw_wrapped(44, 172, copy, F["body"], (98, 112, 124, 255), 680, 7)

    notes = [
        ("ICON LOCKED", "Solution and TAP icons sit in the same left-side area as your reference."),
        ("FIELD ROW", "Middle row now follows 26, Code, and Line Name."),
        ("GUIDE CARD", "Blue stakeout guidance card is added above the map area."),
    ]
    for i, (head, copy2) in enumerate(notes):
        x = 770
        y = 42 + i * 82
        shadow_box(x, y, x + 380, y + 64, 18, (255, 255, 255, 220), shadow=(15, 23, 42, 18), blur=10, offset=(0, 6), outline=(24, 32, 45, 18))
        draw.text((x + 14, y + 10), head, font=F["tag"], fill=(62, 113, 140, 255))
        draw_wrapped(x + 14, y + 28, copy2, F["tag_copy"], (82, 96, 110, 255), 350, 3)


def phone_shell():
    shadow_box(PHONE_X, PHONE_Y, PHONE_X + PHONE_W, PHONE_Y + PHONE_H, 40, COL["bg"], shadow=(15, 23, 42, 60), blur=28, offset=(0, 18), outline=(15, 23, 42, 28))


def screen():
    sx, sy, sw = PHONE_X, PHONE_Y, PHONE_W
    sys_h = 48
    top_h = 472
    map_h = 422
    control_h = 54
    dock_h = 344

    # System bar
    draw.rounded_rectangle((sx, sy, sx + sw, sy + sys_h), radius=40, fill=COL["dark"])
    draw.rectangle((sx, sy + 24, sx + sw, sy + sys_h), fill=COL["dark"])
    draw.text((sx + 16, sy + 12), "11:10 AM", font=F["status"], fill=(255, 255, 255, 240))
    draw.text((sx + sw - 150, sy + 12), "BT", font=F["status"], fill=(255, 255, 255, 240))
    draw.text((sx + sw - 118, sy + 12), "WiFi", font=F["status"], fill=(255, 255, 255, 240))
    draw.text((sx + sw - 66, sy + 12), "46%", font=F["status"], fill=(255, 255, 255, 240))

    # Top shell
    top_y = sy + sys_h
    draw.rectangle((sx, top_y, sx + sw, top_y + top_h), fill=COL["shell"])
    draw.line((sx, top_y + top_h, sx + sw, top_y + top_h), fill=(255, 255, 255, 20))
    bx, by = sx + 14, top_y + 14
    draw.rounded_rectangle((bx, by, bx + 54, by + 54), radius=16, fill=(255, 255, 255, 15), outline=(255, 255, 255, 24))
    draw.line((bx + 34, by + 16, bx + 22, by + 27, bx + 34, by + 38), fill=(255, 255, 255, 240), width=3)
    draw.text((sx + 82, top_y + 22), "Stake Out", font=F["header"], fill=(255, 255, 255, 250))

    # Status cards
    cards_y = top_y + 86
    widths = [74, 146, 168, 176, 88]
    x = sx + 14
    for idx, w in enumerate(widths):
        draw.rounded_rectangle((x, cards_y, x + w, cards_y + 102), radius=20, fill=(255, 255, 255, 16), outline=(255, 255, 255, 22))
        if idx == 0:
            draw.ellipse((x + 14, cards_y + 10, x + 60, cards_y + 56), outline=(255, 255, 255, 240), width=3)
            center_text(x + 37, cards_y + 34, "32", F["big"], (255, 255, 255, 245))
            draw.text((x + 27, cards_y + 64), "SAT", font=F["eyebrow"], fill=(255, 255, 255, 200))
        elif idx == 1:
            draw.text((x + 12, cards_y + 8), "SOLUTION", font=F["eyebrow"], fill=(255, 255, 255, 200))
            draw_solution_icon(x + 12, cards_y + 30)
            draw.text((x + 56, cards_y + 32), "FIXED", font=F["big"], fill=(255, 255, 255, 245))
            draw.text((x + 56, cards_y + 62), "Network\nstable", font=F["sub"], fill=(255, 255, 255, 215), spacing=0)
            pill(x + 12, cards_y + 72, "FIXED", F["badge"], COL["green_soft"], COL["green"], 10, 6)
        elif idx == 2:
            draw.rounded_rectangle((x, cards_y, x + w, cards_y + 102), radius=20, outline=(34, 125, 255, 120), width=2)
            draw.text((x + 12, cards_y + 8), "TAP", font=F["eyebrow"], fill=(255, 255, 255, 200))
            draw_tap_icon(x + 12, cards_y + 30)
            draw.text((x + 58, cards_y + 28), "PDA\nNET", font=F["mid"], fill=(255, 255, 255, 245), spacing=-2)
            draw.text((x + 58, cards_y + 66), "Lat 0.7 s", font=F["sub"], fill=(255, 255, 255, 215))
            pill(x + 12, cards_y + 72, "NET", F["badge"], COL["blue_soft"], COL["blue"], 10, 6)
        elif idx == 3:
            draw.text((x + 12, cards_y + 10), "RECEIVER", font=F["eyebrow"], fill=(255, 255, 255, 200))
            draw.text((x + 12, cards_y + 30), "AH 2.000", font=F["small"], fill=(255, 255, 255, 245))
            pill(x + 12, cards_y + 60, "IMU ON", F["badge"], COL["green_soft"], COL["green"], 10, 6)
            draw.text((x + 12, cards_y + 82), "Tilt 09 deg", font=F["sub"], fill=(255, 255, 255, 215))
        else:
            draw.rounded_rectangle((x + 18, cards_y + 18, x + 54, cards_y + 40), radius=8, outline=(255, 255, 255, 240), width=3)
            draw.rounded_rectangle((x + 55, cards_y + 24, x + 60, cards_y + 34), radius=2, fill=(255, 255, 255, 240))
            draw.rounded_rectangle((x + 21, cards_y + 21, x + 44, cards_y + 37), radius=4, fill=(126, 242, 145, 255))
            center_text(x + 37, cards_y + 60, "46", F["small"], (255, 255, 255, 245))
            draw.text((x + 26, cards_y + 80), "BAT", font=F["eyebrow"], fill=(255, 255, 255, 200))
        x += w + 10

    # Field row
    field_y = top_y + 202
    draw_field(sx + 14, field_y, 194, "26")
    draw_field(sx + 218, field_y, 194, "Code", True)
    draw_field(sx + 422, field_y, 194, "Line Name", True)

    # Blue guide card
    card_x, card_y, card_w, card_h = sx + 14, top_y + 276, sw - 28, 122
    shadow_box(card_x, card_y, card_x + card_w, card_y + card_h, 22, (24, 132, 206, 255), shadow=(15, 23, 42, 28), blur=12, offset=(0, 10), outline=(255, 255, 255, 18))
    draw.text((card_x + 16, card_y + 14), "STAKEOUT GUIDE", font=F["guide_small"], fill=(255, 255, 255, 214))
    draw.text((card_x + 16, card_y + 40), "Slow fine move,\nenter red zone", font=F["guide_big"], fill=(255, 255, 255, 255), spacing=-2)
    draw.text((card_x + card_w - 128, card_y + 50), "0.02 m", font=F["guide_big"], fill=(255, 255, 255, 255))
    meta = [("North", "0.014 m"), ("West", "0.006 m"), ("Vertical", "0.007 m")]
    mx = card_x + 16
    for label, value in meta:
        txt = f"{label} {value}"
        draw.text((mx, card_y + 96), txt, font=F["guide_copy"], fill=(255, 255, 255, 230))
        mx += text_size(txt, F["guide_copy"])[0] + 18

    # Map
    map_y = top_y + top_h
    draw.rectangle((sx, map_y, sx + sw, map_y + map_h), fill=COL["bg"])
    for gy in range(map_y, map_y + map_h, 60):
        draw.line((sx, gy, sx + sw, gy), fill=(108, 120, 136, 28))
    for gx in range(sx, sx + sw, 60):
        draw.line((gx, map_y, gx, map_y + map_h), fill=(108, 120, 136, 28))

    pill(sx + 12, map_y + 14, "Guide priority: map keeps direction and hazard zone only", F["tool"], (255, 255, 255, 246), COL["text"], 12, 9, (18, 24, 35, 18))
    pill(sx + sw - 152, map_y + 14, "Target 0.02 m", F["tool"], (255, 255, 255, 246), COL["text"], 12, 9, (18, 24, 35, 18))

    # Tools
    for i, label in enumerate(["+", "-", "ME", "ALL", "AR", "TXT", "MAP"]):
        draw_tool(sx + 12, map_y + 88 + i * 64, label)
    for i, label in enumerate(["KEY", "LIB"]):
        draw_tool(sx + sw - 70, map_y + 120 + i * 76, label)

    # Red approach zone
    outer_cx, outer_cy = sx + 271, map_y + 317
    outer_r = 179
    draw.ellipse((outer_cx - outer_r, outer_cy - outer_r, outer_cx + outer_r, outer_cy + outer_r), fill=(216, 88, 88, 30), outline=(216, 88, 88, 88), width=3)
    inner_r = 125
    draw.ellipse((outer_cx - inner_r, outer_cy - inner_r, outer_cx + inner_r, outer_cy + inner_r), fill=(216, 88, 88, 54))

    # Target/current cluster
    target_cx, target_cy = sx + 356, map_y + 278
    label_w = text_size("Target testw", F["target"])[0] + 28
    shadow_box(target_cx - 116, target_cy - 44, target_cx - 116 + label_w, target_cy - 6, 20, (255, 255, 255, 248), shadow=(15, 23, 42, 14), blur=8, offset=(0, 6), outline=(18, 24, 35, 16))
    draw.text((target_cx - 102, target_cy - 32), "Target testw", font=F["target"], fill=(42, 49, 63, 255))
    draw.polygon([(target_cx + 18, target_cy - 12), (target_cx - 12, target_cy - 38), (target_cx - 16, target_cy - 2)], fill=(245, 166, 35, 255))

    current_cx, current_cy = sx + 332, map_y + 314
    pr = 44
    draw.ellipse((current_cx - pr, current_cy - pr, current_cx + pr, current_cy + pr), outline=(46, 116, 239, 255), width=5)
    draw.line((current_cx, current_cy - 40, current_cx, current_cy + 40), fill=(46, 116, 239, 255), width=4)
    draw.line((current_cx - 40, current_cy, current_cx + 40, current_cy), fill=(46, 116, 239, 255), width=4)
    draw.ellipse((current_cx - 8, current_cy - 8, current_cx + 8, current_cy + 8), fill=(255, 57, 200, 255))
    draw.ellipse((current_cx + 34, current_cy + 8, current_cx + 58, current_cy + 32), fill=(34, 163, 90, 255), outline=(255, 255, 255, 255), width=5)

    # Route from current to target
    draw.line((current_cx + 10, current_cy - 8, target_cx + 16, target_cy - 2), fill=(34, 125, 255, 235), width=6)
    draw.line((target_cx + 16, target_cy - 2, target_cx + 8, target_cy - 18), fill=(34, 125, 255, 235), width=6)
    draw.line((target_cx + 16, target_cy - 2, target_cx - 4, target_cy - 2), fill=(34, 125, 255, 235), width=6)

    # Note and GNSS
    shadow_box(sx + 118, map_y + 378, sx + 344, map_y + 460, 22, (255, 255, 255, 246), shadow=(15, 23, 42, 16), blur=10, offset=(0, 8), outline=(18, 24, 35, 18))
    draw_wrapped(sx + 134, map_y + 396, "Approach the target. The red zone is expanded, so use small correction moves.", F["guide_copy"], (207, 46, 46, 255), 194, 4)
    draw.text((sx + sw - 42, map_y + 268), "↑\nN", font=F["small"], fill=(17, 17, 17, 255), spacing=-2)

    shadow_box(sx + sw - 138, map_y + 306, sx + sw - 16, map_y + 422, 0, (255, 255, 255, 214), shadow=(15, 23, 42, 16), blur=10, offset=(0, 8), outline=(18, 24, 35, 18))
    cx, cy = sx + sw - 77, map_y + 356
    draw.ellipse((cx - 30, cy - 30, cx + 30, cy + 30), fill=(245, 245, 245, 255))
    draw.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=(151, 218, 34, 255), outline=(255, 255, 255, 255), width=2)
    draw.text((sx + sw - 122, map_y + 392), "GNSS", font=F["small"], fill=(17, 17, 17, 255))

    # Control row
    control_y = map_y + map_h
    draw.rectangle((sx, control_y, sx + sw, control_y + control_h), fill=(255, 255, 255, 245))
    draw.line((sx, control_y, sx + sw, control_y), fill=COL["line"])
    sizes = [150, 284, 150]
    labels = ["LEFT <-", "AUTO NEAREST", "RIGHT ->"]
    start_x = sx + 14
    for i, label in enumerate(labels):
        x0 = start_x + sum(sizes[:i]) + i * 14
        fill = (234, 244, 255, 255) if i == 1 else (255, 255, 255, 255)
        outline = (152, 196, 255, 255) if i == 1 else (18, 24, 35, 18)
        draw.rounded_rectangle((x0, control_y + 8, x0 + sizes[i], control_y + 46), radius=19, fill=fill, outline=outline)
        center_text(x0 + sizes[i] / 2, control_y + 27, label, F["tool"], (15, 98, 230, 255) if i == 1 else (42, 51, 66, 255))

    # Dock
    dock_y = control_y + control_h
    draw.rectangle((sx, dock_y, sx + sw, dock_y + dock_h), fill=(248, 249, 251, 252))
    draw.line((sx, dock_y, sx + sw, dock_y), fill=COL["line"])
    draw.rectangle((sx, dock_y, sx + sw, dock_y + 62), fill=(251, 252, 253, 252))
    draw.line((sx, dock_y + 62, sx + sw, dock_y + 62), fill=COL["line"])
    pill(sx + 14, dock_y + 14, "GUIDE", F["badge"], COL["orange_bg"], COL["orange"], 12, 8)
    draw_wrapped(sx + 92, dock_y + 14, "Move left 0.31 m and north 0.28 m. Final elevation trim is +0.04 m.", F["banner_copy"], (40, 49, 65, 255), 500, 4)

    metrics = [("Left", "0.31 m"), ("North", "0.28 m"), ("Elevation", "+0.04 m"), ("Source", "PDA NET"), ("HRMS", "0.018"), ("TAP Age", "02 s")]
    cell_h = 94
    for i, (label, value) in enumerate(metrics):
        row, col = divmod(i, 2)
        x1 = sx + col * (sw / 2)
        y1 = dock_y + 62 + row * cell_h
        x2 = x1 + sw / 2
        y2 = y1 + cell_h
        draw.rectangle((x1, y1, x2, y2), fill=(248, 249, 251, 252))
        if col == 0:
            draw.line((x2, y1, x2, y2), fill=COL["line"])
        draw.line((x1, y2, x2, y2), fill=COL["line"])
        draw.text((x1 + 14, y1 + 30), label, font=F["metric_label"], fill=(39, 48, 61, 255))
        tw, _ = text_size(value, F["metric_value"])
        draw.text((x2 - tw - 14, y1 + 26), value, font=F["metric_value"], fill=(29, 36, 48, 255))

    nav_y = sy + PHONE_H - 56
    draw.rectangle((sx, nav_y, sx + sw, sy + PHONE_H), fill=(2, 3, 8, 255))
    draw.rounded_rectangle((sx + sw / 2 - 54, nav_y + 22, sx + sw / 2 + 54, nav_y + 32), radius=5, fill=(255, 255, 255, 48))


background()
top_intro()
phone_shell()
screen()

img.convert("RGB").save(OUT, quality=96)
print(OUT)
