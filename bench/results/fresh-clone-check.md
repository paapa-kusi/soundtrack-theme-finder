# Fresh-clone check (2026-12-15/16, Intel Mac, Python 3.11 venv)

Done by hand, commands as in the README quick start, output recorded here because no machine-readable log was kept.

1. `git clone https://github.com/paapa-kusi/soundtrack-theme-finder.git`, `python3.11 -m venv .venv`, `pip install -r requirements.txt -r requirements-model.txt`.
2. `python scripts/fetch_model.py` printed `wrote models/coverhunter.onnx (11.7 MB); ONNX vs PyTorch max abs diff 1.32e-05: ok`.
3. Gallery audio from `scripts/fetch_audio.py gallery` (24 ok, 0 unverified-bytes, 0 FAILED, 8 min 9 s). INST-dev audio was copied from the build machine's earlier verified download (31 files, same hashes) instead of re-downloaded.
4. `python scripts/build_cohort.py` produced 93 excerpts of shape (62, 128); max abs difference to the cohort built earlier with the project's own front end: 0.0.
5. `python -m theme_finder.cli validate`: ok, no unlisted audio. `python -m theme_finder.cli eval`: config_hash 43098d1e40f900e4, 25 positives, 13 family hits, 9 track hits, 9 span hits, 40 negatives, 5 false accepts: identical to `runs/gallery/summary.json` (median search time differs, as expected).
