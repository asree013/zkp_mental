"""
CLI Tool: Cryptographic & ZK-SNARKs Performance Benchmark
=========================================================
รันการทดสอบและวิเคราะห์ประสิทธิภาพเชิงรหัสวิทยาของ Noir ZK Circuit
- ACIR Opcodes & Constraint Complexity
- Latency Distribution Profiling (Min, Mean, Median, P95, P99, Jitter)
- Feature Scaling Complexity O(N)

วิธีรัน:
python lib/benchmark_zk_performance.py
"""

import sys
import os
import asyncio
import pandas as pd

# Root Directory setup
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app.services.zk_benchmark_service import run_cryptographic_benchmark


async def main():
    print("=" * 80)
    print("🔬 กำลังเริ่มการทดลอง: CRYPTOGRAPHIC & ZK PERFORMANCE BENCHMARK")
    print("=" * 80)

    data = await run_cryptographic_benchmark(iterations=10, force_refresh=True)
    summary = data["summary"]

    print("\n📊 [1] SUMMARY STATISTICAL METRICS (PROVER LATENCY & CONSTRAINTS)")
    print(f"   • Total Test Iterations     : {summary['iterations']} runs")
    print(f"   • ACIR Circuit Constraints  : {summary['acir_opcodes']} Opcodes")
    print(f"   • Brillig Gates             : {summary['brillig_opcodes']} Opcodes")
    print(f"   • End-to-end mean (ms)       : {summary['mean_latency_ms']}")
    print(f"   • Witness mean (ms)          : {summary['witness_time_ms']['mean']}")
    print(f"   • Prove mean (ms)            : {summary['prove_time_ms']['mean']}")
    print(f"   • Verify mean (ms)           : {summary['verify_time_ms']['mean']}")
    print(f"   • Proof / VK bytes           : {summary['proof_size_bytes']} / {summary['vk_size_bytes']}")
    print(f"   • Peak prover RSS (MB)       : {summary['peak_prover_ram_mb']}")
    print(f"   • Verify pass rate           : {summary['verify_pass_rate_pct']}%")
    print(f"   • bb version                 : {summary['bb_version']}")

    print("\nMeasured nargo execute witness timings (ms):", data["iteration_series"])

    # Save to CSV
    output_csv = "zk_performance_benchmark_results.csv"
    pd.DataFrame([summary]).to_csv(output_csv, index=False)
    print(f"\n💾 บันทึกผลการทดลอง Scaling เรียบร้อยที่: {output_csv}")


if __name__ == '__main__':
    asyncio.run(main())
