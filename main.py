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
from google.genai import types
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
CLIENT_ID = os.environ["YOUTUBE_CLIENT_ID"]
CLIENT_SECRET = os.environ["YOUTUBE_CLIENT_SECRET"]
REFRESH_TOKEN = os.environ["YOUTUBE_REFRESH_TOKEN"]

HIGH_RPM_TOPICS = [
    "How to Automate Your Entire Business Workflow With Make and AI Agents (Complete Guide)",
    "Hermes Agent on Telegram: Set It Up in 10 Minutes (Full Walkthrough)",
    "Top 7 Free AI Automation Tools Replacing $1,000/Month Software",
    "How to Host AI Agents 24/7 on a Cheap Cloud VPS (Step-by-Step)",
    "9 AI Agent Skills & Plugins Saving Solo Founders 15 Hours Every Week",
    "Build an AI Voice Receptionist That Books Clients Automatically",
    "How to Find Viral High-RPM YouTube Niches Using AI & vidIQ",
    "AI Workflow Automation vs Hiring a Virtual Assistant: Full Cost Breakdown"
]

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

def generate_script():
    client = genai.Client(api_key=GEMINI_KEY)
    topic = random.choice(HIGH_RPM_TOPICS)
    prompt = f"""
    You are scripting an engaging, high-retention 8-minute faceless YouTube tutorial for US business owners on: "{topic}".
    Structure it into 5 clear chapters with curiosity hooks between chapters so viewers watch until the end:
    1. HOOK (0:00-0:30): Promise the exact time/money saved and tease a bonus tip in Step 4.
    2. WHY THIS MATTERS NOW (0:30-1:30): Explain the problem and how AI solves it.
    3. STEP-BY-STEP SETUP (1:30-6:30): Walk through 4 detailed, practical steps in simple spoken English.
    4. COMMON MISTAKES & PRO TIP (6:30-7:30): Share the bonus tip teased in the intro.
    5. AFFILIATE & SUBSCRIBE CTA (7:30-8:00): Tell viewers to grab the setup links pinned in the description below and subscribe for weekly tutorials.

    Target ~1,200 words so the video runs 8+ minutes.
    Return ONLY valid JSON with keys:
    - "title": SEO title under 68 chars with tool name in first 40 chars
    - "thumb_text": 3 to 4 bold uppercase words for the thumbnail
    - "description": detailed summary with timestamps
    - "tags": list of 10 high-RPM tags
    - "scene_prompts": list of 12 vivid, futuristic 3D/UI tech image descriptions matching each part of the script (no text inside images)
    - "narration": plain spoken script ONLY (no markdown, no brackets, no asterisks)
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
def generate_animated_scenes(scene_prompts):
    client = genai.Client(api_key=GEMINI_KEY)
    animated_clips = list(sorted(glob.glob("my_clips/*.mp4") + glob.glob("*.mp4")))

    for idx, p in enumerate(scene_prompts[:12]):
        img_path = f"scene_{idx}.jpg"
        vid_path = f"anim_{idx}.mp4"
        saved = False

        try:
            res = client.models.generate_images(
                model="imagen-3.0-generate-002",
                prompt=f"Futuristic clean tech dashboard and AI workflow visualization, {p}, cinematic dark blue and cyan lighting, 4k digital art, no text",
                config=types.GenerateImagesConfig(number_of_images=1, aspect_ratio="16:9")
            )
            for gen_img in res.generated_images:
                gen_img.image.save(img_path)
                saved = True
        except Exception as e:
            print(f"Imagen fallback for scene {idx}: {e}")
            poll_url = "https://" + "image.pollinations.ai" + "/prompt/" + requests.utils.quote(p + " futuristic AI dashboard dark blue cyan lighting 4k no text") + "?width=1280&height=720&nologo=true"
            r = requests.get(poll_url, timeout=45)
            if r.status_code == 200:
                with open(img_path, "wb") as f:
                    f.write(r.content)
                saved = True

        if saved and os.path.exists(img_path):
            subprocess.run([
                "ffmpeg", "-y", "-loop", "1", "-i", img_path,
                "-vf", "scale=1600:900,zoompan=z='min(zoom+0.0008,1.18)':d=300:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720,fps=30",
                "-t", "10", "-c:v", "libx264", "-pix_fmt", "yuv420p", vid_path
            ], check=True)
            animated_clips.append(vid_path)

    return animated_clips

def create_thumbnail(thumb_text, output_img="thumb.jpg"):
    bg_path = "scene_0.jpg" if os.path.exists("scene_0.jpg") else None
    if bg_path:
        img = Image.open(bg_path).convert("RGB").resize((1280, 720))
        overlay = Image.new("RGBA", (1280, 720), (8, 12, 24, 155))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    else:
        img = Image.new("RGB", (1280, 720), color=(10, 15, 30))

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

def build_video(clip_files, audio_file="voice.mp3", srt_file="subs.srt", output_file="final_video.mp4"):
    with open("clips.txt", "w", encoding="utf-8") as f:
        for _ in range(5):
            for c in clip_files:
                f.write(f"file '{c}'\n")

    has_subs = os.path.exists(srt_file) and os.path.getsize(srt_file) > 10
    if has_subs:
        vf_filter = f"scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=30,subtitles={srt_file}:force_style=FontSize=22\\,PrimaryColour=&H0000FFFF\\,Outline=2\\,MarginV=35"
    else:
        vf_filter = "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=30"

    music_files = sorted(glob.glob("music/*.mp3") + glob.glob("*.mp3"))
    bg_tracks = [m for m in music_files if m != audio_file]
    if bg_tracks:
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
            "-i", audio_file, "-stream_loop", "-1", "-i", bg_tracks[0],
            "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.12[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-vf", vf_filter, "-c:a", "aac", "-b:a", "192k", "-shortest", output_file
        ], check=True)
    else:
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
            "-i", audio_file, "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-vf", vf_filter, "-c:a", "aac", "-b:a", "192k", "-shortest", output_file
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
        print("Thumbnail skipped (verify phone number in YouTube Studio first):", e)

if __name__ == "__main__":
    meta = generate_script()
    asyncio.run(make_voiceover_and_subs(meta["narration"]))
    clips = generate_animated_scenes(meta.get("scene_prompts", ["AI workflow automation dashboard"] * 10))
    create_thumbnail(meta.get("thumb_text", "AI AGENT SETUP"))
    build_video(clips)
    upload_to_youtube("final_video.mp4", "thumb.jpg", meta)
