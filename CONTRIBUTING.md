# Contributing

Contributions to editing, media processing, publishing, accessibility, testing and documentation are welcome.

1. Fork the repository or create a feature branch if you have write access.
2. Install Python, FFmpeg and the development dependencies from the README.
3. Run the existing tests.
4. Make a focused change with a regression test. Use generated footage and mocked provider responses.
5. Run Ruff and the tests.
6. Open a pull request with the reason, changes, test results and compatibility effects.

```text
python -m pip install -e ".[dev]"
python -m ruff check .
python -m ruff format --check .
python -m unittest discover -s tests -v
```

Keep Qt UI, media processing, database storage and publishing transport independently testable. Preserve the 8-minute and 300 MB defaults. History changes must be backward-compatible or include tested migrations.

Do not attach private source videos, exports, raw logs, API keys or account data. Do not perform actual publication in CI. Live-service tests should use the account owner's own media with explicit approval.

Contributions to original code are distributed under the MIT license. Third-party code and assets require compatible licensing and attribution.
