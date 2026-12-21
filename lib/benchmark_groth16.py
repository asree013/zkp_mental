"""Run real Groth16 proof/verification across the held-out MindBridge split."""
import asyncio
import csv
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.models.ml_model import encode_student_features, load_model_weights, preprocess_dataset
from app.services.groth16_service import GROTH16, ZKEY, VKEY, prove_verify


async def run_benchmark():
    model = load_model_weights()
    frame = preprocess_dataset()
    _, test_indices = train_test_split(
        np.arange(len(frame)), test_size=0.2, random_state=42,
        stratify=frame.y,
    )
    results = []
    score_parity = True
    started = time.perf_counter()
    for position, index in enumerate(test_indices, start=1):
        row = frame.iloc[int(index)]
        measured = await prove_verify(row.to_dict(), model)
        features = encode_student_features(row, model)
        expected_score = sum(x * w for x, w in zip(features, model["quantized_weights"])) + model["quantized_bias"]
        score_parity = score_parity and measured["score"] == expected_score
        results.append({
            "test_index": int(index),
            "actual_class": int(row.y),
            "predicted_class": measured["risk_class"],
            "score": measured["score"],
            "score_parity": measured["score"] == expected_score,
            "verified": measured["verified"],
            "witness_time_ms": measured["witness_time_ms"],
            "prove_time_ms": measured["prove_time_ms"],
            "verify_time_ms": measured["verify_time_ms"],
            "mean_latency_ms": measured["mean_latency_ms"],
            "proof_size_bytes": measured["proof_size_bytes"],
            "peak_ram_mb": measured["peak_ram_mb"],
        })
        print(f"Groth16 {position}/{len(test_indices)} verified; class={measured['risk_class']}; score parity={measured['score'] == expected_score}", flush=True)

    accuracy = sum(r["actual_class"] == r["predicted_class"] for r in results) / len(results)
    if len(results) != 98 or not all(r["verified"] for r in results) or not score_parity:
        raise RuntimeError("Groth16 split/proof/score parity validation failed")
    summary = {
        "protocol": "Groth16 (Circom / snarkjs)",
        "circuit_constraints": 2135,
        "public_signal_count": 28,
        "private_input_count": 28,
        "setup": "Local powers-of-tau 2^12; local contribution for development benchmark only",
        "zkey_size_bytes": ZKEY.stat().st_size,
        "verification_key_size_bytes": VKEY.stat().st_size,
        "proof_size_bytes": int(statistics.mean(r["proof_size_bytes"] for r in results)),
        "witness_time_ms": round(statistics.mean(r["witness_time_ms"] for r in results), 3),
        "prove_time_ms": round(statistics.mean(r["prove_time_ms"] for r in results), 3),
        "verify_time_ms": round(statistics.mean(r["verify_time_ms"] for r in results), 3),
        "mean_latency_ms": round(statistics.mean(r["mean_latency_ms"] for r in results), 3),
        "peak_ram_mb": max((r["peak_ram_mb"] or 0) for r in results) or None,
        "test_rows": len(results),
        "test_accuracy_pct": round(accuracy * 100, 6),
        "score_parity": score_parity,
        "all_proofs_verified": all(r["verified"] for r in results),
        "elapsed_benchmark_ms": round((time.perf_counter() - started) * 1000, 3),
        "confidentiality": True,
        "verifiability": True,
        "trusted_setup_per_circuit": True,
        "post_quantum": False,
    }
    with (ROOT / "groth16_benchmark_results.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    (ROOT / "groth16_benchmark_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run_benchmark()), indent=2))
