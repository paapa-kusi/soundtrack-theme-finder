"""One-time model setup for the neural matcher (needed only for Drop Your Own and for tracks without shipped frames).

The CoverHunter weights and source (https://github.com/Liu-Feng-deeplearning/CoverHunter, commit 8ab82d0) have no
license, so this repository does not redistribute them. This script fetches both from their public homes, checks the
checkpoint hash, exports an ONNX file to models/coverhunter.onnx and checks it against a golden output.

    pip install torch pyyaml gdown onnxruntime      # one-time, export only
    python3 scripts/fetch_model.py

Runtime afterwards needs only numpy, scipy and onnxruntime.
"""
import hashlib, subprocess, sys, tarfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "models" / "_build"
ONNX = ROOT / "models" / "coverhunter.onnx"
REPO_URL, COMMIT = "https://github.com/Liu-Feng-deeplearning/CoverHunter.git", "8ab82d040f779195ff652afbc624aa3fce2ea6b0"
DRIVE_ID = "1rDZ9CDInpxQUvXRLv87mr-hfDfnV7Y-j"          # pretrain_model.tar.gz, from the upstream README
CKPT_SHA256 = "8594b2ab291add88d75c5fd8fa8cb6642f36d41cebd07fa1b3058196b52d2283"   # pt_model/g_00000040
GOLDEN_EMBED = [-0.10584, 0.0334, -0.0432, 0.11729, -0.24698, 0.03256]   # embed[0, :6] for the fixed input below
GOLDEN_SUM = 591.128                                                     # frames.sum()


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    repo = WORK / "CoverHunter"
    if not repo.exists():
        subprocess.check_call(["git", "clone", "-q", REPO_URL, str(repo)])
    subprocess.check_call(["git", "-C", str(repo), "checkout", "-q", COMMIT])
    tgz = WORK / "pretrain_model.tar.gz"
    if not tgz.exists():
        import gdown
        gdown.download(id=DRIVE_ID, output=str(tgz), quiet=False)
    with tarfile.open(tgz) as t:
        t.extractall(WORK / "dl", filter="data")
    ck = next((WORK / "dl").rglob("g_00000040"))
    if sha256(ck) != CKPT_SHA256:
        print("checkpoint hash mismatch:", sha256(ck), "expected", CKPT_SHA256); return 1
    import torch, yaml
    sys.path.insert(0, str(repo))
    import src.model as sm
    sm.CenterLoss = lambda **kw: torch.nn.Identity()          # training-only, calls .cuda() in __init__
    hp = yaml.safe_load((ck.parent.parent / "config" / "hparams.yaml").read_text())
    m = sm.Model(hp)
    sd = torch.load(ck, map_location="cpu", weights_only=True)["generator"]
    sd.pop("_center_loss.centers")
    m.load_state_dict(sd, strict=True); m.eval()

    class Export(torch.nn.Module):
        def __init__(self, m):
            super().__init__(); self.m = m
        def forward(self, x):
            x = self.m._global_cmvn(x.transpose(1, 2)).transpose(1, 2)
            lens = torch.full([x.size(0)], fill_value=x.size(1), dtype=torch.long)
            h, _ = self.m._encoder(x, xs_lens=lens, decoding_chunk_size=-1)
            return self.m._pool_layer(h), h
    x = torch.from_numpy(np.random.default_rng(0).normal(-40, 15, (1, 1125, 96)).astype(np.float32))
    ONNX.parent.mkdir(exist_ok=True)
    with torch.no_grad():
        torch.onnx.export(Export(m).eval(), (x,), str(ONNX), input_names=["feat"], output_names=["embed", "frames"],
                          dynamic_axes={"feat": {0: "B", 1: "T"}, "embed": {0: "B"}, "frames": {0: "B", 1: "T4"}},
                          opset_version=17, do_constant_folding=True)
    import onnxruntime as ort
    e, f = ort.InferenceSession(str(ONNX)).run(None, {"feat": x.numpy()})
    ok = np.allclose(e[0, :6], GOLDEN_EMBED, atol=2e-3) and abs(float(f.sum()) - GOLDEN_SUM) < 0.5
    print(f"wrote {ONNX} ({ONNX.stat().st_size / 1e6:.1f} MB); golden check {'ok' if ok else 'FAILED'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
