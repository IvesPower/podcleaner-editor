from podcleaner_editor.advice.report import Usage


def test_usage_adds_up():
    total = Usage(1, 0, 1.5, 10, 3) + Usage(2, 1, 0.5, 5, 2)
    assert total == Usage(calls=3, cached=1, seconds=2.0, input_tokens=15, output_tokens=5)
