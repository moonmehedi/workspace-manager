#!/usr/bin/env python3
"""Renders docs/demo.webm: a 60 s explainer built from SYNTHETIC example data
(no real screen contents, so nothing personal can leak).

    python3 docs/make_demo.py OUTDIR      # writes OUTDIR/frame_00000.png ...
    gst-launch-1.0 multifilesrc location=OUTDIR/frame_%05d.png index=0 \
        caps=image/png,framerate=12/1 ! pngdec ! videoconvert ! vp9enc \
        min-quantizer=20 max-quantizer=40 cpu-used=4 ! webmmux ! filesink location=docs/demo.webm
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SECONDS = 1280, 720, 12, 60
D = "/usr/share/fonts/truetype/dejavu/"
F = lambda n, s: ImageFont.truetype(D + n, s)
MONO, MONOB = F("DejaVuSansMono.ttf", 20), F("DejaVuSansMono-Bold.ttf", 20)
SANS, SANSB = F("DejaVuSans.ttf", 24), F("DejaVuSans-Bold.ttf", 24)
BIG, MID = F("DejaVuSans-Bold.ttf", 52), F("DejaVuSans-Bold.ttf", 34)
BG, PANEL, FG = (15, 20, 25), (24, 31, 40), (225, 230, 235)
GREEN, BLUE, YEL, GREY, RED, PURP = (110, 220, 140), (110, 170, 255), (240, 200, 90), (130, 140, 150), (240, 110, 110), (190, 140, 255)

SCENES = [("title", 0, 6), ("problem", 6, 14), ("close", 14, 25), ("json", 25, 33),
          ("open", 33, 44), ("how", 44, 53), ("end", 53, 60)]
CAPTIONS = {
    "problem": "Every study session starts with the same manual setup.",
    "close": "workspace close <name> looks at what is open, saves it, then closes it politely.",
    "json": "Saved as a plain readable file. No config to write or maintain.",
    "open": "workspace open <name> relaunches everything and puts the windows back.",
    "how": "A tiny GNOME extension sees windows; one small handler per app knows its state.",
}
WINDOWS = [("VS Code", "complaint-system", (700, 140, 1230, 300), BLUE),
           ("Edge", "4 tabs: Classroom, notes, music, docs", (700, 330, 1230, 490), YEL),
           ("Files", "projects", (700, 520, 1230, 640), GREEN)]


def typed(s, t, cps=16):
    return s[:max(0, int(t * cps))]


def box(d, xy, fill, outline=None, r=14):
    d.rounded_rectangle(xy, r, fill=fill, outline=outline, width=2)


def text_c(d, y, s, font, fill=FG):
    w = d.textlength(s, font=font)
    d.text(((W - w) / 2, y), s, font=font, fill=fill)


def terminal(d, lines, x=40, y=110, w=620, h=540):
    box(d, (x, y, x + w, y + h), PANEL, (50, 60, 72))
    for i, c in enumerate([RED, YEL, GREEN]):
        d.ellipse((x + 18 + i * 26, y + 16, x + 32 + i * 26, y + 30), fill=c)
    d.text((x + 120, y + 12), "Terminal", font=SANS, fill=GREY)
    ty = y + 56
    for s, col in lines:
        d.text((x + 20, ty), s, font=MONO, fill=col)
        ty += 30


def mini_windows(d, alphas):
    d.text((700, 100), "Your desktop", font=SANSB, fill=GREY)
    for (name, sub, (x0, y0, x1, y1), col), a in zip(WINDOWS, alphas):
        if a <= 0:
            continue
        k = max(0.0, min(1.0, a))
        mix = lambda c, base: tuple(int(base[i] + (c[i] - base[i]) * k) for i in range(3))
        box(d, (x0, y0, x1, y1), mix(PANEL, BG), mix(col, BG))
        d.rectangle((x0 + 2, y0 + 2, x1 - 2, y0 + 40), fill=mix(col, BG))
        d.text((x0 + 14, y0 + 6), name, font=SANSB, fill=mix((15, 20, 25), BG))
        d.text((x0 + 16, y0 + 60), sub, font=MONO, fill=mix(FG, BG))


def reveal(items, t):
    """items: [(time, text, colour)] -> those already visible at local time t."""
    return [(s, c) for at, s, c in items if t >= at]


CLOSE_OUT = [(3.0, "Captured 3 window(s):", FG),
             (3.6, "  + VS Code   file:///home/user/projects/complaint-system", GREEN),
             (4.2, "  + Edge      4 tab(s): classroom.example.com, ...", GREEN),
             (4.8, "  + Files     /home/user/projects", GREEN),
             (5.6, "Saved -> ~/.config/workspace-manager/workspaces/usability.json", BLUE),
             (7.0, "All captured windows closed.", YEL)]
OPEN_OUT = [(2.8, "  > opening: Edge      4 tab(s)", FG),
            (4.4, "  > opening: VS Code   complaint-system", FG),
            (6.0, "  > opening: Files     /home/user/projects", FG),
            (7.5, "Done: 3 opened, 0 already open.", YEL)]
JSON_LINES = ['{', '  "name": "usability",', '  "windows": [',
              '    {"app": "vscode",', '     "uri": "file:///home/user/projects/complaint-system"},',
              '    {"app": "edge", "tabs": [', '       {"url": "https://classroom.example.com"},',
              '       {"url": "https://music.example.com"}, ... ]},',
              '    {"app": "nautilus", "path": "/home/user/projects"}', '  ]', '}']


def frame(t):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    name, start, end = next(s for s in SCENES if s[1] <= t < s[2])
    lt = t - start
    if name == "title":
        text_c(d, 230, "workspace", BIG, BLUE)
        text_c(d, 310, "Save and restore your whole desktop", MID)
        text_c(d, 380, "with one command each way", SANS, GREY)
        text_c(d, 560, "GNOME on Wayland   ·   VS Code   Edge   Remmina   Files   any app", SANS, GREY)
    elif name == "problem":
        d.text((60, 90), "Without it, every time you start:", font=MID, fill=FG)
        for i, s in enumerate(["open VS Code, find the folder", "open the browser, restore the tabs",
                               "start the remote connection", "open the folders you need"]):
            if lt > 1 + i * 1.2:
                d.text((90, 190 + i * 62), "-  " + s, font=SANS, fill=RED)
        if lt > 6.5:
            box(d, (60, 470, 1220, 570), PANEL, BLUE)
            d.text((90, 497), typed("$ workspace open usability", lt - 6.6, 20), font=MONOB, fill=GREEN)
            if lt > 7.4:
                d.text((90, 610), "...and everything is back.", font=MID, fill=FG)
    elif name in ("close", "open"):
        out, cmd = (CLOSE_OUT, "$ workspace close usability") if name == "close" else (OPEN_OUT, "$ workspace open usability")
        lines = [(typed(cmd, lt - 0.5, 14), GREEN)] + reveal(out, lt)
        terminal(d, lines)
        if name == "close":
            a = [1, 1, 1] if lt < 7.0 else [max(0, 1 - (lt - 7.0) * 2)] * 3
        else:
            a = [min(1, max(0, (lt - at) * 2)) for at in (4.0, 5.6, 7.0)]
        mini_windows(d, a)
    elif name == "json":
        terminal(d, [(typed("$ cat usability.json", lt - 0.3, 14), GREEN)] +
                 [(l, FG) for i, l in enumerate(JSON_LINES) if lt > 1.2 + i * 0.45], x=140, y=110, w=1000, h=540)
    elif name == "how":
        items = [("workspace  (Python command)", (40, 130, 540, 220), BLUE, 0.3),
                 ("D-Bus", (590, 148, 720, 202), GREY, 1.4),
                 ("GNOME Shell extension\nlists / closes / moves windows", (770, 120, 1240, 230), GREEN, 2.4)]
        for s, xy, col, at in items:
            if lt > at:
                box(d, xy, PANEL, col)
                for j, line in enumerate(s.split("\n")):
                    d.text((xy[0] + 20, xy[1] + 22 + j * 34), line, font=SANSB if j == 0 else SANS, fill=col if j == 0 else FG)
        if lt > 1.0:
            d.text((548, 150), "→", font=MID, fill=GREY)
        if lt > 2.0:
            d.text((728, 150), "→", font=MID, fill=GREY)
        if lt > 3.6:
            d.text((80, 300), "One small handler per app knows what to save:", font=SANSB, fill=FG)
        for i, (a, b) in enumerate([("VS Code", "folder"), ("Edge", "tabs per window"), ("Remmina", "connection profile"),
                                    ("Files", "folder"), ("Terminal", "working directory"), ("Anything else", "its start command")]):
            if lt > 4.2 + i * 0.5:
                x, y = 80 + (i % 3) * 385, 360 + (i // 3) * 120
                box(d, (x, y, x + 355, y + 95), PANEL, PURP)
                d.text((x + 18, y + 14), a, font=SANSB, fill=PURP)
                d.text((x + 18, y + 54), b, font=SANS, fill=FG)
    elif name == "end":
        d.text((80, 80), "The whole tool", font=MID, fill=FG)
        cmds = [("workspace close NAME", "save, then close"), ("workspace open NAME", "bring it back"),
                ("workspace save NAME", "save only"), ("workspace list / show / delete", "manage"),
                ("workspace save NAME --dry-run", "preview, change nothing")]
        for i, (c, s) in enumerate(cmds):
            if lt > 0.5 + i * 0.6:
                d.text((100, 170 + i * 62), c, font=MONOB, fill=GREEN)
                d.text((640, 170 + i * 62), s, font=SANS, fill=FG)
        if lt > 4.5:
            text_c(d, 560, "Nothing is force-killed. Unsaved work stays open and is reported.", SANS, YEL)
    cap = CAPTIONS.get(name)
    if cap:
        box(d, (0, H - 70, W, H), (10, 14, 18), None, 0)
        text_c(d, H - 50, cap, F("DejaVuSans.ttf", 22), FG)
    return img


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for n in range(FPS * SECONDS):
        frame(n / FPS).save(f"{out}/frame_{n:05d}.png")
    print("frames written:", FPS * SECONDS)
