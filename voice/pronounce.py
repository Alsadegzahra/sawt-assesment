"""Pronunciation prep before TTS (CLAUDE.md: done in code, not left to the TTS voice).

TTS voices often read digits badly in Arabic: "٤٢" may come out as "four two" or
in the wrong register, and a 6-digit order ID as one huge number. So before TTS:
- order and ticket IDs (and any number with 5+ digits) are read digit by digit,
  in groups of 3: "809689" -> "ثمانية صفر تسعة، ستة ثمانية تسعة"
- Latin letters in an ID are read the way Saudis say them: "C" -> "سي"
- times "06:00" -> "ستة", "01:30" -> "واحد ونص", "06:00-01:00" -> "ستة إلى واحد"
- every other number (prices, quantities, minutes) -> Arabic words: 42 -> "اثنين وأربعين"
- before "دقيقة" (feminine) the number agrees: 15 -> "خمس عشرة دقيقة", 35 -> "خمس وثلاثين"

Known simplification: other nouns are not checked for gender (ريال is masculine, which
is the default form); the noun itself (دقيقة/دقائق) is left as the agent wrote it.
The spoken form is everyday Saudi-friendly, not formal MSA.
"""
import re

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

ONES = ["صفر", "واحد", "اثنين", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة"]
TEENS = ["عشرة", "أحد عشر", "اثنا عشر", "ثلاثة عشر", "أربعة عشر", "خمسة عشر", "ستة عشر",
         "سبعة عشر", "ثمانية عشر", "تسعة عشر"]
TENS = ["", "", "عشرين", "ثلاثين", "أربعين", "خمسين", "ستين", "سبعين", "ثمانين", "تسعين"]
HUNDREDS = ["", "مية", "ميتين", "ثلاثمية", "أربعمية", "خمسمية", "ستمية", "سبعمية", "ثمانمية",
            "تسعمية"]
# Feminine forms (for دقيقة): 3-10 drop the ة; teens end in "عشرة".
ONES_FEMININE = ["صفر", "وحدة", "ثنتين", "ثلاث", "أربع", "خمس", "ست", "سبع", "ثمان", "تسع"]
TEENS_FEMININE = ["عشر", "إحدى عشرة", "اثنتا عشرة", "ثلاث عشرة", "أربع عشرة", "خمس عشرة",
                  "ست عشرة", "سبع عشرة", "ثماني عشرة", "تسع عشرة"]
THOUSANDS_3_TO_10 = {3: "ثلاث", 4: "أربع", 5: "خمس", 6: "ست", 7: "سبع", 8: "ثمان", 9: "تسع",
                     10: "عشر"}
LETTERS = {"A": "إيه", "B": "بي", "C": "سي", "D": "دي", "E": "إي", "F": "إف", "G": "جي",
           "H": "إتش", "I": "آي", "J": "جيه", "K": "كيه", "L": "إل", "M": "إم", "N": "إن",
           "O": "أو", "P": "بي", "Q": "كيو", "R": "آر", "S": "إس", "T": "تي", "U": "يو",
           "V": "في", "W": "دبليو", "X": "إكس", "Y": "واي", "Z": "زد"}

# Borrowed menu words respelled so TTS says them the Saudi way (TTS text only; the agent's
# reply, the log's reply text and the menu are unchanged). "برجر" was said once with an
# American accent and once as "borjer"; "برقر" gives the Saudi hard g.
LOANWORDS = {"برجر": "برقر"}

# Place names the way Riyadh says them (TTS text only, like LOANWORDS). Olaya is "al-Olayya"
# with a doubled y; the shadda asks TTS for it (confirmed by ear, see docs/notes/13-testing.md).
PLACE_NAMES = {"العليا": "العليّا"}

GROUP_SIZE = 3
LONG_NUMBER = re.compile(r"\d{5,}")
TIME = re.compile(r"\b(\d{1,2}):(\d{2})\b")
TIME_RANGE = re.compile(r"(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})")
NUMBER = re.compile(r"\d+")
MINUTES = re.compile(r"\d+(?=\s*(?:دقيقة|دقايق|دقائق))")  # a number counting minutes


def number_words(n: int, feminine: bool = False) -> str:
    """0 <= n < 1,000,000 as Arabic words: 42 -> 'اثنين وأربعين', 250 -> 'ميتين وخمسين'.
    feminine=True for a feminine noun such as دقيقة: 15 -> 'خمس عشرة', 35 -> 'خمس وثلاثين'."""
    if not 0 <= n < 1_000_000:
        raise ValueError(f"number out of range: {n}")
    ones_words = ONES_FEMININE if feminine else ONES
    if n < 10:
        return ones_words[n]
    if n < 20:
        return (TEENS_FEMININE if feminine else TEENS)[n - 10]
    if n < 100:
        ones, tens = n % 10, n // 10
        return TENS[tens] if ones == 0 else f"{ones_words[ones]} و{TENS[tens]}"
    if n < 1000:
        rest = n % 100
        return HUNDREDS[n // 100] + (f" و{number_words(rest, feminine)}" if rest else "")
    thousands, rest = divmod(n, 1000)
    if thousands == 1:
        head = "ألف"
    elif thousands == 2:
        head = "ألفين"
    elif thousands in THOUSANDS_3_TO_10:
        head = f"{THOUSANDS_3_TO_10[thousands]} آلاف"
    else:
        head = f"{number_words(thousands)} ألف"
    return head + (f" و{number_words(rest, feminine)}" if rest else "")


def spell_id(code: str) -> str:
    """'C99925' -> 'سي، تسعة تسعة تسعة، اثنين خمسة'; digits in groups of 3, letters one by one."""
    parts = []
    for token in re.findall(r"[A-Za-z]|\d+", code):
        if token.isdigit():
            groups = [token[i:i + GROUP_SIZE] for i in range(0, len(token), GROUP_SIZE)]
            parts += [" ".join(ONES[int(d)] for d in group) for group in groups]
        else:
            parts.append(LETTERS[token.upper()])
    return "، ".join(parts)


def time_words(hour: int, minute: int) -> str:
    """'01:30' -> 'واحد ونص'; 24-hour times are said on the 12-hour clock."""
    hour = hour % 12 or 12
    if minute == 0:
        return number_words(hour)
    if minute == 30:
        return f"{number_words(hour)} ونص"
    if minute == 15:
        return f"{number_words(hour)} وربع"
    return f"{number_words(hour)} و{number_words(minute)} دقيقة"


def prepare_for_tts(text: str, ids: tuple[str, ...] = ()) -> str:
    """The reply as it should be spoken. `ids`: order/ticket IDs to read in groups."""
    text = text.translate(ARABIC_DIGITS)
    for code in sorted((c for c in ids if c), key=len, reverse=True):
        text = text.replace(code, spell_id(code))
    text = LONG_NUMBER.sub(lambda m: spell_id(m.group()), text)
    text = TIME_RANGE.sub(r"\1 إلى \2", text)  # "06:00-01:00" -> "06:00 إلى 01:00"
    text = TIME.sub(lambda m: time_words(int(m.group(1)), int(m.group(2))), text)
    text = MINUTES.sub(lambda m: number_words(int(m.group()), feminine=True), text)
    text = NUMBER.sub(lambda m: number_words(int(m.group())), text)
    text = text.replace("×", " ").replace("SAR", "ريال")
    for word, spoken in (LOANWORDS | PLACE_NAMES).items():
        text = text.replace(word, spoken)  # also inside "البرجر", "وبرجر"
    return re.sub(r"[ \t]+", " ", text).strip()
