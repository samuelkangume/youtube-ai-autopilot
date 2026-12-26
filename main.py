import os
import re
import glob
import json
import time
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

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
PIXABAY_KEY = os.environ["PIXABAY_API_KEY"]
CLIENT_ID = os.environ["YOUTUBE_CLIENT_ID"]
CLIENT_SECRET = os.environ["YOUTUBE_CLIENT_SECRET"]
REFRESH_TOKEN = os.environ["YOUTUBE_REFRESH_TOKEN"]

CHANNEL_NICHE = os.environ.get("CHANNEL_NICHE", "ai_automation")
CHANNEL_STYLE = os.environ.get("CHANNEL_STYLE", "auto")

NICHE_DESCRIPTIONS = {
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
    "quiet_wealth_mindset": "wealth psychology, stoic habits, negotiation silence tricks, overcoming dopamine traps",
    "uk_vs_us_quiz": "British vs American English vocabulary quizzes, food names, car terms, everyday object differences",
    "ocean_earth_mysteries": "deep sea creatures, Mariana trench secrets, unexplained ocean sounds, extreme Earth phenomena",
    "mega_engineering": "longest underwater tunnels, giant container ships, earthquake-proof mega bridges, impossible construction",
    "aviation_military": "stealth fighter jet radar evasion, nuclear submarine life, fastest military aircraft in history",
    "health_longevity": "reversing brain aging, deep sleep habits, cutting sugar effects, centenarian longevity science, cortisol control",
    "b2b_growth": "landing $5k/month agency retainers, outbound B2B sales systems, irresistible offers, LinkedIn B2B funnels",
    "twenty_year_vision": "future of 2046, AI and humanoid robots reshaping jobs, future billion-dollar industries, 120-year lifespans"
}

FALLBACK_TOPICS = {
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
    "quiet_wealth_mindset": ["7 Psychology Tricks Rich People Use to Stay Calm Under Pressure"],
    "uk_vs_us_quiz": ["British vs American English: 10 Everyday Objects With Different Names"],
    "ocean_earth_mysteries": ["What Happens at the Bottom of the Mariana Trench?"],
    "mega_engineering": ["How Engineers Built the World's Longest Underwater Tunnel"],
    "aviation_military": ["How Stealth Fighter Jets Become Invisible to Enemy Radar"],
    "health_longevity": ["7 Daily Habits That Reverse Brain Aging and Boost Deep Sleep"],
    "b2b_growth": ["How B2B Agencies Land $5,000/Month Retainer Clients Without Cold Calling"],
    "twenty_year_vision": ["What the World Will Look Like in 2046: AI, Energy, and Space Cities"]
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
    if CHANNEL_NICHE in {"personal_finance", "credit_and_debt", "quiet_wealth_mindset"}:
        return "stick_figure"
    if CHANNEL_NICHE in {"ai_automation", "saas_side_hustles", "b2b_growth", "health_longevity"}:
        return "3d_character"
    if CHANNEL_NICHE in {"aviation_military", "mega_engineering", "twenty_year_vision"}:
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
            print(f"Server busy, retrying in 15s... ({e})")
            time.sleep(15)

def pick_fresh_topic():
    niche_desc = NICHE_DESCRIPTIONS.get(CHANNEL_NICHE, "high-value educational insights")
    unique_seed = f"{datetime.utcnow().strftime('%Y-%m-%d-%H')}-{random.randint(1000, 99999)}"
    idea_prompt = f"""
    You are a viral YouTube strategist. Generate 10 completely unique, never-repeated, high-CTR video topic ideas for the niche: "{CHANNEL_NICHE}" ({niche_desc}).
    Randomness seed: {unique_seed}.
    Make sure the topics are evergreen, deeply engaging, and 100% safe for YouTube monetization.
    Return ONLY valid JSON: {{"topics": ["Topic 1", "Topic 2", ...]}}
    """
    try:
        data = json.loads(call_gemini_with_retry(idea_prompt, as_json=True))
        topics = data.get("topics", [])
        if topics:
            chosen = random.choice(topics)
            print(f"Generated fresh topic for {CHANNEL_NICHE}: {chosen}")
            return chosen
    except Exception as e:
        print(f"Topic generator fallback triggered: {e}")
    return random.choice(FALLBACK_TOPICS.get(CHANNEL_NICHE, ["Top 5 Secrets Nobody Tells You"]))

def generate_script():
    topic = pick_fresh_topic()

    if CHANNEL_NICHE == "uk_vs_us_quiz":
        quiz_prompt = f"""
        Create a brand-new 10-round UK vs US English countdown quiz on: "{topic}".
        Use 10 fresh everyday objects, foods, clothing, or household items that British and American people call different names.
        Return ONLY valid JSON:
        - "title": catchy title under 60 chars (e.g. "95% Fail This UK vs US Word Test!")
        - "short_title": punchy title under 45 chars ending with #Shorts
        - "thumb_text": "UK VS US TEST"
        - "thumb_query": "british american flags colorful"
        - "description": 2-sentence quiz challenge description
        - "pinned_comment": fun question asking viewers their score out of 10
        - "tags": ["uk vs us", "english quiz", "trivia", "shorts"]
        - "rounds": list of 10 objects, each with:
          - "item_query": 2-word object name for photo search (e.g. "eggplant", "clothespin", "flashlight")
          - "uk_word": British word
          - "us_word": American word
        """
        meta = json.loads(call_gemini_with_retry(quiz_prompt, as_json=True))
        rounds = meta.get("rounds", [])
        if not rounds:
            rounds = [
                {"item_query": "eggplant", "uk_word": "Aubergine", "us_word": "Eggplant"},
                {"item_query": "clothespin", "uk_word": "Clothes Peg", "us_word": "Clothespin"},
                {"item_query": "flashlight", "uk_word": "Torch", "us_word": "Flashlight"},
                {"item_query": "zucchini", "uk_word": "Courgette", "us_word": "Zucchini"},
                {"item_query": "ladybug", "uk_word": "Ladybird", "us_word": "Ladybug"}
            ]
            meta["rounds"] = rounds
        narration_parts = ["Can you guess both the British and American names before the 3 second timer runs out? Let's test your brain!"]
        for i, r in enumerate(rounds, 1):
            narration_parts.append(f"Round {i}. What is this called in the UK versus the US? Three, two, one! In the UK it's {r['uk_word']}, and in the US it's {r['us_word']}.")
        narration_parts.append("Comment your score out of 10 below and subscribe for daily brain challenges!")
        meta["narration"] = "\n".join(narration_parts)
        meta["search_queries"] = [r["item_query"] for r in rounds]
        return meta

    meta_prompt = f"""
    Create viral, high-CTR YouTube metadata for: "{topic}" (Niche: {CHANNEL_NICHE}).
    Return ONLY valid JSON with keys:
    - "title": high-curiosity catchy title under 62 chars using power words (Secret, Mistake, Truth, Exposed, Exact)
    - "short_title": scroll-stopping 45-char vertical Short title ending with #Shorts
    - "thumb_text": 3 bold uppercase curiosity words for thumbnail (e.g. "STOP DOING THIS" or "THE HIDDEN TRUTH")
    - "thumb_query": 3-word vivid visual scene description for thumbnail and opening hook frame
    - "description": 3-sentence engaging summary with timestamps (0:00 Hook, 0:45 Key Breakdown, 4:30 Action Plan)
    - "pinned_comment": 1 engaging question related to the video to spark viewer comments
    - "tags": list of 12 high-RPM SEO tags
    - "search_queries": list of 20 distinct 3-word visual scene prompts matching every single beat of the video
    """
    meta = json.loads(call_gemini_with_retry(meta_prompt, as_json=True))

    script_prompt = f"""
    Write a captivating, fast-paced 4-minute spoken YouTube script (~650 words) titled: "{meta['title']}".
    Rules:
    - Start with an irresistible 15-second pattern-interrupt hook (a shocking fact, bold question, or immediate promise).
    - Deliver 4 clear, high-value sections in punchy, conversational English. Keep sentences short and rhythmic.
    - Separate each section into its own paragraph.
    - End with a strong takeaway and 2 sentences inviting viewers to grab the free resources at the top of the description and subscribe.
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
    voices = ["en-US-AndrewNeural", "en-US-BrianNeural", "en-US-GuyNeural", "en-US-ChristopherNeural"]
    for attempt in range(5):
        voice = voices[attempt % len(voices)]
        try:
            communicate = edge_tts.Communicate(text_chunk, voice, rate="+6%")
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

def build_quiz_card(item_img_path, uk_word, us_word, reveal=False, out_path="quiz_card.jpg"):
    card = Image.new("RGB", (1280, 720), (245, 240, 225))
    draw = ImageDraw.Draw(card)
    for x in range(0, 1280, 160):
        draw.rectangle([x, 0, x + 80, 720], fill=(235, 228, 208))
    draw.line([(640, 0), (640, 720)], fill=(180, 170, 150), width=6)

    try:
        font_hdr = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 48)
        font_ans = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 64)
    except Exception:
        font_hdr = font_ans = ImageFont.load_default()

    draw.text((180, 50), "UK ENGLISH", fill=(20, 40, 110), font=font_hdr)
    draw.text((810, 50), "US ENGLISH", fill=(160, 20, 30), font=font_hdr)

    if os.path.exists(item_img_path):
        item = Image.open(item_img_path).convert("RGB").resize((340, 340))
        card.paste(item, (470, 180))
        draw.rectangle([470, 180, 810, 520], outline=(40, 40, 40), width=6)

    left_txt = uk_word.upper() if reveal else "3... 2... 1..."
    right_txt = us_word.upper() if reveal else "WHAT IS IT?"
    draw.text((140, 580), left_txt, fill=(10, 120, 40) if reveal else (80, 80, 80), font=font_ans)
    draw.text((770, 580), right_txt, fill=(10, 120, 40) if reveal else (80, 80, 80), font=font_ans)
    card.save(out_path, quality=95)
def fetch_single_image(query, style_hint, out_file):
    slash = chr(47)
    prompt = urllib.parse.quote(f"{query}, {style_hint}")
    img_url = f"https:{slash}{slash}image.pollinations.ai{slash}prompt{slash}{prompt}?width=1280&height=720&seed={random.randint(1,999999)}&nologo=true"
    try:
        resp = requests.get(img_url, timeout=18)
        if resp.status_code == 200 and len(resp.content) > 5000:
            with open(out_file, "wb") as f:
                f.write(resp.content)
            return True
    except Exception:
        pass

    pixabay_api = f"https:{slash}{slash}pixabay.com{slash}api{slash}"
    for q_term in (query, "technology business nature"):
        try:
            params = {"key": PIXABAY_KEY, "q": q_term, "image_type": "photo", "orientation": "horizontal", "per_page": 8}
            hits = requests.get(pixabay_api, params=params, timeout=10).json().get("hits", [])
            if hits:
                chosen = random.choice(hits)
                with open(out_file, "wb") as f:
                    f.write(requests.get(chosen["largeImageURL"], timeout=12).content)
                return True
        except Exception:
            pass
    return False
def encode_animated_clip(img_file, clip_file, idx=0, duration=3.5):
    vf = (
        "scale=1400:788,crop=1280:720:'(in_w-out_w)/2+((in_w-out_w)/2)*sin(t*0.8)':'(in_h-out_h)/2',fps=30"
        if idx % 2 == 0 else
        "scale=1400:788,crop=1280:720:'(in_w-out_w)/2':'(in_h-out_h)/2+((in_h-out_h)/2)*cos(t*0.8)',fps=30"
    )
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", img_file,
        "-vf", vf,
        "-t", str(duration), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-pix_fmt", "yuv420p",
        clip_file
    ], check=True)
    return clip_file

def _download_and_encode_scene(args):
    idx, q, style_hint = args
    img_file = f"scene_img_{idx}.jpg"
    clip_file = f"scene_clip_{idx}.mp4"
    if fetch_single_image(q, style_hint, img_file):
        encode_animated_clip(img_file, clip_file, idx=idx, duration=3.5)
        return idx, clip_file
    return idx, None

def gather_visuals(meta):
    style_hint = STYLE_PROMPTS.get(resolve_style(), STYLE_PROMPTS["cinematic"])

    if CHANNEL_NICHE == "uk_vs_us_quiz":
        quiz_clips = []
        for idx, r in enumerate(meta.get("rounds", [])):
            raw_img = f"quiz_item_{idx}.jpg"
            fetch_single_image(r.get("item_query", "everyday object"), "clean studio product photo white background", raw_img)
            q_card = f"quiz_q_{idx}.jpg"
            a_card = f"quiz_a_{idx}.jpg"
            build_quiz_card(raw_img, r.get("uk_word", ""), r.get("us_word", ""), reveal=False, out_path=q_card)
            build_quiz_card(raw_img, r.get("uk_word", ""), r.get("us_word", ""), reveal=True, out_path=a_card)
            quiz_clips.append(encode_animated_clip(q_card, f"quiz_clip_q_{idx}.mp4", idx=idx, duration=4.0))
            quiz_clips.append(encode_animated_clip(a_card, f"quiz_clip_a_{idx}.mp4", idx=idx+1, duration=3.5))
        return quiz_clips

    queries = meta.get("search_queries", [])
    tasks = [(idx, q, style_hint) for idx, q in enumerate(queries)]
    results = []
    with ThreadPoolExecutor(max_workers=4) as executor:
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
def get_background_music(voice_duration, out_music="bg_music.mp3"):
    local_music = glob.glob("music/*.mp3")
    if local_music:
        subprocess.run([
            "ffmpeg", "-y", "-stream_loop", "-1", "-i", random.choice(local_music),
            "-t", str(voice_duration + 2), "-c:a", "libmp3lame", "-q:a", "4", out_music
        ], check=True)
        return out_music

    # Niche-matched royalty-free ambient synth moods
    if CHANNEL_NICHE in {"what_if_stories", "weird_history", "gaming_lore", "ocean_earth_mysteries", "aviation_military", "cybersecurity"}:
        # Dramatic A-Minor chord
        chosen_chord = "0.025*sin(2*PI*110.00*t)+0.02*sin(2*PI*130.81*t)+0.015*sin(2*PI*164.81*t)"
    elif CHANNEL_NICHE in {"ai_automation", "saas_side_hustles", "b2b_growth", "twenty_year_vision", "mega_engineering", "uk_vs_us_quiz"}:
        # Uplifting F-Major chord
        chosen_chord = "0.025*sin(2*PI*174.61*t)+0.02*sin(2*PI*220.00*t)+0.015*sin(2*PI*261.63*t)"
    else:
        # Calm C-Major chord (Finance, Investing, Health, Real Estate, Mindset)
        chosen_chord = "0.025*sin(2*PI*130.81*t)+0.02*sin(2*PI*164.81*t)+0.015*sin(2*PI*196.00*t)"

    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"aevalsrc={chosen_chord}:d={voice_duration + 2}",
        "-af", "lowpass=f=360,aecho=0.8:0.88:60:0.4", out_music
    ], check=True)
    return out_music

def create_thumbnail_and_hook(thumb_text, thumb_query="dramatic scene", output_img="thumb.jpg"):
    style_hint = STYLE_PROMPTS.get(resolve_style(), STYLE_PROMPTS["cinematic"])
    img = None
    if fetch_single_image(thumb_query, style_hint, "thumb_bg.jpg"):
        img = Image.open("thumb_bg.jpg").convert("RGB").resize((1280, 720))
        img = ImageEnhance.Brightness(img).enhance(0.72)
        img = ImageEnhance.Contrast(img).enhance(1.28)
    if img is None:
        img = Image.new("RGB", (1280, 720), color=(12, 18, 38))

    # Animated opening hook clip (first 3.5s so autoplay grabs viewers immediately)
    img.save("hook_clean.jpg", quality=95)
    hook_clip = encode_animated_clip("hook_clean.jpg", "hook_intro.mp4", idx=0, duration=3.5)

    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 1260, 700], outline=(255, 220, 0), width=12)
    draw.rectangle([60, 560, 440, 640], fill=(255, 35, 75))

    try:
        font_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 115)
        font_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 40)
    except Exception:
        font_big = font_badge = ImageFont.load_default()

    draw.text((88, 574), "WATCH THIS", fill=(255, 255, 255), font=font_badge)
    words = thumb_text.upper().split()
    lines = [" ".join(words[:2]), " ".join(words[2:4])] if len(words) > 2 else [" ".join(words)]
    y = 130
    for idx, line in enumerate(lines):
        fill_color = (255, 235, 0) if idx == 0 else (255, 255, 255)
        for dx in (-7, 0, 7):
            for dy in (-7, 0, 7):
                draw.text((85 + dx, y + dy), line, fill=(0, 0, 0), font=font_big)
        draw.text((85, y), line, fill=fill_color, font=font_big)
        y += 148
    img.save(output_img, quality=95)
    return hook_clip

def build_videos(clip_files, hook_clip=None, audio_file="voice.mp3", long_srt="subs_long.srt", short_srt="subs_short.srt", output_file="final_video.mp4", short_file="short_video.mp4"):
    voice_duration = get_audio_duration(audio_file)
    bg_music = get_background_music(voice_duration)

    needed_clips = int(voice_duration // 3.5) + 6
    with open("clips.txt", "w", encoding="utf-8") as f:
        pool = []
        if hook_clip and os.path.exists(hook_clip):
            pool.append(hook_clip)
        while len(pool) < needed_clips:
            batch = list(clip_files)
            if CHANNEL_NICHE != "uk_vs_us_quiz":
                random.shuffle(batch)
            pool.extend(batch)
        for c in pool[:needed_clips]:
            f.write(f"file '{os.path.abspath(c)}'\n")

    # Main 16:9 video (with safe fallback if subtitle filter ever fails)
    has_long_subs = os.path.exists(long_srt) and os.path.getsize(long_srt) > 10
    long_style = "FontSize=22,PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,Outline=2,Shadow=1,MarginV=35"
    try:
        cmd_long = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
            "-i", audio_file, "-i", bg_music,
            "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.18[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]"
        ]
        if has_long_subs:
            cmd_long += ["-vf", f"subtitles={long_srt}:force_style='{long_style}'"]
        cmd_long += ["-c:v", "libx264", "-preset", "fast", "-crf", "22", "-c:a", "aac", "-b:a", "192k", "-t", str(voice_duration), output_file]
        subprocess.run(cmd_long, check=True)
    except subprocess.CalledProcessError:
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
            "-i", audio_file, "-i", bg_music,
            "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.18[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-c:a", "aac", "-b:a", "192k",
            "-t", str(voice_duration), output_file
        ], check=True)

    # Vertical 9:16 Short (with safe fallback)
    short_len = min(58.0, voice_duration)
    has_short_subs = os.path.exists(short_srt) and os.path.getsize(short_srt) > 10
    short_style = "FontSize=13,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,Shadow=1,Alignment=2,MarginV=65"
    try:
        vf_short = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"
        if has_short_subs:
            vf_short += f",subtitles={short_srt}:force_style='{short_style}'"
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
            "-i", audio_file, "-i", bg_music,
            "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.20[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-vf", vf_short,
            "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-c:a", "aac", "-b:a", "192k",
            "-t", str(short_len), short_file
        ], check=True)
    except subprocess.CalledProcessError:
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "clips.txt",
            "-i", audio_file, "-i", bg_music,
            "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.20[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
            "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-c:a", "aac", "-b:a", "192k",
            "-t", str(short_len), short_file
        ], check=True)
def upload_to_youtube(video_file, thumb_file, meta, is_short=False):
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

    youtube = build("youtube", "v3", credentials=creds)
    affiliates = load_affiliate_links()
    clean_tag = CHANNEL_NICHE.replace("_", "")

    if is_short:
        title = meta.get("short_title", meta["title"][:55] + " #Shorts")[:95]
        full_description = f"{affiliates}\n\nWatch the full breakdown on our channel!\n#Shorts #{clean_tag} #Viral"
    else:
        title = meta["title"][:95]
        full_description = f"{affiliates}\n\n{meta['description']}\n\nSubscribe for daily insights!\n#{clean_tag} #2027"

    body = {
        "snippet": {
            "title": title, "description": full_description, "tags": meta["tags"],
            "categoryId": "22" if CHANNEL_NICHE in {"what_if_stories", "weird_history", "gaming_lore", "uk_vs_us_quiz"} else "28"
        },
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
    }
    response = youtube.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(video_file, chunksize=-1, resumable=True)).execute()
    video_id = response["id"]
    print(f"Uploaded {'58s Short' if is_short else 'Main Video'} ID:", video_id)

    if not is_short:
        if thumb_file and os.path.exists(thumb_file):
            try:
                youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(thumb_file)).execute()
            except Exception as e:
                print("Thumbnail note:", e)
        comment_text = meta.get("pinned_comment", "Which part of this breakdown was most helpful? Comment below! 👇")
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
            print("Comment note:", e)

if __name__ == "__main__":
    meta = generate_script()
    asyncio.run(make_voiceover_and_subs(meta["narration"]))
    hook_clip = create_thumbnail_and_hook(meta.get("thumb_text", "THE HIDDEN TRUTH"), meta.get("thumb_query", "dramatic scene"))
    clips = gather_visuals(meta)
    build_videos(clips, hook_clip=hook_clip)
    upload_to_youtube("final_video.mp4", "thumb.jpg", meta, is_short=False)
    upload_to_youtube("short_video.mp4", None, meta, is_short=True)
