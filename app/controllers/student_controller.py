"""Read-only MindBridge CSV feed; legacy MySQL tables are intentionally untouched."""
import os
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from app.models.ml_model import get_data_preparation_summary, get_prepared_student_records
from app.config.limiter import limiter

router=APIRouter(tags=["MindBridge CSV Data (Read Only)"])
VIEWS_DIR=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"views")
views=Jinja2Templates(directory=VIEWS_DIR)

@router.get("/students")
async def students_redirect(): return RedirectResponse(url="/en/students",status_code=307)

@router.get("/{lang}/students",response_class=HTMLResponse)
@router.get("/{lang}/students/",response_class=HTMLResponse,include_in_schema=False)
async def students_ui_page(request:Request,lang:str="en"):
    if lang not in ("en","th"): return RedirectResponse(url="/en/students",status_code=307)
    summary=get_data_preparation_summary(); records=get_prepared_student_records()
    return views.TemplateResponse(request=request,name="students.html",context={"records":records,"stats":summary,"summary":summary,"active_page":"student","current_lang":lang,"lang":lang})

@router.get("/api/v1/students/statistics")
@limiter.limit("60/minute")
def read_student_stats(request:Request): return get_data_preparation_summary()

@router.get("/api/v1/students/data-preparation")
@limiter.limit("60/minute")
def data_preparation(request:Request): return get_data_preparation_summary()

@router.get("/api/v1/students/records")
@limiter.limit("60/minute")
def read_records(request:Request,skip:int=0,limit:int=500):
    return get_prepared_student_records()[max(skip,0):max(skip,0)+min(max(limit,1),500)]
