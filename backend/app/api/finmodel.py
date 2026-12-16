from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
import io

from app.api.deps import get_db
from app.models.entities import Scenario
from app.schemas import FinmodelRequest, FinmodelResponse, ScenarioIn, ScenarioOut
from app.services.engine import build_finmodel
from app.services.excel_io import export_finmodel_xlsx

router = APIRouter(prefix="/api/finmodel", tags=["finmodel"])


@router.get("/scenarios", response_model=list[ScenarioOut])
def list_scenarios(db: Session = Depends(get_db)):
    return db.query(Scenario).order_by(Scenario.id).all()


@router.put("/scenarios/{code}", response_model=ScenarioOut)
def update_scenario(code: str, payload: ScenarioIn, db: Session = Depends(get_db)):
    row = db.query(Scenario).filter(Scenario.code == code).one_or_none()
    if not row:
        row = Scenario(code=code)
        db.add(row)
    for k, v in payload.model_dump().items():
        setattr(row, k, v)
    db.commit()
    db.refresh(row)
    return row


@router.post("/compute", response_model=FinmodelResponse)
def compute(payload: FinmodelRequest, db: Session = Depends(get_db)):
    data = build_finmodel(db, payload.period_from, payload.period_to, payload.scenario)
    return data


@router.get("/export")
def export_excel(
    period_from: str = "2025-01",
    period_to: str = "2025-06",
    scenario: str = "base",
    db: Session = Depends(get_db),
):
    content = export_finmodel_xlsx(db, period_from, period_to, scenario)
    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="finmodel_{scenario}.xlsx"'},
    )
