from scripts.windows import license_rtf


def test_license_rtf_preserves_unicode_and_escapes_markup():
    result = license_rtf("“NeuTTS”\n{许可}\\🎤")
    assert result.isascii()
    assert r"\u8220?NeuTTS\u8221?\par" in result
    assert r"\{\u-29768?\u21487?\}\\" in result
    assert result.endswith(r"\u-10180?\u-8284?}")
