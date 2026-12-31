import os
import json
import asyncio
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from fr_story import build_script, translate_metadata, clean_tags
from fr_media import make_audio, make_images, make_thumbnail, compile_video

OUT_DIR = "build_fr"
STATE_FILE = "episode_state.json"
BOOKS_FILE = "books.json"
PRIVACY = os.environ.get("PRIVACY", "private")   # private, unlisted or public
os.makedirs(OUT_DIR, exist_ok=True)


def book_line(title):
    if os.path.exists(BOOKS_FILE):
        with open(BOOKS_FILE, encoding="utf-8") as f:
            books = json.load(f)
        # skip placeholder links such as PASTE_YOUR_..., they must never reach viewers
        books = [b for b in books if str(b.get("url", "")).startswith("https://")]
        if books:
            def score(b):
                return sum(k.strip().lower() in title.lower()
                           for k in b.get("topics", "").split(",") if k.strip())
            best = max(books, key=score)
            return f"\n\n📖 {best['title']}: {best['url']}"
    link = os.environ.get("SELAR_PRODUCT_LINK", "")
    return f"\n\n📖 Get the full guide: {link}" if link else ""


def upload(video, thumb, outline):
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_22"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/youtube.upload",
                "https://www.googleapis.com/auth/youtube.force-ssl"],
    )
    yt = build("youtube", "v3", credentials=creds)

    title = clean_tags(outline["title"])[:95]
    short = (f"{outline.get('big_question', '')} Watch to the end for the answer.\n\n"
             f"{outline.get('pin_question', '')}\n\n"
             "Animated fiction made with AI tools.")
    body = {
        "snippet": {
            "title": title,
            "description": short + book_line(title) + "\n\n#whatif #animation #storytime",
            "tags": ["what if", "animated story", "3d animation", "storytime", "Kazi"],
            "categoryId": "24",
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "localizations": translate_metadata(title, short),
        "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False},
    }
    request = yt.videos().insert(
        part="snippet,localizations,status",
        body=body,
        media_body=MediaFileUpload(video, chunksize=8 * 1024 * 1024, resumable=True),
    )
    response = None
    while response is None:
        _, response = request.next_chunk(num_retries=5)
    vid = response["id"]
    print(f"Uploaded ({PRIVACY}): https://youtu.be/{vid}")

    try:
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(thumb)).execute()
    except Exception as e:
        print("Thumbnail not set (is the channel phone-verified?):", e)

    if PRIVACY == "public":
        try:
            yt.commentThreads().insert(part="snippet", body={"snippet": {
                "videoId": vid,
                "topLevelComment": {"snippet": {"textOriginal": outline.get("pin_question", "")}}}}).execute()
            print("Comment posted. Pin it in YouTube Studio.")
        except Exception as e:
            print("Comment not posted:", e)


if __name__ == "__main__":
    state = {"episode": 1, "used": []}
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding="utf-8") as f:
            state.update(json.load(f))

    ep = state["episode"]
    print(f"Starting episode {ep}...")
    premise, outline, scenes = build_script(ep, state["used"])
    print(f"Episode {ep}: {outline.get('title')} ({len(scenes)} scenes)")

    audios = asyncio.run(make_audio(scenes, OUT_DIR))
    images, ref = make_images(scenes, outline.get("cast", ""), OUT_DIR)
    thumb = make_thumbnail(outline, ref, images[0], OUT_DIR)
    video = compile_video(images, audios, OUT_DIR, scenes)
    upload(video, thumb, outline)

    state = {"episode": ep + 1, "used": state["used"] + [premise]}
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    print("Episode state saved.")
