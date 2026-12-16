from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.entities import AiSignal, MappingProfile
from app.schemas import (
    AiSignalOut,
    ChatRequest,
    ChatResponse,
    MappingProfileIn,
    MappingProfileOut,
    MappingSuggestRequest,
    MappingSuggestResponse,
    ReconcileResult,
)
from app.services.engine import generate_heuristic_signals
from app.services.llm import chat, suggest_mapping
from app.services.reconcile import reconcile_bank_to_services

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.post("/mapping/suggest", response_model=MappingSuggestResponse)
async def mapping_suggest(payload: MappingSuggestRequest):
    mapping, confidence, source, notes = await suggest_mapping(
        payload.entity, payload.columns, payload.sample_rows
    )
    return MappingSuggestResponse(mapping=mapping, confidence=confidence, source=source, notes=notes)


@router.get("/mapping/profiles", response_model=list[MappingProfileOut])
def list_profiles(db: Session = Depends(get_db)):
    return db.query(MappingProfile).order_by(MappingProfile.id.desc()).all()


@router.post("/mapping/profiles", response_model=MappingProfileOut)
def save_profile(payload: MappingProfileIn, db: Session = Depends(get_db)):
    row = MappingProfile(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.post("/chat", response_model=ChatResponse)
async def ai_chat(payload: ChatRequest, db: Session = Depends(get_db)):
    reply, source = await chat(payload.message, payload.context)
    signals = db.query(AiSignal).order_by(AiSignal.created_at.desc()).limit(5).all()
    return ChatResponse(reply=reply, source=source, signals=signals)


@router.get("/signals", response_model=list[AiSignalOut])
def list_signals(db: Session = Depends(get_db)):
    return db.query(AiSignal).order_by(AiSignal.created_at.desc()).limit(100).all()


@router.post("/signals/refresh", response_model=list[AiSignalOut])
def refresh_signals(db: Session = Depends(get_db)):
    return generate_heuristic_signals(db)


@router.post("/signals/{signal_id}/read", response_model=AiSignalOut)
def mark_read(signal_id: int, db: Session = Depends(get_db)):
    row = db.get(AiSignal, signal_id)
    if row:
        row.is_read = True
        db.commit()
        db.refresh(row)
    return row


@router.post("/reconcile", response_model=ReconcileResult)
def reconcile(db: Session = Depends(get_db)):
    result = reconcile_bank_to_services(db)
    generate_heuristic_signals(db)
    return result
