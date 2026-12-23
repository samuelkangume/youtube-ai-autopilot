import os
import re
import glob
import json
import time
import asyncio
import random
import urllib.parse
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
# Options: "auto", "3d_character", "stick_figure", "2d_cartoon", "real_figures", "cinematic"
CHANNEL_STYLE = os.environ.get("CHANNEL_STYLE", "auto")

NICHE_TOPICS = {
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
    ],
    "great_leaders_sports": [
        "How Elon Musk Schedules Every 5 Minutes of His Day to Run 6 Companies",
        "Cristiano Ronaldo's Exact Daily Routine That Keeps Him Peak at 40",
        "How Warren Buffett Reads 500 Pages a Day to Spot Billion-Dollar Deals",
        "Lionel Messi vs Cristiano Ronaldo: The Discipline Behind Two Legends"
    ]
}

STYLE_PROMPTS = {
    "3d_character": "3D Pixar clay toy render style, cute expressive stylized character, soft studio lighting, vibrant clean background, high detail, no text",
    "stick_figure": "Minimalist 2D black stick figure illustration on clean off-white paper background, bold expressive lines, subtle yellow highlight, no text",
    "2d_cartoon": "2D cartoon illustration, vibrant comic book art style, clean bold outlines, expressive characters, high contrast, YouTube art, no text",
    "cinematic": "Cinematic movie still, dramatic moody lighting, photorealistic 8k Unreal Engine 5 look, wide angle, no text",
    "real_figures": "Editorial documentary photography, dramatic lighting, ultra-realistic newsroom aesthetic, shallow depth of field, no text"
}

def resolve_style():
    if CHANNEL_STYLE != "auto":
        return CHANNEL_STYLE
    if CHANNEL_NICHE in {"what_if_stories", "weird_history", "gaming_lore"}:
        return "2d_cartoon"
    if CHANNEL_NICHE in {"personal_finance", "credit_and_debt"}:
        return "stick_figure"
    if CHANNEL_NICHE in {"ai_automation", "saas_side_hustles"}:
        return "3d_character"
    if CHANNEL_NICHE == "great_leaders_sports":
        return "real_figures"
    return "cinematic"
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
    Create viral, high-CTR YouTube metadata for: "{topic}" (Niche: {CHANNEL_NICHE}).
    Return ONLY valid JSON with keys:
    - "title": high-curiosity catchy title under 62 chars using power words (Secret, Mistake, Truth, Exposed, Exact)
    - "short_title": scroll-stopping 45-char vertical Short title ending with #Shorts
    - "thumb_text": 3 bold uppercase curiosity words for thumbnail (e.g. "STOP DOING THIS" or "THE $10K SECRET")
    - "thumb_query": 3-word vivid visual scene description for thumbnail background
    - "description": 3-sentence engaging summary with timestamps (0:00 Hook, 0:45 Key Breakdown, 4:30 Action Plan)
    - "tags": list of 12 high-RPM SEO tags
    - "search_queries": list of 16 distinct 3-word visual scene prompts matching every single beat of the story/tutorial
    """
    meta = json.loads(call_gemini_with_retry(meta_prompt, as_json=True))

    script_prompt = f"""
    Write a captivating, fast-paced 5-minute spoken YouTube script (~750 words) titled: "{meta['title']}".
    Rules:
    - Start with an irresistible 15-second pattern-interrupt hook (a shocking fact, bold question, or immediate promise) so viewers cannot scroll away.
    - Deliver 4 clear, high-value sections in punchy, conversational English. Keep sentences short and rhythmic.
    - Separate each section into its own paragraph.
    - End with a strong takeaway and 2 sentences inviting viewers to grab the free resources/links at the top of the description and subscribe.
    - Output ONLY plain spoken narration text (no titles, no markdown, no stage directions, no asterisks).
    """
    meta["narration"] = call_gemini_with_retry(script_prompt, as_json=False).strip()
    return meta

def load_affiliate_links():
    if os.path.exists("links.json"):
        with open("links.json", "r", encoding="utf-8") as f:
            links = json.load(f)
        niche_links = links.get(CHANNEL_NICHE, links) if isinstance(next(iter(links.values())), dict) else links
        lines = ["🔥 RECOMMENDED TOOLS & RESOURCES (Click Below):"]
        for name, url in niche_links.items():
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
            communicate = edge_tts.Communicate(text_chunk, voice, rate="+6%")
            await communicate.save(out_mp3)
            if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 500:
                return True
        except Exception as e:
            print(f"Edge-TTS chunk retry {attempt+1} ({voice}): {e}")
            await asyncio.sleep(3 + attempt * 2)
    return False

async def make_voiceover_and_subs(text, audio_file="voice.mp3", long_srt="subs_long.srt", short_srt="subs_short.srt"):
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    chunk_files = []
    long_entries = []
    short_entries = []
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
        sentences = [s.strip() for s in re.split(r'(?<=[.!?]) +', para) if s.strip()]
        if sentences:
            total_words = sum(len(s.split()) for s in sentences)
            for sent in sentences:
                sent_dur = dur * (len(sent.split()) / max(total_words, 1))
                long_entries.append(
                    f"{len(long_entries)+1}\n{format_srt_time(current_time)} --> {format_srt_time(current_time + sent_dur)}\n{sent}\n"
                )
                words = sent.split()
                word_chunks = [" ".join(words[i:i+3]).upper() for i in range(0, len(words), 3)]
                c_dur = sent_dur / max(len(word_chunks), 1)
                c_time = current_time
                for wc in word_chunks:
                    short_entries.append(
                        f"{len(short_entries)+1}\n{format_srt_time(c_time)} --> {format_srt_time(c_time + c_dur)}\n{wc}\n"
                    )
                    c_time += c_dur
                current_time += sent_dur
        else:
            current_time += dur

        chunk_files.append(chunk_mp3)
        await asyncio.sleep(1.0)

    with open("voice_list.txt", "w", encoding="utf-8") as f:
        for cf in chunk_files:
            f.write(f"file '{cf}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "voice_list.txt",
        "-c:a", "libmp3lame", "-q:a", "2", audio_file
    ], check=True)

    with open(long_srt, "w", encoding="utf-8") as f:
        f.write("\n".join(long_entries))
    with open(short_srt, "w", encoding="utf-8") as f:
        f.write("\n".join(short_entries))
                    
def generate_ai_clips(search_queries, style_key):
    clips = []
    style_hint = STYLE_PROMPTS.get(style_key, STYLE_PROMPTS["cinematic"])
    motions = [
        "scale=1600:900,zoompan=z='min(zoom+0.002,1.18)':d=105:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=30",
        "scale=1600:900,zoompan=z='if(lte(zoom,1.0),1.18,max(1.001,zoom-0.002))':d=105:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=30"
    ]

    for idx, query in enumerate(search_queries[:16]):
        prompt = urllib.parse.quote(f"{query}, {style_hint}")
        seed = random.randint(1, 999999)
        img_url = f"https://pollinations.ai{prompt}?width=1280&height=720&seed={seed}&nologo=true"
        img_file = f"scene_img_{idx}.jpg"
        clip_file = f"scene_clip_{idx}.mp4"

        try:
            resp = requests.get(img_url, timeout=45)
            if resp.status_code == 200 and len(resp.content) > 5000:
                with open(img_file, "wb") as f:
                    f.write(resp.content)
                motion_vf = motions[idx % len(motions)]
                subprocess.run([
                    "ffmpeg", "-y", "-loop", "1", "-i", img_file,
                    "-vf", motion_vf,
                    "-t", "3.5", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    clip_file
                ], check=True)
                clips.append(clip_file)
        except Exception as e:
            print(f"Scene {idx} warning: {e}")

    return clips

def gather_visuals(search_queries):
    style_key = resolve_style()
    local_clips = sorted(glob.glob("my_clips/*.mp4"))

    if style_key != "real_figures":
        print(f"Generating rapid-cut [{style_key}] visuals for {CHANNEL_NICHE}...")
        ai_clips = generate_ai_clips(search_queries, style_key)
        if len(ai_clips) >= 6:
            return local_clips + ai_clips

    pixabay_endpoint = "https://pixabay.com"
    downloaded = []
    for q_idx, query in enumerate(search_queries[:14]):
        params = {"key": PIXABAY_KEY, "q": query, "per_page": 2, "safesearch": "true"}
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

def get_background_music(voice_duration, out_music="bg_music.mp3"):
    try:
        local_music = glob.glob("music/*.mp3")
        if local_music:
            chosen = random.choice(local_music)
            subprocess.run([
                "ffmpeg", "-y", "-stream_loop", "-1", "-i", chosen,
                "-t", str(voice_duration + 1), "-c:a", "libmp3lame", "-q:a", "4", out_music
            ], check=True)
            return out_music
    except Exception as e:
        print("Local music fallback:", e)

    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"aevalsrc=0.025*sin(2*PI*130.81*t)+0.02*sin(2*PI*164.81*t)+0.015*sin(2*PI*196.00*t):d={voice_duration + 1}",
        "-af", "lowpass=f=380,aecho=0.8:0.88:60:0.4", out_music
    ], check=True)
    return out_music

def create_thumbnail(thumb_text, thumb_query="artificial intelligence", output_img="thumb.jpg"):
    style_key = resolve_style()
    img = None

    if style_key != "real_figures":
        try:
            style_hint = STYLE_PROMPTS.get(style_key, STYLE_PROMPTS["cinematic"])
            prompt = urllib.parse.quote(f"{thumb_query}, {style_hint}, dramatic expression, vibrant high contrast")
            img_url = f"https://pollinations.ai{prompt}?width=1280&height=720&seed={random.randint(1,999999)}&nologo=true"
            resp = requests.get(img_url, timeout=45)
            if resp.status_code == 200 and len(resp.content) > 5000:
                with open("thumb_bg.jpg", "wb") as f:
                    f.write(resp.content)
                img = Image.open("thumb_bg.jpg").convert("RGB").resize((1280, 720))
                img = ImageEnhance.Brightness(img).enhance(0.72)
                img = ImageEnhance.Contrast(img).enhance(1.25)
        except Exception as e:
            print("AI thumbnail fallback:", e)

    if img is None:
        try:
            img_api = "https://pixabay.com"
            params = {"key": PIXABAY_KEY, "q": thumb_query, "image_type": "photo", "orientation": "horizontal", "per_page": 5}
            hits = requests.get(img_api, params=params, timeout=20).json().get("hits", [])
            if hits:
                bg_url = random.choice(hits)["largeImageURL"]
                with open("thumb_bg.jpg", "wb") as f:
                    f.write(requests.get(bg_url, timeout=20).content)
                img = Image.open("thumb_bg.jpg").convert("RGB").resize((1280, 720))
                img = ImageEnhance.Brightness(img).enhance(0.50)
                img = ImageEnhance.Contrast(img).enhance(1.25)
        except Exception as e:
            print("Pixabay thumbnail fallback:", e)

    if img is None:
        img = Image.new("RGB", (1280, 720), color=(12, 18, 38))

    draw = ImageDraw.Draw(img)
    badge_color = (255, 45, 85) if style_key in {"cinematic", "real_figures"} else (255, 140, 0)
    badge_text = "MUST WATCH" if style_key in {"cinematic", "real_figures"} else "FULL STORY"
    draw.rectangle([25, 25, 1255, 695], outline=(255, 220, 0), width=10)
    draw.rectangle([60, 560, 420, 635], fill=badge_color)

    try:
        font_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 112)
        font_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 38)
    except Exception:
        font_big = ImageFont.load_default()
        font_badge = ImageFont.load_default()

    draw.text((85, 572), badge_text, fill=(255, 255, 255), font=font_badge)
    words = thumb_text.upper().split()
    lines = [" ".join(words[:2]), " ".join(words[2:4])] if len(words) > 2 else [" ".join(words)]
    y = 135
    for idx, line in enumerate(lines):
        fill_color = (255, 230, 0) if idx == 0 else (255, 255, 255)
        for dx in (-6, 0, 6):
            for dy in (-6, 0, 6):
                draw.text((85 + dx, y + dy), line, fill=(0, 0, 0), font=font_big)
        draw.text((85, y), line, fill=fill_color, font=font_big)
        y += 145

    img.save(output_img, quality=95)
def build_videos(clip_files, audio_file="voice.mp3", long_srt="subs_long.srt", short_srt="subs_short.srt", output_file="final_video.mp4", short_file="short_video.mp4"):
    voice_duration = get_audio_duration(audio_file)
    bg_music = get_background_music(voice_duration)

    trimmed_clips = []
    for i, c in enumerate(clip_files):
        trimmed_name = f"trim_{i}.mp4"
        try:
            subprocess.run([
                "ffmpeg", "-y", "-i", c, "-t", "3.5",
                "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=30",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-an",
                trimmed_name
            ], check=True)
            trimmed_clips.append(trimmed_name)
        except Exception as e:
            print(f"Skipping bad clip {c}: {e}")

    if not trimmed_clips:
        subprocess.run([
            "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=0x0c1226:s=1280x720:r=30",
            "-t", "3.5", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "fallback_clip.mp4"
        ], check=True)
        trimmed_clips.append("fallback_clip.mp4")

    needed_clips = int(voice_duration // 3.5) + 3
    with open("clips.txt", "w", encoding="utf-8") as f:
        pool = []
        while len(pool) < needed_clips:
            batch = list(trimmed_clips)
            random.shuffle(batch)
            pool.extend(batch)
        for c in pool[:needed_clips]:
            f.write(f"file '{c}'\n")

    # 1. Render Main 16:9 Video (try burned subtitles first, fallback to clean video)
    has_long_subs = os.path.exists(long_srt) and os.path.getsize(long_srt) > 10
    long_rendered = False
    if has_long_subs:
        try:
            subprocess.run([
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
                "-i", audio_file, "-i", bg_music,
                "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.18[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-vf", f"subtitles={long_srt}:force_style='FontSize=22,PrimaryColour=&H0000FFFF,Outline=2,MarginV=35'",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
                "-c:a", "aac", "-b:a", "192k", "-t", str(voice_duration), output_file
            ], check=True)
            long_rendered = True
        except Exception as e:
            print("Long subtitles skipped (rendering clean video):", e)

    if not long_rendered:
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
            "-i", audio_file, "-i", bg_music,
            "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.18[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
            "-c:a", "aac", "-b:a", "192k", "-t", str(voice_duration), output_file
        ], check=True)

    # 2. Render 9:16 Short (try burned subtitles first, fallback to clean Short)
    short_len = min(58.0, voice_duration)
    has_short_subs = os.path.exists(short_srt) and os.path.getsize(short_srt) > 10
    short_rendered = False
    if has_short_subs:
        try:
            subprocess.run([
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
                "-i", audio_file, "-i", bg_music,
                "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.20[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-vf", f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,subtitles={short_srt}:force_style='FontSize=14,Bold=1,Outline=2,Alignment=2,MarginV=65'",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
                "-c:a", "aac", "-b:a", "192k", "-t", str(short_len), short_file
            ], check=True)
            short_rendered = True
        except Exception as e:
            print("Short subtitles skipped (rendering clean Short):", e)

    if not short_rendered:
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
            "-i", audio_file, "-i", bg_music,
            "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.20[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
            "-c:a", "aac", "-b:a", "192k", "-t", str(short_len), short_file
        ], check=True)
def upload_to_youtube(video_file, thumb_file, meta, is_short=False):
       creds = Credentials(
        token=None,
        refresh_token=REFRESH_TOKEN,
        token_uri="https://googleapis.com",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET
    )
 youtube
    youtube = build("youtube", "v3", credentials=creds)
    affiliates = load_affiliate_links()

    clean_tag = CHANNEL_NICHE.replace("_", "")
    if is_short:
        title = meta.get("short_title", meta["title"][:55] + " #Shorts")[:95]
        full_description = f"{affiliates}\n\n📺 Watch the full breakdown on our channel!\n#Shorts #{clean_tag} #Viral"
    else:
        title = meta["title"][:95]
        full_description = f"{affiliates}\n\n{meta['description']}\n\n🔔 Subscribe for weekly deep-dives!\n#{clean_tag} #2026"

    body = {
        "snippet": {
            "title": title,
            "description": full_description,
            "tags": meta["tags"],
            "categoryId": "22" if CHANNEL_NICHE in {"what_if_stories", "weird_history", "gaming_lore", "great_leaders_sports"} else "28"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload(video_file, chunksize=-1, resumable=True)
    response = youtube.videos().insert(part="snippet,status", body=body, media_body=media).execute()
    video_id = response["id"]
    print(f"Uploaded {'58s Short' if is_short else 'Main Video'} ID:", video_id)

    if not is_short and thumb_file and os.path.exists(thumb_file):
        try:
            youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(thumb_file)).execute()
            print("Custom thumbnail uploaded!")
        except Exception as e:
            print("Thumbnail note (unverified channels skip custom thumbs cleanly):", e)

if __name__ == "__main__":
    meta = generate_script()
    asyncio.run(make_voiceover_and_subs(meta["narration"]))
    clips = gather_visuals(meta.get("search_queries", ["artificial intelligence", "computer coding", "technology"]))
    create_thumbnail(meta.get("thumb_text", "THE HIDDEN TRUTH"), meta.get("thumb_query", "dramatic cinematic scene"))
    build_videos(clips)
    upload_to_youtube("final_video.mp4", "thumb.jpg", meta, is_short=False)
    upload_to_youtube("short_video.mp4", None, meta, is_short=True)
