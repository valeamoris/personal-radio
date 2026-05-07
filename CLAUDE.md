# Personal Radio

An AI-hosted personal music radio station that recommends and plays music.

## TDD (test-driven development) — REQUIRED

All feature implementation and bug fixes MUST follow TDD:

1. **Write the test first** — before any implementation code. The test must fail.
2. **Write minimal implementation** — only enough to make the test pass.
3. **Refactor** — clean up while tests stay green.
4. **Commit** — one commit per red-green-refactor cycle.

### Test requirements

- Every new function, method, and codepath must have a unit test.
- Every conditional branch (if/else, try/except, early return) must have a test covering both paths.
- Every new error handler must have a test that triggers that specific error.
- Every external API call module (qqmusic, tts, dj/LLM) must have mock-based tests.
- Always run `pytest tests/ -q` before claiming work is done.
- Target: 80%+ coverage for new code. Never reduce overall coverage.

### How to run tests

```bash
PYTHONPATH=src .venv/bin/python -m pytest tests/ -q
PYTHONPATH=src .venv/bin/python -m pytest tests/ --cov=src/personal_radio --cov-report=term
```
