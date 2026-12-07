import sys


def test_core_imports_without_streamlit():
    sys.modules.pop("streamlit", None)
    import core  # noqa: F401

    assert "streamlit" not in sys.modules
