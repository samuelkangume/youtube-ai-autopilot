import os
import glob
import json
import time
import asyncio
import random
import subprocess
import requests
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
PIXABAY_KEY = os.environ["PIXABAY_API_KEY"]
CLIENT_ID = os.environ["YOUTUBE_CLIENT_ID"]
CLIENT_SECRET = os.environ["YOUTUBE_CLIENT_SECRET"]
REFRESH_TOKEN = os.environ["YOUTUBE_REFRESH_TOKEN"]

HIGH_RPM_TOPICS = [
    "How to Automate Your Entire Business Workflow With Make and AI Agents",
    "Hermes Agent on Telegram: Set It Up in 10 Minutes (Full Walkthrough)",
    "Top 5 Free AI Automation Tools Replacing $1,000/Month Software",
    "How to Host AI Agents 24/7 on a Cheap Cloud VPS (Step-by-Step)",
    "9 AI Agent Skills & Plugins Saving Solo Founders 15 Hours Every Week",
    "Build an AI Voice Receptionist That Books Clients Automatically",
    "How to Find Viral High-RPM YouTube Niches Using AI & vidIQ",
    "AI Workflow Automation vs Hiring a Virtual Assistant: Full Cost Breakdown"
]

def call_gemini_with_retry(prompt, as_json=False):
    client = genai.Client(api_key=GEMINI_KEY)
    config = {"response_mime_type": "application/json"} if as_json else {}
    for attempt in range(6):
        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config=config
            )
            return response.text
        except Exception as e:
            if attempt == 5:
                raise
            print(f"Server busy, retrying in 20s... ({e})")
            time.sleep(20)

def generate_script():
    topic = random.choice(HIGH_RPM_TOPICS)
    meta_prompt = f"""
    Create YouTube metadata for a high-RPM tutorial on: "{topic}".
    Return ONLY valid JSON with keys:
    - "title": catchy SEO title under 68 chars with the main tool name in the first 40 chars
    - "thumb_text": 3 to 4 bold uppercase words for the thumbnail
    - "description": concise 3-sentence summary with timestamps (0:00 Intro, 0:45 Step-by-Step Setup, 4:30 Pro Tips & Links)
    - "tags": list of 10 high-RPM tags
    - "search_queries": list of 3 distinct 2-word tech search terms (e.g., ["artificial intelligence", "computer coding", "data center"])
    """
    meta = json.loads(call_gemini_with_retry(meta_prompt, as_json=True))

    script_prompt = f"""
    Write a complete, well-paced 5-minute spoken YouTube tutorial script (~750 words) titled: "{meta['title']}".
    Rules:
    - Start with a sharp 2-sentence hook promising the exact result.
    - Explain 4 clear, practical steps in simple spoken English. Complete every single step fully.
    - End with a proper, complete conclusion summarizing the benefit, followed by 2 sentences reminding viewers to check the setup links pinned in the description below and subscribe for weekly AI automation guides.
    - Output ONLY plain spoken narration text (no titles, no markdown, no stage directions, no asterisks).
    """
    meta["narration"] = call_gemini_with_retry(script_prompt, as_json=False).strip()
    return meta

def load_affiliate_links():
    if os.path.exists("links.json"):
        with open("links.json", "r", encoding="utf-8") as f:
            links = json.load(f)
        lines = ["🔥 Tools, VPS & Automation Links Mentioned:"]
        for name, url in links.items():
                    lines.append(f"👉 {name}: {url}")
        lines.append("\nDisclosure: Some links above are affiliate links; I may earn a commission at no extra cost to you.")
        return "\n".join(lines)
    return ""


async def make_voiceover_and_subs(text, audio_file="voice.mp3", srt_file="subs.srt"):
    communicate = edge_tts.Communicate(text, "en-US-AndrewNeural")
    submaker = edge_tts.SubMaker()
    with open(audio_file, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                submaker.feed(chunk)
    with open(srt_file, "w", encoding="utf-8") as f:
        f.write(submaker.get_srt())


def gather_visuals(search_queries):
    local_clips = sorted(glob.glob("my_clips/*.mp4") + glob.glob("*.mp4"))
    pixabay_endpoint = "https://" + "pixabay.com" + "/api/videos/"
    downloaded = []

    for q_idx, query in enumerate(search_queries[:3]):
        params = {"key": PIXABAY_KEY, "q": query, "per_page": 6, "safesearch": "true"}
        try:
            hits = requests.get(pixabay_endpoint, params=params, timeout=30).json().get("hits", [])
            for idx, hit in enumerate(hits[:5]):
                video_url = hit["videos"]["medium"]["url"]
                fname = f"clip_{q_idx}_{idx}.mp4"
                with open(fname, "wb") as f:
                    f.write(requests.get(video_url, timeout=60).content)
                downloaded.append(fname)
        except Exception as e:
            print(f"Pixabay query '{query}' warning: {e}")

    return local_clips + downloaded

def create_thumbnail(thumb_text, output_img="thumb.jpg"):
    img = Image.new("RGB", (1280, 720), color=(10, 16, 34))
    draw = ImageDraw.Draw(img)
    draw.rectangle([25, 25, 1255, 695], outline=(0, 230, 255), width=10)
    draw.rectangle([60, 560, 520, 635], fill=(255, 45, 85))
    try:
        font_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 105)
        font_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 38)
    except Exception:
        font_big = ImageFont.load_default()
        font_badge = ImageFont.load_default()

    draw.text((85, 576), "FULL AI TUTORIAL", fill=(255, 255, 255), font=font_badge)
    words = thumb_text.upper().split()
    lines = [" ".join(words[:2]), " ".join(words[2:4])] if len(words) > 2 else [" ".join(words)]
    y = 160
    for line in lines:
        draw.text((85, y), line, fill=(255, 230, 0), font=font_big)
        y += 140
    img.save(output_img, quality=95)

def get_audio_duration(audio_file):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", audio_file
        ],
        capture_output=True, text=True, check=True
    )
    return float(result.stdout.strip())


def build_video(clip_files, audio_file="voice.mp3", srt_file="subs.srt", output_file="final_video.mp4"):
    voice_duration = get_audio_duration(audio_file)

    # Pre-trim each clip to a clean 5-second 1280x720 30fps segment so concat never stretches
    trimmed_clips = []
    for i, c in enumerate(clip_files):
        trimmed_name = f"trim_{i}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-i", c, "-t", "5",
            "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=30",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-an",
            trimmed_name
        ], check=True)
        trimmed_clips.append(trimmed_name)

    # Build enough 5-second clips to cover the exact voiceover length
    needed_clips = int(voice_duration // 5) + 2
    with open("clips.txt", "w", encoding="utf-8") as f:
        pool = []
        while len(pool) < needed_clips:
            batch = list(trimmed_clips)
            random.shuffle(batch)
            pool.extend(batch)
        for c in pool[:needed_clips]:
            f.write(f"file '{c}'\n")

    # Generate subtle futuristic ambient synth background track matching exact voice duration
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"aevalsrc=0.03*sin(2*PI*110*t)+0.02*sin(2*PI*165*t)+0.015*sin(2*PI*220*t):d={voice_duration + 1}",
        "-af", "lowpass=f=400", "ambient_bg.mp3"
    ], check=True)

    has_subs = os.path.exists(srt_file) and os.path.getsize(srt_file) > 10
    vf_args = [
        "-vf",
        f"subtitles={srt_file}:force_style=FontSize=22\\,PrimaryColour=&H0000FFFF\\,Outline=2\\,MarginV=35"
    ] if has_subs else []

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
        "-i", audio_file, "-i", "ambient_bg.mp3",
        "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.25[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
        "-map", "0:v", "-map", "[aout]",
        *vf_args,
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "192k",
        "-t", str(voice_duration),
        output_file
    ], check=True)


def upload_to_youtube(video_file, thumb_file, meta):
    google_token_url = "https://" + "oauth2" + ".googleapis.com" + "/token"
    creds = Credentials(
        token=None,
        refresh_token=REFRESH_TOKEN,
        token_uri=google_token_url,
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET
    )
    youtube = build("youtube", "v3", credentials=creds)
    affiliates = load_affiliate_links()
    full_description = f"{meta['description']}\n\n{affiliates}\n\n🔔 Subscribe for weekly AI automation tutorials!\n#AIAutomation #MakeCom #AIAgents"

    body = {
        "snippet": {
            "title": meta["title"][:95],
            "description": full_description,
            "tags": meta["tags"],
            "categoryId": "28"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload(video_file, chunksize=-1, resumable=True)
    response = youtube.videos().insert(part="snippet,status", body=body, media_body=media).execute()
    video_id = response["id"]
    print("Uploaded Public Video ID:", video_id)

    try:
        youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(thumb_file)).execute()
        print("Custom thumbnail uploaded!")
    except Exception as e:
        print("Thumbnail note:", e)

if __name__ == "__main__":
    meta = generate_script()
    asyncio.run(make_voiceover_and_subs(meta["narration"]))
    clips = gather_visuals(meta.get("search_queries", ["artificial intelligence", "computer coding", "technology"]))
    create_thumbnail(meta.get("thumb_text", "AI AGENT SETUP"))
    build_video(clips)
    upload_to_youtube("final_video.mp4", "thumb.jpg", meta)

