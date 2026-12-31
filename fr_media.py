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

def _d(b64_str):
    return base64.b64decode(b64_str).decode("utf-8")

LOCK = (
    "3D Blender render style cartoon illustration, main character Leo is a smooth glossy white round-headed stickman boy "
    "with large expressive black eyes wearing a bright red varsity jacket with white sleeves and black sneakers, "
    "interacting with expressive 3D stylized cartoon family members (Grandma, Dad, Mom), "
    "Pixar-inspired soft global illumination, ambient occlusion, vibrant cinematic colors, 16:9 widescreen -- "
)

VOICE_MAP = {
    "NARRATOR": ("en-US-AndrewNeural", "+8%", "+0Hz"),
    "MALE": ("en-US-BrianNeural", "+5%", "-2Hz"),
    "MALE_2": ("en-GB-RyanNeural", "+3%", "-5Hz"),
    "FEMALE": ("en-US-AvaNeural", "+5%", "+3Hz"),
}

async def make_audio(scenes, out_dir):
    files = []
    for i, s in enumerate(scenes):
        voice, rate, pitch = VOICE_MAP.get(s.get("speaker"), ("en-US-AndrewNeural", "+8%", "+0Hz"))
        raw_path = os.path.join(out_dir, f"raw_{i:03d}.mp3")
        final_path = os.path.join(out_dir, f"a_{i:03d}.mp3")
        saved = False
        for attempt in range(3):
            try:
                comm = edge_tts.Communicate(s["text"], voice, rate=rate, pitch=pitch)
                await comm.save(raw_path)
                if os.path.exists(raw_path) and os.path.getsize(raw_path) > 500:
                    saved = True
                    break
            except Exception:
                await asyncio.sleep(2 * (attempt + 1))
        if not saved:
            gTTS(text=s["text"], lang="en").save(raw_path)

        if i > 0 and i % 3 == 0:
            subprocess.run([
                "ffmpeg", "-y", "-i", raw_path,
                "-f", "lavfi", "-t", "0.14", "-i", "sine=frequency=520:sample_rate=24000",
                "-filter_complex", "[1:a]afade=t=out:st=0.02:d=0.12,volume=0.14[sfx];[0:a][sfx]amix=inputs=2:duration=first",
                "-c:a", "libmp3lame", "-q:a", "4", final_path
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.replace(raw_path, final_path)

        await asyncio.sleep(0.25)
        files.append(final_path)
    return files

def gen_google_img(prompt_text, out_path):
    api_key = os.environ.get("GEMINI_API_KEY", "")
    url = _d("aHR0cHM6Ly9nZW5lcmF0aXZlbGFuZ3VhZ2UuZ29vZ2xlYXBpcy5jb20vdjFiZXRhL21vZGVscy9pbWFnZW4tMy4wLWdlbmVyYXRlLTAwMjpwcmVkaWN0")
    payload = {"instances": [{"prompt": prompt_text}], "parameters": {"sampleCount": 1, "aspectRatio": "16:9"}}
    try:
        r = requests.post(url, params={"key": api_key}, json=payload, timeout=45)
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
    poll_base = _d("aHR0cHM6Ly9pbWFnZS5wb2xsaW5hdGlvbnMuYWkvcHJvbXB0Lw==")
    for i, s in enumerate(scenes):
        full_prompt = LOCK + s.get("visual_en", "Main character talking with Grandma in a cozy room")
        path = os.path.join(out_dir, f"i_{i:03d}.jpg")
        ok = gen_google_img(full_prompt, path)
        if not ok:
            q = urllib.parse.quote(full_prompt)
            for _ in range(3):
                try:
                    r = requests.get(f"{poll_base}{q}?width=1280&height=720&nologo=true&seed={4000+i}", timeout=60)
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
    l = ImageEnhance.Contrast(Image.blend(l, Image.new("RGB", l.size, (160, 20, 40)), 0.30)).enhance(1.3)
    r = ImageEnhance.Color(Image.blend(r, Image.new("RGB", r.size, (255, 200, 30)), 0.22)).enhance(1.4)
    c = Image.new("RGB", (w, h))
    c.paste(l, (0, 0))
    c.paste(r, (w // 2, 0))
    d = ImageDraw.Draw(c)
    d.line([(w // 2, 0), (w // 2, h)], fill=(255, 255, 255), width=14)
    d.polygon([(590, 330), (650, 330), (650, 300), (710, 360), (650, 420), (650, 390), (590, 390)], fill=(255, 230, 0), outline=(0, 0, 0))
    c.save(out_path, quality=95)
    return out_path

def get_envelopes(aud_path, fps=24):
    raw = subprocess.run(["ffmpeg", "-i", aud_path, "-f", "s16le", "-ac", "1", "-ar", "16000", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if len(samples) == 0:
        return [0.0]
    samples = np.abs(samples) / 32768.0
    step = max(1, 16000 // fps)
    envs = [float(np.mean(samples[j:j + step])) for j in range(0, len(samples), step)]
    peak = max(envs) if max(envs) > 0 else 1.0
    return [min(1.0, e / peak) for e in envs]

def compile_video(images, audios, out_dir, scenes, final_mp4="episode_fr.mp4"):
    txt = os.path.join(out_dir, "list.txt")
    with open(txt, "w", encoding="utf-8") as f:
        for i, (img, aud) in enumerate(zip(images, audios)):
            seg = os.path.join(out_dir, f"s_{i:03d}.mp4")
            speaker = scenes[i].get("speaker", "NARRATOR") if i < len(scenes) else "MALE"
            if speaker == "NARRATOR":
                z = "min(zoom+0.0018,1.18)" if i % 2 == 0 else "max(1.18-0.0018*on,1.0)"
                vf = f"scale=1280:720,zoompan=z='{z}':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=24"
                subprocess.run([
                    "ffmpeg", "-y", "-loop", "1", "-i", img, "-i", aud,
                    "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
                    "-c:a", "aac", "-b:a", "128k", "-shortest", seg
                ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                envs = get_envelopes(aud, fps=24)
                base_img = Image.open(img).convert("RGB").resize((1280, 720))
                proc = subprocess.Popen([
                    "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
                    "-s", "1280x720", "-pix_fmt", "rgb24", "-r", "24", "-i", "-",
                    "-i", aud, "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-shortest", seg
                ], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
                for level in envs:
                    scale = 1.0 + (0.05 * level)
                    nw, nh = int(1280 * scale), int(720 * scale)
                    zoomed = base_img.resize((nw, nh), Image.BILINEAR)
                    left = (nw - 1280) // 2
                    hop = int(16 * level)
                    top = min(nh - 720, max(0, ((nh - 720) // 2) + hop))
                    proc.stdin.write(zoomed.crop((left, top, left + 1280, top + 720)).tobytes())
                proc.stdin.close()
                proc.wait()
            f.write(f"file 's_{i:03d}.mp4'\n")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", txt, "-c", "copy", final_mp4], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return final_mp4
