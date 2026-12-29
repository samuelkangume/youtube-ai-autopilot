import static_ffmpeg
static_ffmpeg.add_paths()

import os
import re
import glob
import json
import time
import socket
import asyncio
import random
import urllib.parse
import subprocess
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import requests
import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

socket.setdefaulttimeout(120)

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
PIXABAY_KEY = os.environ["PIXABAY_API_KEY"]
CLIENT_ID = os.environ["YOUTUBE_CLIENT_ID"]
CLIENT_SECRET = os.environ["YOUTUBE_CLIENT_SECRET"]
REFRESH_TOKEN = os.environ["YOUTUBE_REFRESH_TOKEN"]

CHANNEL_NICHE = os.environ.get("CHANNEL_NICHE", "ai_automation")
CHANNEL_STYLE = os.environ.get("CHANNEL_STYLE", "auto")

TOI_MASCOT = (
    "2D flat vector cartoon animation frame, bold clean black ink outlines, vibrant saturated colors, "
    "main character is a round white blank-faced cartoon boy with big expressive anime eyes wearing a bright blue hoodie and dark pants, "
    "dynamic exaggerated reaction pose, dramatic comic lighting, high-budget YouTube story animation style, no text"
)
NICHE_DESCRIPTIONS = {
    "toi_stories": "viral second-person POV survival and what-if challenges: earning $1 per step, swapping bodies, mafia boss for a day, mom secretly training you, illegal to eat in the city, talking to animals",
    "ai_automation": "AI agents, Make/Zapier workflows, AI voice receptionists, replacing expensive SaaS, business automation",
    "personal_finance": "budgeting rules, saving money fast, emergency funds, high-yield savings, middle-class money traps",
    "stock_investing": "index funds, dividend snowballing, S&P 500 dollar-cost averaging, stock valuation ratios, long-term wealth",
    "credit_and_debt": "debt snowball vs avalanche, boosting credit scores, credit utilization, negotiating lower APRs",
    "saas_side_hustles": "starting an AI agency, micro-SaaS ideas, affiliate marketing funnels, selling digital Notion templates",
    "real_estate": "house hacking, REITs vs rental properties, hidden landlord costs, Airbnb arbitrage without owning property",
    "cybersecurity": "protecting bank accounts from hackers, password managers, VPN myths, spotting AI phishing scams",
    "what_if_stories": "wild hypothetical thought experiments from age 0 to 100, money challenges, human biology what-ifs",
    "weird_history": "bizarre historical survival rules, strange trench foods, forgotten ancient inventions, submarine life",
    "gaming_lore": "surviving 100 days in harsh game worlds, level 1 character challenges, secret backstories of iconic game characters",
    "quiet_wealth_mindset": "stoic rules your father never told you, things to never spend money on, silent wealth psychology, dark luxury discipline",
    "uk_vs_us_quiz": "British vs American English vocabulary quizzes, food names, car terms, everyday object differences",
    "ocean_earth_mysteries": "deep sea creatures, Mariana trench secrets, unexplained ocean sounds, extreme Earth phenomena",
    "mega_engineering": "longest underwater tunnels, giant container ships, earthquake-proof mega bridges, impossible construction",
    "aviation_military": "stealth fighter jet radar evasion, nuclear submarine life, fastest military aircraft in history",
    "health_longevity": "reversing brain aging, deep sleep habits, cutting sugar effects, centenarian longevity science, cortisol control",
    "b2b_growth": "landing $5k/month agency retainers, outbound B2B sales systems, irresistible offers, LinkedIn B2B funnels",
    "twenty_year_vision": "future of 2046, AI and humanoid robots reshaping jobs, future billion-dollar industries, 120-year lifespans"
}

FALLBACK_TOPICS = {
    "toi_stories": ["What If You Earned $1 for Every Step You Took?"],
    "ai_automation": ["How to Automate Your Entire Business Workflow With AI Agents"],
    "personal_finance": ["The 50/30/20 Budget Rule Explained: How to Save Your First $10,000"],
    "stock_investing": ["How Dividend Snowball Investing Works (Step-by-Step Math)"],
    "credit_and_debt": ["Debt Snowball vs Debt Avalanche: Fastest Way to Pay Off Debt"],
    "saas_side_hustles": ["How to Start a Faceless AI Automation Agency With Zero Upfront Cost"],
    "real_estate": ["House Hacking Explained: How Beginners Live Free Using Rental Income"],
    "cybersecurity": ["7 Essential Steps to Protect Your Bank Accounts From Hackers"],
    "what_if_stories": ["What If You Earned $1 Every Second From Age 0 to Age 100?"],
    "weird_history": ["5 Bizarre Ancient Inventions That Were Ahead of Their Time"],
    "gaming_lore": ["Surviving 100 Days in a Frozen Wasteland: Full Story Breakdown"],
    "quiet_wealth_mindset": ["Tell Your Son to Never Spend Money on These 4 Things"],
    "uk_vs_us_quiz": ["British vs American English: 10 Everyday Objects With Different Names"],
    "ocean_earth_mysteries": ["What Happens at the Bottom of the Mariana Trench?"],
    "mega_engineering": ["How Engineers Built the World's Longest Underwater Tunnel"],
    "aviation_military": ["How Stealth Fighter Jets Become Invisible to Enemy Radar"],
    "health_longevity": ["7 Daily Habits That Reverse Brain Aging and Boost Deep Sleep"],
    "b2b_growth": ["How B2B Agencies Land $5,000/Month Retainer Clients Without Cold Calling"],
    "twenty_year_vision": ["What the World Will Look Like in 2046: AI, Energy, and Space Cities"]
}

STYLE_PROMPTS = {
    "toi_cartoon": TOI_MASCOT,
    "stoic_dark": "Moody dark luxury aesthetic, shadow silhouette of man in tailored dark coat on rainy city street at night, warm amber highlights, film grain, 8k, no text",
    "3d_character": "3D Pixar clay toy render style, cute expressive stylized character, soft studio lighting, vibrant clean background, high detail, no text",
    "stick_figure": "Minimalist 2D black stick figure illustration on clean off-white paper background, bold expressive lines, subtle yellow highlight, no text",
    "2d_cartoon": "2D cartoon illustration, vibrant comic book art style, clean bold outlines, expressive characters, high contrast, YouTube art, no text",
    "cinematic": "Cinematic movie still, dramatic moody lighting, photorealistic 8k Unreal Engine 5 look, wide angle, no text",
    "real_figures": "Editorial documentary photography, dramatic lighting, ultra-realistic newsroom aesthetic, shallow depth of field, no text"
}

CARTOON_NICHES = {"toi_stories", "what_if_stories", "weird_history", "gaming_lore", "personal_finance", "credit_and_debt"}

def resolve_style():
    if CHANNEL_STYLE != "auto":
        return CHANNEL_STYLE
    if CHANNEL_NICHE in {"toi_stories", "what_if_stories"}:
        return "toi_cartoon"
    if CHANNEL_NICHE == "quiet_wealth_mindset":
        return "stoic_dark"
    if CHANNEL_NICHE in {"weird_history", "gaming_lore"}:
        return "2d_cartoon"
    if CHANNEL_NICHE in {"personal_finance", "credit_and_debt"}:
        return "stick_figure"
    if CHANNEL_NICHE in {"ai_automation", "saas_side_hustles", "b2b_growth", "health_longevity"}:
        return "3d_character"
    if CHANNEL_NICHE in {"aviation_military", "mega_engineering", "twenty_year_vision"}:
        return "real_figures"
    return "cinematic"

def get_youtube_service():
    slash = chr(47)
    host = "oauth2" + "." + "googleapis.com"
    token_url = f"https:{slash}{slash}{host}{slash}token"
    creds = Credentials(
        token=None,
        refresh_token=REFRESH_TOKEN,
        token_uri=token_url,
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET
    )
    return build("youtube", "v3", credentials=creds)

def fetch_channel_identity(youtube):
    try:
        res = youtube.channels().list(part="snippet", mine=True).execute()
        items = res.get("items", [])
        if items:
            snip = items[0]["snippet"]
            name = snip.get("title", "Unknown Channel")
            handle = snip.get("customUrl", "@no-handle")
            desc = snip.get("description", "")[:160]
            print(f"=== TARGET CHANNEL: {name} ({handle}) | NICHE: {CHANNEL_NICHE} ===")
            return name, handle, desc
    except Exception as e:
        print(f"[DIAGNOSTIC] Could not read channel identity: {e}")
    return "Channel", "@unknown", ""
def as_clean_str(val, default=""):
    if isinstance(val, list):
        return " ".join(str(x) for x in val if x).strip() or default
    if val is None:
        return default
    return str(val).strip() or default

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
            print(f"Gemini busy, retrying in 12s... ({e})")
            time.sleep(12)

def pick_fresh_topic(channel_name="", channel_desc=""):
    niche_desc = NICHE_DESCRIPTIONS.get(CHANNEL_NICHE, "high-value educational insights")
    unique_seed = f"{datetime.utcnow().strftime('%Y-%m-%d-%H')}-{random.randint(1000, 99999)}"
    brand_context = f' specifically tailored to match the YouTube channel named "{channel_name}" ({channel_desc})' if channel_name else ""
    idea_prompt = f"""
    You are a viral YouTube outlier strategist. Generate 10 completely unique, scroll-stopping video topic ideas for "{CHANNEL_NICHE}" ({niche_desc}){brand_context}.
    Randomness seed: {unique_seed}.
    Model the curiosity gap of 10M+ view viral outliers (extreme stakes, time challenges, hidden rules, or shocking before/after contrasts).
    Return ONLY valid JSON: {{"topics": ["Topic 1", "Topic 2", ...]}}
    """
    try:
        data = json.loads(call_gemini_with_retry(idea_prompt, as_json=True))
        topics = data.get("topics", [])
        if topics:
            chosen = as_clean_str(random.choice(topics))
            print(f"Selected topic for {channel_name or CHANNEL_NICHE}: {chosen}")
            return chosen
    except Exception as e:
        print(f"[DIAGNOSTIC] Topic generator fallback used: {e}")
    return random.choice(FALLBACK_TOPICS.get(CHANNEL_NICHE, ["Top 5 Secrets Nobody Tells You"]))

def translate_metadata(title, description):
    prompt = f"""
    Translate this YouTube video title (keep under 90 chars, punchy & natural) and description into French (fr), Spanish (es), Portuguese (pt), and Hindi (hi).
    Title: {title}
    Description: {description[:450]}
    Return ONLY valid JSON:
    {{
      "fr": {{"title": "...", "description": "..."}},
      "es": {{"title": "...", "description": "..."}},
      "pt": {{"title": "...", "description": "..."}},
      "hi": {{"title": "...", "description": "..."}}
    }}
    """
    try:
        return json.loads(call_gemini_with_retry(prompt, as_json=True))
    except Exception as e:
        print("[DIAGNOSTIC] Translation skipped:", e)
        return {}

def generate_script(channel_name="", channel_desc=""):
    topic = pick_fresh_topic(channel_name, channel_desc)

    if CHANNEL_NICHE == "uk_vs_us_quiz":
        quiz_prompt = f"""
        Create a brand-new 10-round UK vs US English countdown quiz for "{channel_name or 'Word Battle'}" on: "{topic}".
        Use 10 clear, recognizable everyday foods, objects, or clothing that British and American people call different names.
        Return ONLY valid JSON:
        - "title": string catchy title under 60 chars (e.g. "95% Fail This UK vs US Word Battle!")
        - "short_title": string punchy title under 45 chars ending with #Shorts
        - "thumb_text": string "UK VS US BATTLE"
        - "hook_banner": string "95% FAIL ROUND 7!"
        - "thumb_query": string "british american flags colorful split"
        - "description": string 2-sentence quiz challenge description
        - "pinned_comment": string fun question asking viewers their score out of 10
        - "tags": ["uk vs us", "word battle", "english quiz", "trivia", "shorts"]
        - "rounds": list of 10 objects, each with:
          - "item_query": simple 1 or 2-word object name for photo lookup (e.g. "eggplant", "flashlight", "zucchini", "sweater")
          - "uk_word": British word
          - "us_word": American word
        """
        meta = json.loads(call_gemini_with_retry(quiz_prompt, as_json=True))
        rounds = meta.get("rounds", []) or [
            {"item_query": "eggplant", "uk_word": "Aubergine", "us_word": "Eggplant"},
            {"item_query": "clothespin", "uk_word": "Clothes Peg", "us_word": "Clothespin"},
            {"item_query": "flashlight", "uk_word": "Torch", "us_word": "Flashlight"},
            {"item_query": "zucchini", "uk_word": "Courgette", "us_word": "Zucchini"},
            {"item_query": "ladybug", "uk_word": "Ladybird", "us_word": "Ladybug"}
        ]
        meta["rounds"] = rounds
        meta["title"] = as_clean_str(meta.get("title"), "95% Fail This UK vs US Word Battle!")
        meta["short_title"] = as_clean_str(meta.get("short_title"), "UK vs US Word Battle! #Shorts")
        meta["thumb_text"] = as_clean_str(meta.get("thumb_text"), "UK VS US BATTLE")
        meta["hook_banner"] = as_clean_str(meta.get("hook_banner"), "95% FAIL ROUND 7!")
        meta["thumb_query"] = as_clean_str(meta.get("thumb_query"), "british american flags colorful")
        meta["description"] = as_clean_str(meta.get("description"), "Test your British vs American English vocabulary!")
        meta["narration"] = "UK vs US Word Battle Quiz"
        meta["search_queries"] = [r["item_query"] for r in rounds]
        return meta

    is_story_niche = CHANNEL_NICHE in {"toi_stories", "what_if_stories", "weird_history", "gaming_lore"}
    scene_count = 36 if is_story_niche else 28

    meta_prompt = f"""
    Create viral, scroll-stopping YouTube metadata for "{channel_name or CHANNEL_NICHE}" on: "{topic}".
    Return ONLY valid JSON where every text field is a plain string (not a list):
    - "title": high-curiosity catchy string under 62 chars
    - "short_title": scroll-stopping 45-char vertical Short string ending with #Shorts
    - "thumb_text": 2 to 3 bold uppercase curiosity words as a single string (e.g. "YES, BOSS!" or "1000 LBS LATER")
    - "hook_banner": 4-word shocking scroll-stopper string shown at 0:00 (e.g. "NEVER DO THIS AT 3AM")
    - "thumb_query": 6-word dramatic cartoon/visual action scene string for thumbnail
    - "description": 3-sentence engaging summary string with timestamps (0:00 Hook, 1:30 Escalation, 5:00 Turning Point, 8:00 Final Twist)
    - "pinned_comment": 1 engaging question string to spark viewer comments
    - "tags": list of 15 high-RPM SEO tag strings
    - "search_queries": list of {scene_count} distinct 5-word visual scene prompt strings showing chronological action beats
    """
    meta = json.loads(call_gemini_with_retry(meta_prompt, as_json=True))
    meta["title"] = as_clean_str(meta.get("title"), topic)
    meta["short_title"] = as_clean_str(meta.get("short_title"), meta["title"][:45] + " #Shorts")
    meta["thumb_text"] = as_clean_str(meta.get("thumb_text"), "THE HIDDEN TRUTH")
    meta["hook_banner"] = as_clean_str(meta.get("hook_banner"), "WAIT FOR THE END")
    meta["thumb_query"] = as_clean_str(meta.get("thumb_query"), "dramatic shocked cartoon reaction")
    meta["description"] = as_clean_str(meta.get("description"), topic)
    meta["pinned_comment"] = as_clean_str(meta.get("pinned_comment"), "What do you think? Comment below!")

    if is_story_niche:
        script_prompt = f"""
        Write an addictive, high-retention 8.5-minute second-person ("You") story script (~1,350 words) titled: "{meta['title']}".
        Rules:
        - 0:00 to 0:25 Pattern-Interrupt Hook: Drop the viewer straight into the extreme situation on Day 1, show an immediate shock, and open a massive curiosity loop ("Wait until you see what happens when Year 5 hits...").
        - Divide the story into 6 escalating chapters (Day 1, Week 1, Month 1, Year 1, Year 5, The Final Twist) with vivid sensory details, humor, and fast pacing.
        - Re-hook the viewer every 90 seconds with a sudden twist or stakes escalation.
        - Separate each paragraph cleanly with a newline.
        - Final 3 sentences (Binge-Loop Ending): End with a jaw-dropping cliffhanger that connects straight into the next crazy scenario on this channel ("Click the video on your screen right now to see what happens next!").
        - Output ONLY plain spoken narration text (no chapter titles, no markdown, no stage directions).
        """
    else:
        script_prompt = f"""
        Write a captivating, high-retention 8.5-minute spoken YouTube script (~1,300 words) titled: "{meta['title']}".
        Rules:
        - 0:00 to 0:25 Pattern-Interrupt Hook: Open with a shocking statistic, a costly mistake most people make, and a clear promise of what they will master by the end.
        - Deliver 5 deep, actionable sections with concrete numbers, real-world examples, and mini-cliffhangers between sections so viewers watch past the 8-minute mark.
        - Keep sentences punchy, conversational, and rhythmic. Separate each paragraph with a newline.
        - Final 3 sentences (Binge-Loop Ending): Tell viewers to grab the free tools at the top of the description and click the next breakdown on screen right now.
        - Output ONLY plain spoken narration text (no headers, no markdown, no stage directions).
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
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", audio_file],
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
    voices = (
        ["en-US-BrianNeural", "en-US-AndrewNeural"]
        if CHANNEL_NICHE in {"toi_stories", "what_if_stories", "gaming_lore"}
        else ["en-US-AndrewNeural", "en-US-ChristopherNeural", "en-US-GuyNeural"]
    )
    for attempt in range(5):
        voice = voices[attempt % len(voices)]
        try:
            communicate = edge_tts.Communicate(text_chunk, voice, rate="+7%")
            await communicate.save(out_mp3)
            if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 500:
                return True
        except Exception:
            await asyncio.sleep(2 + attempt)
    return False

async def make_voiceover_and_subs(text, audio_file="voice.mp3", long_srt="subs_long.srt", short_srt="subs_short.srt"):
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    chunk_files = []
    long_entries = []
    short_entries = []
    current_time = 0.0

    for idx, para in enumerate(paragraphs):
        chunk_mp3 = f"voice_part_{idx}.mp3"
        try:
            ok = await asyncio.wait_for(synth_chunk_edge(para, chunk_mp3), timeout=45)
        except asyncio.TimeoutError:
            ok = False
        if not ok:
            from gtts import gTTS
            gTTS(text=para, lang="en", slow=False).save(chunk_mp3)

        dur = get_audio_duration(chunk_mp3)
        sentences = [s.strip() for s in re.split(r'(?<=[.!?]) +', para) if s.strip()]
        if sentences:
            total_words = sum(len(s.split()) for s in sentences)
            for sent in sentences:
                sent_dur = dur * (len(sent.split()) / max(total_words, 1))
                long_entries.append(f"{len(long_entries)+1}\n{format_srt_time(current_time)} --> {format_srt_time(current_time + sent_dur)}\n{sent}\n")
                words = sent.split()
                word_chunks = [" ".join(words[i:i+3]).upper() for i in range(0, len(words), 3)]
                c_dur = sent_dur / max(len(word_chunks), 1)
                c_time = current_time
                for wc in word_chunks:
                    short_entries.append(f"{len(short_entries)+1}\n{format_srt_time(c_time)} --> {format_srt_time(c_time + c_dur)}\n{wc}\n")
                    c_time += c_dur
                current_time += sent_dur
        else:
            current_time += dur
        chunk_files.append(chunk_mp3)

    with open("voice_list.txt", "w", encoding="utf-8") as f:
        for cf in chunk_files:
            f.write(f"file '{os.path.abspath(cf)}'\n")

    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "voice_list.txt", "-c:a", "libmp3lame", "-q:a", "2", audio_file], check=True)
    with open(long_srt, "w", encoding="utf-8") as f:
        f.write("\n".join(long_entries))
    with open(short_srt, "w", encoding="utf-8") as f:
        f.write("\n".join(short_entries))
def fetch_single_image(query, style_hint, out_file):
    slash = chr(47)
    prompt = urllib.parse.quote(f"{query}, {style_hint}")
    img_host = "image" + "." + "pollinations.ai"

    for attempt in range(3):
        seed = random.randint(1, 999999)
        img_url = f"https:{slash}{slash}{img_host}{slash}prompt{slash}{prompt}?width=1280&height=720&seed={seed}&model=flux&nologo=true"
        try:
            resp = requests.get(img_url, timeout=25)
            if resp.status_code == 200 and len(resp.content) > 8000:
                with open(out_file, "wb") as f:
                    f.write(resp.content)
                return True
        except Exception:
            pass
        time.sleep(2 + attempt * 2)

    # Strictly use vector/illustration search on Pixabay for cartoon niches so real people NEVER appear in TOI videos
    pix_host = "pixabay" + "." + "com"
    pixabay_api = f"https:{slash}{slash}{pix_host}{slash}api{slash}"
    is_cartoon = CHANNEL_NICHE in CARTOON_NICHES
    img_type = "illustration" if is_cartoon else "photo"
    fallback_q = "cartoon character funny" if is_cartoon else "technology business nature"

    for q_term in (query, fallback_q):
        try:
            params = {
                "key": PIXABAY_KEY,
                "q": q_term,
                "image_type": img_type,
                "orientation": "horizontal",
                "safesearch": "true",
                "per_page": 10
            }
            hits = requests.get(pixabay_api, params=params, timeout=12).json().get("hits", [])
            if hits:
                chosen = random.choice(hits)
                img_bytes = requests.get(chosen["largeImageURL"], timeout=15).content
                if len(img_bytes) > 6000:
                    with open(out_file, "wb") as f:
                        f.write(img_bytes)
                    return True
        except Exception:
            pass
    return False

def fetch_real_photo(query, out_file):
    slash = chr(47)
    pix_host = "pixabay" + "." + "com"
    pixabay_api = f"https:{slash}{slash}{pix_host}{slash}api{slash}"
    for q_term in (query, query.split()[0], "food object"):
        try:
            params = {
                "key": PIXABAY_KEY,
                "q": q_term,
                "image_type": "photo",
                "orientation": "horizontal",
                "safesearch": "true",
                "per_page": 6
            }
            hits = requests.get(pixabay_api, params=params, timeout=10).json().get("hits", [])
            if hits:
                img_bytes = requests.get(hits[0]["webformatURL"], timeout=12).content
                if len(img_bytes) > 4000:
                    with open(out_file, "wb") as f:
                        f.write(img_bytes)
                    return True
        except Exception:
            pass
    return fetch_single_image(query, "bright clear isolated object studio photography", out_file)

def encode_animated_clip(img_file, clip_file, idx=0, duration=4.0):
    vf = (
        "scale=1400:788,crop=1280:720:'(in_w-out_w)/2+((in_w-out_w)/2)*sin(t*0.9)':'(in_h-out_h)/2',fps=25"
        if idx % 2 == 0 else
        "scale=1400:788,crop=1280:720:'(in_w-out_w)/2':'(in_h-out_h)/2+((in_h-out_h)/2)*cos(t*0.9)',fps=25"
    )
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", img_file,
        "-vf", vf,
        "-t", str(duration), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        clip_file
    ], check=True)
    return clip_file

def _download_and_encode_scene(args):
    idx, q, style_hint = args
    img_file = f"scene_img_{idx}.jpg"
    clip_file = f"scene_clip_{idx}.mp4"
    if fetch_single_image(q, style_hint, img_file):
        encode_animated_clip(img_file, clip_file, idx=idx, duration=4.0)
        return idx, clip_file
    return idx, None

def gather_visuals(meta):
    style_hint = STYLE_PROMPTS.get(resolve_style(), STYLE_PROMPTS["cinematic"])
    queries = meta.get("search_queries", [])
    tasks = [(idx, q, style_hint) for idx, q in enumerate(queries)]
    results = []
    with ThreadPoolExecutor(max_workers=3) as executor:
        for idx, clip_path in executor.map(_download_and_encode_scene, tasks):
            if clip_path:
                results.append((idx, clip_path))
    results.sort(key=lambda x: x[0])
    clips = [c for _, c in results]

    if not clips:
        fallback = Image.new("RGB", (1280, 720), (18, 24, 48))
        fallback.save("fallback.jpg")
        clips.append(encode_animated_clip("fallback.jpg", "fallback.mp4", idx=0, duration=4.0))
    return clips

def get_background_music_with_sfx(voice_duration, out_music="bg_music.mp3"):
    local_music = glob.glob("music/*.mp3")
    base_track = "base_bg.mp3"
    if local_music:
        subprocess.run([
            "ffmpeg", "-y", "-stream_loop", "-1", "-i", random.choice(local_music),
            "-t", str(voice_duration + 2), "-c:a", "libmp3lame", "-q:a", "4", base_track
        ], check=True)
    else:
        niche_seed = sum(ord(c) for c in CHANNEL_NICHE) % 5
        chords = [
            "0.025*sin(2*PI*110.00*t)+0.02*sin(2*PI*130.81*t)+0.015*sin(2*PI*164.81*t)",
            "0.025*sin(2*PI*174.61*t)+0.02*sin(2*PI*220.00*t)+0.015*sin(2*PI*261.63*t)",
            "0.025*sin(2*PI*130.81*t)+0.02*sin(2*PI*164.81*t)+0.015*sin(2*PI*196.00*t)",
            "0.025*sin(2*PI*146.83*t)+0.02*sin(2*PI*174.61*t)+0.015*sin(2*PI*220.00*t)",
            "0.025*sin(2*PI*98.00*t)+0.02*sin(2*PI*123.47*t)+0.015*sin(2*PI*146.83*t)"
        ]
        chosen_chord = chords[niche_seed]
        subprocess.run([
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"aevalsrc={chosen_chord}:d={voice_duration + 2}",
            "-af", "lowpass=f=360,aecho=0.8:0.88:60:0.4", base_track
        ], check=True)

    subprocess.run([
        "ffmpeg", "-y", "-i", base_track,
        "-f", "lavfi", "-i", f"anoisesrc=c=pink:r=44100:a=0.07:d={voice_duration + 2}",
        "-f", "lavfi", "-i", f"aevalsrc=0.18*sin(2*PI*(95-55*t)*t)*exp(-4*t):d=1.2",
        "-filter_complex", "[1:a]volume='if(lt(mod(t,8),0.22),sin(PI*mod(t,8)/0.22),0)':eval=frame,bandpass=f=900:width_type=h:w=600[sfx];[0:a][sfx][2:a]amix=inputs=3:duration=first[out]",
        "-map", "[out]", "-c:a", "libmp3lame", "-q:a", "4", out_music
    ], check=True)
    return out_music

def create_thumbnail_and_hook(thumb_text, thumb_query="dramatic scene", hook_banner="WAIT FOR THE END", output_img="thumb.jpg"):
    thumb_text = as_clean_str(thumb_text, "THE HIDDEN TRUTH")
    thumb_query = as_clean_str(thumb_query, "dramatic scene")
    hook_banner = as_clean_str(hook_banner, "WAIT FOR THE END")

    style_hint = STYLE_PROMPTS.get(resolve_style(), STYLE_PROMPTS["cinematic"])
    base_img = None
    if fetch_single_image(thumb_query, style_hint, "thumb_bg.jpg"):
        base_img = Image.open("thumb_bg.jpg").convert("RGB").resize((1280, 720))
        base_img = ImageEnhance.Brightness(base_img).enhance(0.90 if CHANNEL_NICHE in CARTOON_NICHES else 0.80)
        base_img = ImageEnhance.Contrast(base_img).enhance(1.30)
    if base_img is None:
        base_img = Image.new("RGB", (1280, 720), color=(12, 18, 38))

    hook_img = base_img.copy()
    hdraw = ImageDraw.Draw(hook_img)
    hdraw.rectangle([160, 34, 1120, 128], fill=(225, 25, 45), outline=(255, 235, 0), width=6)
    try:
        font_hook = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 52)
    except Exception:
        font_hook = ImageFont.load_default()
    bbox = hdraw.textbbox((0, 0), hook_banner.upper(), font=font_hook)
    hw = bbox[2] - bbox[0]
    hdraw.text((640 - hw // 2, 54), hook_banner.upper(), fill=(255, 255, 255), font=font_hook)
    hook_img.save("hook_clean.jpg", quality=95)
    hook_clip = encode_animated_clip("hook_clean.jpg", "hook_intro.mp4", idx=0, duration=3.5)

    img = base_img.copy()
    draw = ImageDraw.Draw(img)
    border_col = (255, 215, 0) if CHANNEL_NICHE != "toi_stories" else (255, 65, 55)
    draw.rectangle([16, 16, 1264, 704], outline=border_col, width=14)

    try:
        font_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 122)
    except Exception:
        font_big = ImageFont.load_default()

    words = thumb_text.upper().split()
    lines = [" ".join(words[:2]), " ".join(words[2:4])] if len(words) > 2 else [" ".join(words)]
    y = 75
    for idx, line in enumerate(lines):
        fill_color = (255, 235, 0) if idx == 0 else (255, 255, 255)
        for dx in (-9, 0, 9):
            for dy in (-9, 0, 9):
                draw.text((68 + dx, y + dy), line, fill=(0, 0, 0), font=font_big)
        draw.text((68, y), line, fill=fill_color, font=font_big)
        y += 142
    img.save(output_img, quality=95)
    return hook_clip
def render_quiz_frame(item_img_path, uk_word, us_word, round_num, total_rounds, countdown_num=0, progress=1.0, reveal=False, vertical=False, out_path="frame.jpg"):
    W, H = (1080, 1920) if vertical else (1280, 720)
    card = Image.new("RGB", (W, H), (246, 241, 227))
    draw = ImageDraw.Draw(card)

    def draw_centered(text, center_x, center_y, max_w, base_size, color):
        size = base_size
        font = ImageFont.load_default()
        while size >= 24:
            try:
                font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
            except Exception:
                break
            bbox = draw.textbbox((0, 0), text, font=font)
            if (bbox[2] - bbox[0]) <= max_w:
                break
            size -= 4
        bbox = draw.textbbox((0, 0), text, font=font)
        w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((center_x - w // 2, center_y - h // 2), text, fill=color, font=font)

    if vertical:
        draw.rounded_rectangle([340, 120, 740, 195], radius=25, fill=(25, 35, 65))
        draw_centered(f"ROUND {round_num}/{total_rounds}", 540, 158, 360, 38, (255, 230, 0))
        draw_centered("UK vs US WORD BATTLE", 540, 260, 960, 56, (20, 40, 110))

        if os.path.exists(item_img_path):
            item = Image.open(item_img_path).convert("RGB").resize((520, 520))
            card.paste(item, (280, 340))
        draw.rectangle([280, 340, 800, 860], outline=(35, 35, 35), width=8)

        if not reveal:
            cx, cy, r = 540, 1080, 115
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255), outline=(210, 210, 210), width=18)
            end_angle = -90 + int(360 * max(0.05, progress))
            draw.arc([cx - r, cy - r, cx + r, cy + r], start=-90, end=end_angle, fill=(235, 45, 75), width=20)
            draw_centered(str(countdown_num), cx, cy, 160, 110, (25, 35, 65))
            draw_centered("UK NAME vs US NAME?", 540, 1280, 920, 52, (80, 80, 80))
        else:
            draw.rounded_rectangle([90, 940, 990, 1130], radius=24, fill=(20, 55, 140))
            draw_centered(f"UK: {uk_word.upper()}", 540, 1035, 840, 62, (255, 255, 255))
            draw.rounded_rectangle([90, 1175, 990, 1365], radius=24, fill=(22, 135, 55))
            draw_centered(f"US: {us_word.upper()}", 540, 1270, 840, 62, (255, 255, 255))
    else:
        for x in range(0, 1280, 160):
            draw.rectangle([x, 0, x + 80, 720], fill=(236, 229, 210))
        draw.line([(640, 0), (640, 720)], fill=(185, 175, 155), width=6)

        draw.rounded_rectangle([530, 18, 750, 66], radius=20, fill=(25, 35, 65))
        draw_centered(f"ROUND {round_num}/{total_rounds}", 640, 42, 190, 26, (255, 230, 0))
        draw_centered("UK ENGLISH", 290, 80, 480, 46, (20, 40, 110))
        draw_centered("US ENGLISH", 990, 80, 480, 46, (165, 25, 35))

        if os.path.exists(item_img_path):
            item = Image.open(item_img_path).convert("RGB").resize((330, 330))
            card.paste(item, (475, 145))
        draw.rectangle([475, 145, 805, 475], outline=(35, 35, 35), width=6)

        if not reveal:
            cx, cy, r = 640, 595, 72
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255), outline=(210, 210, 210), width=12)
            end_angle = -90 + int(360 * max(0.05, progress))
            draw.arc([cx - r, cy - r, cx + r, cy + r], start=-90, end=end_angle, fill=(235, 45, 75), width=14)
            draw_centered(str(countdown_num), cx, cy, 100, 68, (25, 35, 65))
            draw_centered("BRITISH WORD?", 275, 595, 450, 42, (90, 90, 90))
            draw_centered("AMERICAN WORD?", 1005, 595, 450, 42, (90, 90, 90))
        else:
            draw.rounded_rectangle([55, 535, 585, 665], radius=18, fill=(22, 135, 55))
            draw.rounded_rectangle([695, 535, 1225, 665], radius=18, fill=(22, 135, 55))
            draw_centered(uk_word.upper(), 320, 600, 500, 54, (255, 255, 255))
            draw_centered(us_word.upper(), 960, 600, 500, 54, (255, 255, 255))

    card.save(out_path, quality=92)
def _make_static_clip(img_path, mp4_path, dur):
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", img_path, "-t", f"{dur:.3f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", "-pix_fmt", "yuv420p", mp4_path
    ], check=True)
    return mp4_path

def build_synced_quiz_video(meta, audio_file="voice.mp3", output_file="final_video.mp4", short_file="short_video.mp4"):
    rounds = meta.get("rounds", [])
    total = len(rounds)
    audio_parts = []
    horiz_clips = []
    vert_clips = []

    intro_mp3 = "q_intro.mp3"
    intro_txt = "Can you guess both the British and American names before the 3 second circle runs out? Let's test your brain!"
    if not asyncio.run(synth_chunk_edge(intro_txt, intro_mp3)):
        from gtts import gTTS
        gTTS(text=intro_txt, lang="en", slow=False).save(intro_mp3)
    intro_dur = get_audio_duration(intro_mp3)
    audio_parts.append(intro_mp3)

    first_img = "quiz_item_0.jpg"
    fetch_real_photo(rounds[0].get("item_query", "apple"), first_img)
    render_quiz_frame(first_img, "", "", 1, total, countdown_num=3, progress=1.0, reveal=False, vertical=False, out_path="qh_intro.jpg")
    render_quiz_frame(first_img, "", "", 1, total, countdown_num=3, progress=1.0, reveal=False, vertical=True, out_path="qv_intro.jpg")
    horiz_clips.append(_make_static_clip("qh_intro.jpg", "qh_intro.mp4", intro_dur))
    vert_clips.append(_make_static_clip("qv_intro.jpg", "qv_intro.mp4", intro_dur))

    for idx, r in enumerate(rounds, 1):
        item_img = f"quiz_item_{idx - 1}.jpg"
        if not os.path.exists(item_img):
            fetch_real_photo(r.get("item_query", "object"), item_img)

        q_mp3 = f"q_ask_{idx}.mp3"
        q_txt = f"Round {idx}. What is this called in the UK versus the US? Three... two... one!"
        if not asyncio.run(synth_chunk_edge(q_txt, q_mp3)):
            from gtts import gTTS
            gTTS(text=q_txt, lang="en", slow=False).save(q_mp3)
        q_dur = get_audio_duration(q_mp3)
        audio_parts.append(q_mp3)

        step_dur = q_dur / 6.0
        for step, (num, prog) in enumerate([(3, 1.0), (3, 0.84), (2, 0.67), (2, 0.50), (1, 0.33), (1, 0.16)]):
            render_quiz_frame(item_img, r["uk_word"], r["us_word"], idx, total, countdown_num=num, progress=prog, reveal=False, vertical=False, out_path=f"qh_{idx}_{step}.jpg")
            render_quiz_frame(item_img, r["uk_word"], r["us_word"], idx, total, countdown_num=num, progress=prog, reveal=False, vertical=True, out_path=f"qv_{idx}_{step}.jpg")
            horiz_clips.append(_make_static_clip(f"qh_{idx}_{step}.jpg", f"qh_{idx}_{step}.mp4", step_dur))
            vert_clips.append(_make_static_clip(f"qv_{idx}_{step}.jpg", f"qv_{idx}_{step}.mp4", step_dur))

        a_mp3 = f"q_ans_{idx}.mp3"
        a_txt = f"In the UK it's {r['uk_word']}, and in the US it's {r['us_word']}."
        if not asyncio.run(synth_chunk_edge(a_txt, a_mp3)):
            from gtts import gTTS
            gTTS(text=a_txt, lang="en", slow=False).save(a_mp3)
        a_dur = get_audio_duration(a_mp3)
        audio_parts.append(a_mp3)

        render_quiz_frame(item_img, r["uk_word"], r["us_word"], idx, total, reveal=True, vertical=False, out_path=f"qh_{idx}_rev.jpg")
        render_quiz_frame(item_img, r["uk_word"], r["us_word"], idx, total, reveal=True, vertical=True, out_path=f"qv_{idx}_rev.jpg")
        horiz_clips.append(_make_static_clip(f"qh_{idx}_rev.jpg", f"qh_{idx}_rev.mp4", a_dur))
        vert_clips.append(_make_static_clip(f"qv_{idx}_rev.jpg", f"qv_{idx}_rev.mp4", a_dur))

    outro_mp3 = "q_outro.mp3"
    outro_txt = f"Comment your score out of {total} below and watch our next word battle right now!"
    if not asyncio.run(synth_chunk_edge(outro_txt, outro_mp3)):
        from gtts import gTTS
        gTTS(text=outro_txt, lang="en", slow=False).save(outro_mp3)
    outro_dur = get_audio_duration(outro_mp3)
    audio_parts.append(outro_mp3)

    last_img = f"quiz_item_{total - 1}.jpg"
    render_quiz_frame(last_img, rounds[-1]["uk_word"], rounds[-1]["us_word"], total, total, reveal=True, vertical=False, out_path="qh_outro.jpg")
    render_quiz_frame(last_img, rounds[-1]["uk_word"], rounds[-1]["us_word"], total, total, reveal=True, vertical=True, out_path="qv_outro.jpg")
    horiz_clips.append(_make_static_clip("qh_outro.jpg", "qh_outro.mp4", outro_dur))
    vert_clips.append(_make_static_clip("qv_outro.jpg", "qv_outro.mp4", outro_dur))

    with open("voice_list.txt", "w", encoding="utf-8") as f:
        for cf in audio_parts:
            f.write(f"file '{os.path.abspath(cf)}'\n")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "voice_list.txt", "-c:a", "libmp3lame", "-q:a", "2", audio_file], check=True)

    with open("clips_h.txt", "w", encoding="utf-8") as f:
        for c in horiz_clips:
            f.write(f"file '{os.path.abspath(c)}'\n")
    with open("clips_v.txt", "w", encoding="utf-8") as f:
        for c in vert_clips:
            f.write(f"file '{os.path.abspath(c)}'\n")

    voice_duration = get_audio_duration(audio_file)
    bg_music = get_background_music_with_sfx(voice_duration)

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips_h.txt",
        "-i", audio_file, "-i", bg_music,
        "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.18[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
        "-t", str(voice_duration), output_file
    ], check=True)

    short_len = min(58.0, voice_duration)
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips_v.txt",
        "-i", audio_file, "-i", bg_music,
        "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.20[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
        "-t", str(short_len), short_file
    ], check=True)
def build_videos(clip_files, hook_clip=None, audio_file="voice.mp3", long_srt="subs_long.srt", short_srt="subs_short.srt", output_file="final_video.mp4", short_file="short_video.mp4"):
    voice_duration = get_audio_duration(audio_file)
    bg_music = get_background_music_with_sfx(voice_duration)

    needed_clips = int(voice_duration // 4.0) + 6
    with open("clips.txt", "w", encoding="utf-8") as f:
        pool = []
        if hook_clip and os.path.exists(hook_clip):
            pool.append(hook_clip)
        keep_chronological = CHANNEL_NICHE in {"toi_stories", "what_if_stories", "gaming_lore"}
        while len(pool) < needed_clips:
            batch = list(clip_files)
            if not keep_chronological:
                random.shuffle(batch)
            pool.extend(batch)
        for c in pool[:needed_clips]:
            f.write(f"file '{os.path.abspath(c)}'\n")

    has_long_subs = os.path.exists(long_srt) and os.path.getsize(long_srt) > 10
    long_style = "FontSize=22,PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,Outline=2,Shadow=1,MarginV=35"
    try:
        cmd_long = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
            "-i", audio_file, "-i", bg_music,
            "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.22[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]"
        ]
        if has_long_subs:
            cmd_long += ["-vf", f"subtitles={long_srt}:force_style='{long_style}'"]
        cmd_long += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-t", str(voice_duration), output_file]
        subprocess.run(cmd_long, check=True)
    except subprocess.CalledProcessError:
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
            "-i", audio_file, "-i", bg_music,
            "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.22[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
            "-t", str(voice_duration), output_file
        ], check=True)

    short_len = min(58.0, voice_duration)
    has_short_subs = os.path.exists(short_srt) and os.path.getsize(short_srt) > 10
    short_style = "FontSize=15,Bold=1,PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,Outline=2,Shadow=1,Alignment=2,MarginV=120"
    try:
        vf_short = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"
        if has_short_subs:
            vf_short += f",subtitles={short_srt}:force_style='{short_style}'"
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
            "-i", audio_file, "-i", bg_music,
            "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.22[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-vf", vf_short,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
            "-t", str(short_len), short_file
        ], check=True)
    except subprocess.CalledProcessError:
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
            "-i", audio_file, "-i", bg_music,
            "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.22[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
            "-t", str(short_len), short_file
        ], check=True)
def upload_to_youtube(youtube, ch_name, ch_handle, video_file, thumb_file, meta, is_short=False):
    affiliates = load_affiliate_links()
    clean_tag = CHANNEL_NICHE.replace("_", "")
    handle_path = ch_handle if ch_handle.startswith("@") else f"@{ch_handle}"
    sub_link = f"https://youtube.com{handle_path}?sub_confirmation=1" if ch_handle != "@unknown" else ""
    sub_cta = f"🔔 Subscribe for daily videos: {sub_link}\n\n" if sub_link else ""

    if is_short:
        title = as_clean_str(meta.get("short_title"), meta["title"][:55] + " #Shorts")[:95]
        full_description = f"{sub_cta}{affiliates}\n\nWatch the full video on our channel!\n#Shorts #{clean_tag} #Viral"
    else:
        title = as_clean_str(meta["title"])[:95]
        full_description = f"{sub_cta}{affiliates}\n\n{meta['description']}\n\n#{clean_tag} #2027"

    body = {
        "snippet": {
            "title": title,
            "description": full_description,
            "tags": meta["tags"],
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
            "categoryId": "22" if CHANNEL_NICHE in {"toi_stories", "what_if_stories", "weird_history", "gaming_lore", "uk_vs_us_quiz"} else "28"
        },
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
    }

    media = MediaFileUpload(video_file, chunksize=8 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    for attempt in range(5):
        try:
            while response is None:
                status, response = request.next_chunk()
            break
        except HttpError as e:
            print(f"[ERROR REPORT | {ch_name} ({ch_handle}) | {CHANNEL_NICHE}] Upload failed: {e}")
            return
        except Exception as net_err:
            if attempt == 4:
                print(f"[ERROR REPORT | {ch_name} ({ch_handle}) | {CHANNEL_NICHE}] Network upload failed after 5 tries: {net_err}")
                return
            print(f"Upload connection hiccup ({net_err}), resuming chunk in 10s...")
            time.sleep(10)

    if not response or "id" not in response:
        print(f"[ERROR REPORT | {ch_name} ({ch_handle}) | {CHANNEL_NICHE}] Upload returned empty response.")
        return

    video_id = response["id"]
    kind = "58s Short" if is_short else "Main Video"
    print(f"[SUCCESS | {ch_name} ({ch_handle}) | {CHANNEL_NICHE}] {kind} Video ID: {video_id}")

    if not is_short:
        if thumb_file and os.path.exists(thumb_file):
            try:
                youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(thumb_file)).execute()
            except Exception as e:
                print(f"[ACTION NEEDED | {ch_name}] Verify phone in YouTube Studio to unlock custom thumbnails: {e}")

        localizations = translate_metadata(title, meta["description"])
        if localizations:
            try:
                youtube.videos().update(
                    part="localizations",
                    body={"id": video_id, "localizations": localizations}
                ).execute()
                print(f"[SUCCESS | {ch_name}] Added FR/ES/PT/HI localizations for Auto-Dubbing!")
            except Exception as e:
                print(f"[ACTION NEEDED | {ch_name}] Re-authorize token with youtube.force-ssl scope for Auto-Dubbing titles: {e}")

        comment_text = as_clean_str(meta.get("pinned_comment"), "Which part surprised you most? Comment below! 👇")
        if sub_link:
            comment_text += f"\n\n👉 Don't miss tomorrow's upload: {sub_link}"
        try:
            youtube.commentThreads().insert(
                part="snippet",
                body={
                    "snippet": {
                        "videoId": video_id,
                        "topLevelComment": {"snippet": {"textOriginal": comment_text}}
                    }
                }
            ).execute()
        except Exception as e:
            print(f"[DIAGNOSTIC | {ch_name}] Pinned comment skipped: {e}")

if __name__ == "__main__":
    try:
        yt = get_youtube_service()
        ch_name, ch_handle, ch_desc = fetch_channel_identity(yt)
        meta = generate_script(ch_name, ch_desc)
        hook_clip = create_thumbnail_and_hook(
            meta.get("thumb_text", "THE HIDDEN TRUTH"),
            meta.get("thumb_query", "dramatic scene"),
            meta.get("hook_banner", "WAIT FOR THE END")
        )
        if CHANNEL_NICHE == "uk_vs_us_quiz":
            build_synced_quiz_video(meta)
        else:
            asyncio.run(make_voiceover_and_subs(meta["narration"]))
            clips = gather_visuals(meta)
            build_videos(clips, hook_clip=hook_clip)
        upload_to_youtube(yt, ch_name, ch_handle, "final_video.mp4", "thumb.jpg", meta, is_short=False)
        upload_to_youtube(yt, ch_name, ch_handle, "short_video.mp4", None, meta, is_short=True)
    except Exception as fatal_err:
        print(f"[FATAL CHANNEL ERROR | Niche: {CHANNEL_NICHE}] {fatal_err}")
        raise
