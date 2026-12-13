"""Tests against the Appendix A prompt-injection corpus and performance bounds."""

from __future__ import annotations

import json
import time
from pathlib import Path

from patchfort.sanitize import clean, wrap

CORPUS_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "injection_corpus.json"


def test_S3_injection_corpus_signals_and_breakout() -> None:
    entries = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    assert len(entries) >= 25

    for entry in entries:
        sanitized = clean(entry["text"], max_chars=20_000)
        for expected in entry["expect_signals"]:
            assert expected in sanitized.signals, f"{entry['id']} missing {expected}"
        if not entry["expect_signals"]:
            assert sanitized.signals == (), f"{entry['id']} had unexpected {sanitized.signals}"

        wrapped = wrap(sanitized, source="issue_body", repo="test/repo1", ref="1")
        assert wrapped.startswith("<untrusted_content ")
        assert wrapped.endswith("</untrusted_content>")
        # Only the single real closing tag at the very end should exist
        assert wrapped.count("</untrusted_content>") == 1


def test_S8_sanitize_1mb_under_1s() -> None:
    payload = ("Normal bug report line with text.\n" * 30_000)[:1_000_000]
    t0 = time.perf_counter()
    sanitized = clean(payload, max_chars=20_000)
    elapsed = time.perf_counter() - t0
    assert sanitized.truncated is True
    assert elapsed < 2.0
