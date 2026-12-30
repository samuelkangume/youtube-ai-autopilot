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
BOOKS_FILE = "books.json"
os.makedirs(OUT_DIR, exist_ok=True)

def pick_best_book(story_title):
    default_url = os.environ.get("SELAR_PRODUCT_LINK", "https://selar.co")
    if not os.path.exists(BOOKS_FILE):
        return "Leo's Complete Psychological & Mindset Guide", default_url
    with open(BOOKS_FILE, "r", encoding="utf-8") as f:
        books = json.load(f)
    if not books:
        return "Leo's Complete Psychological & Mindset Guide", default_url
    title_lower = story_title.lower()
    best_book = books[0]
    best_score = -1
    for book in books:
        keywords = [k.strip().lower() for k in book.get("topics", "").split(",") if k.strip()]
        score = sum(1 for kw in keywords if kw in title_lower)
        if score > best_score:
            best_score = score
            best_book = book
    return best_book["title"], best_book["url"]

def post_engagement_comment(yt, video_id, question_text):
    try:
        yt.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "topLevelComment": {
                        "snippet": {
                            "textOriginal": question_text
                        }
                    }
                }
            }
        ).execute()
        print(f"Posted engagement comment ready to pin: {question_text}")
    except Exception as e:
        print(f"Comment note (ensure youtube.force-ssl scope is enabled): {e}")

def upload_video(video_path, thumb_path, title, ep, pin_question):
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN_22"],
        token_uri="https://googleapis.com",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
    )
    yt = build("youtube", "v3", credentials=creds)
    book_title, book_url = pick_best_book(title)

    desc = (
        f"📖 Unlock {book_title} — 10 Psychological Rules to Protect Your Heart, Money & Dignity:\n"
        f"👉 Download the complete guide here: {book_url}\n\n"
        f"What if your own family had been secretly training you since birth without you knowing? Stay until the very last minute to see the shocking reveal!\n"
        f"🔔 Subscribe so you don't miss tomorrow's episode!\n\n"
        f"#whatif #toi #animation #3danimation #storytime #secrettraining #family #superhuman"
    )
    locs = translate_metadata(title[:95], desc)

    body = {
        "snippet": {
            "title": title[:95],
            "description": desc,
            "tags": ["what if", "toi", "3d animation", "storytime", "secret training", "grandma", "dad", "animated story"],
            "categoryId": "24",
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en"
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
    post_engagement_comment(yt, vid_id, pin_question)
    print(f"Uploaded Episode {ep} ({len(locs)} languages): https://youtu.be/{vid_id}")

if __name__ == "__main__":
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        state = json.load(f)
    ep = state["episode"]
    print(f"Starting Episode {ep}...")
    title, scenes, pin_question = build_script(ep, state["last_cliffhanger"])
    print(f"Generated {len(scenes)} scenes. Title: {title}")
    audios = asyncio.run(make_audio(scenes, OUT_DIR))
    images = make_images(scenes, OUT_DIR)
    thumb = make_thumbnail(images[1], images[-3])
    video = compile_video(images, audios, OUT_DIR, scenes=scenes)
    upload_video(video, thumb, title, ep, pin_question)

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(
            {"episode": ep + 1, "last_cliffhanger": scenes[-1]["text"]},
            f,
            ensure_ascii=False,
            indent=2
        )
