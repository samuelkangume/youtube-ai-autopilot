import os
import json
import asyncio
import random
import subprocess
import requests
import edge_tts
from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_KEY = os.environ[AQ.Ab8RN6IiOqKyAvaWqCVg9q1AIhtBMlDT8a0lvBhkgzV-CAvBGA]
PIXABAY_KEY = os.environ[59249460-ec766c6d673f3d105cda788bf]
CLIENT_ID = os.environ[1025325977458-0krv3p3k2atca2lts23at4n8mf053dqn.apps.googleusercontent.com]
CLIENT_SECRET = os.environ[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]
REFRESH_TOKEN = os.environ[1//04pGom3J-oNjeCgYIARAAGAQSSQF-L9IrcdfnMrMdePaoLunGKGc4oDxJQP1DLLA6x8ymtaXebBNM3ad9VGUH8o9WUThFeboEr0m5H8rJxoPrX2HAP94Sh2zCPRg]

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
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config={"response_mime_type": "application/json"}
    )
    return json.loads(response.text)

async def make_voiceover(text, output_file="voice.mp3"):
    communicate = edge_tts.Communicate(text, "en-US-AndrewNeural")
    await communicate.save(output_file)

def download_clips(query, count=5):
    url = f"https://pixabay.com{PIXABAY_KEY}&q={requests.utils.quote(query)}&per_page={count}&safesearch=true"
    data = requests.get(url, timeout=30).json()
    hits = data.get("hits", [])
    if not hits:
        url = f"https://pixabay.com{PIXABAY_KEY}&q=technology&per_page={count}"
        hits = requests.get(url, timeout=30).json().get("hits", [])
    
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
    creds = Credentials(
        token=None,
        refresh_token=REFRESH_TOKEN,
        token_uri="https://googleapis.com",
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
