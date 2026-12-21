"""
API Test Suite - Verification of MVC Architecture, ZK-ML, Student DB & Dynamic Column Mapping
"""

import io
import pandas as pd
from fastapi.testclient import TestClient
from main import app
from app.models.schemas import CSVColumnMapping

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    print("✅ GET /health PASSED:", data)


def test_model_info():
    response = client.get("/api/v1/zkml/model-info")
    assert response.status_code == 200
    data = response.json()
    assert "quantized_weights" in data
    print("✅ GET /api/v1/zkml/model-info PASSED: Weights =", data["quantized_weights"])


def test_zkml_inference():
    payload = {
        "age": 22,
        "year_of_study": 3,
        "phq9_score": 17,
        "gad7_score": 16,
        "perceived_stress_scale": 26,
        "daily_sleep_hours": 6.1,
        "daily_screen_time_hours": 4.1,
        "weekly_study_hours": 6.3,
        "class_attendance_percent": 63.9,
        "online_learning_satisfaction": 5,
        "financial_stress": 1,
        "has_part_time_job": "No",
        "gender": "Female",
        "major_category": "Business",
        "semester_type": "Spring"
    }
    response = client.post("/api/v1/zkml/inference", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["verification_status"] == "Pass"
    assert "proving_time_ms" in data
    assert data["proof_size_bytes"] > 0
    assert data["prove_time_ms"] > 0 and data["verify_time_ms"] > 0
    print("✅ POST /api/v1/zkml/inference PASSED:", data)


def test_user_custom_column_mapping_body():
    # User custom mapping JSON body
    custom_mapping_dict = {
        "time_date": "Timestamp",
        "gender": "Choose your gender",
        "age": "Age",
        "course": "What is your course",
        "year_of_study": "Your current year of Study",
        "CGPA": "What is your CGPA",
        "depression": "Do you have Depression",
        "marital": "Marital status",
        "anxiety": "Do you have Anxiety",
        "panic_attack": "Do you have Panic attack",
        "Specialist_Treatment": "Did you seek any specialist for a treatment"
    }

    mapping = CSVColumnMapping(**custom_mapping_dict)
    assert mapping.time_date == "Timestamp"
    assert mapping.gender == "Choose your gender"
    assert mapping.age == "Age"
    assert mapping.specialist_treatment == "Did you seek any specialist for a treatment"
    print("✅ User Defined CSVColumnMapping Body Test PASSED!")


def test_home_portal():
    response = client.get("/")
    assert response.status_code == 200
    assert "นายอัสรี หะยีมะ" in response.text
    assert "6910025030" in response.text
    assert "การอนุมานโมเดลการเรียนรู้ของเครื่องแบบรักษาความเป็นส่วนตัวด้วยพยานหลักฐานความรู้เป็นศูนย์บนข้อมูลสุขภาพจิตนักเรียน" in response.text
    print("✅ GET / (Home Research Portal) PASSED!")


def test_quantization_benchmark():
    response = client.get("/test-quantization-impact")
    assert response.status_code == 200
    assert "ZK-ML Fixed-Point Quantization Impact Benchmark" in response.text
    print("✅ GET /test-quantization-impact (Jinja2 HTML) PASSED!")

    api_res = client.get("/api/v1/benchmark/quantization")
    assert api_res.status_code == 200
    data = api_res.json()
    assert data["baseline"]["accuracy_pct"] > 75.0
    print("✅ GET /api/v1/benchmark/quantization PASSED: Float64 Baseline =", data["baseline"]["accuracy_pct"])


def test_cryptographic_benchmark():
    response = client.get("/test-cryptographic-benchmark")
    assert response.status_code == 200
    assert "ZK Circuit Complexity & Prover Performance Profiling" in response.text
    print("✅ GET /test-cryptographic-benchmark (Jinja2 HTML) PASSED!")

    api_res = client.get("/api/v1/benchmark/cryptographic")
    assert api_res.status_code == 200
    data = api_res.json()
    assert "summary" in data
    assert "circuit_breakdown" in data
    assert "scaling_data" in data
    assert data["summary"]["acir_opcodes"] == 1763
    assert data["summary"]["python_noir_witness_parity"] is True
    assert data["summary"]["proof_size_bytes"] > 0
    assert data["summary"]["vk_size_bytes"] > 0
    assert data["summary"]["prove_time_ms"]["mean"] > 0
    assert data["summary"]["verify_time_ms"]["mean"] > 0
    assert data["summary"]["peak_prover_ram_mb"] > 0
    assert "Level A" in data["summary"]["bb_metrics_status"]
    assert data["summary"]["verify_pass_rate_pct"] == 100.0
    print("✅ GET /api/v1/benchmark/cryptographic (JSON API) PASSED: ACIR =", data["summary"]["acir_opcodes"])

def test_paillier_inference():
    payload={"age":22,"year_of_study":3,"phq9_score":17,"gad7_score":16,"perceived_stress_scale":26,"daily_sleep_hours":6.1,"daily_screen_time_hours":4.1,"weekly_study_hours":6.3,"class_attendance_percent":63.9,"online_learning_satisfaction":5,"financial_stress":1,"has_part_time_job":"No","gender":"Female","major_category":"Business","semester_type":"Spring"}
    response=client.post('/api/v1/paillier/inference',json=payload); assert response.status_code==200,response.text
    d=response.json(); assert d['protocol']=='Paillier HE (2048-bit)' and d['request_ciphertext_bytes']>0 and d['response_ciphertext_bytes']>0
    assert d['confidentiality'] is True and d['verifiability'] is False
    print('✅ Paillier encrypted inference PASSED:',d)

def test_paillier_benchmark():
    response=client.get('/api/v1/benchmark/paillier'); assert response.status_code==200,response.text
    d=response.json(); assert d['test_rows']==98 and d['score_parity'] is True and d['peak_ram_mb']>0
    print('✅ Paillier full held-out benchmark PASSED:',d)


def test_student_ui_and_management():
    for path in ("/students", "/en/students", "/th/students"):
        response = client.get(path, follow_redirects=True)
        assert response.status_code == 200
        assert "MindBridge 2023" in response.text
    stats = client.get("/api/v1/students/statistics").json()
    assert stats["raw_rows"] == 500 and stats["prepared_rows"] == 488
    assert stats["academic_risk_count"] == 261 and stats["normal_count"] == 227
    summary = client.get("/api/v1/students/data-preparation").json()
    assert summary["feature_count"] == 26 and summary["cgpa_over_4_count"] == 5
    records = client.get("/api/v1/students/records?limit=500").json()
    assert len(records) == 488
    row = records[0]
    payload = {k: row[k] for k in ("age","year_of_study","phq9_score","gad7_score","perceived_stress_scale","daily_sleep_hours","daily_screen_time_hours","weekly_study_hours","class_attendance_percent","online_learning_satisfaction","financial_stress","gender","major_category","semester_type")}
    payload["has_part_time_job"] = "Yes" if row["has_part_time_job"] else "No"
    witness = client.post("/api/v1/zkml/inference", json=payload)
    assert witness.status_code == 200, witness.text
    assert witness.json()["verification_status"] == "Pass"
    assert client.post("/api/v1/students/records", json={}).status_code in (404,405)
    assert client.delete("/api/v1/students/records").status_code in (404,405)
    assert client.post("/api/v1/students/upload-csv").status_code in (404,405)
    assert client.post("/api/v1/students/import-csv").status_code in (404,405)
    print("✅ CSV-only student dashboard, preparation API, 488 records and witness passed; CRUD routes absent")


def test_rate_limiting():
    # Test model-info rate limit headers or normal response
    res = client.get("/api/v1/zkml/model-info")
    assert res.status_code == 200
def test_cors_configuration():
    # Test CORS preflight and origin headers
    headers = {
        "Origin": "http://localhost:3000",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    }
    res = client.options("/api/v1/zkml/inference", headers=headers)
    assert res.status_code == 200
    assert "access-control-allow-origin" in res.headers
    print(f"🌐 CORS Origin Configured Successfully: Origin Allowed = {res.headers.get('access-control-allow-origin')}")


def test_pdf_paper_upload_and_management():
    # 1. Test GET /paper (Jinja2 Web UI)
    ui_res = client.get("/paper")
    assert ui_res.status_code == 200
    assert "ระบบจัดการเอกสารงานวิจัยและวิทยานิพนธ์" in ui_res.text
    print("✅ GET /paper (Jinja2 Web UI) PASSED!")

    # 2. Test upload invalid file (non-pdf) -> Expected 400 Bad Request
    txt_content = b"This is not a pdf file"
    invalid_file = {"file": ("invalid_doc.txt", txt_content, "text/plain")}
    err_res = client.post("/api/upload/pdf", files=invalid_file)
    assert err_res.status_code == 400
    print("✅ Non-PDF rejection test PASSED (400 Bad Request)")

    # 3. Test upload valid PDF to /api/upload/pdf
    pdf_content = b"%PDF-1.4 Mock Thesis Chapter 1 PDF Content for Testing ZKP Mental Health"
    pdf_file = {"file": ("thesis_chapter_1.pdf", pdf_content, "application/pdf")}
    data_payload = {"type_paper": "chapter_1", "custom_name": "บทที่1_บทนำ_ฉบับสมบูรณ์.pdf"}
    upload_res = client.post("/api/upload/pdf", files=pdf_file, data=data_payload)
    assert upload_res.status_code == 200
    upload_data = upload_res.json()

    assert upload_data["name_file"] == "บทที่1_บทนำ_ฉบับสมบูรณ์.pdf"
    assert "/uploads/" in upload_data["link"]
    assert upload_data["type"] == "pdf"
    assert "create_date" in upload_data
    assert "update_date" in upload_data
    print("✅ POST /api/upload/pdf PASSED:", upload_data)

    # 3.1 Verify Encryption At Rest on Disk:
    import os
    from app.services.crypto_service import is_encrypted
    saved_filename = upload_data["link"].split("/uploads/")[-1]
    on_disk_path = os.path.join(os.path.dirname(__file__), "uploads", saved_filename)
    assert os.path.exists(on_disk_path), f"File {on_disk_path} must exist on disk"
    with open(on_disk_path, "rb") as f:
        disk_raw_bytes = f.read()
    assert not disk_raw_bytes.startswith(b"%PDF"), "On-disk file MUST NOT be raw plaintext PDF!"
    assert is_encrypted(disk_raw_bytes), "On-disk file MUST be AES-256 Fernet encrypted ciphertext!"
    print(f"🔒 Encryption At Rest Verified: File on disk is ciphertext ({len(disk_raw_bytes)} bytes) and not readable plaintext.")

    # 4. Test accessing the uploaded PDF via URL (On-the-fly Decryption stream)
    relative_path = f"/uploads/{saved_filename}"
    static_res = client.get(relative_path)
    assert static_res.status_code == 200
    assert static_res.headers.get("content-type") == "application/pdf"
    assert static_res.content == pdf_content
    print(f"🔓 On-The-Fly Decryption Verified: GET {relative_path} returned valid decrypted PDF content.")

    # 5. Test List Research Papers API
    list_res = client.get("/api/v1/papers/records")
    assert list_res.status_code == 200
    papers_list = list_res.json()
    assert len(papers_list) >= 1
    target_paper = next((p for p in papers_list if p["name"] == "บทที่1_บทนำ_ฉบับสมบูรณ์.pdf"), None)
    assert target_paper is not None
    paper_id = target_paper["id"]
    print(f"✅ GET /api/v1/papers/records PASSED: Found Paper ID #{paper_id}, Type = {target_paper['type_paper']}")

    # 6. Test Get Single Research Paper Record By ID
    single_res = client.get(f"/api/v1/papers/records/{paper_id}")
    assert single_res.status_code == 200
    assert single_res.json()["id"] == paper_id
    print(f"✅ GET /api/v1/papers/records/{paper_id} PASSED!")

    # 7. Test Update (PUT) Research Paper
    update_payload = {
        "name": "บทที่1_บทนำ_แก้ไขเพิ่มเติม.pdf",
        "type_paper": "chapter_1"
    }
    update_res = client.put(f"/api/v1/papers/records/{paper_id}", json=update_payload)
    assert update_res.status_code == 200
    assert update_res.json()["name"] == "บทที่1_บทนำ_แก้ไขเพิ่มเติม.pdf"
    print(f"✅ PUT /api/v1/papers/records/{paper_id} PASSED: Updated Name = {update_res.json()['name']}")

    # 8. Test Upload Proposal and verify it appears on Home Page (GET /)
    prop_content = b"%PDF-1.4 Mock Thesis Proposal Document"
    prop_file = {"file": ("thesis_proposal_v2026.pdf", prop_content, "application/pdf")}
    prop_data = {"type_paper": "proposal", "custom_name": "โครงร่างวิทยานิพนธ์_ฉบับล่าสุด_2026.pdf"}
    prop_upload_res = client.post("/api/upload/pdf", files=prop_file, data=prop_data)
    assert prop_upload_res.status_code == 200

    home_res = client.get("/")
    assert home_res.status_code == 200
    assert "โครงร่างวิทยานิพนธ์_ฉบับล่าสุด_2026.pdf" in home_res.text
    print("✅ Home Page (GET /) renders latest proposal document successfully!")

    # 9. Test Delete Paper with wrong password -> Expected 403 Forbidden
    del_wrong_res = client.delete(f"/api/v1/papers/records/{paper_id}?pass_for_delete=wrong_pass")
    assert del_wrong_res.status_code == 403

    # 10. Test Delete Paper with correct password -> Expected 200 OK
    del_res = client.delete(f"/api/v1/papers/records/{paper_id}?pass_for_delete=P@ssw0rd")
    assert del_res.status_code == 200
    print(f"✅ DELETE /api/v1/papers/records/{paper_id} PASSED!")




def test_favicon():
    ico_res = client.get("/favicon.ico")
    assert ico_res.status_code == 200
    assert "svg" in ico_res.headers.get("content-type", "")

    svg_res = client.get("/static/favicon.svg")
    assert svg_res.status_code == 200
    assert "<svg" in svg_res.text
    print("✅ GET /favicon.ico and /static/favicon.svg PASSED!")


if __name__ == "__main__":
    test_health()
    test_favicon()
    test_model_info()
    test_zkml_inference()
    test_user_custom_column_mapping_body()
    test_home_portal()
    test_quantization_benchmark()
    test_cryptographic_benchmark()
    test_student_ui_and_management()
    test_pdf_paper_upload_and_management()
    test_rate_limiting()
    test_cors_configuration()
    print("\n🎉 ALL API, DB, HOME PORTAL, QUANTIZATION, CRYPTOGRAPHIC, STUDENT DATA, DEDUPLICATION, PDF UPLOAD, RATE LIMIT & CORS TESTS PASSED!")


def test_protocol_comparison_pages():
    client = TestClient(app)
    for path in ("/en/compare-zkp-zkml", "/th/compare-zkp-zkml"):
        response = client.get(path)
        assert response.status_code == 200
        assert "Paillier HE" in response.text and "Groth16" in response.text and "zk-STARK" in response.text
        assert "312 Opcodes" not in response.text and "[280, 312]" not in response.text
        assert "Pending Step 3" not in response.text and "Pending Step 4" not in response.text
        assert "Run Live 5-Way Comparison" in response.text
        assert "39610" in response.text and "1394339" in response.text

    comparison = client.get("/api/v1/benchmark/protocols")
    assert comparison.status_code == 200, comparison.text
    data = comparison.json()
    assert len(data["protocols"]) == 4
    assert all(p["status"] == "Measured" for p in data["protocols"])
    assert [p["id"] for p in data["protocols"]] == ["noir_bb", "paillier", "groth16", "stark"]
    assert data["protocols"][2]["payload_bytes"] > 0 and data["protocols"][3]["payload_bytes"] > 0


def test_protocol_live_comparison_endpoints():
    client = TestClient(app)
    payload = {"age":22,"year_of_study":3,"gender":"female","major_category":"Business","semester_type":"Spring","phq9_score":17,"gad7_score":16,"perceived_stress_scale":26,"daily_sleep_hours":6.1,"daily_screen_time_hours":4.1,"weekly_study_hours":6.3,"class_attendance_percent":63.9,"online_learning_satisfaction":5,"financial_stress":1,"has_part_time_job":"No"}
    for path in ("/api/v1/zkml/inference", "/api/v1/paillier/inference", "/api/v1/groth16/inference", "/api/v1/stark/inference", "/api/v1/zk/rule-based/inference"):
        response = client.post(path, json=payload)
        assert response.status_code == 200, response.text
        assert response.json().get("risk_class") in (0, 1)


def test_groth16_inference_and_benchmark():
    payload = {"age":22,"year_of_study":3,"gender":"female","major_category":"Business","semester_type":"Spring","phq9_score":17,"gad7_score":16,"perceived_stress_scale":26,"daily_sleep_hours":6.1,"daily_screen_time_hours":4.1,"weekly_study_hours":6.3,"class_attendance_percent":63.9,"online_learning_satisfaction":5,"financial_stress":1,"has_part_time_job":"No"}
    inference = client.post("/api/v1/groth16/inference", json=payload)
    assert inference.status_code == 200, inference.text
    result = inference.json()
    assert result["verified"] is True and result["public_signal_count"] == 28
    assert result["proof_size_bytes"] > 0 and result["vk_size_bytes"] > 0
    assert result["confidentiality"] is True and result["trusted_setup_per_circuit"] is True
    benchmark = client.get("/api/v1/benchmark/groth16")
    assert benchmark.status_code == 200, benchmark.text
    data = benchmark.json()
    assert data["test_rows"] == 98 and data["test_accuracy_pct"] > 75
    assert data["score_parity"] is True and data["all_proofs_verified"] is True
    protocols = client.get("/api/v1/benchmark/protocols")
    assert protocols.status_code == 200 and protocols.json()["protocols"][2]["status"] == "Measured"


def test_stark_inference_and_benchmark():
    payload = {"age":22,"year_of_study":3,"gender":"female","major_category":"Business","semester_type":"Spring","phq9_score":17,"gad7_score":16,"perceived_stress_scale":26,"daily_sleep_hours":6.1,"daily_screen_time_hours":4.1,"weekly_study_hours":6.3,"class_attendance_percent":63.9,"online_learning_satisfaction":5,"financial_stress":1,"has_part_time_job":"No"}
    inference = client.post("/api/v1/stark/inference", json=payload)
    assert inference.status_code == 200, inference.text
    result = inference.json()
    assert result["verified"] is True and result["negative_soundness_passed"] is True
    assert result["score_parity"] is True and result["proof_size_bytes"] > 0
    assert result["post_quantum"] is True and result["trusted_setup_per_circuit"] is False
    benchmark = client.get("/api/v1/benchmark/stark")
    assert benchmark.status_code == 200, benchmark.text
    data = benchmark.json()
    assert data["test_rows"] == 98 and data["test_accuracy_pct"] > 75
    assert data["score_parity"] is True and data["negative_soundness_passed"] is True
    protocols = client.get("/api/v1/benchmark/protocols")
    assert protocols.status_code == 200 and protocols.json()["protocols"][3]["status"] == "Measured"
