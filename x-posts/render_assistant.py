"""
Advert video for the site's Fiscal Assistant (the AI chat on /assistant): a
question is typed into the chat box and sent, the assistant "thinks", and its
answer streams in word by word, the chat scrolling as it grows, then a card
inviting people to ask their own question.

  render_assistant(question, answer, out_mp4)

`answer` is the assistant's reply in the site's light markdown: paragraphs
separated by blank lines, **bold**, and numbered points ("1. ..."), numbered
in order on screen whatever numbers the text uses.

Local preview:
  python render_assistant.py --out assistant.mp4
"""
from __future__ import annotations

import argparse
import re
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from render_video import DARK, DEEP_GREEN, FPS, GREY, H, IEA_GREEN, W, WHITE, font, load_logo
from render_extra import _encode, _ease

SITE = "kenyadebtcounter.vercel.app"
PAGE_BG = (243, 246, 249)
BUBBLE_USER = (21, 128, 61)        # the site's green question bubble
BUBBLE_AI = (248, 250, 252)
BORDER = (226, 232, 240)
SLATE = (51, 65, 85)
MUTED = (100, 116, 139)
LIVE_BG = (220, 252, 231)

EXAMPLE_Q = ("What are three options economists suggest to bring debt service below 30% of revenue, "
             "and what would each mean for an ordinary Kenyan?")
EXAMPLE_A = (
    "To get from **72.3%** to 30%, debt service would need to fall from KSh 1,872.1 billion (FY2025/26) to about "
    "KSh 777 billion. That is roughly KSh 1.1 trillion less. The 30% target is not an IMF–World Bank threshold on the "
    "counter, so these are general economist views, not official policy.\n\n"
    "1. **Raise revenue.** Widen the tax base and collect better. Revenue would have to be about 2.4 times larger to hit "
    "30% on its own, so it can only be part of the answer. For Kenyans, it could mean more informal businesses paying "
    "tax, or higher tax rates, depending on the design.\n\n"
    "2. **Borrow less by restraining spending.** A smaller deficit means less new debt and lower future interest. For "
    "Kenyans, it could mean slower growth in some public spending, or pressure on subsidies and project budgets.\n\n"
    "3. **Manage the debt itself.** Refinance costly loans, lengthen maturities and seek cheaper concessional loans. "
    "For Kenyans, success could free money for services; the risk is higher borrowing costs if it goes badly."
)

# Layout of the chat screen
HEAD_H = 76
INPUT_Y = H - 118          # top of the input box
CHAT_TOP = HEAD_H + 14
CHAT_BOTTOM = INPUT_Y - 14
MARGIN = 56
FS = 25                    # body text size
LINE = 36


def _tokens(md: str):
    """Paragraphs of (word, bold) tokens, with a marker for list items: numbered
    points renumbered 1, 2, 3 in order, "- " points shown as bullets. Lines in a
    block that are list items become their own paragraphs; *italic* is shown as
    plain text."""
    paras, n = [], 0
    for block in [b.strip() for b in md.split("\n\n") if b.strip()]:
        items, buf = [], []
        for line in block.split("\n"):
            line = line.strip()
            if re.match(r"^(\d+[.)]|[-*•])\s+", line):
                if buf:
                    items.append((None, " ".join(buf))); buf = []
                items.append((line, None))
            elif line:
                buf.append(line)
        if buf:
            items.append((None, " ".join(buf)))
        for item, text in items:
            marker = None
            if item is not None:
                m = re.match(r"^(\d+[.)]|[-*•])\s+", item)
                if m.group(1)[0].isdigit():
                    n += 1
                    marker = f"{n}."
                else:
                    marker = "•"
                text = item[m.end():]
            words, bold = [], False
            for part in re.split(r"(\*\*)", text):
                if part == "**":
                    bold = not bold
                    continue
                part = re.sub(r"(?<![\w*])\*([^*]+)\*(?![\w*])", r"\1", part)  # *italic* -> plain
                for w in part.split():
                    words.append((w, bold))
            paras.append((marker, words))
    return paras


def _layout(paras, width: int):
    """Lines of positioned words: [(y, [(x, word, bold)])], and the total height."""
    reg, bld = font("regular", FS), font("bold", FS)
    meas = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    lines, y, index = [], 0, []
    for pi, (marker, words) in enumerate(paras):
        indent = 40 if marker else 0
        x, cur = indent, []
        if marker:
            # The number appears with the point's first word.
            cur.append((0, marker, True, len(index)))
        for wi, (w, b) in enumerate(words):
            f = bld if b else reg
            ww = meas.textlength(w, font=f)
            if x > indent and x + ww > width:
                lines.append((y, cur)); y += LINE; x, cur = indent, []
            cur.append((x, w, b, len(index)))
            index.append(1)
            x += ww + meas.textlength(" ", font=reg)
        lines.append((y, cur)); y += LINE
        if pi < len(paras) - 1:
            y += 14
    return lines, y, len(index)


def _header(d: ImageDraw.ImageDraw, im: Image.Image):
    d.rectangle([0, 0, W, HEAD_H], fill=WHITE)
    d.line([0, HEAD_H, W, HEAD_H], fill=BORDER, width=2)
    logo = load_logo("iea-kenya.png", 44)
    x = MARGIN
    if logo is not None:
        im.paste(logo, (x, (HEAD_H - logo.height) // 2), logo)
        x += logo.width + 18
    d.text((x, HEAD_H / 2 - 12), "Fiscal Assistant", font=font("bold", 26), fill=DARK, anchor="lm")
    d.text((x, HEAD_H / 2 + 16), "Kenya National Debt Counter · AI answers from the latest figures",
           font=font("regular", 17), fill=MUTED, anchor="lm")
    d.rounded_rectangle([W - MARGIN - 150, HEAD_H / 2 - 17, W - MARGIN, HEAD_H / 2 + 17], 17, fill=LIVE_BG)
    d.text((W - MARGIN - 75, HEAD_H / 2), "● Live data", font=font("bold", 17), fill=DEEP_GREEN, anchor="mm")


def _input(d: ImageDraw.ImageDraw, text: str, caret: bool, sending: float):
    d.rounded_rectangle([MARGIN, INPUT_Y, W - MARGIN, INPUT_Y + 70], 35, fill=WHITE, outline=BORDER, width=2)
    f = font("regular", 23)
    if text:
        shown = text
        while d.textlength(shown, font=f) > W - 2 * MARGIN - 190 and len(shown) > 10:
            shown = "…" + shown[2:]
        d.text((MARGIN + 34, INPUT_Y + 35), shown + ("|" if caret else ""), font=f, fill=DARK, anchor="lm")
    else:
        d.text((MARGIN + 34, INPUT_Y + 35), "Ask about Kenya's debt…" if not caret else "|", font=f, fill=MUTED, anchor="lm")
    cx, cy = W - MARGIN - 44, INPUT_Y + 35
    g = tuple(round(c + (255 - c) * (1 - 0.55 - 0.45 * sending)) for c in BUBBLE_USER)
    d.ellipse([cx - 27, cy - 27, cx + 27, cy + 27], fill=g)
    d.polygon([(cx, cy - 13), (cx - 11, cy), (cx - 4, cy), (cx - 4, cy + 13), (cx + 4, cy + 13), (cx + 4, cy), (cx + 11, cy)], fill=WHITE)
    d.text((W / 2, H - 22), f"Try it free: {SITE}/assistant", font=font("bold", 19), fill=DEEP_GREEN, anchor="mm")


def _wrap(text: str, f, width: int, d: ImageDraw.ImageDraw):
    out, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) > width and cur:
            out.append(cur); cur = w
        else:
            cur = t
    if cur:
        out.append(cur)
    return out


def _title_card(t: float) -> Image.Image:
    im = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 14], fill=IEA_GREEN)
    a = _ease(t / 0.6)
    col = lambda c: tuple(round(255 + (x - 255) * a) for x in c)
    d.text((W / 2, 250), "NEW ON THE KENYA DEBT COUNTER", font=font("bold", 26), fill=col(IEA_GREEN), anchor="mm")
    d.text((W / 2, 330), "Ask the Fiscal Assistant", font=font("bold", 72), fill=col(DARK), anchor="mm")
    d.text((W / 2, 410), "Questions about Kenya's public debt, answered in plain words", font=font("regular", 30), fill=col(GREY), anchor="mm")
    d.text((W / 2, 455), "from the latest CBK and Treasury figures", font=font("regular", 30), fill=col(GREY), anchor="mm")
    logo = load_logo("iea-kenya.png", 70)
    if logo is not None and a > 0.5:
        im.paste(logo, ((W - logo.width) // 2, 540), logo)
    return im


def _end_card(t: float) -> Image.Image:
    im = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 14], fill=IEA_GREEN)
    d.rectangle([0, H - 14, W, H], fill=IEA_GREEN)
    a = _ease(t / 0.5)
    col = lambda c: tuple(round(255 + (x - 255) * a) for x in c)
    d.text((W / 2, 220), "Got a question about Kenya's debt?", font=font("bold", 54), fill=col(DARK), anchor="mm")
    d.text((W / 2, 300), "Ask the Fiscal Assistant, in English or Kiswahili. It's free.", font=font("regular", 32), fill=col(GREY), anchor="mm")
    d.rounded_rectangle([W / 2 - 400, 370, W / 2 + 400, 450], 40, fill=col(BUBBLE_USER))
    d.text((W / 2, 410), f"{SITE}/assistant", font=font("bold", 34), fill=WHITE if a > 0.3 else col(WHITE), anchor="mm")
    d.text((W / 2, 520), "Kenya National Debt Counter · Institute of Economic Affairs Kenya", font=font("regular", 24), fill=col(MUTED), anchor="mm")
    logo = load_logo("iea-kenya.png", 64)
    if logo is not None and a > 0.5:
        im.paste(logo, ((W - logo.width) // 2, 570), logo)
    return im


def render_assistant(question: str, answer: str, out_mp4: Path, words_per_sec: float = 9.0) -> Path:
    out_mp4 = Path(out_mp4)
    tmp = Path(tempfile.mkdtemp())
    meas = ImageDraw.Draw(Image.new("RGB", (1, 1)))

    # Timeline (seconds)
    T_TITLE = 2.6
    T_TYPE = T_TITLE + 0.5
    type_secs = max(2.5, len(question) / 32)
    T_SEND = T_TYPE + type_secs + 0.3
    T_THINK = T_SEND + 0.5
    T_STREAM = T_THINK + 1.3
    paras = _tokens(answer)
    bubble_w = W - 2 * MARGIN - 120
    lines, text_h, n_words = _layout(paras, bubble_w - 56)
    stream_secs = n_words / words_per_sec
    T_HOLD = T_STREAM + stream_secs
    T_END = T_HOLD + 3.5
    T_DONE = T_END + 4.0

    qf = font("regular", 25)
    q_lines = _wrap(question, qf, W * 0.62, meas)
    q_w = max(meas.textlength(ln, font=qf) for ln in q_lines) + 56
    q_h = len(q_lines) * 36 + 36
    reg, bld = font("regular", FS), font("bold", FS)

    n_frames = int(T_DONE * FPS)
    for i in range(n_frames):
        t = i / FPS
        if t < T_TITLE:
            im = _title_card(t)
        elif t >= T_END:
            im = _end_card(t - T_END)
        else:
            im = Image.new("RGB", (W, H), PAGE_BG)
            d = ImageDraw.Draw(im)
            typed = question[: int(len(question) * min(1, max(0, (t - T_TYPE) / type_secs)))] if t < T_SEND else ""
            caret = t < T_SEND and int(t * 2) % 2 == 0
            sending = 1.0 if T_SEND - 0.35 < t < T_SEND + 0.1 else (min(1, len(typed) / max(1, len(question))) * 0.6)

            # The conversation, scrolled so its newest part is in view.
            content = []  # (y, draw fn) in content coordinates
            y = 10
            if t >= T_SEND:
                qy = y
                content.append(("q", qy))
                y += q_h + 22
                ay = y
                shown = int(n_words * min(1, max(0, (t - T_STREAM) / stream_secs))) if t >= T_STREAM else 0
                if t >= T_THINK:
                    shown_h = text_h if shown >= n_words else max(
                        [ly for ly, ws in lines if any(k < shown for _, _, _, k in ws)] + [0]) + LINE
                    a_h = (shown_h if shown else LINE) + 44
                    content.append(("a", ay, a_h, shown))
                    y += a_h
            view_h = CHAT_BOTTOM - CHAT_TOP
            scroll = max(0, y - view_h + 10)
            chat = Image.new("RGB", (W, view_h), PAGE_BG)
            cd = ImageDraw.Draw(chat)
            for item in content:
                if item[0] == "q":
                    top = item[1] - scroll
                    x1 = W - MARGIN
                    cd.rounded_rectangle([x1 - q_w, top, x1, top + q_h], 26, fill=BUBBLE_USER)
                    for k, ln in enumerate(q_lines):
                        cd.text((x1 - q_w + 28, top + 18 + k * 36), ln, font=qf, fill=WHITE)
                else:
                    _, ay0, a_h, shown = item
                    top = ay0 - scroll
                    cd.rounded_rectangle([MARGIN, top, MARGIN + bubble_w, top + a_h], 22, fill=BUBBLE_AI, outline=BORDER, width=2)
                    if t < T_STREAM:
                        for k in range(3):
                            ph = (t * 3 + k * 0.33) % 1
                            r = 6 + 3 * (1 - abs(ph - 0.5) * 2)
                            cx, cy = MARGIN + 40 + k * 26, top + a_h / 2
                            cd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=MUTED)
                    else:
                        for ly, ws in lines:
                            yy = top + 22 + ly
                            if yy > view_h or yy + LINE < 0:
                                continue
                            for x, w, b, k in ws:
                                if k >= shown:
                                    continue
                                cd.text((MARGIN + 28 + x, yy), w, font=bld if b else reg, fill=DARK if b else SLATE)
            im.paste(chat, (0, CHAT_TOP))
            _header(d, im)
            _input(d, typed, caret, sending)
        im.save(tmp / f"f{i:04d}.png")
    return _encode(tmp, out_mp4)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--question", default=EXAMPLE_Q)
    ap.add_argument("--answer", default=EXAMPLE_A)
    ap.add_argument("--out", default="assistant.mp4")
    a = ap.parse_args()
    print(render_assistant(a.question, a.answer, Path(a.out)))
