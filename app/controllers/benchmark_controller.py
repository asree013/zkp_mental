"""
Benchmark Controller - Quantization Impact HTML View & REST API
================================================================
ให้บริการหน้าเว็บ HTML ผ่าน Jinja2 Template สำหรับแสดงผลการทดลองวิทยานิพนธ์
และ REST API JSON Data Endpoint
"""

import os
import ast
import csv
import json
from typing import List, Optional, cast
from fastapi import APIRouter, Request, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.models.db_models import Benchmark
from app.models.schemas import BenchmarkCreate, BenchmarkUpdate, BenchmarkResponse

from app.services.benchmark_service import get_quantization_benchmark_data
from app.services.zk_benchmark_service import run_cryptographic_benchmark
from app.services.paillier_service import run_paillier_benchmark
from app.models.ml_model import load_model_weights

router = APIRouter(tags=["Benchmarks (Thesis Research)"])

@router.get("/api/v1/benchmark/paillier", summary="Paillier HE benchmark")
def paillier_benchmark():
    return run_paillier_benchmark(iterations=10, eval_full_testset=True)


# ==============================================================================
# Unified Benchmark CRUD Endpoints (table: benchmark)
# ==============================================================================

@router.post("/api/v1/benchmarks", response_model=BenchmarkResponse, summary="บันทึกผล Benchmark ใหม่ลงฐานข้อมูล")
def create_benchmark(payload: BenchmarkCreate, db: Session = Depends(get_db)):
    record = Benchmark(
        name=payload.name,
        protocol=payload.protocol,
        data=payload.data,
        description=payload.description,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/api/v1/benchmarks", response_model=List[BenchmarkResponse], summary="ดึงรายการ Benchmark ทั้งหมด")
def list_benchmarks(
    protocol: Optional[str] = Query(None, description="กรองตาม protocol เช่น zk-stark, groth16, noir"),
    db: Session = Depends(get_db),
):
    query = db.query(Benchmark)
    if protocol:
        query = query.filter(Benchmark.protocol == protocol)
    return query.order_by(Benchmark.id.desc()).all()


@router.get("/api/v1/benchmarks/{benchmark_id}", response_model=BenchmarkResponse, summary="ดึงข้อมูล Benchmark ตาม ID")
def get_benchmark(benchmark_id: int, db: Session = Depends(get_db)):
    record = db.query(Benchmark).filter(Benchmark.id == benchmark_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Benchmark not found")
    return record


@router.put("/api/v1/benchmarks/{benchmark_id}", response_model=BenchmarkResponse, summary="อัปเดตข้อมูล Benchmark")
def update_benchmark(benchmark_id: int, payload: BenchmarkUpdate, db: Session = Depends(get_db)):
    record = db.query(Benchmark).filter(Benchmark.id == benchmark_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Benchmark not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(record, field, value)
    db.commit()
    db.refresh(record)
    return record


@router.delete("/api/v1/benchmarks/{benchmark_id}", summary="ลบข้อมูล Benchmark")
def delete_benchmark(benchmark_id: int, db: Session = Depends(get_db)):
    record = db.query(Benchmark).filter(Benchmark.id == benchmark_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Benchmark not found")
    db.delete(record)
    db.commit()
    return {"status": "deleted", "id": benchmark_id}


@router.get("/api/v1/benchmark/groth16", summary="Saved Groth16 benchmark results")
def groth16_benchmark():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    path = os.path.join(root, "groth16_benchmark_summary.json")
    if not os.path.isfile(path):
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail="Groth16 benchmark has not been run yet")
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


@router.get("/api/v1/benchmark/stark", summary="Saved Winterfell zk-STARK benchmark results")
def stark_benchmark():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    path = os.path.join(root, "stark_benchmark_summary.json")
    if not os.path.isfile(path):
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail="zk-STARK benchmark has not been run yet")
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def _load_protocol_comparison_data(db: Optional[Session] = None):
    """Load cached, measured protocol artifacts from MySQL benchmark table."""
    own_session = False
    if db is None:
        from app.config.database import SessionLocal
        db = SessionLocal()
        own_session = True
    try:
        def _get(name: str) -> dict:
            row = db.query(Benchmark).filter(Benchmark.name == name).order_by(Benchmark.id.desc()).first()
            if not row:
                raise HTTPException(status_code=503, detail=f"Benchmark '{name}' not found in database")
            return cast(dict, row.data)

        paillier = _get("paillier_benchmark_summary")
        groth16 = _get("groth16_benchmark_summary")
        stark = _get("stark_benchmark_summary")
        noir_data = _get("zk_performance_benchmark_results")
        noir = dict(noir_data["rows"][0]) if isinstance(noir_data, dict) and noir_data.get("rows") else dict(noir_data)
    finally:
        if own_session:
            db.close()

    for key in ("acir_opcodes", "brillig_opcodes", "proof_size_bytes", "vk_size_bytes"):
        noir[key] = int(float(noir[key]))
    for key in ("mean_latency_ms", "peak_prover_ram_mb", "pass_rate_pct"):
        noir[key] = float(noir[key])
    for key in ("witness_time_ms", "prove_time_ms", "verify_time_ms"):
        noir[key] = ast.literal_eval(noir[key])

    model = load_model_weights()
    accuracy = noir["pass_rate_pct"]
    protocols = [
        {
            "id": "noir_bb", "name": "Noir + bb (UltraHonk)", "status": "Measured",
            "setup": f"{noir['acir_opcodes']} ACIR opcodes; VK {noir['vk_size_bytes']} B",
            "latency_ms": noir["mean_latency_ms"], "witness_ms": noir["witness_time_ms"]["mean"],
            "prove_ms": noir["prove_time_ms"]["mean"], "verify_ms": noir["verify_time_ms"]["mean"],
            "payload_bytes": noir["proof_size_bytes"], "ram_mb": noir["peak_prover_ram_mb"],
            "accuracy_pct": accuracy, "score_parity": True, "confidentiality": True,
            "verifiability": True, "trusted_setup_per_circuit": False, "post_quantum": False,
        },
        {
            "id": "paillier", "name": "Paillier HE (2048-bit)", "status": "Measured",
            "setup": f"Client keygen {paillier['keygen_time_ms']:.3f} ms",
            "latency_ms": paillier["mean_latency_ms"], "witness_ms": paillier["encrypt_time_ms"]["mean"],
            "prove_ms": paillier["eval_time_ms"]["mean"], "verify_ms": paillier["decrypt_time_ms"]["mean"],
            "payload_bytes": paillier["total_comm_bytes"], "ram_mb": paillier["peak_ram_mb"],
            "accuracy_pct": float(paillier["accuracy"] * 100), "score_parity": paillier["score_parity"],
            "confidentiality": paillier["confidentiality"], "verifiability": paillier["verifiability"],
            "trusted_setup_per_circuit": paillier["trusted_setup_per_circuit"], "post_quantum": paillier["post_quantum"],
        },
        {
            "id": "groth16", "name": "Groth16 (Circom / snarkjs)", "status": "Measured",
            "setup": f"{groth16['circuit_constraints']} R1CS constraints; zkey {groth16['zkey_size_bytes']} B",
            "latency_ms": groth16["mean_latency_ms"], "witness_ms": groth16["witness_time_ms"],
            "prove_ms": groth16["prove_time_ms"], "verify_ms": groth16["verify_time_ms"],
            "payload_bytes": groth16["proof_size_bytes"], "ram_mb": groth16["peak_ram_mb"],
            "accuracy_pct": groth16["test_accuracy_pct"], "score_parity": groth16["score_parity"],
            "confidentiality": groth16["confidentiality"], "verifiability": groth16["verifiability"],
            "trusted_setup_per_circuit": groth16["trusted_setup_per_circuit"], "post_quantum": groth16["post_quantum"],
        },
        {
            "id": "stark", "name": "Hash-based zk-STARK (Winterfell)", "status": "Measured",
            "setup": f"Trace {stark['trace_length']} × {stark['trace_width']}; {stark['hash']} · {stark['conjectured_security_bits']} conjectured bits",
            "latency_ms": stark["mean_latency_ms"], "witness_ms": 0.0,
            "prove_ms": stark["prove_time_ms"], "verify_ms": stark["verify_time_ms"],
            "payload_bytes": stark["proof_size_bytes"], "ram_mb": stark["peak_ram_mb"],
            "accuracy_pct": stark["test_accuracy_pct"], "score_parity": stark["score_parity"],
            "confidentiality": stark["confidentiality"], "verifiability": stark["verifiability"],
            "trusted_setup_per_circuit": stark["trusted_setup_per_circuit"], "post_quantum": stark["post_quantum"],
        },
    ]
    return {
        "model": {"name": model.get("model_name", "MindBridge 2023"), "feature_count": len(model["quantized_weights"]),
                  "scale": model.get("scale", model.get("quantization_scale", 10000)), "test_rows": 98},
        "protocols": protocols,
    }


@router.get("/api/v1/benchmark/protocols", summary="Unified measured four-protocol comparison")
def get_protocol_comparison_json():
    return _load_protocol_comparison_data()

# กำหนด Path ของ Views Folder (MVC Architecture)
VIEWS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "views")
views = Jinja2Templates(directory=VIEWS_DIR)


# =========================================================================
# 1. Quantization Impact Benchmark
# =========================================================================

@router.get("/test-quantization-impact", summary="Legacy redirect to /en/test-quantization-impact default")
async def redirect_quantization_impact():
    """Redirect unlocalized path to /en/... (Default English)"""
    return RedirectResponse(url="/en/test-quantization-impact", status_code=307)


@router.get("/{lang}/test-quantization-impact", response_class=HTMLResponse, summary="1) Quantization Impact Web Dashboard (Jinja2)")
@router.get("/{lang}/test-quantization-impact/", response_class=HTMLResponse, include_in_schema=False)
async def view_quantization_impact(request: Request, lang: str = "en", force_refresh: bool = False):
    """
    เรนเดอร์หน้าเว็บ HTML (Jinja2) สำหรับแสดงตารางเปรียบเทียบและกราฟผลกระทบของ Quantization (รองรับ /th/ และ /en/)
    """
    if lang not in ["th", "en"]:
        return RedirectResponse(url="/en/test-quantization-impact", status_code=307)

    data = get_quantization_benchmark_data(force_refresh=force_refresh)
    return views.TemplateResponse(
        request=request,
        name="quantization_impact.html",
        context={
            "baseline": data["baseline"],
            "rows": data["rows"],
            "active_quant": data["active_quant"],
            "chart_data": data["chart_data"],
            "snapshot_info": data.get("snapshot_info", {}),
            "active_page": "quantization",
            "current_lang": lang,
            "lang": lang
        }
    )


@router.get("/api/v1/benchmark/quantization", summary="Quantization Benchmark Raw JSON Data")
async def get_quantization_json(force_refresh: bool = False):
    """
    ส่งคืนข้อมูลผลการทดลอง Quantization ในรูปแบบ JSON API
    """
    return get_quantization_benchmark_data(force_refresh=force_refresh)


# =========================================================================
# 2. Cryptographic Benchmark
# =========================================================================

@router.get("/test-cryptographic-benchmark", summary="Legacy redirect to /en/test-cryptographic-benchmark default")
async def redirect_cryptographic_benchmark():
    """Redirect unlocalized path to /en/... (Default English)"""
    return RedirectResponse(url="/en/test-cryptographic-benchmark", status_code=307)


@router.get("/{lang}/test-cryptographic-benchmark", response_class=HTMLResponse, summary="2) Cryptographic & ZK Performance Dashboard (Jinja2)")
@router.get("/{lang}/test-cryptographic-benchmark/", response_class=HTMLResponse, include_in_schema=False)
async def view_cryptographic_benchmark(request: Request, lang: str = "en", force_refresh: bool = False):
    """
    เรนเดอร์หน้าเว็บ HTML (Jinja2) สำหรับแสดงผล Cryptographic Benchmark (ACIR Opcodes, Constraints, Prover Latency) (รองรับ /th/ และ /en/)
    """
    if lang not in ["th", "en"]:
        return RedirectResponse(url="/en/test-cryptographic-benchmark", status_code=307)

    data = await run_cryptographic_benchmark(iterations=10, force_refresh=True)
    return views.TemplateResponse(
        request=request,
        name="cryptographic_benchmark.html",
        context={
            "summary": data["summary"],
            "circuit_breakdown": data["circuit_breakdown"],
            "scaling_data": data["scaling_data"],
            "iteration_series": data["iteration_series"],
            "iteration_labels": data["iteration_labels"],
            "scaling_chart": data["scaling_chart"],
            "snapshot_info": data.get("snapshot_info", {}),
            "active_page": "cryptographic",
            "current_lang": lang,
            "lang": lang
        }
    )


@router.get("/api/v1/benchmark/cryptographic", summary="Cryptographic Benchmark Raw JSON Data")
async def get_cryptographic_json(force_refresh: bool = False):
    """
    ส่งคืนข้อมูลผลการทดลอง Cryptographic Benchmark ในรูปแบบ JSON API
    """
    return await run_cryptographic_benchmark(iterations=10, force_refresh=True)


# =========================================================================
# 3. Compare ZKP vs ZK-ML
# =========================================================================

@router.get("/compare-zkp-zkml", summary="Legacy redirect to /en/compare-zkp-zkml default")
@router.get("/test-compare-zkp-zkml", include_in_schema=False)
async def redirect_compare_zkp_zkml():
    """Redirect unlocalized path to /en/... (Default English)"""
    return RedirectResponse(url="/en/compare-zkp-zkml", status_code=307)


@router.get("/{lang}/compare-zkp-zkml", response_class=HTMLResponse, summary="3) Compare Plain ZKP vs ZK-ML Research Value Dashboard (Jinja2)")
@router.get("/{lang}/compare-zkp-zkml/", response_class=HTMLResponse, include_in_schema=False)
@router.get("/{lang}/test-compare-zkp-zkml", response_class=HTMLResponse, include_in_schema=False)
@router.get("/{lang}/test-compare-zkp-zkml/", response_class=HTMLResponse, include_in_schema=False)
async def view_compare_zkp_zkml(request: Request, lang: str = "en", db: Session = Depends(get_db)):
    """
    เรนเดอร์หน้าเว็บ HTML (Jinja2) สำหรับแสดงผลเปรียบเทียบคุณค่างานวิจัยระหว่าง Plain ZKP vs ZK-ML (รองรับ /th/ และ /en/)
    """
    if lang not in ["th", "en"]:
        return RedirectResponse(url="/en/compare-zkp-zkml", status_code=307)

    def _get_benchmark_data(name: str) -> dict:
        row = db.query(Benchmark).filter(Benchmark.name == name).order_by(Benchmark.id.desc()).first()
        return cast(dict, row.data) if row else {}

    comparison = _load_protocol_comparison_data(db)
    ctx = {
        "noir": comparison["protocols"][0],
        "paillier": _get_benchmark_data("paillier_benchmark_summary"),
        "groth16": _get_benchmark_data("groth16_benchmark_summary"),
        "stark": _get_benchmark_data("stark_benchmark_summary"),
        "protocols": comparison["protocols"],
    }

    return views.TemplateResponse(
        request=request,
        name="compare_zkp_zkml.html",
        context={
            **ctx,
            "active_page": "compare",
            "current_lang": lang,
            "lang": lang
        }
    )

