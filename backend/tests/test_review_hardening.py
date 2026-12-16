"""Tests for the December review fixes (config, auth, proxy and API details)."""
import pytest

from app import config


def test_csv_settings_ignore_spaces_and_empty_items(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", " http://a.test , http://b.test,, ")
    assert config.csv_list("CORS_ORIGINS", "") == ["http://a.test", "http://b.test"]


def test_numeric_setting_errors_name_the_variable(monkeypatch):
    monkeypatch.setenv("TILE_SIZE", "big")
    with pytest.raises(RuntimeError, match="TILE_SIZE must be a int"):
        config.number("TILE_SIZE", "1000")
    monkeypatch.setenv("MIN_BLUR", "4.5")
    assert config.number("MIN_BLUR", "45", float) == 4.5


@pytest.mark.parametrize("raw,expected", [("true", True), ("TRUE", True), (" 1 ", True), ("yes", True),
                                          ("on", True), ("false", False), ("0", False), ("", False)])
def test_flags_accept_common_true_values(monkeypatch, raw, expected):
    monkeypatch.setenv("SOME_FLAG", raw)
    assert config.flag("SOME_FLAG") is expected
