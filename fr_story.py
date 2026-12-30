import os
import json
import google.generativeai as genai

genai.configure(api_key=os.environ["GEMINI_API_KEY"])
model = genai.GenerativeModel("gemini-3.5-flash-lite")

VIRAL_FAMILY_SECRETS = [
    "What If Your GRANDMA Had Been Secretly Training You for 20 YEARS… and YOU Had No Idea?",
    "What If Your DAD Had Been Secretly Training You Since Birth… and YOU Only Found Out at 16?",
    "What If Your MOM Made You Wear Shoes That Get 1 KILO Heavier Every DAY for 10 Years?",
    "What If Your GRANDPA Secretly Trained You in a Mountain Village… and You Became SUPERHUMAN?",
    "What If Your PARENTS Pretended to Be Poor While Secretly Raising You to Beat the World's Best?"
]

LANGS = ["fr", "es", "pt", "hi", "de", "it", "ar", "ja", "ko", "id", "ru", "tr"]

def build_script(ep, cliffhanger):
    hook = VIRAL_FAMILY_SECRETS[(ep - 1) % len(VIRAL_FAMILY_SECRETS)]
    acts = [
        ("Act 1: 0:00 Hook + Baby/Childhood Origin (650 words)",
         f"Write in SECOND-PERSON POV ('You'). Start with '{hook}' connected to: {cliffhanger}. "
         "Open with a dramatic public moment at age 15 where you accidentally show superhuman strength, then rewind to when you were a baby/kid and Grandma/Dad/Mom started sneaking secret heavy weights into your daily toys and chores."),
        ("Act 2: The Absurd Daily Chores (700 words)",
         "Show you growing up from age 5 to 12 doing crazy disguised training (e.g. a 250kg broom, a 500kg water bucket, weighted backpack) while thinking it's totally normal. Include funny, fast-paced dialogue between YOU (MALE), Grandma/Mom (FEMALE), and Dad/Grandpa (MALE_2)."),
        ("Act 3: School Life & Hidden Power (700 words)",
         "At high school, bullies or a rival challenge you, thinking you are weak. You accidentally break records or lift something impossible without realizing your own strength."),
        ("Act 4: The Secret Basement / Shocking Reveal (700 words)",
         "In the final minutes, you discover the hidden training room or scale the objects, realizing the truth behind the opening question—followed by a massive public rescue or showdown."),
        ("Act 5: Tomorrow's Episode Cliffhanger (450 words)",
         "End with a mysterious rival family member or stranger appearing at your door who knows your family's secret training method.")
    ]
    scenes = []
    ctx = f"Episode {ep}. Previous note: {cliffhanger}"
    for title, inst in acts:
        prompt = (
            f"Viral TOI-style YouTube animator scriptwriter in English (second-person 'YOU' POV). Context: {ctx}. Write {title}. {inst} "
            "Break into 20-24 punchy, fast-paced scenes (25-35 words each). Alternate NARRATOR, MALE (You/Leo), MALE_2 (Dad/Grandpa/Rival), FEMALE (Grandma/Mom). "
            "In 'visual_en', ALWAYS describe the main character (smooth glossy 3D white round-headed boy in a red varsity jacket) interacting with expressive 3D cartoon family members (Grandma, Dad, Mom) in vibrant scenes. "
            "Reply ONLY as a valid JSON array: [{\"speaker\":\"NARRATOR\",\"text\":\"...\",\"visual_en\":\"...\"}]"
        )
        res = model.generate_content(prompt, generation_config={"response_mime_type": "application/json"})
        part = json.loads(res.text, strict=False)
        scenes.extend(part)
        ctx = f"Last scene: {part[-1]['text']}"

    t_prompt = f"Viral TOI-style YouTube title in English (max 65 chars) with ALL-CAPS power words based on: {hook}. Reply ONLY with the title."
    video_title = model.generate_content(t_prompt).text.strip().replace('"', '')

    q_prompt = f"Write ONE short, funny, viral pinned comment question (like 'How many days would you last in those shoes? 😂🤣') based on this story: {hook}. Reply ONLY with the comment text."
    pin_question = model.generate_content(q_prompt).text.strip().replace('"', '')
    return video_title, scenes, pin_question

def translate_metadata(title, desc):
    prompt = (
        f"Translate this English YouTube title and description into {json.dumps(LANGS)}. "
        f"Title: {title}\nDescription: {desc}\n"
        "Return ONLY valid JSON: {\"fr\": {\"title\": \"...\", \"description\": \"...\"}}"
    )
    try:
        res = model.generate_content(prompt, generation_config={"response_mime_type": "application/json"})
        raw = json.loads(res.text, strict=False)
        return {k: {"title": v["title"][:95], "description": v["description"][:4500]} for k, v in raw.items() if "title" in v}
    except Exception:
        return {}
