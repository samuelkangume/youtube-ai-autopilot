{
  "episode": 1,
  "last_cliffhanger": "Léo découvre un secret caché dans le coffre de son père le jour de son mariage."
}
import os
import json
import google.generativeai as genai

genai.configure(api_key=os.environ["GEMINI_API_KEY"])
model = genai.GenerativeModel("gemini-3.5-flash-lite")

THEMES = [
    "Et si ta propre famille te chassait le jour de ton mariage sans savoir que tu possédais leur maison ?",
    "Et si ta fiancée te quittait pour ton meilleur ami juste avant que tu ne deviennes milliardaire ?",
    "Et si tu découvrais que tes parents avaient échangé ton identité avec celle de ton frère à la naissance ?",
    "Et si tu faisais semblant d'être pauvre pendant 5 ans pour tester qui t'aime vraiment dans ta famille ?",
    "Et si le sans-abri que tu as aidé sous la pluie était en réalité le père secret de ton patron ?"
]

LANGS = ["en", "es", "pt", "hi", "de", "it", "ar", "ja", "ko", "id", "ru", "tr"]


def build_script(ep, cliffhanger):
    hook = THEMES[(ep - 1) % len(THEMES)]
    acts = [
        ("Acte 1 (650 mots)", f"Commence par '{hook}' lié à: {cliffhanger}. Dis dans les 10 premières secondes: 'La réponse à la toute dernière minute va te glacer le sang.'"),
        ("Acte 2 (700 mots)", "Développe le dilemme familial ou amoureux avec des dialogues intenses entre Léo et les autres personnages."),
        ("Acte 3 (700 mots)", "Ajoute trois rebondissements inattendus qui compliquent la situation tout en gardant le suspense."),
        ("Acte 4 (700 mots)", "Révèle enfin la réponse choquante à la question du début dans les dernières minutes avec un retournement de karma."),
        ("Acte 5 (450 mots)", "Termine sur un nouveau mystère irrésistible pour que le spectateur revienne voir l'épisode suivant demain.")
    ]
    scenes = []
    ctx = f"Épisode {ep}. Précédent: {cliffhanger}"
    for title, inst in acts:
        prompt = (
            f"Scénariste viral YouTube français (style TOI). Contexte: {ctx}. Écris {title}. {inst} "
            "Découpe en 18-20 scènes courtes (35-45 mots). Alterne NARRATOR, MALE, FEMALE. "
            "Ajoute 'visual_en' en anglais pour chaque scène. "
            "Réponds UNIQUEMENT en tableau JSON valide: [{\"speaker\":\"NARRATOR\",\"text\":\"...\",\"visual_en\":\"...\"}]"
        )
        res = model.generate_content(prompt, generation_config={"response_mime_type": "application/json"})
        part = json.loads(res.text, strict=False)
        scenes.extend(part)
        ctx = f"Dernière scène: {part[-1]['text']}"

    t_prompt = f"Titre YouTube viral en français (max 60 caractères) commençant par 'Et si...' avec '(Épisode {ep})' sur: {hook}. Réponds juste le titre."
    video_title = model.generate_content(t_prompt).text.strip().replace('"', '')
    return video_title, scenes


def translate_metadata(title, desc):
    prompt = (
        f"Translate this French YouTube title and description into {json.dumps(LANGS)}. "
        f"Title: {title}\nDescription: {desc}\n"
        "Return ONLY valid JSON: {\"en\": {\"title\": \"...\", \"description\": \"...\"}}"
    )
    try:
        res = model.generate_content(prompt, generation_config={"response_mime_type": "application/json"})
        raw = json.loads(res.text, strict=False)
        return {k: {"title": v["title"][:95], "description": v["description"][:4500]} for k, v in raw.items() if "title" in v}
    except Exception:
        return {}
import os
import time
import urllib.parse
import requests
import subprocess
from PIL import Image, ImageDraw, ImageEnhance
import edge_tts

LOCK = (
    "3D Blender render style cartoon illustration, smooth glossy white stickman character "
    "with large expressive black eyes, wearing a bright red varsity jacket with white sleeves "
    "and black sneakers, Pixar-inspired soft global illumination, vibrant colors, 16:9 -- "
)


async def make_audio(scenes, out_dir):
    files = []
    for i, s in enumerate(scenes):
        voice = "fr-FR-DeniseNeural" if s.get("speaker") == "FEMALE" else "fr-FR-HenriNeural"
        rate = "+3%" if s.get("speaker") == "NARRATOR" else "+0%"
        path = os.path.join(out_dir, f"a_{i:03d}.mp3")
        await edge_tts.Communicate(s["text"], voice, rate=rate).save(path)
        files.append(path)
    return files


def make_images(scenes, out_dir):
    files = []
    for i, s in enumerate(scenes):
        q = urllib.parse.quote(LOCK + s.get("visual_en", "Leo standing in a city street"))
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
import os
import json
import asyncio
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from fr_story import build_script, translate_metadata
from fr_media import make_audio, make_images, make_thumbnail, compile_video

OUT_DIR = "build_fr"
STATE_FILE = "episode_state.json"
os.makedirs(OUT_DIR, exist_ok=True)


def upload_video(video_path, thumb_path, title, ep):
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN_22"],
        token_uri="https://googleapis.com",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
    )
    yt = build("youtube", "v3", credentials=creds)
    link = os.environ.get("SELAR_PRODUCT_LINK", "https://selar.co")

    desc = (
        f"📖 Découvre les secrets cachés de Léo et les 10 règles psychologiques pour protéger ton cœur et ta famille :\n"
        f"👉 Télécharge le guide complet ici : {link}\n\n"
        f"Bienvenue dans l'Épisode {ep} des histoires de Léo ! Reste jusqu'à la toute dernière minute...\n"
        f"🔔 Abonne-toi pour ne pas rater l'épisode de demain !\n\n"
        f"#histoire #animation #etsi #toi #francais #famille #amour"
    )
    locs = translate_metadata(title[:95], desc)

    body = {
        "snippet": {
            "title": title[:95],
            "description": desc,
            "tags": ["histoire", "et si", "animation 3d", "toi", "histoire vraie", "famille", "amour", "what if"],
            "categoryId": "24",
            "defaultLanguage": "fr",
            "defaultAudioLanguage": "fr"
        },
        "localizations": locs,
        "status": {
            "privacyStatus": "unlisted",
            "selfDeclaredMadeForKids": False
        }
    }

    req = yt.videos().insert(part="snippet,localizations,status", body=body, media_body=MediaFileUpload(video_path, chunksize=-1, resumable=True))
    res = req.execute()
    vid_id = res["id"]
    yt.thumbnails().set(videoId=vid_id, media_body=MediaFileUpload(thumb_path)).execute()
    print(f"Uploaded Episode {ep} ({len(locs)} languages): https://youtu.be{vid_id}")


if __name__ == "__main__":
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        state = json.load(f)
    ep = state["episode"]
    title, scenes = build_script(ep, state["last_cliffhanger"])
    audios = asyncio.run(make_audio(scenes, OUT_DIR))
    images = make_images(scenes, OUT_DIR)
    thumb = make_thumbnail(images[1], images[-3])
    video = compile_video(images, audios, OUT_DIR)
    upload_video(video, thumb, title, ep)

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"episode": ep + 1, "last_cliffhanger": scenes[-1]["text"]}, f, ensure_ascii=False, indent=2)
