"""Decode all 160 recordings once (parallel) and time it."""
import time
from concurrent.futures import ProcessPoolExecutor
from bench.data import recordings, decode
if __name__ == "__main__":
    t = time.time(); rs = recordings()
    with ProcessPoolExecutor(8) as ex:
        ys = list(ex.map(decode, [r["path"] for r in rs]))
    tot = sum(len(y) for y in ys) / 16000 / 60
    print(f"decoded {len(ys)} files, {tot:.1f} min audio in {time.time()-t:.0f}s")
