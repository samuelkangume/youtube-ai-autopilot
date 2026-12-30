import os
import json
import google.generativeai as genai

genai.configure(api_key=os.environ["GEMINI_API_KEY"])
model = genai.GenerativeModel("gemini-3.5-flash-lite")

THEMES = [
    "Et si ta propre famille te chassait le jour de ton mariage sans savoir que tu possédais leur maison ?",
    "Et si ta fiancée te quittait pour ton meilleur ami juste avant que tu ne deviennes milliardaire ?",
    "Et si tu découvrais que tes parents avaient échangé ton identité avec celle de ton frère à la naissance ?",
    "Et si tu faisais semblant d'être pauvre pendant 5 ans pour tester qui t'aime vraiment dans ta famille ?",
    "Et si le sans-abri que tu as aidé sous la pluie était en réalité le père secret de ton patron ?"
]

LANGS = ["en", "es", "pt", "hi", "de", "it", "ar", "ja", "ko", "id", "ru", "tr"]


def build_script(ep, cliffhanger):
    hook = THEMES[(ep - 1) % len(THEMES)]
    acts = [
        ("Acte 1 (650 mots)", f"Commence par '{hook}' lié à: {cliffhanger}. Dis dans les 10 premières secondes: 'La réponse à la toute dernière minute va te glacer le sang.'"),
        ("Acte 2 (700 mots)", "Fais dialoguer Léo (MALE) avec sa fiancée ou sa mère (FEMALE) et son frère ou patron (MALE_2) autour d'une trahison."),
        ("Acte 3 (700 mots)", "Ajoute trois rebondissements et des disputes intenses entre Léo et les autres personnages."),
        ("Acte 4 (700 mots)", "Révèle enfin la réponse choquante à la question du début face à toute la famille réunie."),
        ("Acte 5 (450 mots)", "Termine sur un mystère irrésistible entre Léo et un personnage mystérieux pour l'épisode de demain.")
    ]
    scenes = []
    ctx = f"Épisode {ep}. Précédent: {cliffhanger}"
    for title, inst in acts:
        prompt = (
            f"Scénariste viral YouTube français (style TOI). Contexte: {ctx}. Écris {title}. {inst} "
            "Découpe en 18-20 scènes courtes (35-45 mots). Alterne NARRATOR, MALE (Léo), MALE_2 (autre homme), FEMALE (femme). "
            "Dans 'visual_en', décris TOUJOURS Léo en train d'interagir avec les autres personnages 3D (ex: 'Leo arguing face to face with an angry woman in a pink dress and a man in a black suit'). "
            "Réponds UNIQUEMENT en tableau JSON valide: [{\"speaker\":\"MALE\",\"text\":\"...\",\"visual_en\":\"...\"}]"
        )
        res = model.generate_content(prompt, generation_config={"response_mime_type": "application/json"})
        part = json.loads(res.text, strict=False)
        scenes.extend(part)
        ctx = f"Dernière scène: {part[-1]['text']}"

    t_prompt = f"Titre YouTube viral en français (max 60 caractères) commençant par 'Et si...' avec '(Épisode {ep})' sur: {hook}. Réponds juste le titre."
    video_title = model.generate_content(t_prompt).text.strip().replace('"', '')
    return video_title, scenes


def translate_metadata(title, desc):
    prompt = (
        f"Translate this French YouTube title and description into {json.dumps(LANGS)}. "
        f"Title: {title}\nDescription: {desc}\n"
        "Return ONLY valid JSON: {\"en\": {\"title\": \"...\", \"description\": \"...\"}}"
    )
    try:
        res = model.generate_content(prompt, generation_config={"response_mime_type": "application/json"})
        raw = json.loads(res.text, strict=False)
        return {k: {"title": v["title"][:95], "description": v["description"][:4500]} for k, v in raw.items() if "title" in v}
    except Exception:
        return {}
