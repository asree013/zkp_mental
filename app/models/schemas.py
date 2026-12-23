from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field


class StudentFeatures(BaseModel):
    """MindBridge tabular features; categoricals are encoded by the model metadata."""
    age: int = Field(..., ge=15, le=100)
    year_of_study: int = Field(..., ge=1, le=5)
    phq9_score: int = Field(..., ge=0, le=27)
    gad7_score: int = Field(..., ge=0, le=21)
    perceived_stress_scale: int = Field(..., ge=0, le=45)
    daily_sleep_hours: float = Field(..., ge=0, le=24)
    daily_screen_time_hours: float = Field(..., ge=0, le=24)
    weekly_study_hours: float = Field(..., ge=0, le=168)
    class_attendance_percent: float = Field(..., ge=0, le=100)
    online_learning_satisfaction: int = Field(..., ge=1, le=5)
    financial_stress: int = Field(..., ge=1, le=5)
    has_part_time_job: str = Field(...)
    gender: str = Field(...)
    major_category: str = Field(...)
    semester_type: str = Field(...)


class ZKMLResult(BaseModel):
    """Response payload for ZK-ML inference and verification result."""
    student_index: Optional[int] = Field(None, description="Index of student if running from sample dataset")
    verification_status: str = Field(..., description="'Pass' if proof generated & verified, otherwise 'Not Pass'")
    risk_class: int = Field(..., description="0 = Low Risk, 1 = High Risk / Welfare Support Recommended")
    risk_label: str = Field(..., description="Human-readable risk label")
    proving_time_ms: float = Field(..., description="Latency of ZK Proof execution in milliseconds")
    message: str = Field(..., description="Status summary message")
    witness_time_ms: Optional[float] = None
    prove_time_ms: Optional[float] = None
    verify_time_ms: Optional[float] = None
    proof_size_bytes: Optional[int] = None
    vk_size_bytes: Optional[int] = None


class RuleBasedZKResult(BaseModel):
    """Response payload for Plain / Rule-Based (Non-ML) ZK Proof execution."""
    decision_method: str = Field("Rule-Based Heuristics (Non-ML)", description="Decision mechanism name")
    rule_description: str = Field("Unweighted Symptom Threshold: (Depression + Anxiety + Panic >= 2)", description="Static heuristic rule evaluated")
    verification_status: str = Field(..., description="'Pass' if proof verified, otherwise 'Not Pass'")
    risk_class: int = Field(..., description="0 = Low Risk, 1 = High Risk / Welfare Support Recommended")
    risk_label: str = Field(..., description="Human-readable risk label")
    proving_time_ms: float = Field(..., description="Latency of ZK Proof execution in milliseconds")
    message: str = Field(..., description="Summary status message")
    witness_time_ms: Optional[float] = None
    prove_time_ms: Optional[float] = None
    verify_time_ms: Optional[float] = None
    limitations: list[str] = Field(
        default_factory=lambda: [
            "ละเลยค่าน้ำหนักความสำคัญทางสถิติ (Ignores Empirical Weights: Age, CGPA)",
            "ไม่สามารถเรียนรู้สหสัมพันธ์ระหว่างปัจจัยต่างๆ ได้ (Cannot learn multivariate correlations)",
            "ต้องรื้อตรรกะระบบใหม่เมื่อกลุ่มตัวอย่างเปลี่ยน (Inflexible: cannot retrain with new data)"
        ],
        description="Scientific limitations of non-ML rule-based approach"
    )


class ZKComparisonResult(BaseModel):
    """Side-by-side comparison payload between Plain ZKP (Rule-Based) and ZK-ML."""
    plain_zk: RuleBasedZKResult = Field(..., description="Plain Rule-Based ZKP result")
    zk_ml: ZKMLResult = Field(..., description="Machine Learning ZK-ML result")
    scientific_discussion: Dict[str, Any] = Field(
        ...,
        description="Comparative research insights justifying why ZK-ML provides superior research value"
    )


class HealthCheckResponse(BaseModel):
    """System health check payload."""
    status: str
    nargo_bin: str
    service: str
    database: Optional[Dict[str, Any]] = None


from enum import Enum


class EducationLevel(str, Enum):
    """
    ระดับการศึกษา (Education Level)
    - PP: Pre-primary Education (การศึกษาก่อนประถมศึกษา)
    - PE: Primary Education (ประถมศึกษา)
    - LSE: Lower Secondary Education (มัธยมศึกษาตอนต้น)
    - USE_VS: Upper Secondary Education / Vocational Stream (มัธยมศึกษาตอนปลาย / สายอาชีวศึกษา)
    - BBDL: Below bachelor's degree level (ต่ำกว่าปริญญาตรี / อนุปริญญา / ปวส.)
    - BD: Bachelor's degree (ปริญญาตรี)
    - MD: Master's Degree (ปริญญาโท)
    - PHD: Doctoral Degree (ปริญญาเอก)
    - UNK: Unknown / Not Specified (ไม่ระบุ / ไม่ทราบข้อมูล)
    """
    PP = "PP"
    PE = "PE"
    LSE = "LSE"
    USE_VS = "USE_VS"
    BBDL = "BBDL"
    BD = "BD"
    MD = "MD"
    PHD = "PHD"
    UNK = "UNK"


# -------------------------------------------------------------
# DATABASE RECORD SCHEMAS
# -------------------------------------------------------------

class MentalHealthCreate(BaseModel):
    """Schema สำหรับรับ JSON Body เพิ่มข้อมูลสุขภาพจิต 1 รายการลง DB"""
    time_date: Optional[str] = Field(None, alias="time_date", description="Timestamp จากแบบสำรวจ")
    gender: Optional[str] = Field(None, description="เพศ e.g. Female, Male")
    age: int = Field(..., ge=10, le=100, description="อายุ")
    education_level: Optional[EducationLevel] = Field(default=EducationLevel.UNK, description="ระดับการศึกษา (Enum: PP, PE, LSE, USE_VS, BBDL, BD, MD, PHD, UNK)")
    course: Optional[str] = Field(None, description="สาขาวิชา/คณะ")
    year_of_study: Optional[str] = Field(None, description="ชั้นปีการศึกษา e.g. Year 1, year 2")
    cgpa: Optional[str] = Field(None, alias="CGPA", description="เกรดเฉลี่ยสะสม CGPA e.g. 3.50 - 4.00")
    marital_status: Optional[str] = Field(None, description="สถานภาพสมรส")
    depression: str = Field(..., description="ภาวะซึมเศร้า (Yes / No)")
    anxiety: str = Field(..., description="ภาวะวิตกกังวล (Yes / No)")
    panic_attack: str = Field(..., description="ภาวะแพนิค (Yes / No)")
    specialist_treatment: str = Field(..., alias="Specialist_Treatment", description="การเคยพบผู้เชี่ยวชาญ (Yes / No)")

    class Config:
        populate_by_name = True


class MentalHealthResponse(BaseModel):
    """Schema สำหรับส่งคืนข้อมูลจากตาราง mental_health_records"""
    id: int
    time_date: Optional[str] = None
    gender: Optional[str] = None
    age: int
    education_level: Optional[str] = "UNK"
    course: Optional[str] = None
    year_of_study: Optional[str] = None
    cgpa: Optional[str] = None
    marital_status: Optional[str] = None
    depression: str
    anxiety: str
    panic_attack: str
    specialist_treatment: str
    create_date: datetime
    update_date: datetime

    class Config:
        from_attributes = True


class CSVColumnMapping(BaseModel):
    """Schema สำหรับให้ User กำหนดชื่อ Column Mapping จากไฟล์ CSV เองใน Body"""
    time_date: Optional[str] = Field("Timestamp", description="ชื่อคอลัมน์ใน CSV สำหรับ Time/Date")
    gender: Optional[str] = Field("Choose your gender", description="ชื่อคอลัมน์ใน CSV สำหรับ Gender")
    age: Optional[str] = Field("Age", description="ชื่อคอลัมน์ใน CSV สำหรับ Age")
    education_level: Optional[str] = Field("Education Level", alias="education_level", description="ชื่อคอลัมน์ใน CSV สำหรับ Education Level")
    course: Optional[str] = Field("What is your course?", description="ชื่อคอลัมน์ใน CSV สำหรับ Course")
    year_of_study: Optional[str] = Field("Your current year of Study", description="ชื่อคอลัมน์ใน CSV สำหรับ Year of Study")
    cgpa: Optional[str] = Field("What is your CGPA?", alias="CGPA", description="ชื่อคอลัมน์ใน CSV สำหรับ CGPA")
    marital_status: Optional[str] = Field("Marital status", alias="marital", description="ชื่อคอลัมน์ใน CSV สำหรับ Marital status")
    depression: Optional[str] = Field("Do you have Depression?", description="ชื่อคอลัมน์ใน CSV สำหรับ Depression")
    anxiety: Optional[str] = Field("Do you have Anxiety?", description="ชื่อคอลัมน์ใน CSV สำหรับ Anxiety")
    panic_attack: Optional[str] = Field("Do you have Panic attack?", description="ชื่อคอลัมน์ใน CSV สำหรับ Panic attack")
    specialist_treatment: Optional[str] = Field("Did you seek any specialist for a treatment?", alias="Specialist_Treatment", description="ชื่อคอลัมน์ใน CSV สำหรับ Specialist Treatment")

    class Config:
        populate_by_name = True


class ImportCSVResponse(BaseModel):
    """Schema ตอบกลับผลลัพธ์การนำเข้าไฟล์ CSV"""
    imported_count: int
    skipped_count: Optional[int] = 0
    status: str
    message: str


# -------------------------------------------------------------
# RESEARCH PAPER / PDF UPLOAD SCHEMAS
# -------------------------------------------------------------

class PaperType(str, Enum):
    """
    ประเภทเอกสารงานวิจัย/วิทยานิพนธ์
    - chapter_1: บทที่ 1 บทนำ (Introduction)
    - chapter_2: บทที่ 2 ทบทวนวรรณกรรม (Literature Review)
    - chapter_3: บทที่ 3 ระเบียบวิธีวิจัย (Methodology)
    - chapter_4: บทที่ 4 ผลการทดลองและการวิเคราะห์ (Results & Analysis)
    - chapter_5: บทที่ 5 สรุปผลการวิจัยและข้อเสนอแนะ (Conclusion & Discussion)
    - all_paper: เล่มงานวิจัยฉบับสมบูรณ์ (Full Paper / Thesis)
    - proposal: เอกสารโครงร่างงานวิจัย (Proposal)
    - proposol: เอกสารโครงร่างงานวิจัย (Alias)
    - recommend: ข้อเสนอแนะและข้อคิดเห็น (Recommendations & Review Comments)
    - recomment: ข้อเสนอแนะและข้อคิดเห็น (Alias)
    - ieee: เอกสาร IEEE Paper / งานวิจัยมาตรฐาน IEEE
    - project_paper: เอกสารรายงานโครงงาน / Project Paper / Technical Report
    """
    CHAPTER_1 = "chapter_1"
    CHAPTER_2 = "chapter_2"
    CHAPTER_3 = "chapter_3"
    CHAPTER_4 = "chapter_4"
    CHAPTER_5 = "chapter_5"
    ALL_PAPER = "all_paper"
    PROPOSAL = "proposal"
    PROPOSOL = "proposol"
    RECOMMEND = "recommend"
    RECOMMENT = "recomment"
    IEEE = "ieee"
    PROJECT_PAPER = "project_paper"


class PDFUploadResponse(BaseModel):
    """Schema ตอบกลับเมื่ออัปโหลดไฟล์ PDF งานวิจัยสำเร็จ"""
    name_file: str = Field(..., description="ชื่อไฟล์เดิมที่อัปโหลด")
    link: str = Field(..., description="URL หรือ Path สำหรับเรียกเปิด/ดาวน์โหลดไฟล์")
    type: str = Field("pdf", description="ประเภทไฟล์ (pdf)")
    create_date: datetime = Field(..., description="เวลาที่อัปโหลดไฟล์")
    update_date: datetime = Field(..., description="เวลาอัปเดตไฟล์")


class ResearchPaperCreate(BaseModel):
    """Schema สำหรับสร้าง/บันทึกข้อมูลเอกสารงานวิจัยลงฐานข้อมูล"""
    type_paper: PaperType = Field(default=PaperType.PROPOSAL, description="ประเภทเอกสาร (chapter_1..chapter_5, all_paper, proposal, recommend, ieee, project_paper)")
    name: str = Field(..., description="ชื่อไฟล์เอกสาร")
    link: str = Field(..., description="Link หรือ Path ไฟล์ที่ได้จาก API Upload PDF")
    file_type: Optional[str] = Field("pdf", description="ประเภทไฟล์ (pdf)")


class ResearchPaperUpdate(BaseModel):
    """Schema สำหรับแก้ไขข้อมูลเอกสารงานวิจัยในฐานข้อมูล"""
    name: Optional[str] = Field(None, description="ชื่อไฟล์เอกสารใหม่")
    type_paper: Optional[PaperType] = Field(None, description="ประเภทเอกสารใหม่")


class ResearchPaperResponse(BaseModel):
    """Schema ตอบกลับข้อมูลเอกสารงานวิจัยจากตาราง research_papers"""
    id: int
    type_paper: str
    name: str
    link: str
    file_type: str
    create_date: datetime
    update_date: datetime

    class Config:
        from_attributes = True


# ==============================================================================
# Unified Benchmark Storage Schemas (table: benchmark)
# ==============================================================================

class BenchmarkCreate(BaseModel):
    """Schema สำหรับบันทึกผล Benchmark ใหม่ลงตาราง benchmark"""
    name: str = Field(..., description="ชื่อ benchmark เช่น stark_winterfell_v1")
    protocol: Optional[str] = Field(None, description="ประเภท protocol เช่น zk-stark, groth16, noir, quantization")
    data: Dict[str, Any] = Field(..., description="ข้อมูลผล benchmark (JSON object)")
    description: Optional[str] = Field(None, description="คำอธิบายเพิ่มเติม")


class BenchmarkUpdate(BaseModel):
    """Schema สำหรับแก้ไขข้อมูล Benchmark"""
    name: Optional[str] = Field(None, description="ชื่อ benchmark")
    protocol: Optional[str] = Field(None, description="ประเภท protocol")
    data: Optional[Dict[str, Any]] = Field(None, description="ข้อมูลผล benchmark (JSON object)")
    description: Optional[str] = Field(None, description="คำอธิบายเพิ่มเติม")


class BenchmarkResponse(BaseModel):
    """Schema ตอบกลับข้อมูล Benchmark จากตาราง benchmark"""
    id: int
    name: str
    protocol: Optional[str] = None
    data: Dict[str, Any]
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


