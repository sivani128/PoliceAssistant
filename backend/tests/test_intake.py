from app.services.ai.mock_provider import MockLLMProvider
from app.services.intake import ai_category, keyword_category, named_language, pick_language


def test_language_by_name():
    assert named_language("Punjabi") == "pa"
    assert named_language("मुझे पंजाबी आती है") == "pa"
    assert named_language("ਪੰਜਾਬੀ") == "pa"
    assert named_language("Odia") == "or" and named_language("oriya") == "or"
    # a long sentence that happens to contain a language name is not an answer to "which language?"
    assert named_language("my friend who speaks hindi took my phone yesterday near the bus stand") is None


def test_language_by_speech():
    assert pick_language("ta", "என் பெயர் முருகன்") == ("ta", "detected")
    assert pick_language("ur", "मेरा नाम रामू है") == ("hi", "detected")     # Hindi labelled as Urdu
    assert pick_language("hi", "ਮੇਰਾ ਨਾਮ ਗੁਰਮੀਤ ਹੈ") == ("pa", "script")    # words came back in Gurmukhi
    assert pick_language("mr", "माझं नाव सुनील आहे") == ("mr", "detected")   # same script as Hindi: trust detection
    assert pick_language(None, "") == (None, "unknown")
    assert pick_language("en", "Tamil") == ("ta", "named")


def test_matter_keywords():
    assert keyword_category("मेरी बाइक चोरी हो गई") == "vehicle_theft"
    assert keyword_category("someone took my money with an OTP call") == "cyber_fraud"
    assert keyword_category("मेरा बेटा कल से लापता है") == "missing_person"
    assert keyword_category("मेरा फोन चोरी हो गया") == "theft_other"
    assert keyword_category("नमस्ते") is None


def test_matter_via_provider():
    cat, clear, info = ai_category(MockLLMProvider(), "मेरी बाइक चोरी हो गई")
    assert cat == "vehicle_theft" and clear and info["provider"] == "mock"


def test_romanised_words():
    assert keyword_category("chori ho gayi") == "theft_other"
    assert keyword_category("meri gaadi chori ho gayi") == "vehicle_theft"
    assert keyword_category("beta lapata hai") == "missing_person"


def test_hints_for_every_language():
    from app.services.intake import MATTER_HINTS, SUPPORTED
    assert set(MATTER_HINTS) == set(SUPPORTED)
