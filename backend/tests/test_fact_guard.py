from app.services.ai import fact_guard as fg


def codes(flags):
    return {f.code for f in flags}


def test_spec_example_uncertainty_preserved_passes():
    src = ["I think my bike was stolen sometime after lunch. Maybe around 3 PM."]
    draft = ("I believe my motorcycle was stolen sometime after lunch. The exact time is not "
             "known to me but may have been around 3 PM.")
    flags = fg.check_block(draft, "ai", src)
    assert not any(f.severity == fg.BLOCKING for f in flags), flags
    assert "UNCERTAINTY_KEPT" in codes(flags)


def test_uncertainty_dropped_is_blocking():
    src = ["I think my bike was stolen sometime after lunch. Maybe around 3 PM."]
    flags = fg.check_block("My motorcycle was stolen at 3 PM.", "ai", src)
    assert "UNCERTAINTY_DROPPED" in codes(flags)


def test_invented_number_blocked():
    src = ["मेरा पर्स चोरी हो गया, उसमें कुछ पैसे थे"]
    flags = fg.check_block("मेरा पर्स चोरी हो गया, उसमें 5000 रुपये थे।", "ai", src)
    assert "UNSUPPORTED_NUMBER" in codes(flags)


def test_indic_digits_match_ascii_digits():
    src = ["मेरे पर्स में ५,००० रुपये थे"]
    flags = fg.check_block("मेरे पर्स में 5000 रुपये थे।", "ai", src)
    assert "UNSUPPORTED_NUMBER" not in codes(flags)


def test_indian_grouping():
    flags = fg.check_block("Rs 1,50,000 was taken.", "ai", ["one lakh fifty thousand, 150000 rupees"])
    assert "UNSUPPORTED_NUMBER" not in codes(flags)


def test_vehicle_number_spacing_normalised():
    src = ["my scooter number is MH 12 AB 1234"]
    ok = fg.check_block("My scooter bearing number MH12AB1234 was stolen.", "ai", src)
    assert "UNSUPPORTED_VEHICLE_NO" not in codes(ok)
    bad = fg.check_block("My scooter bearing number MH12AB1284 was stolen.", "ai", src)
    assert "UNSUPPORTED_VEHICLE_NO" in codes(bad)


def test_legal_term_added_by_ai_blocked_but_not_if_spoken():
    src = ["he hit me with a stick"]
    assert "LEGAL_TERM" in codes(fg.check_block("The accused hit me with a stick.", "ai", src))
    src2 = ["I want a case under section 115"]
    assert "LEGAL_TERM" not in codes(fg.check_block("I want a case under section 115.", "ai", src2))


def test_hindi_legal_term():
    assert "LEGAL_TERM" in codes(fg.check_block("धारा 303 के अंतर्गत मेरी शिकायत", "ai", ["मेरा फोन चोरी हुआ 303"]))


def test_placeholder_always_blocking_even_for_officer():
    flags = fg.check_block("On [[UNKNOWN:DATE]] my phone was stolen.", "officer", [])
    assert any(f.code == "UNKNOWN_PLACEHOLDER" and f.severity == fg.BLOCKING for f in flags)


def test_no_source_blocking_for_ai_only():
    assert "NO_SOURCE" in codes(fg.check_block("Something happened.", "ai", []))
    assert "NO_SOURCE" not in codes(fg.check_block("Something happened.", "officer", []))


def test_officer_numbers_are_info_not_blocking():
    flags = fg.check_block("Registration number MH12AB9999.", "officer_edited", ["my bike"])
    assert flags and all(f.severity == fg.INFO for f in flags)


def test_new_name_warning():
    flags = fg.check_block("I went to the market with Ramesh.", "ai", ["I went to the market with my brother"])
    assert "NEW_NAME" in codes(flags)


def test_check_draft_uncited_segment_and_ack_merge():
    segs = {"s1": "my phone was stolen", "s2": "it was a black phone"}
    blocks = [{"id": "b1", "text": "My phone was stolen on [[UNKNOWN:DATE]].", "source_segment_ids": ["s1"],
               "origin": "ai", "status": "pending", "flags": []}]
    out, draft_flags = fg.check_draft(blocks, segs)
    assert [f["evidence"] for f in draft_flags] == ["s2"]
    assert any(f["code"] == "UNKNOWN_PLACEHOLDER" for f in out[0]["flags"])
    assert not fg.block_is_ready({**out[0], "status": "approved"})


def test_acknowledged_flag_survives_recheck():
    segs = {"s1": "around lunch my bag was taken"}
    blocks = [{"id": "b1", "text": "Around lunch my bag was taken by Suresh.", "source_segment_ids": ["s1"],
               "origin": "ai", "status": "approved",
               "flags": [{"code": "NEW_NAME", "evidence": "Suresh", "acknowledged": True}]}]
    out, _ = fg.check_draft(blocks, segs)
    f = [x for x in out[0]["flags"] if x["code"] == "NEW_NAME"][0]
    assert f["acknowledged"]


def test_translation_checks():
    src = "मुझे लगता है कि लगभग 3 बजे MH12AB1234 नंबर की गाड़ी चोरी हुई।"
    good = "I think the vehicle number MH12AB1234 was stolen at around 3 o'clock."
    assert not fg.check_translation(src, good)
    bad = "The vehicle MH12AB1234 was stolen at 4 o'clock."
    c = codes(fg.check_translation(src, bad))
    assert {"NUMBER_LOST", "NUMBER_ADDED", "UNCERTAINTY_DROPPED"} <= c
