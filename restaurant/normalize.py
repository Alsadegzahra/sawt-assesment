"""Arabic text normalisation for matching what a caller says against our data.

STT output and our data can spell the same word differently (الصحافة / الصحافه,
أ / ا, ى / ي, with or without diacritics, Arabic or Western digits). We never
show normalised text to the caller; it is only used to compare two strings.
"""
import re

# Harakat (fathatan .. sukun) and the superscript alef. They change the sound,
# not the word, and STT output may or may not include them.
_DIACRITICS = re.compile("[ً-ْٰ]")
_TATWEEL = "ـ"  # the stretching character in "شـــاورما"

_LETTER_MAP = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",  # alef forms -> bare alef
    "ة": "ه",  # taa marbuta -> haa
    "ى": "ي",  # alef maqsura -> yaa
})

# Arabic-Indic (٠-٩) and Eastern Arabic-Indic / Persian (۰-۹) digits -> 0-9
_DIGIT_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# Anything that is not a letter, digit or space becomes a space (، ؟ . , - etc.)
_PUNCTUATION = re.compile(r"[^\w\s]")


def normalize(text: str) -> str:
    """Character-level normalisation: same word, same output."""
    text = text.lower()
    text = _DIACRITICS.sub("", text)
    text = text.replace(_TATWEEL, "")
    text = text.translate(_LETTER_MAP)
    text = text.translate(_DIGIT_MAP)
    text = _PUNCTUATION.sub(" ", text)
    return " ".join(text.split())  # collapse runs of spaces, trim the ends


def strip_al(word: str) -> str:
    """Drop a leading "ال" (the article): الصحافه -> صحافه.

    Only when at least two letters remain, so short words are left alone.
    """
    if word.startswith("ال") and len(word) >= 4:
        return word[2:]
    return word


def match_key(text: str) -> str:
    """Key for comparing names: normalise, then drop "ال" from every word."""
    return " ".join(strip_al(word) for word in normalize(text).split())
