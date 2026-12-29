"""Rule baseline for the emotion of a sentence (BA US-07, KPI-2; docs/emotion.md).

One of six labels: joy, sadness, surprise, fear, anger, neutral. The rule: count the words of the
sentence that start with a marker stem of each emotion (a hand-made list, in the spirit of the emotive
vocabulary CEDR was collected with); a marker right after "не"/"ни" does not count ("не рад"). The
emotion with most markers wins; "!" strengthens joy, anger and surprise when they already have a marker,
and "?!" alone means surprise. No marker: neutral.

It is the baseline the trained models must beat (macro-F1), and the fallback of the `annotate` worker
when no trained model is installed. No dependencies.
"""
import re

LABELS = ("joy", "sadness", "surprise", "fear", "anger", "neutral")

# stems: a word counts when it starts with one; EXACT: whole words only (short or ambiguous ones)
STEMS = {
    "joy": ("радост", "радова", "рада", "радый", "счаст", "весел", "весёл", "улыб", "смея", "смеял", "смех",
            "хохот", "ликов", "восторг", "восхищ", "доволь", "прекрасн", "чудесн", "замечательн", "отличн",
            "любл", "любим", "любов", "нрав", "наслажд", "удовольств", "праздн", "поздравл", "благодар",
            "спасиб", "обожа", "ласков", "нежн", "блаженств", "торжеств", "сиял", "сияющ", "ура"),
    "sadness": ("груст", "печал", "тоск", "скорб", "плак", "плач", "слез", "слёз", "горест", "горьк",
                "несчаст", "жаль", "жалел", "сожал", "одинок", "уныл", "уныни", "разочаров", "обид",
                "страда", "умер", "умира", "смерт", "похорон", "потерял", "потеря", "отчая", "безнадёж",
                "безнадеж", "горюет", "горева", "рыда", "вздохну", "тяжко"),
    "surprise": ("удив", "неожидан", "внезапн", "изумл", "изумит", "поразит", "поражён", "поражен",
                 "ошелом", "ошеломл", "невероятн", "неужели", "оторопел", "опешил", "диковин", "чудн"),
    "fear": ("страх", "страш", "боял", "боюсь", "боит", "боять", "испуг", "пуга", "ужас", "жутк", "жуть",
             "трев", "опасн", "опасал", "паник", "дрожа", "дрожь", "трепет", "кошмар", "угроз", "насторож",
             "оробел", "робе", "замер", "похолод", "оцепен"),
    "anger": ("злой", "злая", "злые", "злоб", "злост", "злил", "злит", "разозл", "гнев", "ярост", "яростн",
              "бешен", "взбес", "раздраж", "возмущ", "негодов", "ненавид", "ненавист", "сердит", "сердил",
              "рассерд", "бесит", "проклят", "мерзк", "мерзав", "сволоч", "дурак", "идиот", "обнаглел",
              "наглец", "орал", "рявкн", "прорычал"),
}
EXACT = {"joy": {"рад", "рады"}, "sadness": {"горе", "увы"}, "surprise": {"ого", "ах", "вдруг"},
         "fear": set(), "anger": {"чёрт", "черт", "гад"}}
NEGATION = {"не", "ни"}
WORD = re.compile(r"[а-яё]+", re.IGNORECASE)


def scores(text: str) -> dict[str, float]:
    words = [w.lower() for w in WORD.findall(text)]
    s = dict.fromkeys(STEMS, 0.0)
    for i, w in enumerate(words):
        if i and words[i - 1] in NEGATION:
            continue
        for label, stems in STEMS.items():
            if w in EXACT[label] or w.startswith(stems):
                s[label] += 1
    if "!" in text:
        for label in ("joy", "anger", "surprise"):
            if s[label]:
                s[label] += 0.5
    if ("?!" in text or "!?" in text) and not any(s.values()):
        s["surprise"] = 1
    return s


def classify(text: str) -> str:
    s = scores(text)
    best = max(s, key=lambda k: s[k])        # ties: the order of STEMS
    return best if s[best] > 0 else "neutral"
