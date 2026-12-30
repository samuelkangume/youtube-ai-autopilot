import os
import io
import time
import base64
import asyncio
import urllib.parse
import requests
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance
import edge_tts
from gtts import gTTS

LOCK = (
    "3D Blender render style cartoon illustration, main character Leo is a smooth glossy white stickman "
    "with large expressive black eyes wearing a bright red varsity jacket with white sleeves and black sneakers, "
    "interacting with other colorful 3D stylized cartoon characters, Pixar-inspired soft global illumination, vibrant colors, 16:9 widescreen -- "
)

VOICE_MAP = {
    "NARRATOR": ("fr-FR-HenriNeural", "+2%", "+0Hz"),
    "MALE": ("fr-FR-HenriNeural", "+0%", "-4Hz"),
    "MALE_2": ("fr-FR-AlainNeural", "-2%", "-6Hz"),
    "FEMALE": ("fr-FR-DeniseNeural", "+0%", "+2Hz"),
}

async def make_audio(scenes, out_dir):
    files = []
    for i, s in enumerate(scenes):
        voice, rate, pitch = VOICE_MAP.get(s.get("speaker"), ("fr-FR-HenriNeural", "+0%", "+0Hz"))
        path = os.path.join(out_dir, f"a_{i:03d}.mp3")
        saved = False
        for attempt in range(3):
            try:
                comm = edge_tts.Communicate(s["text"], voice, rate=rate, pitch=pitch)
                await comm.save(path)
                if os.path.exists(path) and os.path.getsize(path) > 500:
                    saved = True
                    break
            except Exception:
                await asyncio.sleep(2 * (attempt + 1))
        if not saved:
            gTTS(text=s["text"], lang="fr").save(path)
        await asyncio.sleep(0.35)
        files.append(path)
    return files

def generate_google_image(prompt_text, out_path):
    api_key = os.environ.get("GEMINI_API_KEY", "")
    url = f"https://googleapis.com{api_key}"
    payload = {
        "instances": [{"prompt": prompt_text}],
        "parameters": {"sampleCount": 1, "aspectRatio": "16:9"}
    }
    try:
        r = requests.post(url, json=payload, timeout=45)
        if r.status_code == 200:
            preds = r.json().get("predictions", [])
            if preds and "bytesBase64Encoded" in preds[0]:
                img_bytes = base64.b64decode(preds[0]["bytesBase64Encoded"])
                Image.open(io.BytesIO(img_bytes)).convert("RGB").resize((1280, 720)).save(out_path, quality=95)
                return True
    except Exception:
        pass
    return False

def make_images(scenes, out_dir):
    files = []
    for i, s in enumerate(scenes):
        full_prompt = LOCK + s.get("visual_en", "Leo talking with another character in a city street")
        path = os.path.join(out_dir, f"i_{i:03d}.jpg")
        ok = generate_google_image(full_prompt, path)
        if not ok:
            q = urllib.parse.quote(full_prompt)
            url = f"https://pollinations.ai{q}?width=1280&height=720&nologo=true&seed={3000+i}"
            for _ in range(3):
                try:
                    r = requests.get(url, timeout=60)
                    if r.status_code == 200 and len(r.content) > 5000:
                        with open(path, "wb") as f:
                            f.write(r.content)
                        ok = True
                        break
                except Exception:
                    time.sleep(2)
        if not ok:
            if files:
                Image.open(files[-1]).save(path)
            else:
                Image.new("RGB", (1280, 720), (30, 30, 45)).save(path)
        files.append(path)
    return files

def make_thumbnail(img_left, img_right, out_path="thumb_fr.jpg"):
    w, h = 1280, 720
    l = Image.open(img_left).resize((w, h)).crop((0, 0, w // 2, h))
    r = Image.open(img_right).resize((w, h)).crop((w // 2, 0, w, h))
    l = ImageEnhance.Contrast(Image.blend(l, Image.new("RGB", l.size, (160, 20, 40)), 0.32)).enhance(1.3)
    r = ImageEnhance.Color(Image.blend(r, Image.new("RGB", r.size, (255, 200, 30)), 0.22)).enhance(1.4)
    c = Image.new("RGB", (w, h))
    c.paste(l, (0, 0))
    c.paste(r, (w // 2, 0))
    d = ImageDraw.Draw(c)
    d.line([(w // 2, 0), (w // 2, h)], fill=(255, 255, 255), width=14)
    d.polygon([(590, 330), (650, 330), (650, 300), (710, 360), (650, 420), (650, 390), (590, 390)], fill=(255, 230, 0), outline=(0, 0, 0))
    c.save(out_path, quality=95)
    return out_path

def get_audio_envelopes(aud_path, fps=24):
    cmd = ["ffmpeg", "-i", aud_path, "-f", "s16le", "-ac", "1", "-ar", "16000", "-"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if len(samples) == 0:
        return [0.0]
    samples = np.abs(samples) / 32768.0
    step = max(1, 16000 // fps)
    envs = [float(np.mean(samples[j:j + step])) for j in range(0, len(samples), step)]
    peak = max(envs) if max(envs) > 0 else 1.0
    return [min(1.0, e / peak) for e in envs]

def compile_video(images, audios, out_dir, final_mp4="episode_fr.mp4", scenes=None):
    txt = os.path.join(out_dir, "list.txt")
    with open(txt, "w", encoding="utf-8") as f:
        for i, (img, aud) in enumerate(zip(images, audios)):
            seg = os.path.join(out_dir, f"s_{i:03d}.mp4")
            speaker = scenes[i].get("speaker", "NARRATOR") if scenes and i < len(scenes) else "MALE"

            if speaker == "NARRATOR":
                z = "min(zoom+0.0012,1.15)" if i % 2 == 0 else "max(1.15-0.0012*on,1.0)"
                vf = f"scale=1280:720,zoompan=z='{z}':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=24"
                subprocess.run([
                    "ffmpeg", "-y", "-loop", "1", "-i", img, "-i", aud,
                    "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
                    "-c:a", "aac", "-b:a", "128k", "-shortest", seg
                ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                envs = get_audio_envelopes(aud, fps=24)
                base_img = Image.open(img).convert("RGB").resize((1280, 720))
                ff_cmd = [
                    "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
                    "-s", "1280x720", "-pix_fmt", "rgb24", "-r", "24", "-i", "-",
                    "-i", aud, "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-shortest", seg
                ]
                proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
                for level in envs:
                    # Audio-synced scale pulse + vertical hop when speaking
                    scale = 1.0 + (0.045 * level)
                    nw, nh = int(1280 * scale), int(720 * scale)
                    zoomed = base_img.resize((nw, nh), Image.BILINEAR)
                    left = (nw - 1280) // 2
                    hop = int(14 * level)
                    top = min(nh - 720, max(0, ((nh - 720) // 2) + hop))
                    frame = zoomed.crop((left, top, left + 1280, top + 720))
                    proc.stdin.write(frame.tobytes())
                proc.stdin.close()
                proc.wait()

            f.write(f"file 's_{i:03d}.mp4'\n")

    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", txt, "-c", "copy", final_mp4], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return final_mp4
