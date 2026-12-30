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
        f"Bienvenue dans l'Épisode {ep} des histoires de Léo ! Reste jusqu'à la toute dernière minute pour découvrir la vérité...\n"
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

    req = yt.videos().insert(
        part="snippet,localizations,status",
        body=body,
        media_body=MediaFileUpload(video_path, chunksize=-1, resumable=True)
    )
    res = req.execute()
    vid_id = res["id"]
    yt.thumbnails().set(videoId=vid_id, media_body=MediaFileUpload(thumb_path)).execute()
    print(f"Uploaded Episode {ep} ({len(locs)} languages): https://youtu.be{vid_id}")

if __name__ == "__main__":
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        state = json.load(f)
    ep = state["episode"]
    print(f"Starting Episode {ep}...")
    title, scenes = build_script(ep, state["last_cliffhanger"])
    print(f"Generated {len(scenes)} scenes. Title: {title}")
    audios = asyncio.run(make_audio(scenes, OUT_DIR))
    images = make_images(scenes, OUT_DIR)
    thumb = make_thumbnail(images[1], images[-3])
    video = compile_video(images, audios, OUT_DIR, scenes=scenes)
    upload_video(video, thumb, title, ep)

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(
            {"episode": ep + 1, "last_cliffhanger": scenes[-1]["text"]},
            f,
            ensure_ascii=False,
            indent=2
        )
