"""Benchmark actual Winterfell FRI proofs on the fixed MindBridge test split."""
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
from app.services.stark_service import BIN, prove_verify


async def run_benchmark():
    if not BIN.is_file():
        raise RuntimeError("Build the release prover first: cargo +1.84.1 build --release")
    model = load_model_weights()
    frame = preprocess_dataset()
    _, test_indices = train_test_split(
        np.arange(len(frame)), test_size=0.2, random_state=42, stratify=frame.y,
    )
    rows = []
    began = time.perf_counter()
    for position, index in enumerate(test_indices, 1):
        record = frame.iloc[int(index)]
        result = await prove_verify(record.to_dict(), model)
        x = encode_student_features(record, model)
        exact_score = sum(a * b for a, b in zip(x, model["quantized_weights"])) + model["quantized_bias"]
        parity = result["score"] == exact_score and result["risk_class"] == int(exact_score >= model["quantized_threshold"])
        rows.append({
            "test_index": int(index),
            "actual_class": int(record.y),
            "predicted_class": result["risk_class"],
            "score": result["score"],
            "score_parity": parity,
            "verified": result["verified"],
            "negative_soundness_passed": result["negative_soundness_passed"],
            "prove_time_ms": result["prove_time_ms"],
            "verify_time_ms": result["verify_time_ms"],
            "mean_latency_ms": result["mean_latency_ms"],
            "process_latency_ms": result["process_latency_ms"],
            "proof_size_bytes": result["proof_size_bytes"],
            "peak_ram_mb": result["peak_ram_mb"],
        })
        print(f"zk-STARK {position}/{len(test_indices)} verified; class={result['risk_class']}; parity={parity}; tamper rejected={result['negative_soundness_passed']}", flush=True)

    # Exercise the comparator exactly at and one integer below the public threshold.
    boundary_row = frame.iloc[int(test_indices[0])].to_dict()
    boundary_x = encode_student_features(boundary_row, model)
    boundary_score = sum(a * b for a, b in zip(boundary_x, model["quantized_weights"])) + model["quantized_bias"]
    exact_model = dict(model, quantized_threshold=boundary_score)
    below_model = dict(model, quantized_threshold=boundary_score + 1)
    exact_boundary = await prove_verify(boundary_row, exact_model)
    below_boundary = await prove_verify(boundary_row, below_model)
    if exact_boundary["risk_class"] != 1 or below_boundary["risk_class"] != 0 or not exact_boundary["verified"] or not below_boundary["verified"]:
        raise RuntimeError("zk-STARK threshold boundary cases failed")

    accuracy = sum(row["actual_class"] == row["predicted_class"] for row in rows) / len(rows)
    score_parity = all(row["score_parity"] for row in rows)
    negative_soundness = all(row["negative_soundness_passed"] for row in rows)
    if len(rows) != 98 or not all(row["verified"] for row in rows) or not score_parity or not negative_soundness:
        raise RuntimeError("zk-STARK 98-row proof, parity, or tamper check failed")
    ram = [row["peak_ram_mb"] for row in rows if row["peak_ram_mb"] is not None]
    summary = {
        "protocol": "Hash-based zk-STARK (Winterfell 0.10.3 / Blake3 FRI / Goldilocks f64)",
        "trace_length": 32,
        "trace_width": 69,
        "gates_count": 72,
        "public_inputs_count": 28,
        "public_inputs_size_bytes": 224,
        "private_inputs": "26 encoded features + expected risk class + range/compare witness columns",
        "hash": "Blake3_256 Merkle commitments and FRI",
        "prove_time_ms": round(statistics.mean(row["prove_time_ms"] for row in rows), 3),
        "verify_time_ms": round(statistics.mean(row["verify_time_ms"] for row in rows), 3),
        "mean_latency_ms": round(statistics.mean(row["mean_latency_ms"] for row in rows), 3),
        "process_latency_ms": round(statistics.mean(row["process_latency_ms"] for row in rows), 3),
        "proof_size_bytes": int(statistics.mean(row["proof_size_bytes"] for row in rows)),
        "peak_ram_mb": max(ram) if ram else None,
        "test_rows": len(rows),
        "test_accuracy_pct": round(accuracy * 100, 6),
        "positive_test_cases": sum(row["predicted_class"] == 1 for row in rows),
        "negative_test_cases": sum(row["predicted_class"] == 0 for row in rows),
        "score_parity": score_parity,
        "all_proofs_verified": all(row["verified"] for row in rows),
        "negative_soundness_passed": negative_soundness,
        "threshold_equal_boundary_verified": True,
        "threshold_plus_one_negative_boundary_verified": True,
        "conjectured_security_bits": 55,
        "benchmark_elapsed_ms": round((time.perf_counter() - began) * 1000, 3),
        "confidentiality": True,
        "verifiability": True,
        "trusted_setup_per_circuit": False,
        "post_quantum": True,
        "demo_endpoint_receives_plaintext_features": True,
    }
    with (ROOT / "stark_benchmark_results.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (ROOT / "stark_benchmark_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run_benchmark()), indent=2))
