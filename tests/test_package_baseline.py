import s7_logger


def test_application_package_is_importable_from_src_layout() -> None:
    assert s7_logger.__package__ == "s7_logger"
