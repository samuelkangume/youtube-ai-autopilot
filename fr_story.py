import os
import json
import time
from google import genai
from google.genai import types

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
TEXT_MODEL = os.environ.get("TEXT_MODEL", "gemini-3.5-flash-lite")

HERO = "Kazi"
LANGS = ["fr", "es", "pt", "hi", "de", "it", "ar", "ja", "ko", "id", "ru", "tr", "vi", "sw"]

PREMISES = [
    "What if every lie you told made your shadow grow bigger?",
    "What if your grandma's old radio played tomorrow's news?",
    "What if you had only 100 words left to speak in your whole life?",
    "What if your phone battery was your life battery?",
    "What if you could stop time, but you aged while it was stopped?",
    "What if everyone in the world forgot you except your little sister?",
    "What if you could see the price of everything, even friendship?",
    "What if gravity switched off only for you?",
]


def clean_tags(text):
    return str(text).replace("<", "").replace(">", "")


def ask(prompt, as_json=True, tries=4):
    last = None
    for n in range(tries):
        try:
            cfg = types.GenerateContentConfig(response_mime_type="application/json") if as_json else None
            res = client.models.generate_content(model=TEXT_MODEL, contents=prompt, config=cfg)
            return json.loads(res.text, strict=False) if as_json else res.text.strip()
        except Exception as e:
            last = e
            time.sleep(10 * (n + 1))
    raise RuntimeError(f"Gemini failed after {tries} tries: {last}")


def make_outline(premise, used):
    return ask(
        "You plan an original 20-minute animated 'What If' story in simple English, second person ('you'). "
        f"The viewer IS the hero, {HERO}, age 15. Premise: {premise}\n"
        f"Do not copy any existing channel's story. Avoid these earlier stories: {used[-20:]}.\n"
        "Rules: the first sentence drops us into danger or shock. One big question is opened in the first "
        "15 seconds and ANSWERED clearly in act 5. Every act ends on a new smaller question. The story centres "
        "on the viewer's own family (a parent, sibling or grandparent), and ends on an emotional family moment, "
        "not just a personal win. Include real emotion (fear, shame, love, sacrifice, victory) and one surprise twist.\n"
        'Return JSON: {"title": "max 65 chars, catchy, with ALL-CAPS power words", "thumb_text": "2-4 words", '
        '"thumb_visual": "one dramatic moment", "big_question": "...", "answer": "...", '
        '"acts": ["beats of act 1", "act 2", "act 3", "act 4", "act 5"], '
        '"cast": "exact looks of every side character", "pin_question": "short question viewers want to answer"}'
    )


def write_act(outline, n, previous, fix=""):
    scenes = ask(
        f"Write act {n + 1} of 5 of this story.\n"
        f"Plan: {json.dumps(outline, ensure_ascii=False)}\n"
        f"Previous lines: {previous}\n{fix}\n"
        "Write 22 scenes, 26-32 words each. Short punchy sentences. Mostly dialogue and action. No filler. "
        f"Speakers: NARRATOR, MALE ({HERO}), MALE_2 (older man or rival), FEMALE (mother, grandma, friend). "
        + ("Scene 1 is a shocking hook under 14 words. " if n == 0 else "")
        + ("Answer the big question fully, give an emotional family ending, then one line inviting a comment. " if n == 4 else "")
        + "visual: describe only this frame (action, faces, place, camera angle). "
        "emotion: calm, shock, sad or happy. caption: 0-3 big words on key moments only, otherwise empty.\n"
        'Return a JSON array: [{"speaker":"","text":"","visual":"","emotion":"","caption":""}]'
    )
    if not isinstance(scenes, list):
        scenes = []
    good = [s for s in scenes if isinstance(s, dict) and s.get("text")]
    if len(good) < 15:
        raise RuntimeError(f"Act {n + 1} came back with only {len(good)} usable scenes")
    return good


def review(outline, acts):
    text = "\n".join(f"ACT {i + 1}: " + " ".join(s["text"] for s in a) for i, a in enumerate(acts))
    report = ask(
        "You are a harsh YouTube retention editor. Score 1-10: hook, curiosity, emotion, no_repetition, payoff. "
        f"Big question: {outline.get('big_question', '')}\n{text}\n"
        'Return JSON: {"scores": {"hook": 0, "curiosity": 0, "emotion": 0, "no_repetition": 0, "payoff": 0}, '
        '"weak_acts": [{"act": 1, "fix": "what to change"}]}'
    )
    return report if isinstance(report, dict) else {}


def build_script(ep, used):
    if ep <= len(PREMISES):
        premise = PREMISES[ep - 1]
    else:
        premise = ask(
            f"Invent one fresh, emotional 'What if you...' premise about family, unlike these: {used[-30:]}. "
            "Reply with the question only.",
            as_json=False,
        )
    outline = make_outline(premise, used)

    acts = []
    for n in range(5):
        prev = " ".join(s["text"] for s in acts[-1][-4:]) if acts else "none"
        acts.append(write_act(outline, n, prev))

    report = review(outline, acts)
    print("Script check:", report.get("scores"))
    for w in (report.get("weak_acts") or [])[:2]:
        if not isinstance(w, dict):
            continue
        try:
            n = int(w.get("act", 0)) - 1
        except (TypeError, ValueError):
            continue
        if 0 <= n < 5:
            prev = " ".join(s["text"] for s in acts[n - 1][-4:]) if n else "none"
            acts[n] = write_act(outline, n, prev, fix=f"Improve: {w.get('fix', '')}. Keep the same events.")

    scenes = [s for a in acts for s in a]
    return premise, outline, scenes


def translate_metadata(title, desc):
    try:
        raw = ask(
            f"Translate this YouTube title and short description into these language codes: {LANGS}. "
            "Make titles catchy and natural, not word-for-word. Keep the same meaning. "
            f"Title: {title}\nDescription: {desc}\n"
            'Return JSON like {"fr": {"title": "...", "description": "..."}}, one key per language code.'
        )
        out = {}
        for code, v in raw.items():
            if code in LANGS and isinstance(v, dict) and v.get("title"):
                out[code] = {
                    "title": clean_tags(v["title"])[:95],
                    "description": clean_tags(v.get("description", desc))[:4500],
                }
        return out
    except Exception as e:
        print("Translation skipped:", e)
        return {}
