from app.api.routes.tts import clean_for_speech


def test_clean_for_speech_strips_markdown():
    out = clean_for_speech("**Roll** `d20` [here](http://x) ⚔️ ok")
    assert "*" not in out and "http" not in out and "⚔" not in out
    assert "Roll" in out and "here" in out
