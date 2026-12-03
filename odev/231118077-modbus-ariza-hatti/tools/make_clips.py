#!/usr/bin/env python3
"""Klip üretici: data/catalog.json'daki her klip için seslendirmeli, terminal animasyonlu video üretir.

Ses   : macOS `say -v Yelda` (TR-TR) → klibin `script` alanı (transkript ile birebir aynı metin)
Görüntü: Pillow ile çizilir (başlık, kayan RS-485 A/B sinyali, sırayla yazılan komutlar, altyazı, uyarı)
Kodlama: ffmpeg, 1280×720, 10 fps, H.264 + AAC mono → clips/<CLIP_ID>.mp4
Ayrıca sessiz, kesintisiz dönen bekleme döngüsü: clips/WAIT_LOOP.mp4

Kullanım (macOS, ffmpeg ve Pillow gerekir):
    python3 tools/make_clips.py                 # hepsi
    python3 tools/make_clips.py CRC_ERROR_01    # tek klip
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "clips"
W, H, FPS = 1280, 720, 10
BG, PANEL, LINE = (11, 15, 13), (17, 24, 20), (31, 44, 37)
TEXT, MUTED, A, B, BAD = (228, 239, 232), (138, 160, 148), (80, 255, 160), (255, 179, 71), (255, 92, 92)
VOICE, RATE = "Yelda", 175

MONO = "/System/Library/Fonts/Menlo.ttc"
SANS = "/System/Library/Fonts/HelveticaNeue.ttc"
f_mono = ImageFont.truetype(MONO, 21)
f_mono_s = ImageFont.truetype(MONO, 17)
f_title = ImageFont.truetype(SANS, 40, index=1)  # bold
f_sub = ImageFont.truetype(SANS, 27)
f_small = ImageFont.truetype(SANS, 19)


def wrap(text, font, width, draw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = f"{cur} {w}".strip()
        if draw.textlength(t, font=font) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def uart_bits(data: bytes):
    bits = [1] * 10
    for b in data:
        d = [(b >> i) & 1 for i in range(8)]
        bits += [0, *d, sum(d) % 2, 1]  # start + 8 veri (LSB önce) + çift parite + stop
    return bits + [1] * 10


def draw_scope(d, x0, y0, w, h, bits, offset, bit_w=6):
    d.rectangle([x0, y0, x0 + w, y0 + h], fill=(6, 16, 11), outline=LINE)
    for gx in range(x0, x0 + w, 30):
        d.line([gx, y0, gx, y0 + h], fill=(20, 40, 30))
    hiA, loA, hiB, loB = y0 + h * .2, y0 + h * .45, y0 + h * .8, y0 + h * .55
    for color, hi, lo in ((A, hiA, loA), (B, hiB, loB)):
        pts = []
        for x in range(0, w + 1, 2):
            bit = bits[((x + offset) // bit_w) % len(bits)]
            pts.append((x0 + x, hi if bit else lo))
        d.line(pts, fill=color, width=2)


def tts(text: str, path: Path) -> float:
    subprocess.run(["say", "-v", VOICE, "-r", str(RATE), "-o", str(path), text], check=True)
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def sentences(text):
    parts, cur = [], ""
    for ch in text:
        cur += ch
        if ch in ".!?" and len(cur.strip()) > 1:
            parts.append(cur.strip())
            cur = ""
    if cur.strip():
        parts.append(cur.strip())
    return parts


def encode(frames, audio: Path | None, dest: Path):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if audio:
        cmd += ["-i", str(audio), "-c:a", "aac", "-b:a", "48k", "-ac", "1", "-shortest"]
    else:
        cmd += ["-an"]
    cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "30", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(dest)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for img in frames:
        p.stdin.write(img.tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f"ffmpeg başarısız: {dest}")


def header(d, right_text):
    d.rectangle([0, 0, W, 64], fill=PANEL)
    d.line([0, 64, W, 64], fill=LINE)
    d.ellipse([28, 24, 44, 40], fill=A)
    d.text((58, 18), "MODBUS ARIZA HATTI", font=f_small, fill=TEXT)
    tw = d.textlength(right_text, font=f_mono_s)
    d.text((W - 32 - tw, 22), right_text, font=f_mono_s, fill=A)


def render_clip(clip, duration):
    title, steps, warn = clip["title"], clip.get("steps", []), clip.get("warning", "")
    sents = sentences(clip["script"])
    total_chars = sum(len(s) for s in sents)
    n = max(1, int(duration * FPS))
    bits = uart_bits(clip["clip_id"].encode())
    probe = Image.new("RGB", (W, H))
    pd = ImageDraw.Draw(probe)
    title_lines = wrap(title, f_title, W - 80, pd)[:2]
    step_lines = []
    for s in steps:
        for i, ln in enumerate(wrap(s, f_mono, W - 140, pd) or [""]):
            step_lines.append((s.startswith("#"), ln, i == 0))
    step_lines = step_lines[:9]
    typing_end = 0.65 * n

    for f in range(n):
        t = f / n
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        header(d, f"{clip['clip_id']} · {clip['category']}")
        y = 88
        for ln in title_lines:
            d.text((40, y), ln, font=f_title, fill=TEXT)
            y += 50
        draw_scope(d, 40, y + 8, W - 80, 70, bits, f * 6)
        # terminal
        ty = y + 96
        d.rounded_rectangle([40, ty, W - 40, ty + 300], radius=10, fill=(7, 10, 8), outline=LINE)
        chars_total = sum(len(l[1]) for l in step_lines) or 1
        shown = int(min(1.0, f / typing_end) * chars_total) if typing_end else chars_total
        ly = ty + 16
        for is_cmt, ln, first in step_lines:
            if shown <= 0:
                break
            part = ln[:shown]
            shown -= len(ln)
            x = 60
            if not is_cmt and first:
                d.text((x, ly), "›", font=f_mono, fill=A)
            d.text((x + 26, ly), part, font=f_mono, fill=MUTED if is_cmt else (207, 227, 215))
            ly += 31
        if (f // 5) % 2 == 0 and f < typing_end:  # yanıp sönen imleç
            d.rectangle([86 + 0, ly + 4, 98, ly + 26], fill=A)
        # uyarı: son %30'da
        if warn and t > 0.7:
            for i, ln in enumerate(wrap("Dikkat: " + warn, f_small, W - 80, d)[:2]):
                d.text((40, ty + 312 + i * 24), ln, font=f_small, fill=B)
        # altyazı: o anda okunan cümle
        acc, cur = 0, sents[-1]
        for s in sents:
            acc += len(s) / total_chars
            if t <= acc:
                cur = s
                break
        lines = wrap(cur, f_sub, W - 120, d)[-2:]
        d.rectangle([0, H - 30 - 36 * len(lines) - 14, W, H], fill=(0, 0, 0))
        for i, ln in enumerate(lines):
            tw = d.textlength(ln, font=f_sub)
            d.text(((W - tw) / 2, H - 30 - 36 * (len(lines) - i)), ln, font=f_sub, fill=TEXT)
        yield img


def render_wait(seconds=6):
    n = seconds * FPS
    bits = uart_bits(bytes.fromhex("0103000000018 40A".replace(" ", "")[:16]) + b"MODBUS")
    period = len(bits) * 6  # bir tam tur → kesintisiz döngü
    lines = ["$ hat dinleniyor... 19200 8E1", "Diferansiyel gerilim ölçülüyor...",
             "t3.5 sessizlik aralıkları taranıyor...", "CRC hesaplanıyor...", "Uygun arıza klibi aranıyor..."]
    for f in range(n):
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        header(d, "NÖBETÇİ TEKNİSYEN HATTI DİNLİYOR")
        draw_scope(d, 40, 110, W - 80, 300, bits, int(period * f / n), bit_w=6)
        d.text((40, 420), "A", font=f_mono, fill=A)
        d.text((70, 420), "B", font=f_mono, fill=B)
        d.text((110, 420), "19200 baud · 8E1", font=f_mono_s, fill=MUTED)
        k = int(len(lines) * f / n) + 1
        for i, ln in enumerate(lines[:k]):
            d.text((40, 470 + i * 34), ln, font=f_mono, fill=(207, 227, 215) if i == k - 1 else MUTED)
        yield img


def main():
    OUT.mkdir(exist_ok=True)
    catalog = json.loads((HERE / "data" / "catalog.json").read_text(encoding="utf-8"))
    only = set(sys.argv[1:])
    with tempfile.TemporaryDirectory() as tmp:
        for clip in catalog["clips"]:
            if only and clip["clip_id"] not in only:
                continue
            audio = Path(tmp) / f"{clip['clip_id']}.aiff"
            dur = tts(clip["script"], audio) + 0.8
            dest = OUT / f"{clip['clip_id']}.mp4"
            encode(render_clip(clip, dur), audio, dest)
            print(f"{dest.name:28s} {dur:5.1f} sn  {dest.stat().st_size / 1024:6.0f} KB")
        if not only or "WAIT_LOOP" in only:
            encode(render_wait(), None, OUT / "WAIT_LOOP.mp4")
            print(f"{'WAIT_LOOP.mp4':28s}   6.0 sn  {(OUT / 'WAIT_LOOP.mp4').stat().st_size / 1024:6.0f} KB")


if __name__ == "__main__":
    main()
