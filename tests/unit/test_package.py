import calculator


def test_package_exposes_version() -> None:
    assert calculator.__version__ == "0.1.0"
