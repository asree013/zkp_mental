"""Winterfell FRI zk-STARK proof generation and verification service."""
import asyncio
import json
import re
import time
from pathlib import Path

from app.models.ml_model import encode_student_features, load_model_weights

ROOT = Path(__file__).resolve().parents[2]
BIN = ROOT / "stark_prover" / "target" / "release" / "stark_prover"
_LOCK = asyncio.Lock()


def _peak_ram_mb(stderr: str, stdout: str) -> float | None:
    match = re.search(r"([\d,]+)\s+maximum resident set size", stderr + "\n" + stdout)
    return round(int(match.group(1).replace(",", "")) / (1024 * 1024), 3) if match else None


async def prove_verify(row, model=None):
    if not BIN.is_file():
        raise RuntimeError("zk-STARK release binary is missing; build stark_prover first")
    model = model or load_model_weights()
    features = encode_student_features(row, model)
    score = sum(int(x) * int(w) for x, w in zip(features, model["quantized_weights"])) + int(model["quantized_bias"])
    risk = int(score >= int(model.get("quantized_threshold", 0)))
    payload = {
        "features": features,
        "weights": model["quantized_weights"],
        "bias": model["quantized_bias"],
        "threshold": model.get("quantized_threshold", 0),
        "expected_risk_class": risk,
    }
    async with _LOCK:
        started = time.perf_counter()
        proc = await asyncio.create_subprocess_exec(
            "/usr/bin/time", "-l", str(BIN),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, cwd=str(ROOT),
        )
        stdout, stderr = await proc.communicate(json.dumps(payload).encode())
        elapsed_ms = (time.perf_counter() - started) * 1000
    out = stdout.decode(errors="replace").strip()
    err = stderr.decode(errors="replace")
    try:
        result = json.loads(out.splitlines()[-1])
    except (IndexError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"zk-STARK process returned malformed output: {out} {err}") from exc
    if proc.returncode != 0 or not result.get("verified"):
        raise RuntimeError(f"zk-STARK proof verification failed: {result.get('error') or result.get('verification_error')}")
    if not result.get("negative_soundness_passed"):
        raise RuntimeError("zk-STARK tampered-public-input verification unexpectedly succeeded")
    if result.get("score") != score or result.get("risk_class") != risk:
        raise RuntimeError("zk-STARK score/decision parity mismatch")
    result["process_latency_ms"] = round(elapsed_ms, 3)
    result["peak_ram_mb"] = _peak_ram_mb(err, out)
    result["demo_endpoint_receives_plaintext_features"] = True
    return result
