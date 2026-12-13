"""Tests for voice/pronounce.py (no AI, no audio)."""
import pytest

from voice.pronounce import number_words, prepare_for_tts, spell_id, time_words


@pytest.mark.parametrize("n, words", [
    (0, "صفر"), (7, "سبعة"), (10, "عشرة"), (12, "اثنا عشر"), (20, "عشرين"),
    (42, "اثنين وأربعين"), (99, "تسعة وتسعين"), (100, "مية"), (200, "ميتين"),
    (250, "ميتين وخمسين"), (305, "ثلاثمية وخمسة"), (1000, "ألف"), (2000, "ألفين"),
    (3500, "ثلاث آلاف وخمسمية"), (12000, "اثنا عشر ألف"),
])
def test_number_words(n, words):
    assert number_words(n) == words


def test_number_words_out_of_range():
    with pytest.raises(ValueError):
        number_words(1_000_000)


def test_spell_order_id_in_groups():
    assert spell_id("809689") == "ثمانية صفر تسعة، ستة ثمانية تسعة"


def test_spell_ticket_id_with_letter():
    assert spell_id("C99925") == "سي، تسعة تسعة تسعة، اثنين خمسة"


@pytest.mark.parametrize("hour, minute, words", [
    (6, 0, "ستة"), (1, 0, "واحد"), (13, 30, "واحد ونص"), (0, 0, "اثنا عشر"), (9, 15, "تسعة وربع"),
])
def test_time_words(hour, minute, words):
    assert time_words(hour, minute) == words


def test_prices_and_minutes_with_arabic_digits():
    spoken = prepare_for_tts("المجموع ٤٢ ريال، ويوصلك خلال ٣٠ دقيقة.")
    assert spoken == "المجموع اثنين وأربعين ريال، ويوصلك خلال ثلاثين دقيقة."


def test_order_id_read_in_groups_not_as_a_number():
    spoken = prepare_for_tts("تم تأكيد طلبك، رقمه ٨٠٩٦٨٩.", ids=("809689",))
    assert spoken == "تم تأكيد طلبك، رقمه ثمانية صفر تسعة، ستة ثمانية تسعة."


def test_ticket_id_and_unknown_long_number():
    spoken = prepare_for_tts("تذكرتك C99925 ورقم طلبك القديم 482913", ids=("C99925",))
    assert "سي، تسعة تسعة تسعة، اثنين خمسة" in spoken
    assert "أربعة ثمانية اثنين، تسعة واحد ثلاثة" in spoken  # 5+ digits: never one huge number


def test_hours_and_sar():
    spoken = prepare_for_tts("الدوام 06:00-01:00، والحد الأدنى 30 SAR")
    assert spoken == "الدوام ستة إلى واحد، والحد الأدنى ثلاثين ريال"


def test_text_without_numbers_unchanged():
    assert prepare_for_tts("أبشر، تبي شي ثاني؟") == "أبشر، تبي شي ثاني؟"


# --- feminine agreement for minutes (دقيقة is feminine) ------------------------------------

@pytest.mark.parametrize("n, words", [
    (3, "ثلاث"), (10, "عشر"), (11, "إحدى عشرة"), (12, "اثنتا عشرة"), (15, "خمس عشرة"),
    (18, "ثماني عشرة"), (20, "عشرين"), (35, "خمس وثلاثين"), (45, "خمس وأربعين"),
])
def test_feminine_number_words(n, words):
    assert number_words(n, feminine=True) == words


@pytest.mark.parametrize("said, spoken", [
    ("جاهز بعد ١٥ دقيقة", "جاهز بعد خمس عشرة دقيقة"),
    ("يوصلك خلال ٣٥ دقيقة", "يوصلك خلال خمس وثلاثين دقيقة"),
    ("خلال 30 دقيقة", "خلال ثلاثين دقيقة"),
    ("بعد ١٠ دقايق", "بعد عشر دقايق"),
    ("بعد ٥ دقائق", "بعد خمس دقائق"),
])
def test_minutes_agree_with_feminine_noun(said, spoken):
    assert prepare_for_tts(said) == spoken


def test_prices_stay_masculine_next_to_minutes():
    spoken = prepare_for_tts("المجموع ١٥ ريال، وجاهز بعد ١٥ دقيقة")
    assert spoken == "المجموع خمسة عشر ريال، وجاهز بعد خمس عشرة دقيقة"


def test_burger_is_respelled_the_saudi_way_for_tts():
    assert prepare_for_tts("وجبة برجر لحم دبل") == "وجبة برقر لحم دبل"
    assert prepare_for_tts("شلت البرجر") == "شلت البرقر"


def test_olaya_gets_a_shadda_for_tts_only():
    assert prepare_for_tts("خليها استلام من فرع العليا") == "خليها استلام من فرع العليّا"
    assert prepare_for_tts("التوصيل لحي النرجس") == "التوصيل لحي النرجس"  # others unchanged
