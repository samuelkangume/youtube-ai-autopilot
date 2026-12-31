import os
import json
import asyncio
import traceback
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# Import your story and media helpers
try:
    from fr_story import generate_episode_script
    from fr_media import build_episode_video
except ImportError:
    from src.fr_story import generate_episode_script
    from src.fr_media import build_episode_video

STATE_FILE = Path("episode_state.json")
BOOKS_FILE = Path("books.json")
OUTPUT_VIDEO = Path("final_episode.mp4")

def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"episode": 1, "history": []}

def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")

def get_book_cta(topic_tags):
    if not BOOKS_FILE.exists():
        return ""
    try:
        books = json.loads(BOOKS_FILE.read_text(encoding="utf-8"))
        for item in books:
            keywords = [k.lower() for k in item.get("keywords", [])]
            if any(tag.lower() in keywords for tag in topic_tags):
                return f"\n\n📘 {item.get('title', 'Get the Full Guide')}: {item.get('url', '')}"
        if books:
            default_item = books[0]
            return f"\n\n📘 {default_item.get('title', 'Get the Full Guide')}: {default_item.get('url', '')}"
    except Exception:
        pass
    return ""

def get_youtube_service():
    client_id = os.environ.get("YT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YT_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YT_REFRESH_TOKEN_22", "").strip()

    if not all([client_id, client_secret, refresh_token]):
        raise RuntimeError(
            "Missing YouTube OAuth secrets! Check YT_CLIENT_ID, YT_CLIENT_SECRET, and YT_REFRESH_TOKEN_22 in GitHub Secrets."
        )

    # Full URLs are mandatory here so Google OAuth does not hit '/' and throw a 404
    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://googleapis.com",
        client_id=client_id,
        client_secret=client_secret,
        scopes=[
            "https://googleapis.com",
            "https://googleapis.com",
        ],
    )
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds, static_discovery=False)

def upload_video(youtube, video_path, episode_data, cta_text):
    title = episode_data.get("title", "What If You Kept A Secret From Your Family?")[:95]
    base_desc = episode_data.get("description", "")
    full_description = f"{base_desc}{cta_text}\n\n#WhatIf #Storytime #Animation".strip()
    tags = episode_data.get("tags", ["what if", "storytime", "animation", "3d story"])
    localizations = episode_data.get("localizations", {})

    body = {
        "snippet": {
            "title": title,
            "description": full_description,
            "tags": tags[:15],
            "categoryId": "24",  # Entertainment
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": "unlisted",
            "selfDeclaredMadeForKids": False,
        },
    }

    if localizations:
        body["localizations"] = localizations

    media = MediaFileUpload(str(video_path), chunksize=5 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(
        part="snippet,status" + (",localizations" if localizations else ""),
        body=body,
        media_body=media,
    )

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"Upload progress: {int(status.progress() * 100)}%")

    video_id = response["id"]
    print(f"Uploaded successfully! Video ID: {video_id}")

    # Post pinned/engagement comment
    pinned_question = episode_data.get("pinned_comment", "What would YOU have done in this situation? Comment below!")
    try:
        youtube.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "topLevelComment": {
                        "snippet": {"textOriginal": f"{pinned_question}{cta_text}"}
                    },
                }
            },
        ).execute()
        print("Engagement comment posted.")
    except Exception as comment_err:
        print(f"Warning: Could not post comment (non-fatal): {comment_err}")

    return video_id

def main():
    state = load_state()
    ep_num = state.get("episode", 1)
    print(f"=== Starting Episode {ep_num} ===")

    # 1. Generate script & localized metadata
    episode_data = generate_episode_script(ep_num, state.get("history", []))

    # 2. Build audio + 3D-style video
    if asyncio.iscoroutinefunction(build_episode_video):
        asyncio.run(build_episode_video(episode_data, str(OUTPUT_VIDEO)))
    else:
        build_episode_video(episode_data, str(OUTPUT_VIDEO))

    if not OUTPUT_VIDEO.exists():
        raise FileNotFoundError(f"Rendered video not found at {OUTPUT_VIDEO}")

    # 3. Authenticate & Upload to YouTube
    cta_text = get_book_cta(episode_data.get("tags", []))
    youtube = get_youtube_service()
    video_id = upload_video(youtube, OUTPUT_VIDEO, episode_data, cta_text)

    # 4. Update episode state for next run
    state["episode"] = ep_num + 1
    history = state.get("history", [])
    history.append(episode_data.get("title", f"Episode {ep_num}"))
    state["history"] = history[-20:]
    state["last_video_id"] = video_id
    save_state(state)
    print(f"=== Finished Episode {ep_num} ===")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("FATAL ERROR:")
        traceback.print_exc()
        raise
