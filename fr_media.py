import os
import time
import urllib.parse
import requests
import subprocess
from PIL import Image, ImageDraw, ImageEnhance
import edge_tts

LOCK = (
    "3D Blender render style cartoon illustration, main character Leo is a smooth glossy white stickman "
    "with large expressive black eyes wearing a bright red varsity jacket with white sleeves and black sneakers, "
    "interacting with other colorful 3D stylized cartoon characters, Pixar-inspired soft global illumination, vibrant colors, 16:9 -- "
)

VOICE_MAP = {
    "NARRATOR": ("fr-FR-HenriNeural", "+3%"),
    "MALE": ("fr-FR-RemyMultilingualNeural", "+0%"),
    "MALE_2": ("fr-FR-AlainNeural", "-2%"),
    "FEMALE": ("fr-FR-DeniseNeural", "+0%"),
}


async def make_audio(scenes, out_dir):
    files = []
    for i, s in enumerate(scenes):
        voice, rate = VOICE_MAP.get(s.get("speaker"), ("fr-FR-HenriNeural", "+2%"))
        path = os.path.join(out_dir, f"a_{i:03d}.mp3")
        await edge_tts.Communicate(s["text"], voice, rate=rate).save(path)
        files.append(path)
    return files


def make_images(scenes, out_dir):
    files = []
    for i, s in enumerate(scenes):
        q = urllib.parse.quote(LOCK + s.get("visual_en", "Leo talking with another character in a city street"))
        url = f"https://pollinations.ai{q}?width=1280&height=720&nologo=true&seed={3000+i}"
        path = os.path.join(out_dir, f"i_{i:03d}.jpg")
        ok = False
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


def compile_video(images, audios, out_dir, final_mp4="episode_fr.mp4"):
    txt = os.path.join(out_dir, "list.txt")
    with open(txt, "w", encoding="utf-8") as f:
        for i, (img, aud) in enumerate(zip(images, audios)):
            seg = os.path.join(out_dir, f"s_{i:03d}.mp4")
            z = "min(zoom+0.0012,1.15)" if i % 2 == 0 else "max(1.15-0.0012*on,1.0)"
            subprocess.run([
                "ffmpeg", "-y", "-loop", "1", "-i", img, "-i", aud,
                "-vf", f"scale=1280:720,zoompan=z='{z}':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=24",
                "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
                "-c:a", "aac", "-b:a", "128k", "-shortest", seg
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            f.write(f"file 's_{i:03d}.mp4'\n")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", txt, "-c", "copy", final_mp4], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return final_mp4
