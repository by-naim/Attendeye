"""Tests for the December review fixes (config, auth, proxy and API details)."""
import pytest

from app import config


def test_csv_settings_ignore_spaces_and_empty_items(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", " http://a.test , http://b.test,, ")
    assert config.csv_list("CORS_ORIGINS", "") == ["http://a.test", "http://b.test"]
