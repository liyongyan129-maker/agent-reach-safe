# -*- coding: utf-8 -*-
"""Tests for OpenWebIntel core class."""

import pytest

from open_web_intel.config import Config
from open_web_intel.core import OpenWebIntel


@pytest.fixture
def eyes(tmp_path):
    config = Config(config_path=tmp_path / "config.yaml")
    return OpenWebIntel(config=config)


class TestOpenWebIntel:
    def test_init(self, eyes):
        assert eyes.config is not None

    def test_doctor(self, eyes):
        results = eyes.doctor()
        assert isinstance(results, dict)
        assert "web" in results
        assert "github" in results

    def test_doctor_report(self, eyes):
        report = eyes.doctor_report()
        assert isinstance(report, str)
        assert "OpenWebIntel" in report
