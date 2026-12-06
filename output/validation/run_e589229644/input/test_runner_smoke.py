from importlib.metadata import version


def test_click_baseline_imports():
    import click

    assert version("click") == "8.5.1"
    assert click is not None