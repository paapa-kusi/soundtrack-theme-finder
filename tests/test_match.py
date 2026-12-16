"""The shipped NumPy matcher must give the score of the reference recurrence (the one the numba kernel in
bench/dsp.py implements, which produced the benchmark numbers), and must find a planted passage."""
import unittest
import numpy as np
from theme_finder.match import passage_match


def reference(Q, R):
    C = (1.0 - Q @ R.T).astype(np.float32)
    n, m = C.shape
    INF = 1e9
    D = np.full((n, m), INF, dtype=np.float32); L = np.ones((n, m), dtype=np.float32)
    D[0] = C[0]
    for i in range(1, n):
        for j in range(m):
            best, bl = INF, 1.0
            if j >= 1:
                v = D[i - 1, j - 1] + C[i, j]
                if v < best: best, bl = v, L[i - 1, j - 1] + 1
            if j >= 2:
                v = D[i - 1, j - 2] + C[i, j] + C[i, j - 1]
                if v < best: best, bl = v, L[i - 1, j - 2] + 2
            if i >= 2 and j >= 1:
                v = D[i - 2, j - 1] + C[i, j] + C[i - 1, j]
                if v < best: best, bl = v, L[i - 2, j - 1] + 2
            if j == 0:
                v = D[i - 1, 0] + C[i, 0]
                if v < best: best, bl = v, L[i - 1, 0] + 1
            D[i, j], L[i, j] = best, bl
    return 1.0 - float((D[n - 1] / L[n - 1]).min())


def unit(x):
    return (x / np.linalg.norm(x, axis=1, keepdims=True)).astype(np.float32)


class MatchTest(unittest.TestCase):
    def test_score_equals_reference_recurrence(self):
        rng = np.random.default_rng(3)
        for _ in range(6):
            n, m = int(rng.integers(6, 25)), int(rng.integers(30, 90))
            Q, R = unit(rng.normal(size=(n, 16))), unit(rng.normal(size=(m, 16)))
            self.assertAlmostEqual(passage_match(Q, R).score, reference(Q, R), places=5)

    def test_planted_passage_is_found_with_start_and_end(self):
        rng = np.random.default_rng(4)
        Q = unit(rng.normal(size=(30, 32))); R = unit(rng.normal(size=(200, 32)))
        R[70:100] = unit(Q + 0.05 * rng.normal(size=Q.shape))
        p = passage_match(Q, R)
        self.assertEqual((p.start, p.end), (70, 99))
        self.assertGreater(p.score, 0.9)
        self.assertEqual(p.path[0][0], 0); self.assertEqual(p.path[-1][0], 29)

    def test_unrelated_material_scores_low(self):
        rng = np.random.default_rng(5)
        Q, R = unit(rng.normal(size=(30, 32))), unit(rng.normal(size=(200, 32)))
        self.assertLess(passage_match(Q, R).score, 0.5)


if __name__ == "__main__":
    unittest.main()
