import os
import glob
import json
import time
import asyncio
import random
import subprocess
import requests
import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
PIXABAY_KEY = os.environ["PIXABAY_API_KEY"]
CLIENT_ID = os.environ["YOUTUBE_CLIENT_ID"]
CLIENT_SECRET = os.environ["YOUTUBE_CLIENT_SECRET"]
REFRESH_TOKEN = os.environ["YOUTUBE_REFRESH_TOKEN"]
CHANNEL_NICHE = os.environ.get("CHANNEL_NICHE", "ai_automation")

NICHE_TOPICS = {
    # 1-7: High-RPM Finance, Business & Tech Niches
    "ai_automation": [
        "How to Automate Your Entire Business Workflow With Make and AI Agents",
        "Top 5 Free AI Automation Tools Replacing $1,000/Month Software",
        "Build an AI Voice Receptionist That Books Clients Automatically",
        "AI Workflow Automation vs Hiring a Virtual Assistant: Full Cost Breakdown"
    ],
    "personal_finance": [
        "The 50/30/20 Budget Rule Explained: How to Save Your First $10,000",
        "7 Silent Money Habits Keeping Middle-Class Earners Broke",
        "How to Build a 6-Month Emergency Fund Fast on an Average Salary",
        "High-Yield Savings Accounts vs Money Market Funds: Where to Park Cash"
    ],
    "stock_investing": [
        "Index Funds vs Individual Stocks: Which Builds Wealth Faster?",
        "How Dividend Snowball Investing Works (Step-by-Step Math)",
        "S&P 500 Dollar-Cost Averaging Explained for Complete Beginners",
        "5 Financial Ratios Every Investor Must Check Before Buying a Stock"
    ],
    "credit_and_debt": [
        "Debt Snowball vs Debt Avalanche: Fastest Way to Pay Off Debt",
        "How Credit Utilization Impacts Your Credit Score (And How to Fix It)",
        "5 Credit Card Mistakes Costing Beginners Thousands in Interest",
        "How to Negotiate Lower Interest Rates With Lenders Step-by-Step"
    ],
    "saas_side_hustles": [
        "How to Start a Faceless AI Automation Agency With Zero Upfront Cost",
        "Top 5 Micro-SaaS Ideas Solo Founders Can Launch in 30 Days",
        "How Affiliate Marketing Funnels Generate Passive Commissions 24/7",
        "Selling Digital Templates & Notion Systems Online: Full Roadmap"
    ],
    "real_estate": [
        "House Hacking Explained: How Beginners Live Free Using Rental Income",
        "REITs vs Physical Rental Properties: Best Real Estate Investment?",
        "5 Hidden Costs Every First-Time Rental Property Buyer Must Calculate",
        "How Airbnb Arbitrage Works Without Owning Property"
    ],
    "cybersecurity": [
        "7 Essential Steps to Protect Your Bank Accounts From Hackers",
        "How Password Managers Work and Why Reusing Passwords Is Dangerous",
        "VPNs Explained: What They Actually Hide and When You Need One",
        "How to Spot AI Phishing Scams Before Clicking Malicious Links"
    ],

    # 8-10: High-Viral Storytelling & Cartoon Niches (From Your Screenshots)
    "what_if_stories": [
        "What If You Earned $1 Every Second From Age 0 to Age 100?",
        "What If Everyone's Bank Balance Was Visible Above Their Head?",
        "What If You Had to Spend $10 Million in 24 Hours or Lose Everything?",
        "What If Sleep Was Optional and You Never Felt Tired Again?"
    ],
    "weird_history": [
        "7 Strange Foods Soldiers Actually Ate in the Trenches",
        "Weird Survival Rules Medieval Knights Had to Follow Every Day",
        "5 Bizarre Ancient Inventions That Were Ahead of Their Time",
        "What Daily Life Was Really Like Inside a Submarine Crew"
    ],
    "gaming_lore": [
        "Living an Entire Life From Age 0 to 100 Inside a Survival Game World",
        "What Happens When a Level 1 Character Refuses to Leave the Starter Village",
        "Surviving 100 Days in a Frozen Wasteland: Full Story Breakdown",
        "The Secret Backstory Behind Gaming's Most Famous Masked Soldiers"
    ]
}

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
    topics = NICHE_TOPICS.get(CHANNEL_NICHE, NICHE_TOPICS["ai_automation"])
    topic = random.choice(topics)

    meta_prompt = f"""
    Create YouTube metadata for a high-RPM tutorial on: "{topic}".
    Return ONLY valid JSON with keys:
    - "title": catchy SEO title under 65 chars with the main tool name in the first 40 chars
    - "short_title": punchy 45-char vertical Short title ending with #Shorts
    - "thumb_text": 3 bold uppercase words for the thumbnail
    - "thumb_query": 2-word tech background photo search term (e.g., "cyberpunk server" or "artificial intelligence")
    - "description": concise 3-sentence summary with timestamps (0:00 Intro, 0:45 Step-by-Step Setup, 4:30 Pro Tips & Links)
    - "tags": list of 10 high-RPM tags
    - "search_queries": list of 10 distinct 2-word visual search terms matching each step of a tutorial on this topic
    """
    meta = json.loads(call_gemini_with_retry(meta_prompt, as_json=True))

    script_prompt = f"""
    Write a complete, well-paced 5-minute spoken YouTube tutorial script (~750 words) titled: "{meta['title']}".
    Rules:
    - Start with a sharp 2-sentence hook promising the exact result within the first 15 seconds.
    - Explain 4 clear, practical steps in simple spoken English. Complete every single step fully.
    - Separate each step into its own paragraph.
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
def get_audio_duration(audio_file):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", audio_file
        ],
        capture_output=True, text=True, check=True
    )
    return float(result.stdout.strip())

def format_srt_time(seconds):
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"

async def synth_chunk_edge(text_chunk, out_mp3):
    voices = ["en-US-AndrewNeural", "en-US-BrianNeural", "en-US-GuyNeural", "en-US-ChristopherNeural"]
    for attempt in range(6):
        voice = voices[attempt % len(voices)]
        try:
            communicate = edge_tts.Communicate(text_chunk, voice)
            await communicate.save(out_mp3)
            if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 500:
                return True
        except Exception as e:
            print(f"Edge-TTS chunk retry {attempt+1} ({voice}): {e}")
            await asyncio.sleep(3 + attempt * 2)
    return False

async def make_voiceover_and_subs(text, audio_file="voice.mp3", srt_file="subs.srt"):
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    chunk_files = []
    srt_entries = []
    current_time = 0.0

    for idx, para in enumerate(paragraphs):
        chunk_mp3 = f"voice_part_{idx}.mp3"
        success = await synth_chunk_edge(para, chunk_mp3)
        if not success:
            print(f"Falling back to gTTS for chunk {idx}...")
            from gtts import gTTS
            tts = gTTS(text=para, lang="en", slow=False)
            tts.save(chunk_mp3)

        dur = get_audio_duration(chunk_mp3)
        sentences = [s.strip() for s in para.replace("?", ".").replace("!", ".").split(".") if s.strip()]
        if sentences:
            sec_per_sent = dur / len(sentences)
            for s_idx, sent in enumerate(sentences):
                start_t = current_time + s_idx * sec_per_sent
                end_t = start_t + sec_per_sent
                srt_entries.append(
                    f"{len(srt_entries)+1}\n{format_srt_time(start_t)} --> {format_srt_time(end_t)}\n{sent}\n"
                )
        current_time += dur
        chunk_files.append(chunk_mp3)
        await asyncio.sleep(1.2)

    with open("voice_list.txt", "w", encoding="utf-8") as f:
        for cf in chunk_files:
            f.write(f"file '{cf}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "voice_list.txt",
        "-c:a", "libmp3lame", "-q:a", "2", audio_file
    ], check=True)

    with open(srt_file, "w", encoding="utf-8") as f:
        f.write("\n".join(srt_entries))

CARTOON_NICHES = {"what_if_stories", "weird_history", "gaming_lore"}

def generate_cartoon_clips(search_queries):
    import urllib.parse
    cartoon_clips = []
    style_hint = "2d cartoon illustration, vibrant comic book art style, clean bold outlines, expressive characters, high contrast, YouTube thumbnail art, no text"

    for idx, query in enumerate(search_queries[:8]):
        prompt = urllib.parse.quote(f"{query}, {style_hint}")
        seed = random.randint(1, 999999)
        img_url = f"https://image.pollinations.ai/prompt/{prompt}?width=1280&height=720&seed={seed}&nologo=true"
        img_file = f"cartoon_{idx}.jpg"
        clip_file = f"cartoon_clip_{idx}.mp4"

        try:
            resp = requests.get(img_url, timeout=45)
            if resp.status_code == 200 and len(resp.content) > 5000:
                with open(img_file, "wb") as f:
                    f.write(resp.content)
                # Turn static 2D cartoon image into a smooth 5-second animated zoom clip
                subprocess.run([
                    "ffmpeg", "-y", "-loop", "1", "-i", img_file,
                    "-vf", "scale=1600:900,zoompan=z='min(zoom+0.0015,1.15)':d=150:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=30",
                    "-t", "5", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    clip_file
                ], check=True)
                cartoon_clips.append(clip_file)
        except Exception as e:
            print(f"Cartoon scene {idx} warning: {e}")

    return cartoon_clips

def gather_visuals(search_queries):
    if CHANNEL_NICHE in CARTOON_NICHES:
        print(f"Generating 2D cartoon visuals for {CHANNEL_NICHE}...")
        clips = generate_cartoon_clips(search_queries)
        if clips:
            return clips

    local_clips = sorted(glob.glob("my_clips/*.mp4"))
    pixabay_endpoint = "https://" + "pixabay.com" + "/api/videos/"
    downloaded = []

    for q_idx, query in enumerate(search_queries[:10]):
        params = {"key": PIXABAY_KEY, "q": query, "per_page": 3, "safesearch": "true"}
        try:
            hits = requests.get(pixabay_endpoint, params=params, timeout=30).json().get("hits", [])
            for idx, hit in enumerate(hits[:2]):
                video_url = hit["videos"]["medium"]["url"]
                fname = f"clip_{q_idx}_{idx}.mp4"
                with open(fname, "wb") as f:
                    f.write(requests.get(video_url, timeout=60).content)
                downloaded.append(fname)
        except Exception as e:
            print(f"Pixabay query '{query}' warning: {e}")

    return local_clips + downloaded

def create_thumbnail(thumb_text, thumb_query="artificial intelligence", output_img="thumb.jpg"):
    import urllib.parse
    img = None

    if CHANNEL_NICHE in CARTOON_NICHES:
        try:
            prompt = urllib.parse.quote(f"{thumb_query}, 2d cartoon YouTube thumbnail, dramatic expression, bright vibrant colors, bold comic outlines, no text")
            img_url = f"https://image.pollinations.ai/prompt/{prompt}?width=1280&height=720&seed={random.randint(1,999999)}&nologo=true"
            resp = requests.get(img_url, timeout=45)
            if resp.status_code == 200 and len(resp.content) > 5000:
                with open("thumb_bg.jpg", "wb") as f:
                    f.write(resp.content)
                img = Image.open("thumb_bg.jpg").convert("RGB").resize((1280, 720))
                img = ImageEnhance.Brightness(img).enhance(0.75)
                img = ImageEnhance.Contrast(img).enhance(1.2)
        except Exception as e:
            print("Cartoon thumbnail fallback:", e)
    else:
        try:
            img_api = "https://" + "pixabay.com" + "/api/"
            params = {"key": PIXABAY_KEY, "q": thumb_query, "image_type": "photo", "orientation": "horizontal", "per_page": 5}
            hits = requests.get(img_api, params=params, timeout=20).json().get("hits", [])
            if hits:
                bg_url = random.choice(hits)["largeImageURL"]
                with open("thumb_bg.jpg", "wb") as f:
                    f.write(requests.get(bg_url, timeout=20).content)
                img = Image.open("thumb_bg.jpg").convert("RGB").resize((1280, 720))
                img = ImageEnhance.Brightness(img).enhance(0.45)
                img = ImageEnhance.Contrast(img).enhance(1.25)
        except Exception as e:
            print("Thumbnail photo fallback:", e)

    if img is None:
        img = Image.new("RGB", (1280, 720), color=(10, 16, 34))

    draw = ImageDraw.Draw(img)
    badge_color = (255, 45, 85) if CHANNEL_NICHE not in CARTOON_NICHES else (255, 140, 0)
    badge_text = "2026 GUIDE" if CHANNEL_NICHE not in CARTOON_NICHES else "FULL STORY"
    draw.rectangle([25, 25, 1255, 695], outline=(0, 230, 255), width=12)
    draw.rectangle([60, 560, 420, 635], fill=badge_color)

    try:
        font_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 115)
        font_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 38)
    except Exception:
        font_big = ImageFont.load_default()
        font_badge = ImageFont.load_default()

    draw.text((85, 572), badge_text, fill=(255, 255, 255), font=font_badge)
    words = thumb_text.upper().split()
    lines = [" ".join(words[:2]), " ".join(words[2:4])] if len(words) > 2 else [" ".join(words)]
    y = 140
    for idx, line in enumerate(lines):
        fill_color = (255, 230, 0) if idx == 0 else (255, 255, 255)
        for dx in (-5, 0, 5):
            for dy in (-5, 0, 5):
                draw.text((85 + dx, y + dy), line, fill=(0, 0, 0), font=font_big)
        draw.text((85, y), line, fill=fill_color, font=font_big)
        y += 145

    img.save(output_img, quality=95)

def build_videos(clip_files, audio_file="voice.mp3", srt_file="subs.srt", output_file="final_video.mp4", short_file="short_video.mp4"):
    voice_duration = get_audio_duration(audio_file)

    trimmed_clips = []
    for i, c in enumerate(clip_files):
        trimmed_name = f"trim_{i}.mp4"
        try:
            subprocess.run([
                "ffmpeg", "-y", "-i", c, "-t", "5",
                "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=30",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-an",
                trimmed_name
            ], check=True)
            trimmed_clips.append(trimmed_name)
        except Exception as e:
            print(f"Skipping bad clip {c}: {e}")

    needed_clips = int(voice_duration // 5) + 2
    with open("clips.txt", "w", encoding="utf-8") as f:
        pool = []
        while len(pool) < needed_clips:
            batch = list(trimmed_clips)
            pool.extend(batch)
        for c in pool[:needed_clips]:
            f.write(f"file '{c}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"aevalsrc=0.03*sin(2*PI*110*t)+0.02*sin(2*PI*165*t)+0.015*sin(2*PI*220*t):d={voice_duration + 1}",
        "-af", "lowpass=f=400", "ambient_bg.mp3"
    ], check=True)

    has_subs = os.path.exists(srt_file) and os.path.getsize(srt_file) > 10
    vf_args = [
        "-vf",
        f"subtitles={srt_file}:force_style=FontSize=24\\,PrimaryColour=&H0000FFFF\\,Outline=2\\,MarginV=35"
    ] if has_subs else []

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
        "-i", audio_file, "-i", "ambient_bg.mp3",
        "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.22[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
        "-map", "0:v", "-map", "[aout]",
        *vf_args,
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "192k",
        "-t", str(voice_duration),
        output_file
    ], check=True)

    short_len = min(45.0, voice_duration)
    subprocess.run([
        "ffmpeg", "-y", "-i", output_file, "-t", str(short_len),
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "192k",
        short_file
    ], check=True)

def upload_to_youtube(video_file, thumb_file, meta, is_short=False):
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

    if is_short:
        title = meta.get("short_title", meta["title"][:55] + " #Shorts")[:95]
        full_description = f"Watch the full step-by-step tutorial on our channel!\n\n{affiliates}\n\n#Shorts #AIAutomation #AIAgents"
    else:
        title = meta["title"][:95]
        full_description = f"{meta['description']}\n\n{affiliates}\n\n🔔 Subscribe for weekly AI automation tutorials!\n#AIAutomation #MakeCom #AIAgents"

    body = {
        "snippet": {
            "title": title,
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
    print(f"Uploaded {'Short' if is_short else 'Main Video'} ID:", video_id)

    if not is_short and thumb_file and os.path.exists(thumb_file):
        try:
            youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(thumb_file)).execute()
            print("Custom thumbnail uploaded!")
        except Exception as e:
            print("Thumbnail note:", e)

if __name__ == "__main__":
    meta = generate_script()
    asyncio.run(make_voiceover_and_subs(meta["narration"]))
    clips = gather_visuals(meta.get("search_queries", ["artificial intelligence", "computer coding", "technology"]))
    create_thumbnail(meta.get("thumb_text", "AI AGENT SETUP"), meta.get("thumb_query", "artificial intelligence"))
    build_videos(clips)
    upload_to_youtube("final_video.mp4", "thumb.jpg", meta, is_short=False)
    upload_to_youtube("short_video.mp4", None, meta, is_short=True)
