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
BOOK_EVERY_N = max(1, int(os.environ.get("BOOK_EVERY_N_EPISODES", "3")))
UPDATE_BIO = os.environ.get("UPDATE_CHANNEL_BIO", "1") == "1"
os.makedirs(OUT_DIR, exist_ok=True)


def real_books():
    if not os.path.exists(BOOKS_FILE) or os.path.getsize(BOOKS_FILE) == 0:
        return []
    with open(BOOKS_FILE, encoding="utf-8") as f:
        raw = f.read().strip()
        books = json.loads(raw) if raw else []
    # a placeholder such as PASTE_YOUR_... must never reach viewers
    return [b for b in books if str(b.get("url", "")).startswith("https://")]


def book_line(title):
    books = real_books()
    if not books:
        link = os.environ.get("SELAR_PRODUCT_LINK", "")
        return f"\n\n📖 Get the full guide: {link}" if link else ""

    def score(b):
        return sum(k.strip().lower() in title.lower() for k in b.get("topics", "").split(",") if k.strip())
    best = max(books, key=score)
    return f"\n\n📖 {best['title']}: {best['url']}"


def maybe_make_book(ep):
    """Every BOOK_EVERY_N episodes (and on the very first one), also write and
    publish a new digital product, so the video always has a fresh link to show.
    Runs inside its own try/except: a failed book never stops the video."""
    if ep != 1 and (ep - 1) % BOOK_EVERY_N != 0:
        return
    try:
        print("Also writing and publishing a new digital product for this cycle...")
        import book_factory
        book_factory.main()
    except Exception as e:
        print("Book factory did not complete, the video will still upload:", e)


def update_channel_bio():
    """Put the newest real book link in the channel's About page.
    Needs the refresh token to have been granted the full
    'https://www.googleapis.com/auth/youtube' scope, which the upload-only
    scopes below do not include. Safe to fail: it only prints a message."""
    books = real_books()
    if not books:
        return
    title, url = books[-1]["title"], books[-1]["url"]
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_22"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/youtube"],
    )
    yt = build("youtube", "v3", credentials=creds)
    item = yt.channels().list(part="brandingSettings,id", mine=True).execute()["items"][0]
    desc = (item.get("brandingSettings", {}).get("channel", {}).get("description") or "")
    start, end = "\n\n[BOOK-LINK-START]\n", "\n[BOOK-LINK-END]"
    desc = desc.split(start)[0].rstrip() if start in desc else desc
    new_desc = f"{desc}{start}📖 {title}\n{url}{end}"
    yt.channels().update(part="brandingSettings",
                         body={"id": item["id"], "brandingSettings": {"channel": {"description": new_desc}}}).execute()
    print("Channel About page updated with the book link.")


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
    try:
        localizations = translate_metadata(title, short)
    except Exception as e:
        print("Metadata translation failed, uploading without localizations:", e)
        localizations = {}

    body = {
        "snippet": {
            "title": title,
            "description": short + book_line(title) + "\n\n#whatif #animation #storytime #family",
            "tags": ["what if", "animated story", "3d animation", "storytime", "family", "Kazi"],
            "categoryId": "24",
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False},
    }
    parts = "snippet,status"
    if localizations:
        body["localizations"] = localizations
        parts = "snippet,localizations,status"

    request = yt.videos().insert(
        part=parts,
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
    if os.path.exists(STATE_FILE) and os.path.getsize(STATE_FILE) > 0:
        with open(STATE_FILE, encoding="utf-8") as f:
            raw_state = f.read().strip()
            if raw_state:
                state.update(json.loads(raw_state))

    ep = state["episode"]
    maybe_make_book(ep)

    print(f"Starting episode {ep}...")
    premise, outline, scenes = build_script(ep, state["used"])
    print(f"Episode {ep}: {outline.get('title')} ({len(scenes)} scenes)")

    audios = asyncio.run(make_audio(scenes, OUT_DIR))
    images, ref = make_images(scenes, outline.get("cast", ""), OUT_DIR)
    thumb = make_thumbnail(outline, ref, images[0], OUT_DIR)
    video = compile_video(images, audios, OUT_DIR, scenes)
    upload(video, thumb, outline)

    if UPDATE_BIO:
        try:
            update_channel_bio()
        except Exception as e:
            print("Could not update the channel About page "
                  "(it likely needs a new YouTube sign-in with the full access scope):", e)

    state = {"episode": ep + 1, "used": state["used"] + [premise]}
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    print("Episode state saved.")
