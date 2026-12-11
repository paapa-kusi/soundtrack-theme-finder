# Benchmark protocol (pinned before any scoring)

Data: Covers80 (LabROSA, 80 songs x 2 versions = 160 real recordings, 32 kbps mp3). Audio is used for local evaluation only and is never in this repo, the demo library or the release bundle. The four extra mp3s in the archive that are not in `list1.list`/`list2.list` are excluded.

Split: by song, seed 20261211, `bench/split.json`: **val = 40 songs / 80 recordings, test = 40 songs / 80 recordings.** No model is trained here (all neural models are used as published, zero-shot), so there is no train split. Val is the only place thresholds, method choices and fusion weights are set.

Task: each recording in a split queries the other 79 recordings of the same split. Exactly one is relevant (its partner).
- **MAP** (= mean reciprocal rank with one relevant item), **MR1** (mean rank of the partner), **P@1**.
- **Negative control:** the same queries with the partner removed from the gallery. A *false positive* is a top-1 score at or above the threshold tau. FPR = false positives / queries. TPR = positive queries whose top-1 is the partner and score >= tau.
- **tau rule (set on val only):** smallest tau whose FPR on val partner-removed queries is <= 5%. It is frozen and applied unchanged to test.
- **Window protocol (closer to the app):** three 30 s query excerpts per recording at 25/50/75% of its duration, searched against full gallery tracks; hit = partner ranked first. Reported as P@1 and FPR at the same tau rule.
- **CPU cost:** wall-clock CPU seconds (single process, i9-9880H) for features + all pair scoring, divided by minutes of audio in the split; embedding and alignment time are reported separately.

Methods (all scored on the same test split):
1. DSP baseline: CQT/CENS chroma + key-transposition-invariant subsequence DTW.
2. Neural: a pretrained public cover/music model run on CPU (ONNX) + cosine and/or alignment.
3. Hybrid: score fusion, weights fit on val only, evaluated only if val shows gain.

Selection rule: each method's hyper-parameters are chosen by highest val MAP (ties: lower CPU cost). The test split is run once per frozen configuration; every test run is logged in `bench/results/test-runs.log` with commit SHA. A test rerun after a bug fix is logged with its reason; no configuration may change after a test result has been seen.
