import os
import io
import math
import time
import random
import zlib
import base64
import asyncio
import subprocess

import requests
import edge_tts
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont

FPS = 24
FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
]
USE_GEMINI_IMAGES = os.environ.get("USE_GEMINI_IMAGES") == "1"   # "1" = paid Gemini, otherwise free Cloudflare
IMAGE_MODEL = os.environ.get("IMAGE_MODEL", "gemini-nano-banana-3")
CF_MODEL = "@cf/black-forest-labs/flux-1-schnell"
INTRO_SECONDS = 2.5
OUTRO_SECONDS = 3.0

SHOT_MIN, SHOT_MAX = 1.2, 1.9   # a new picture every 1.2 to 1.9 seconds
SHOT_FRAMES = [
    # (centre x, centre y, zoom at start, zoom at end)
    (0.50, 0.50, 1.00, 1.10),   # wide, slow push-in
    (0.35, 0.40, 1.25, 1.35),   # left medium
    (0.65, 0.40, 1.25, 1.35),   # right medium
    (0.50, 0.35, 1.55, 1.70),   # close-up on the face
    (0.30, 0.55, 1.40, 1.25),   # left pull-out
    (0.70, 0.55, 1.40, 1.25),   # right pull-out
]

STYLE = (
    "Original 3D animated film still, soft cinematic lighting, rich colours, expressive faces, no text. "
    "Hero Kazi: 15-year-old boy, warm brown skin, tall curly black hair puff, big bright eyes, "
    "turquoise hoodie with a yellow lightning patch, orange sneakers. Subject in the middle of the frame. "
)

VOICE_MAP = {
    "NARRATOR": ("en-US-AndrewNeural", "+8%", "+0Hz"),
    "MALE": ("en-US-BrianNeural", "+8%", "+2Hz"),
    "MALE_2": ("en-GB-RyanNeural", "+5%", "-5Hz"),
    "FEMALE": ("en-US-AvaNeural", "+7%", "+3Hz"),
}


def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode(errors="ignore")[-1500:])
    return p.stdout


def duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "csv=p=0", path]).strip())


def font(size):
    for p in FONT_PATHS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)


def cover(img, w, h):
    """Scale and centre-crop an image to exactly w x h without stretching it."""
    s = max(w / img.width, h / img.height)
    img = img.resize((math.ceil(img.width * s), math.ceil(img.height * s)), Image.BILINEAR)
    left, top = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((left, top, left + w, top + h))


async def make_audio(scenes, out_dir):
    files = []
    for i, s in enumerate(scenes):
        voice, rate, pitch = VOICE_MAP.get(s.get("speaker"), VOICE_MAP["NARRATOR"])
        raw = os.path.join(out_dir, f"raw_{i:03d}.mp3")
        final = os.path.join(out_dir, f"a_{i:03d}.wav")
        for attempt in range(3):
            try:
                await edge_tts.Communicate(s["text"], voice, rate=rate, pitch=pitch).save(raw)
                if os.path.getsize(raw) > 500:
                    break
            except Exception:
                await asyncio.sleep(3 * (attempt + 1))
        else:
            gTTS(text=s["text"], lang="en").save(raw)

        if s.get("emotion") == "shock" or s.get("caption"):   # short whoosh on key moments only
            run(["ffmpeg", "-y", "-i", raw, "-f", "lavfi", "-t", "0.35", "-i",
                 "anoisesrc=color=pink:sample_rate=48000",
                 "-filter_complex",
                 "[1:a]bandpass=f=900:w=700,afade=t=in:d=0.2,afade=t=out:st=0.2:d=0.15,volume=0.5[w];"
                 "[0:a]aresample=48000[v];[v][w]amix=inputs=2:duration=first:normalize=0,apad=pad_dur=0.12",
                 "-ac", "2", "-ar", "48000", final])
        else:
            run(["ffmpeg", "-y", "-i", raw, "-af", "apad=pad_dur=0.12", "-ac", "2", "-ar", "48000", final])
        files.append(final)
    return files


def cloudflare_image(prompt):
    """Free picture from Cloudflare Workers AI (FLUX.1 schnell). Returns a PIL image."""
    url = f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID']}/ai/run/{CF_MODEL}"
    r = requests.post(url, headers={"Authorization": f"Bearer {os.environ['CF_API_TOKEN']}"},
                      json={"prompt": prompt[:2000], "steps": 4}, timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"Cloudflare {r.status_code}: {r.text[:300]}")
    if r.headers.get("content-type", "").startswith("image/"):
        raw = r.content
    else:
        raw = base64.b64decode(r.json()["result"]["image"])
    return Image.open(io.BytesIO(raw)).convert("RGB")


_gclient = None


def gemini_image(prompt, reference=None):
    global _gclient
    from google import genai
    from google.genai import types
    if _gclient is None:
        _gclient = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    contents = [prompt]
    if reference:
        contents = [Image.open(reference), "Keep this hero's face and clothes exactly. " + prompt]
    res = _gclient.models.generate_content(
        model=IMAGE_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(aspect_ratio="16:9"),
        ),
    )
    for part in res.candidates[0].content.parts:
        if part.inline_data:
            return Image.open(io.BytesIO(part.inline_data.data)).convert("RGB")
    raise RuntimeError("no image returned")


def make_image(prompt, path, seed=4000, reference=None):
    for attempt in range(3):
        try:
            img = gemini_image(prompt, reference) if USE_GEMINI_IMAGES else cloudflare_image(prompt)
            img.save(path, quality=95)
            return True
        except Exception as e:
            msg = str(e).lower()
            print(f"image attempt {attempt + 1} failed: {type(e).__name__}: {str(e)[:200]}")
            if "allocation" in msg or "neuron" in msg or "quota" in msg:
                return False          # the free daily allowance is used up, stop trying
            time.sleep(10 * (attempt + 1))
    return False


def make_images(scenes, cast, out_dir):
    ref = None
    if USE_GEMINI_IMAGES:
        ref = os.path.join(out_dir, "hero.jpg")
        if not make_image(STYLE + "Full body portrait of Kazi, plain background.", ref):
            raise RuntimeError("Could not create the hero image. Check billing and the model name.")
    files, failed, last_good = [], 0, None
    for i, s in enumerate(scenes):
        path = os.path.join(out_dir, f"i_{i:03d}.jpg")
        prompt = (f"{STYLE}Scene: {s.get('visual') or s['text']}. "
                  f"Mood: {s.get('emotion') or 'calm'}. Other characters: {cast}")
        if make_image(prompt, path, 4000 + i, ref):
            last_good = path
        else:
            failed += 1
            if last_good is None or failed > len(scenes) * 0.4:
                raise RuntimeError("Too many pictures failed (free daily allowance used up?). "
                                   "Not uploading a video with repeated pictures.")
            Image.open(last_good).save(path)     # reuse the last picture, the camera still moves
        files.append(path)
    return files, ref


def big_text(img, text, size, y):
    d = ImageDraw.Draw(img)
    text = text.upper()
    f = font(size)
    while d.textlength(text, font=f) > img.width - 80 and size > 20:
        size -= 6
        f = font(size)
    x = (img.width - d.textlength(text, font=f)) / 2
    d.text((x, y), text, font=f, fill=(255, 230, 0),
           stroke_width=max(4, size // 12), stroke_fill=(0, 0, 0))


def make_thumbnail(outline, ref, fallback, out_dir):
    path = os.path.join(out_dir, "thumb.jpg")
    prompt = (f"{STYLE}YouTube thumbnail, extreme close-up of Kazi with a huge emotional reaction, "
              f"{outline.get('thumb_visual', 'dramatic moment')}, bright contrasting colours, empty space at the top.")
    if not make_image(prompt, path, 99, ref):
        Image.open(fallback).save(path)
    img = cover(Image.open(path).convert("RGB"), 1280, 720)
    big_text(img, outline.get("thumb_text", ""), 130, 30)
    img.save(path, quality=88)
    return path


def plan_shots(dur, seed):
    rnd = random.Random(seed)
    shots, t, last = [], 0.0, -1
    while t < dur - 1e-6:
        length = rnd.uniform(SHOT_MIN, SHOT_MAX)
        if dur - (t + length) < 0.8:          # avoid a tiny last shot
            length = dur - t
        choice = rnd.randrange(len(SHOT_FRAMES))
        if choice == last:
            choice = (choice + 1) % len(SHOT_FRAMES)
        last = choice
        shots.append((t, t + length, SHOT_FRAMES[choice]))
        t += length
    return shots


def frame_plan(dur, seed):
    total = int(round(dur * FPS))
    plan = [(int(round(s0 * FPS)), int(round(s1 * FPS)), params) for s0, s1, params in plan_shots(dur, seed)]
    f0, _, params = plan[-1]
    plan[-1] = (f0, total, params)
    return total, plan


def frames_for(base, dur, shake, seed, still=False):
    W, H = base.size
    total, plan = frame_plan(dur, seed)
    if still:                                  # title card and end card: one slow push-in, no cuts
        plan = [(0, total, (0.50, 0.45, 1.00, 1.12))]
    for f0, f1, (cx, cy, z0, z1) in plan:
        n = max(1, f1 - f0)
        for k in range(f0, f1):
            z = z0 + (z1 - z0) * (k - f0) / n
            cw = W / z
            ch = cw * 9 / 16                   # always a 16:9 window, so square pictures work too
            x = cx * W - cw / 2
            y = cy * H - ch / 2
            if shake and k < 12:
                x += 30 * math.sin(k * 2.5)
            x = min(max(0.0, x), W - cw)
            y = min(max(0.0, y), H - ch)
            box = (int(x), int(y), int(x + cw), int(y + ch))
            yield base.crop(box).resize((1280, 720), Image.BILINEAR)


def silent_wav(seconds, path):
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{seconds}", path])


def make_segment(image, audio, scene, seg, out_dir, still=False):
    dur = duration(audio)
    seed = zlib.crc32(os.path.basename(seg).encode())
    base = Image.open(image).convert("RGB")

    caption = None
    if scene.get("caption"):
        caption = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
        big_text(caption, scene["caption"], 100, 560)
    caption_frames = int(1.8 * FPS)

    proc = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1280x720", "-r", str(FPS), "-i", "-",
        "-i", audio,
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-t", f"{dur:.3f}", seg,
    ], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    for k, frame in enumerate(frames_for(base, dur, scene.get("emotion") == "shock", seed, still)):
        if caption is not None and k < caption_frames:
            frame = Image.alpha_composite(frame.convert("RGBA"), caption).convert("RGB")
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    err = proc.stderr.read()
    if proc.wait() != 0:
        raise RuntimeError(err.decode(errors="ignore")[-1500:])


def compile_video(images, audios, out_dir, scenes, final_mp4="episode.mp4"):
    parts = []   # (picture, sound, scene, still)
    thumb = os.path.join(out_dir, "thumb.jpg")
    if os.path.exists(thumb):                  # title card at the start, made from the thumbnail
        intro = os.path.join(out_dir, "intro.wav")
        silent_wav(INTRO_SECONDS, intro)
        parts.append((thumb, intro, {"emotion": "calm"}, True))
    parts += [(img, aud, scenes[i], False) for i, (img, aud) in enumerate(zip(images, audios))]
    if images:                                 # end card with a subscribe caption
        outro = os.path.join(out_dir, "outro.wav")
        silent_wav(OUTRO_SECONDS, outro)
        parts.append((images[-1], outro, {"caption": "SUBSCRIBE", "emotion": "calm"}, True))

    listing = os.path.join(out_dir, "list.txt")
    with open(listing, "w") as f:
        for n, (img, aud, scene, still) in enumerate(parts):
            seg = os.path.join(out_dir, f"s_{n:03d}.mp4")
            make_segment(img, aud, scene, seg, out_dir, still=still)
            f.write(f"file '{os.path.basename(seg)}'\n")
    joined = os.path.join(out_dir, "joined.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", joined])
    if os.path.exists("music.mp3"):            # optional: only use music you have the rights to
        run(["ffmpeg", "-y", "-i", joined, "-stream_loop", "-1", "-i", "music.mp3", "-filter_complex",
             "[1:a]volume=0.08[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
             "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", final_mp4])
    else:
        os.replace(joined, final_mp4)
    return final_mp4
