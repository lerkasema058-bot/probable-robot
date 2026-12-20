#!/usr/bin/env python3
"""Assemble a tender family video: generated illustrations + Russian voiceover + music-box music."""
import math
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from imageio_ffmpeg import get_ffmpeg_exe

BASE = os.path.dirname(os.path.abspath(__file__))
SR = 44100
W, H = 1280, 720
FPS = 30

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

FFMPEG = get_ffmpeg_exe()


def midi_freq(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def decode_mp3(path):
    cmd = [FFMPEG, "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"]
    raw = subprocess.check_output(cmd)
    return np.frombuffer(raw, dtype=np.float32).copy()


# ---------------------------------------------------------------- scenes
SCENES = [
    dict(
        img="scene1_cover.jpg", seg="seg1.mp3", pre=2.0, post=1.2, zoom_in=True,
        subtitle="Привет, папа и братья! Это я — ваш будущий братик или сестрёнка ♥",
    ),
    dict(
        img="scene2_family.jpg", seg="seg2.mp3", pre=0.7, post=1.15, zoom_in=False,
        subtitle="Я пока ещё совсем маленький, но уже скоро приеду к вам домой. Ждите меня через 9 месяцев!",
    ),
    dict(
        img="scene3_growing.jpg", seg="seg3.mp3", pre=0.7, post=1.15, zoom_in=True,
        subtitle="Я уже расту, слушаю ваши голоса и чувствую, как сильно вы меня ждёте ♥",
    ),
    dict(
        img="scene4_mystery.jpg", seg="seg4.mp3", pre=0.7, post=1.15, zoom_in=False,
        subtitle="P.S. Мальчик я или девочка — пока секрет! Но обещаю быть классным: весёлым, добрым и очень-очень вашим!",
    ),
    dict(
        img="scene5_ending.jpg", seg="seg5.mp3", pre=0.7, post=3.4, zoom_in=True,
        subtitle="До встречи! Скоро увидимся. Люблю вас — заранее!",
    ),
]

for i, s in enumerate(SCENES):
    s["audio"] = decode_mp3(os.path.join(BASE, "audio", s["seg"]))
    s["dur_audio"] = len(s["audio"]) / SR
    s["dur"] = s["pre"] + s["dur_audio"] + s["post"]

t = 0.0
for s in SCENES:
    s["start"] = t
    s["voice_start"] = t + s["pre"]
    s["voice_end"] = s["voice_start"] + s["dur_audio"]
    t += s["dur"]
TOTAL = t
print(f"Total duration: {TOTAL:.1f}s")
for i, s in enumerate(SCENES, 1):
    print(f"  scene{i}: start={s['start']:.1f} voice={s['voice_start']:.1f}s dur={s['dur']:.1f} ({s['dur_audio']:.1f}s speech)")

# ---------------------------------------------------------------- music (music box + soft pad)
def make_music(total_dur):
    n = int(total_dur * SR)
    track = np.zeros(n, dtype=np.float64)
    # chord progressions (midi), gentle lullaby: C – Am – F – G
    chords = [
        [48, 52, 55, 60],   # C
        [45, 48, 52, 57],   # Am
        [41, 45, 48, 53],   # F (root lower)
        [43, 47, 50, 55],   # G
    ]
    chord_dur = 2.7
    step = chord_dur / 6.0
    note_len = int(1.9 * SR)
    tt = np.arange(note_len) / SR
    ci = 0
    pos = 0.0
    while pos < total_dur:
        chord = chords[ci % len(chords)]
        pattern = [chord[0] + 24, chord[1] + 24, chord[2] + 24, chord[3] + 24, chord[2] + 24, chord[1] + 24]
        for j, m in enumerate(pattern):
            start = int((pos + j * step) * SR)
            if start >= n:
                break
            f = midi_freq(m)
            env = np.exp(-2.6 * tt) * (1 - np.exp(-tt * 300))
            wave_note = env * (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(4 * np.pi * f * tt) + 0.12 * np.sin(6 * np.pi * f * tt))
            end = min(n, start + note_len)
            track[start:end] += 0.16 * wave_note[: end - start]
        # soft pad for the whole chord
        pad_len = int(chord_dur * SR)
        ptt = np.arange(pad_len) / SR
        pad_env = np.minimum(1.0, np.minimum(ptt / 0.5, (chord_dur - ptt) / 0.5))
        pad = np.zeros(pad_len)
        for m in chord:
            f = midi_freq(m - 12) if m > 44 else midi_freq(m)
            pad += np.sin(2 * np.pi * f * ptt) + 0.3 * np.sin(4 * np.pi * f * ptt)
        start = int(pos * SR)
        end = min(n, start + pad_len)
        if end > start:
            track[start:end] += 0.028 * pad_env[: end - start] * pad[: end - start]
        pos += chord_dur
        ci += 1
    # global fades
    fade_in = int(1.6 * SR)
    track[:fade_in] *= np.linspace(0, 1, fade_in)
    fade_out = int(3.5 * SR)
    if fade_out < n:
        track[-fade_out:] *= np.linspace(1, 0, fade_out)
    return track


def make_voice_track():
    n = int(TOTAL * SR)
    track = np.zeros(n, dtype=np.float64)
    for s in SCENES:
        a = s["audio"].astype(np.float64)
        # tiny fades at the edges of each phrase
        f = int(0.05 * SR)
        if len(a) > 2 * f:
            a[:f] *= np.linspace(0, 1, f)
            a[-f:] *= np.linspace(1, 0, f)
        start = int(s["voice_start"] * SR)
        end = min(n, start + len(a))
        track[start:end] += a[: end - start]
    return track


voice = make_voice_track()
music = make_music(TOTAL)
mix = voice * 1.05 + music * 0.60
peak = np.max(np.abs(mix))
if peak > 0.95:
    mix *= 0.95 / peak
print(f"Voice peak/RMS: {np.max(np.abs(voice)):.2f}/{np.sqrt(np.mean(voice**2)):.3f}  "
      f"Music peak/RMS: {np.max(np.abs(music)):.2f}/{np.sqrt(np.mean(music**2)):.3f}  Mix peak: {np.max(np.abs(mix)):.2f}")

wav_path = os.path.join(BASE, "audio", "mix.wav")
pcm = (mix * 32767).astype(np.int16)
stereo = np.stack([pcm, pcm], axis=1)
with wave.open(wav_path, "wb") as wf:
    wf.setnchannels(2)
    wf.setsampwidth(2)
    wf.setframerate(SR)
    wf.writeframes(stereo.tobytes())
print("Wrote", wav_path)

# ---------------------------------------------------------------- frames
def load_base_image(path):
    im = Image.open(path).convert("RGB")
    # cover-crop/resize to a slightly larger canvas for Ken Burns moves
    target_w, target_h = 1450, 816
    scale = max(target_w / im.width, target_h / im.height)
    nw, nh = int(im.width * scale + 0.5), int(im.height * scale + 0.5)
    im = im.resize((nw, nh), Image.LANCZOS)
    x = (nw - target_w) // 2
    y = (nh - target_h) // 2
    return im.crop((x, y, x + target_w, y + target_h))


BASE_IMAGES = [load_base_image(os.path.join(BASE, "images", s["img"])) for s in SCENES]

font_title = ImageFont.truetype(FONT_BOLD, 54)
font_final = ImageFont.truetype(FONT_BOLD, 50)
font_label = ImageFont.truetype(FONT_BOLD, 23)
font_final_sub = ImageFont.truetype(FONT_BOLD, 31)
font_sub = ImageFont.truetype(FONT_BOLD, 32)

# bottom gradient for subtitle readability
grad = Image.new("L", (1, H))
for y in range(H):
    grad.putpixel((0, y), int(150 * max(0.0, (y - H * 0.55) / (H * 0.45)) ** 1.5))
grad = grad.resize((W, H))
black_layer = Image.new("RGBA", (W, H), (60, 30, 10, 255))
black_layer.putalpha(grad)

cream = Image.new("RGBA", (W, H), (255, 244, 224, 255))


def heart_points(cx, cy, size):
    pts = []
    for k in range(28):
        th = 2 * math.pi * k / 28
        x = 16 * math.sin(th) ** 3
        y = -(13 * math.cos(th) - 5 * math.cos(2 * th) - 2 * math.cos(3 * th) - math.cos(4 * th))
        pts.append((cx + x * size / 34, cy + y * size / 34))
    return pts


# deterministic floating hearts per scene
rng = np.random.default_rng(7)
HEARTS = []
for si in range(len(SCENES)):
    hs = []
    for _ in range(15):
        hs.append(dict(
            x=float(rng.uniform(0.03, 0.97)), y=float(rng.uniform(0, 1)),
            speed=float(rng.uniform(9, 26)), size=float(rng.uniform(12, 30)),
            phase=float(rng.uniform(0, 6.28)),
            color=[(255, 150, 175), (255, 190, 150), (255, 255, 255), (255, 170, 200)][int(rng.integers(0, 4))],
        ))
    HEARTS.append(hs)


def wrap_text(draw, text, font, max_w):
    words = text.split()
    lines, cur = [], ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def fade_factor(local_t, dur, fade_in_at=0.35, fade_in_len=0.6, fade_out_len=0.6):
    a = 1.0
    if local_t < fade_in_at + fade_in_len:
        a *= max(0.0, min(1.0, (local_t - fade_in_at) / fade_in_len)) if local_t > fade_in_at else 0.0
    rem = dur - local_t
    if rem < fade_out_len:
        a *= max(0.0, rem / fade_out_len)
    return a


def draw_centered(draw, lines, font, center_y, alpha, fill=(255, 252, 245), shadow=(90, 45, 20)):
    line_h = font.size + 14
    total_h = line_h * len(lines)
    y = center_y - total_h / 2
    for ln in lines:
        w = draw.textlength(ln, font=font)
        x = (W - w) / 2
        sa = int(170 * alpha)
        draw.text((x + 3, y + 3), ln, font=font, fill=shadow + (sa,))
        draw.text((x, y), ln, font=font, fill=fill + (int(255 * alpha),))
        y += line_h


def draw_pill(draw, lines, font, alpha, bottom_y):
    line_h = font.size + 13
    pad_x, pad_y = 30, 18
    widths = [draw.textlength(ln, font=font) for ln in lines]
    bw = max(widths) + pad_x * 2
    bh = line_h * len(lines) + pad_y * 2 - 13
    x0 = (W - bw) / 2
    y0 = bottom_y - bh
    draw.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=28,
                           fill=(255, 250, 240, int(215 * alpha)),
                           outline=(255, 255, 255, int(160 * alpha)), width=2)
    y = y0 + pad_y
    for ln in lines:
        w = draw.textlength(ln, font=font)
        draw.text(((W - w) / 2, y), ln, font=font, fill=(92, 52, 28, int(255 * alpha)))
        y += line_h


def scene_at(t):
    for i, s in enumerate(SCENES):
        if s["start"] <= t < s["start"] + s["dur"]:
            return i, s, t - s["start"]
    return len(SCENES) - 1, SCENES[-1], SCENES[-1]["dur"] - 0.01


def render_frame(t):
    idx, s, local = scene_at(t)
    p = local / s["dur"]
    base = BASE_IMAGES[idx]
    # Ken Burns crop window
    z = (1.0 - 0.10 * p) if s["zoom_in"] else (0.90 + 0.10 * p)
    cw, ch = int(W * z * 1.13), int(H * z * 1.13)
    cx = base.width / 2 + (p - 0.5) * (36 if idx % 2 == 0 else -36)
    cy = base.height / 2 + (p - 0.5) * 14
    x0 = int(max(0, min(base.width - cw, cx - cw / 2)))
    y0 = int(max(0, min(base.height - ch, cy - ch / 2)))
    frame = base.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS).convert("RGBA")

    frame.alpha_composite(black_layer)

    # floating hearts
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for hpar in HEARTS[idx]:
        y = ((hpar["y"] * H - local * hpar["speed"]) % (H + 70)) - 35
        x = hpar["x"] * W + math.sin(local * 0.8 + hpar["phase"]) * 12
        a = int(110 * (0.55 + 0.45 * math.sin(local * 1.3 + hpar["phase"])))
        od.polygon(heart_points(x, y, hpar["size"]), fill=hpar["color"] + (max(25, a),))
    frame.alpha_composite(overlay)

    # text overlay
    text_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(text_layer)

    if idx == 0:
        a = fade_factor(local, s["dur"], fade_in_at=0.4, fade_in_len=1.0, fade_out_len=1.1)
        if a > 0.01:
            draw_centered(d, ["Письмо от будущего", "братика или сестрёнки"], font_title, 150, a)
    else:
        a = fade_factor(local, s["dur"], fade_in_at=0.25, fade_in_len=0.6, fade_out_len=0.7)
        if idx == 4:
            # label fades away before the final message appears
            out_at = s["voice_end"] - s["start"] + 0.3
            if local > out_at:
                a *= max(0.0, 1 - (local - out_at) / 0.6)
        if a > 0.01:
            lines = wrap_text(d, "Письмо от будущего братика или сестрёнки", font_label, W - 240)
            tw = max(d.textlength(ln, font=font_label) for ln in lines)
            lh = (font_label.size + 10) * len(lines)
            d.rounded_rectangle([(W - tw) / 2 - 22, 30 - lh / 2 - 10, (W + tw) / 2 + 22, 30 + lh / 2 + 10],
                                radius=20, fill=(255, 250, 240, int(185 * a)),
                                outline=(255, 255, 255, int(150 * a)), width=2)
            y = 30 - lh / 2
            for ln in lines:
                w = d.textlength(ln, font=font_label)
                d.text(((W - w) / 2, y), ln, font=font_label, fill=(120, 70, 38, int(255 * a)))
                y += font_label.size + 10

    # subtitle pill (appears with the voice)
    sub_rel = s["pre"] - 0.25
    sub_alpha = fade_factor(local - sub_rel, s["dur"] - sub_rel, fade_in_at=0.0, fade_in_len=0.55, fade_out_len=0.65)
    if idx == 4:
        out_at = s["voice_end"] - s["start"] + 0.4
        if local > out_at:
            sub_alpha *= max(0.0, 1 - (local - out_at) / 0.7)
    if sub_alpha > 0.01:
        lines = wrap_text(d, s["subtitle"], font_sub, W - 300)
        draw_pill(d, lines, font_sub, sub_alpha, H - 34)

    # final message on the last scene
    if idx == 4:
        show_at = s["dur_audio"] + s["pre"] + 0.7
        if local > show_at:
            fa = min(1.0, (local - show_at) / 0.9)
            draw_centered(d, ["Ждите меня через 9 месяцев!"], font_final, 140, fa)
            draw_centered(d, ["Ваш будущий братик или сестрёнка ♥"], font_final_sub, 212, fa * 0.98,
                          fill=(255, 250, 238))

    frame.alpha_composite(text_layer)

    # soft dip-to-cream transitions between scenes
    trans = 0.0
    if local < 0.55:
        trans = max(trans, 1 - local / 0.55)
    rem = s["dur"] - local
    if rem < 0.55:
        trans = max(trans, 1 - rem / 0.55)
    if trans > 0.01:
        solid = cream.copy()
        solid.putalpha(int(255 * min(1.0, trans)))
        frame.alpha_composite(solid)

    return frame.convert("RGB")


# ---------------------------------------------------------------- encode
out_path = os.path.join(BASE, "Pismo_ot_buduschego_malysha.mp4")
cmd = [
    FFMPEG, "-y",
    "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
    "-i", wav_path,
    "-map", "0:v", "-map", "1:a",
    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "19",
    "-c:a", "aac", "-b:a", "160k",
    "-movflags", "+faststart",
    "-shortest", out_path,
]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
n_frames = int(TOTAL * FPS)
try:
    for i in range(n_frames):
        frame = render_frame(i / FPS)
        proc.stdin.write(frame.tobytes())
        if i % 150 == 0:
            print(f"frame {i}/{n_frames}  t={i/FPS:.1f}s", flush=True)
    proc.stdin.close()
except BrokenPipeError:
    print("ffmpeg pipe broke", file=sys.stderr)
    raise
ret = proc.wait()
print("ffmpeg exit:", ret)
print("Output:", out_path, os.path.getsize(out_path) // 1024, "KB")
