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
    assert pick_language("ta", "என் பெயர் முருகன்") == ("ta", "script")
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


def test_marathi_is_not_taken_for_hindi():
    assert pick_language("hi", "साहेब, माझं नाव सुनील आहे, काल माझी गाडी चोरीला गेली") == ("mr", "words")
    assert pick_language("mr", "मेरा नाम सुनील है और मेरी गाड़ी चोरी हो गई") == ("hi", "words")


def test_romanised_speech_is_not_taken_for_english():
    assert pick_language("en", "mera naam ramesh hai, kal meri bike chori ho gayi") == ("hi", "words")
    assert pick_language("en", "tusi sanu dasso ji, mera bhra hospital vich hega") == ("pa", "words")
    assert pick_language("en", "my name is Ramesh and my phone was stolen yesterday") == ("en", "detected")


def test_distinct_script_beats_a_wrong_guess():
    assert pick_language("hi", "ನನ್ನ ಹೆಸರು ರವಿ ಕುಮಾರ್") == ("kn", "script")
    assert pick_language("hi", "ਮੇਰਾ ਨਾਮ ਗੁਰਪ੍ਰੀਤ ਹੈ") == ("pa", "script")


def test_no_silent_fallback_to_hindi():
    assert pick_language(None, "") == (None, "unknown")
    assert pick_language("xx", "zzz") == (None, "unknown")


def test_recorded_turn_language_is_refined():
    from app.services.intake import refine_detected
    assert refine_detected("hi", "काल रात्री माझी गाडी चोरीला गेली, साहेब ती नवीन होती आणि मला खूप त्रास झाला") == "mr"
    assert refine_detected("en", "kal raat meri gaadi chori ho gayi aur main ghar pe tha") == "hi"
    assert refine_detected("hi", "मेरी गाड़ी पंजाबी ढाबे के पास चोरी हुई") == "hi"   # a language name in a sentence
    assert refine_detected("ta", "நேற்று இரவு") == "ta"



def test_odia_in_wrong_script_is_flagged():
    from app.api.v1.transcription import _script_flags
    assert _script_flags("or", "ನನ್ನ ಮೊಬೈಲ್ ಕಳುವಾಗಿದೆ")[0]["code"] == "WRONG_SCRIPT"     # Kannada letters for Odia speech
    assert _script_flags("or", "ମୋ ମୋବାଇଲ ଚୋରି ହୋଇଗଲା") == []                       # Odia letters: fine
    assert _script_flags("kn", "ನನ್ನ ಮೊಬೈಲ್ ಕಳುವಾಗಿದೆ") == []
