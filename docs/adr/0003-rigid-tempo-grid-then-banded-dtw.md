# ADR 0003: rigid tempo-grid match, then banded subsequence DTW

Status: accepted for the first slice (B1). Development evidence only.

## Context
R1 and the decision record called for 12-shift pitch-class features with constrained subsequence DTW (steps (1,1),(2,1),(1,2)) and an absolute admission threshold.

## What happened (dead end, recorded so nobody repeats it)
Plain 12-shift subsequence DTW over two-stream pitch-class features (`pc2stream-v1`) gave the true boss arrangement a similarity of about 0.85. Unrelated tracks scored 0.89 to 0.90 on the same query. The step set lets the path pick favourable frames, and with 12 shifts and free start points, unrelated material reached a high mean cost. No threshold could separate them. Sharpening the features alone did not fix it: across the sweep, the gap between the lowest true-match score and the highest negative score stayed between -0.185 and +0.023.

## Decision
1. Features (`pc2stream-v2`). Use a full-band stream (100–2100 Hz) and an upper-register stream (500–4200 Hz, sharpened with gamma 6 so the melody note dominates). Each frame is mean-centred and also centred on the track's own average pitch-class profile. The fused cost weights the upper stream at alpha = 0.9.
2. Ranking score. A rigid match over 25 global tempo ratios (0.5x to 2x) × 12 transpositions × all start frames. Each placement compares every query frame with exactly one target frame on a straight line, which removes frame cherry-picking.
3. Timing. Subsequence DTW with the R1 step set inside a ±6-frame band around the best rigid placement. It gives the reported span and the alignment path. Step weights (1, 2, 1) make every path's total weight equal the query length. A unit test checks this normalisation.
4. Admission. A candidate is admitted only if its similarity reaches `tau_abs`, it exceeds the median of the other candidates (`tau_margin` = 0), and its tempo ratio is within [0.5, 2]. `tau_abs` is calibrated offline (`python3 -m theme_finder.cli calibrate`) as the midpoint between the highest non-matching and lowest matching candidate on the 7 development queries. The background margin is a diagnostic, as the decision record asks for a tiny corpus.

## Evidence (development set, same queries used for calibration)
True matches scored 0.884 and 0.887. The highest negative scored 0.837, and `tau_abs` is 0.8605. The shifted-and-stretched recovery test (+3 semitones, about 1.19x) passes with IoU ≥ 0.7. These are case-level results on synthetic renders. They are not a held-out estimate.

## Risks
A global tempo grid assumes a roughly constant tempo ratio inside a 2–30 s phrase. Heavy rubato will lower the rigid score, though the banded DTW still refines timing. Test this on independent recordings before claiming more.
