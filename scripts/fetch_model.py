"""One-time model setup for the neural matcher (the matcher cannot run without it).

The CoverHunter weights and source (https://github.com/Liu-Feng-deeplearning/CoverHunter, commit 8ab82d0) have no
license, so this repository does not redistribute them. This script fetches both from their public homes, checks the
checkpoint hash, exports an ONNX file to models/coverhunter.onnx and checks the ONNX file against the PyTorch model it came from, on your machine.

    pip install -r requirements.txt -r requirements-model.txt   # one-time, export only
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
    dest = (WORK / "dl").resolve()
    with tarfile.open(tgz) as t:
        for mem in t.getmembers():   # regular files and directories only, nothing may land outside dest (no `filter=` on older 3.11)
            if not (mem.isfile() or mem.isdir()) or dest not in (dest / mem.name).resolve().parents and (dest / mem.name).resolve() != dest:
                raise SystemExit(f"refusing unsafe tar member {mem.name!r}")
        t.extractall(dest)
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
    with torch.no_grad():
        te, tf = Export(m).eval()(x)
    e, f = ort.InferenceSession(str(ONNX)).run(None, {"feat": x.numpy()})
    err = max(float(np.abs(e - te.numpy()).max()), float(np.abs(f - tf.numpy()).max()))
    ok = err < 1e-3
    print(f"wrote {ONNX} ({ONNX.stat().st_size / 1e6:.1f} MB); ONNX vs PyTorch max abs diff {err:.2e}: {'ok' if ok else 'FAILED'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
