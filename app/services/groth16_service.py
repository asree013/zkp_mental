"""Groth16 proof generation and verification for MindBridge inference."""
import asyncio
import json
import re
import shutil
import tempfile
import time
from pathlib import Path

from app.models.ml_model import encode_student_features, load_model_weights

ROOT = Path(__file__).resolve().parents[2]
GROTH16 = ROOT / "groth16"
WASM = GROTH16 / "build" / "circuit_js" / "circuit.wasm"
ZKEY = GROTH16 / "keys" / "circuit_final.zkey"
VKEY = GROTH16 / "keys" / "verification_key.json"
SNARKJS = GROTH16 / "node_modules" / ".bin" / "snarkjs"
_LOCK = asyncio.Lock()
OFFSET = 1 << 31


async def _run(args, cwd=ROOT, timed=False):
    command = (["/usr/bin/time", "-l"] if timed else []) + list(map(str, args))
    started = time.perf_counter()
    proc = await asyncio.create_subprocess_exec(
        *command, cwd=str(cwd), stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    elapsed = (time.perf_counter() - started) * 1000
    return proc.returncode, elapsed, stdout.decode(errors="replace"), stderr.decode(errors="replace")


def _ram_mb(stderr, stdout):
    match = re.search(r"([\d,]+)\s+maximum resident set size", stderr + "\n" + stdout)
    return round(int(match.group(1).replace(",", "")) / 1024 / 1024, 3) if match else None


def _check_artifacts():
    missing = [str(path.relative_to(ROOT)) for path in (WASM, ZKEY, VKEY) if not path.is_file() or path.stat().st_size == 0]
    if missing:
        raise RuntimeError("Groth16 artifacts missing or empty: " + ", ".join(missing))


async def prove_verify(row, model=None):
    """Generate and verify one proof; student fields and class stay private."""
    async with _LOCK:
        _check_artifacts()
        model = model or load_model_weights()
        features = encode_student_features(row, model)
        weights = [int(w) + OFFSET for w in model["quantized_weights"]]
        bias = int(model["quantized_bias"]) + OFFSET
        threshold = int(model.get("quantized_threshold", 0))
        score = sum(x * int(w) for x, w in zip(features, model["quantized_weights"])) + int(model["quantized_bias"])
        risk = int(score >= threshold)

        with tempfile.TemporaryDirectory(prefix="groth16-run-", dir=GROTH16) as tmp:
            tmp = Path(tmp)
            witness_json, witness = tmp / "input.json", tmp / "witness.wtns"
            proof, public = tmp / "proof.json", tmp / "public.json"
            witness_json.write_text(json.dumps({
                "features": features,
                "expected_risk_class": risk,
                "expected_score": OFFSET + score,
                "weights": weights,
                "bias": bias,
                "threshold": threshold,
            }))
            rc, witness_ms, out, err = await _run([SNARKJS, "wtns", "calculate", WASM, witness_json, witness], cwd=GROTH16)
            if rc:
                raise RuntimeError(f"Groth16 witness generation failed: {err or out}")
            rc, prove_ms, out, err = await _run([SNARKJS, "groth16", "prove", ZKEY, witness, proof, public], cwd=GROTH16, timed=True)
            if rc:
                raise RuntimeError(f"Groth16 prove failed: {err or out}")
            peak_ram_mb = _ram_mb(err, out)
            public_values = json.loads(public.read_text())
            if len(public_values) != 28:
                raise RuntimeError(f"Privacy check failed: expected 28 public signals, received {len(public_values)}")
            rc, verify_ms, out, err = await _run([SNARKJS, "groth16", "verify", VKEY, public, proof], cwd=GROTH16)
            output = (out + "\n" + err).strip()
            verified = rc == 0 and "OK" in output
            if not verified:
                raise RuntimeError(f"Groth16 verification failed: {output}")
            return {
                "protocol": "Groth16 (Circom / snarkjs)",
                "risk_class": risk,
                "score": score,
                "verification_status": "Pass",
                "verified": True,
                "public_signal_count": len(public_values),
                "witness_time_ms": round(witness_ms, 3),
                "prove_time_ms": round(prove_ms, 3),
                "verify_time_ms": round(verify_ms, 3),
                "mean_latency_ms": round(witness_ms + prove_ms + verify_ms, 3),
                "proof_size_bytes": proof.stat().st_size,
                "vk_size_bytes": VKEY.stat().st_size,
                "peak_ram_mb": peak_ram_mb,
                "confidentiality": True,
                "demo_endpoint_receives_plaintext_features": True,
                "verifiability": True,
                "trusted_setup_per_circuit": True,
                "post_quantum": False,
            }
