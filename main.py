import os
import json
import time
import asyncio
import random
import subprocess
import requests
import edge_tts
from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
PIXABAY_KEY = os.environ["PIXABAY_API_KEY"]
CLIENT_ID = os.environ["YOUTUBE_CLIENT_ID"]
CLIENT_SECRET = os.environ["YOUTUBE_CLIENT_SECRET"]
REFRESH_TOKEN = os.environ["YOUTUBE_REFRESH_TOKEN"]

TOPICS = [
    "How Small Businesses Replace Expensive Software With Free AI Agents",
    "Top 5 Free AI Workflow Automation Tools Saving 10 Hours a Week",
    "How AI Voice Receptionists Are Changing Local Service Businesses",
    "Automate Your Daily Computer Tasks With These Free AI Tools",
    "Why Solo Founders Are Using AI Agents Instead of Hiring Large Teams"
]

def generate_script():
    client = genai.Client(api_key=GEMINI_KEY)
    topic = random.choice(TOPICS)
    prompt = f"""
    Write a high-retention, faceless YouTube video script (around 450 words, ~3 minutes) on: "{topic}".
    Target US business owners and tech enthusiasts. Keep sentences punchy, clear, and engaging.
    Return ONLY valid JSON with keys: "title", "description", "tags" (list of 8 strings), "search_query" (2-word tech visual keyword like "artificial intelligence" or "computer coding"), and "narration" (plain spoken text only, no stage directions or asterisks).
    """
    for attempt in range(6):
        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config={"response_mime_type": "application/json"}
            )
            return json.loads(response.text)
        except Exception as e:
            if attempt == 5:
                raise
            print(f"Server busy, retrying in 20s... ({e})")
            time.sleep(20)

async def make_voiceover(text, output_file="voice.mp3"):
    communicate = edge_tts.Communicate(text, "en-US-AndrewNeural")
    await communicate.save(output_file)

def download_clips(query, count=5):
    pixabay_endpoint = "https://" + "pixabay.com" + "/api/videos/"
    params = {"key": PIXABAY_KEY, "q": query, "per_page": count, "safesearch": "true"}
    data = requests.get(pixabay_endpoint, params=params, timeout=30).json()
    hits = data.get("hits", [])
    if not hits:
        params["q"] = "technology"
        hits = requests.get(pixabay_endpoint, params=params, timeout=30).json().get("hits", [])

    files = []
    for idx, hit in enumerate(hits[:count]):
        video_url = hit["videos"]["medium"]["url"]
        fname = f"clip_{idx}.mp4"
        with open(fname, "wb") as f:
            f.write(requests.get(video_url, timeout=60).content)
        files.append(fname)
    return files

def build_video(clip_files, audio_file="voice.mp3", output_file="final_video.mp4"):
    with open("clips.txt", "w") as f:
        for _ in range(6):
            for c in clip_files:
                f.write(f"file '{c}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
        "-i", audio_file, "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=30",
        "-c:a", "aac", "-b:a", "192k", "-shortest", output_file
    ], check=True)

def upload_to_youtube(video_file, meta):
    google_token_url = "https://" + "oauth2" + ".googleapis.com" + "/token"
    creds = Credentials(
        token=None,
        refresh_token=REFRESH_TOKEN,
        token_uri=google_token_url,
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET
    )
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": meta["title"][:95],
            "description": meta["description"] + "\n\n#AI #Automation #TechTools",
            "tags": meta["tags"],
            "categoryId": "28"
        },
        "status": {
            "privacyStatus": "unlisted",
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload(video_file, chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    print("Uploaded Video ID:", response["id"])

if __name__ == "__main__":
    meta = generate_script()
    asyncio.run(make_voiceover(meta["narration"]))
    clips = download_clips(meta.get("search_query", "artificial intelligence"))
    build_video(clips)
    upload_to_youtube("final_video.mp4", meta)

