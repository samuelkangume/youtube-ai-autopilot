import os
import json
import asyncio
import urllib.parse
import requests
import subprocess
from PIL import Image, ImageDraw, ImageEnhance
import edge_tts
import google.generativeai as genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# 1. CONFIGURATION
genai.configure(api_key=os.environ["GEMINI_API_KEY"])
model = genai.GenerativeModel("gemini-3.5-flash-lite")


CHARACTER_LOCK = (
    "3D Blender render style cartoon illustration, smooth glossy white stickman character "
    "with large expressive black eyes, wearing a bright red varsity jacket with white sleeves "
    "and black sneakers, Pixar-inspired soft global illumination, ambient occlusion, "
    "vibrant cinematic colors, 16:9 widescreen -- "
)

NARRATOR_VOICE = "fr-FR-HenriNeural"
FEMALE_VOICE = "fr-FR-DeniseNeural"
OUTPUT_DIR = "build_fr_episode"
STATE_FILE = "episode_state.json"
os.makedirs(OUTPUT_DIR, exist_ok=True)


# 2. EPISODE TRACKER (SO EVERY VIDEO CONTINUES THE SERIES)
def get_next_episode():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            data = json.load(f)
    else:
        data = {"episode": 1, "last_cliffhanger": "Léo découvre un secret caché dans le coffre de son père le jour de son mariage."}
    return data


def save_episode_state(episode_num, next_cliffhanger):
    with open(STATE_FILE, "w") as f:
        json.dump({"episode": episode_num + 1, "last_cliffhanger": next_cliffhanger}, f, indent=2)


# 3. SERIALIZED 5-ACT FRENCH SCRIPT (~3,200 WORDS)
def generate_serialized_script(episode_num, last_cliffhanger):
    acts = [
        ("Acte 1: Accroche 30 secondes + Suite directe (650 mots)",
         f"Commence par une question choc 'Et si...' liée à ce mystère: {last_cliffhanger}. Promets la réponse à la toute dernière minute."),
        ("Acte 2: Le Dilemme Familial ou Amoureux (700 mots)",
         "Développe une tension émotionnelle forte autour de l'amour, la famille ou l'argent avec des dialogues intenses."),
        ("Acte 3: Trois Rebonds Inattendus (700 mots)",
         "Ajoute trois obstacles qui compliquent la situation de Léo tout en gardant le suspense sur la question du début."),
        ("Acte 4: La Révélation Finale & Karma (700 mots)",
         "Donne enfin la réponse choquante à la question du début dans les dernières minutes avec un retournement émotionnel."),
        ("Acte 5: Cliffhanger pour l'Épisode Suivant (450 mots)",
         "Termine sur un nouveau mystère irrésistible pour que le spectateur revienne voir l'épisode suivant demain.")
    ]

    full_scenes = []
    context = f"Épisode {episode_num}. Résumé précédent: {last_cliffhanger}"

    for act_title, instruction in acts:
        prompt = f"""
        Tu es un scénariste viral YouTube en français (style TOI).
        Contexte: {context}
        Écris {act_title}. {instruction}
        
        RÈGLES STRICTES:
        - Découpe en 18 à 20 scènes courtes (35-45 mots par scène).
        - Alterne entre "NARRATOR", "MALE" (Léo), et "FEMALE".
        - Fournis une description visuelle en ANGLAIS pour chaque scène.
        - Réponds UNIQUEMENT en JSON valide:
        [{{"speaker": "NARRATOR", "text": "Texte français...", "visual_en": "Leo looking shocked in a modern living room"}}]
        """
        resp = model.generate_content(prompt)
        clean_json = resp.text.strip().removeprefix("```json").removesuffix("```").strip()
        scenes = json.loads(clean_json)
        full_scenes.extend(scenes)
        context = f"Dernière scène: {scenes[-1]['text']}"

    # Generate Viral French Title & Summary for next episode
    meta_prompt = f"Donne un titre YouTube viral en français (max 65 caractères) avec 'Et si...' et '(Épisode {episode_num})' basé sur: {full_scenes[0]['text']} -> {full_scenes[-1]['text']}. Réponds juste le titre."
    title = model.generate_content(meta_prompt).text.strip().replace('"', '')
    return title, full_scenes


# 4. DUAL-VOICE FRENCH AUDIO
async def generate_audio_clips(scenes):
    audio_files = []
    for i, scene in enumerate(scenes):
        voice = FEMALE_VOICE if scene["speaker"] == "FEMALE" else NARRATOR_VOICE
        rate = "+6%" if scene["speaker"] == "NARRATOR" else "+2%"
        out_path = os.path.join(OUTPUT_DIR, f"audio_{i:03d}.mp3")
        await edge_tts.Communicate(scene["text"], voice, rate=rate).save(out_path)
        audio_files.append(out_path)
    return audio_files


# 5. 3D STICKMAN IMAGES
def generate_3d_images(scenes):
    image_files = []
    for i, scene in enumerate(scenes):
        prompt = urllib.parse.quote(CHARACTER_LOCK + scene["visual_en"])
        url = f"https://pollinations.ai{prompt}?width=1280&height=720&nologo=true&seed={2000+i}"
        out_path = os.path.join(OUTPUT_DIR, f"img_{i:03d}.jpg")
        r = requests.get(url, timeout=60)
        with open(out_path, "wb") as f:
            f.write(r.content)
        image_files.append(out_path)
    return image_files


# 6. COLOR-SWAPPED SPLIT THUMBNAIL
def build_split_thumbnail(left_img_path, right_img_path, out_thumb="thumbnail_fr.jpg"):
    w, h = 1280, 720
    left = Image.open(left_img_path).resize((w, h)).crop((0, 0, w // 2, h))
    right = Image.open(right_img_path).resize((w, h)).crop((w // 2, 0, w, h))

    left = Image.blend(left, Image.new("RGB", left.size, (160, 20, 40)), 0.32)
    left = ImageEnhance.Contrast(left).enhance(1.3)

    right = Image.blend(right, Image.new("RGB", right.size, (255, 200, 30)), 0.22)
    right = ImageEnhance.Color(right).enhance(1.4)

    canvas = Image.new("RGB", (w, h))
    canvas.paste(left, (0, 0))
    canvas.paste(right, (w // 2, 0))

    draw = ImageDraw.Draw(canvas)
    draw.line([(w // 2, 0), (w // 2, h)], fill=(255, 255, 255), width=14)
    draw.polygon([(590, 330), (650, 330), (650, 300), (710, 360), (650, 420), (650, 390), (590, 390)],
                 fill=(255, 230, 0), outline=(0, 0, 0))
    canvas.save(out_thumb, quality=95)
    return out_thumb


# 7. FFMPEG MOTION COMPILER
def render_video(images, audios, final_output="episode_fr.mp4"):
    seg_list = os.path.join(OUTPUT_DIR, "segments.txt")
    with open(seg_list, "w") as f:
        for i, (img, aud) in enumerate(zip(images, audios)):
            seg_out = os.path.join(OUTPUT_DIR, f"seg_{i:03d}.mp4")
            zoom = "min(zoom+0.0012,1.15)" if i % 2 == 0 else "max(1.15-0.0012*on,1.0)"
            subprocess.run([
                "ffmpeg", "-y", "-loop", "1", "-i", img, "-i", aud,
                "-vf", f"scale=1280:720,zoompan=z='{zoom}':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=24",
                "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
                "-c:a", "aac", "-b:a", "128k", "-shortest", seg_out
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            f.write(f"file 'seg_{i:03d}.mp4'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", seg_list, "-c", "copy", final_output
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return final_output


# 8. YOUTUBE UPLOADER FOR CHANNEL 22
def upload_to_youtube(video_path, thumb_path, title, episode_num):
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN_22"],
        token_uri="https://googleapis.com",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
    )
    youtube = build("youtube", "v3", credentials=creds)
    product_link = os.environ.get("SELAR_PRODUCT_LINK", "https://selar.co")

    description = (
        f"📖 Découvre les secrets cachés de Léo et les 10 règles psychologiques pour protéger ton cœur et ta famille :\n"
        f"👉 Télécharge le guide complet ici : {product_link}\n\n"
        f"Bienvenue dans l'Épisode {episode_num} des histoires de Léo ! Reste jusqu'à la toute dernière minute pour découvrir la vérité...\n"
        f"🔔 Abonne-toi pour ne pas rater l'épisode de demain !\n\n"
        f"#histoire #animation #etsi #toi #francais #famille #amour"
    )

    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": ["histoire", "et si", "animation 3d", "toi", "histoire vraie", "famille", "amour"],
            "categoryId": "24",
            "defaultLanguage": "fr"
        },
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
    }

    media = MediaFileUpload(video_path, chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    video_id = response["id"]

    youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(thumb_path)).execute()
    print(f"Uploaded French Episode {episode_num}: https://youtu.be{video_id}")


if __name__ == "__main__":
    state = get_next_episode()
    ep = state["episode"]
    title, scenes = generate_serialized_script(ep, state["last_cliffhanger"])
    audios = asyncio.run(generate_audio_clips(scenes))
    images = generate_3d_images(scenes)
    thumb = build_split_thumbnail(images[1], images[-3])
    video = render_video(images, audios)
    upload_to_youtube(video, thumb, title, ep)
    save_episode_state(ep, scenes[-1]["text"])

