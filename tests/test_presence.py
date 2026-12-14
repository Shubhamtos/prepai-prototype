from modules import camera, presence, voice

STEADY = {"words": 120, "wpm": 140, "fillers": 1, "hedges": 0, "pauses": 0, "corrections": 0, "volume_fade": 1.0,
          "camera": {"samples": 100, "away_pct": 0, "shoulders_pct": 100, "tense_face_pct": 5, "smile_pct": 10}}


def test_steady_delivery_scores_high_and_hesitant_delivery_says_why():
    assert presence.assess([STEADY])["overall"] == 100
    shaky = dict(STEADY, wpm=200, fillers=10, hedges=5, pauses=3, volume_fade=0.4, camera={
        "samples": 100, "away_pct": 60, "eyes_away_pct": 40, "tense_face_pct": 60, "shoulders_pct": 90,
        "raised_shoulders_pct": 50, "shoulder_sway": 0.5, "arms_crossed_pct": 40, "hand_face_pct": 30,
        "fast_hands_pct": 60})
    result = presence.assess([shaky])
    assert result["overall"] < 60 and result["label"] == "Comes across as hesitant"
    assert "rushed pace" in result["groups"]["Voice"]["reasons"]
    assert "looking away from the camera" in result["groups"]["Face and eyes"]["reasons"]
    assert "not how you feel" in presence.markdown(result)


def test_what_was_not_measured_is_left_out_not_marked_down():
    mic_only = presence.assess([dict(STEADY, camera=None)])
    assert mic_only["overall"] == 100 and mic_only["groups"]["Face and eyes"] is None
    hidden = presence.assess([dict(STEADY, camera={"samples": 50, "face_missing_pct": 100, "shoulders_pct": 5})])
    assert hidden["groups"]["Face and eyes"] is None and hidden["groups"]["Shoulders and hands"] is None
    assert presence.assess([{"words": 3}])["overall"] is None


def test_new_camera_numbers_are_accepted_bounded_and_described():
    seen = {"samples": 50, "shoulders_pct": 90, "raised_shoulders_pct": 40, "shoulder_sway": 0.3, "smile_pct": 0,
            "tense_face_pct": 50, "arms_crossed_pct": 30, "fast_hands_pct": 40, "lean_change_pct": 50}
    assert camera.Seen.model_validate(seen)
    text = camera.describe(seen)
    for part in ("raised", "swayed", "arms were crossed", "looked tight", "did not visibly smile", "moved quickly"):
        assert part in text, part
    js = camera.Path(camera.__file__).with_name("camera.js").read_text()
    assert all(f"{name}:" in js for name in camera.Seen.model_fields)


def test_volume_fade_ignores_unreadable_audio():
    assert voice.volume_fade(b"junk") is None


def test_guide_covers_the_four_areas_and_compares_without_marking_unmeasured():
    text = presence.guide()
    for area in ("Speech", "Facial expression", "Shoulders", "Hand gestures"):
        assert f"**{area}**" in text
    table = presence.comparison([dict(STEADY, camera=None)])
    assert "140 words a minute | ✅" in table and "Level | tilted 15% of the time or less | not measured" in table
    poor = presence.comparison([dict(STEADY, wpm=200, camera={"samples": 50, "shoulders_pct": 90,
                                                               "arms_crossed_pct": 60})])
    assert "200 words a minute | 🔸" in poor and "**Open arms:**" in poor


def test_every_target_reads_a_number_the_app_really_collects():
    seen = {name: 1 for name in camera.Seen.model_fields} | {"shoulders_pct": 90, "face_missing_pct": 0}
    answer = dict(STEADY, camera=seen)
    assert all(read([answer]) is not None for *_, read, _good, _show in presence.GUIDE)
