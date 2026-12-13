from app.services.speech.hallucination import clean


def seg(text, nsp=0.1, lp=-0.3, cr=1.2):
    return {"text": text, "no_speech_prob": nsp, "avg_logprob": lp, "compression_ratio": cr}


def test_cough_heard_as_thanks_is_dropped():
    assert clean("धन्यवाद।", [seg("धन्यवाद।", nsp=0.8, lp=-1.4)]) == ("", True)
    assert clean("धन्यवाद", [seg("धन्यवाद")])[0] == ""                 # even when Whisper is confident
    assert clean(" Thank you. ", [])[0] == ""
    assert clean("Thanks for watching!", None)[0] == ""
    assert clean("[संगीत]", None)[0] == "" and clean("(coughs)", None)[0] == ""
    for t in ("ধন্যবাদ", "நன்றி", "ಧನ್ಯವಾದಗಳು", "നന്ദി", "આભાર", "ਧੰਨਵਾਦ", "सब्सक्राइब करें"):
        assert clean(t, None)[0] == "", t


def test_real_speech_is_kept():
    assert clean("हाँ", [seg("हाँ")]) == ("हाँ", False)                  # a real short answer
    t = "कल शाम मेरी बाइक चोरी हो गई, धन्यवाद।"
    assert clean(t, [seg(t)])[0] == t                                  # thanks inside real speech stays


def test_noise_segment_dropped_but_speech_kept():
    segs = [seg("मेरा नाम सीमा है।"), seg(" धन्यवाद।", nsp=0.9, lp=-1.6), seg(" आ आ आ आ आ आ", cr=3.1)]
    assert clean("मेरा नाम सीमा है। धन्यवाद। आ आ आ आ आ आ", segs) == ("मेरा नाम सीमा है।", True)
