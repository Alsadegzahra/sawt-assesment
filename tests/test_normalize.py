"""Tests for restaurant/normalize.py (no AI)."""
from restaurant.normalize import match_key, normalize, strip_al


def test_taa_marbuta_and_haa_match():
    assert normalize("الصحافة") == normalize("الصحافه")


def test_alef_forms():
    assert normalize("أرز") == normalize("ارز")
    assert normalize("إفطار") == "افطار"
    assert normalize("آيس كريم") == "ايس كريم"


def test_alef_maqsura_and_yaa():
    assert normalize("حلوى") == normalize("حلوي")


def test_diacritics_removed():
    assert normalize("شَكْشُوكَة") == normalize("شكشوكة")
    assert normalize("كُنَافَةٌ") == normalize("كنافة")


def test_tatweel_removed():
    assert normalize("شـــاورما") == "شاورما"


def test_digits():
    assert normalize("٢ شاورما") == "2 شاورما"
    assert normalize("۳") == "3"


def test_english_lowercase_and_spaces():
    assert normalize("  Large   MEAL ") == "large meal"


def test_punctuation_becomes_space():
    assert normalize("العليا، الرياض؟") == "العليا الرياض"


def test_strip_al():
    assert strip_al("الصحافه") == "صحافه"
    assert strip_al("الم") == "الم"  # too short, leave it
    assert strip_al("حطين") == "حطين"


def test_match_key_with_and_without_al():
    assert match_key("الصحافة") == match_key("صحافه")
    assert match_key("حي الروضة") == "حي روضه"
