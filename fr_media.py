import os
import json
import asyncio
import tempfile
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from story import build_script, translate_metadata, clean_tags
from media import make_audio, make_images, make_thumbnail, compile_video

STATE_FILE = "episode_state.json"


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"episode": 1, "used": []}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def get_youtube():
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN_22"],
        token_uri="https://googleapis.com",
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        scopes=[
            "https://googleapis.com",
            "https://googleapis.com",
        ],
    )
    return build("youtube", "v3", credentials=creds, static_discovery=False)


def main():
    state = load_state()
    ep = int(state.get("episode", 1))
    used = list(state.get("used", []))

    print(f"Building Episode {ep}...")
    premise, outline, scenes = build_script(ep, used)
    title = clean_tags(outline.get("title", f"What If Episode {ep}"))[:95]
    cast = outline.get("cast", "")

    selar = os.environ.get("SELAR_PRODUCT_LINK", "").strip()
    desc_lines = [
        outline.get("big_question", premise),
        "",
        f"Question for you: {outline.get('pin_question', 'What would you do?')}",
    ]
    if selar:
        desc_lines += ["", f"Get the story & bonus pack: {selar}"]
    description = clean_tags("\n".join(desc_lines))[:4800]

    localizations = translate_metadata(title, description)

    with tempfile.TemporaryDirectory() as out_dir:
        print("Generating voices...")
        audios = asyncio.run(make_audio(scenes, out_dir))
        print("Generating Cloudflare 3D scenes...")
        images, ref = make_images(scenes, cast, out_dir)
        thumb = make_thumbnail(outline, ref, images[0], out_dir)
        print("Rendering 3D video...")
        video_path = compile_video(images, audios, out_dir, scenes, final_mp4="episode.mp4")

        print("Uploading to YouTube...")
        youtube = get_youtube()
        body = {
            "snippet": {
                "title": title,
                "description": description,
                "categoryId": "24",
                "defaultLanguage": "en",
                "defaultAudioLanguage": "en",
            },
            "status": {
                "privacyStatus": os.environ.get("PRIVACY", "private"),
                "selfDeclaredMadeForKids": False,
            },
        }
        if localizations:
            body["localizations"] = localizations

        media = MediaFileUpload(video_path, mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
        req = youtube.videos().insert(
            part=",".join(body.keys()),
            body=body,
            media_body=media,
        )
        response = None
        while response is None:
            status, response = req.next_chunk()
            if status:
                print(f"Upload progress: {int(status.progress() * 100)}%")

        video_id = response["id"]
        print(f"Uploaded video ID: {video_id}")

        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(thumb, mimetype="image/jpeg"),
        ).execute()

    used.append(premise)
    save_state({"episode": ep + 1, "used": used[-50:]})
    print("Done!")


if __name__ == "__main__":
    main()
