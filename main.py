"""
main.py
FastAPI application exposing API endpoints for patients, history, and consultations.
Run with: uvicorn main:app --reload
"""
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, conint, confloat, constr
from typing import List, Optional
from datetime import datetime, date
from sqlalchemy.orm import Session

from database import (
    SessionLocal,
    engine,
    Base,
    Patient,
    Consultation,
    Refraction,
    IntraocularPressure,
    EyeSide,
)

# Create DB tables on import if they don't exist
Base.metadata.create_all(bind=engine)

app = FastAPI(title="MedEyes EHR (Demo)")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class PatientOut(BaseModel):
    id: int
    name: str
    birth_date: Optional[date]
    cpf: Optional[str]

    class Config:
        orm_mode = True


class RefractionIn(BaseModel):
    eye_side: EyeSide
    esferico: Optional[confloat(gt=-50, lt=50)] = None
    cilindrico: Optional[confloat(gt=-50, lt=50)] = None
    eixo: Optional[conint(ge=0, le=180)] = None
    adicao: Optional[confloat(gt=-10, lt=20)] = None
    acuidade: Optional[str] = None


class PIOIn(BaseModel):
    pio_od: Optional[conint(ge=0, le=100)] = None
    pio_oe: Optional[conint(ge=0, le=100)] = None


class ConsultationIn(BaseModel):
    patient_id: int
    anamnese: Optional[str] = Field(None, max_length=2000)
    biomicroscopia: Optional[str] = None
    refractions: List[RefractionIn] = []
    pio: Optional[PIOIn] = None


class RefractionOut(BaseModel):
    id: int
    eye_side: EyeSide
    esferico: Optional[float]
    cilindrico: Optional[float]
    eixo: Optional[int]
    adicao: Optional[float]
    acuidade: Optional[str]

    class Config:
        orm_mode = True


class PIOOut(BaseModel):
    id: int
    pio_od: Optional[int]
    pio_oe: Optional[int]

    class Config:
        orm_mode = True


class ConsultationOut(BaseModel):
    id: int
    patient_id: int
    date: datetime
    anamnese: Optional[str]
    biomicroscopia: Optional[str]
    refractions: List[RefractionOut] = []
    pio: Optional[PIOOut] = None

    class Config:
        orm_mode = True


@app.get("/api/patients", response_model=List[PatientOut])
def list_patients(db: Session = Depends(get_db)):
    patients = db.query(Patient).order_by(Patient.name).all()
    return patients


@app.get("/api/patients/{patient_id}/history", response_model=List[ConsultationOut])
def patient_history(patient_id: int, db: Session = Depends(get_db)):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    consultations = (
        db.query(Consultation)
        .filter(Consultation.patient_id == patient_id)
        .order_by(Consultation.date.desc())
        .all()
    )
    # Eager load refractions and pio by accessing attributes (SQLAlchemy lazy loads)
    for c in consultations:
        _ = c.refractions
        _ = c.pio
    return consultations


@app.post("/api/consultations", response_model=ConsultationOut, status_code=201)
def create_consultation(payload: ConsultationIn, db: Session = Depends(get_db)):
    # Verify patient exists
    patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    # Atomic transaction
    try:
        consultation = Consultation(
            patient_id=payload.patient_id,
            anamnese=payload.anamnese,
            biomicroscopia=payload.biomicroscopia,
        )
        db.add(consultation)
        db.flush()  # get consultation.id

        # Refractions
        for r in payload.refractions:
            ref = Refraction(
                consultation_id=consultation.id,
                eye_side=r.eye_side,
                esferico=r.esferico,
                cilindrico=r.cilindrico,
                eixo=r.eixo,
                adicao=r.adicao,
                acuidade=r.acuidade,
            )
            db.add(ref)

        # PIO
        if payload.pio:
            p = IntraocularPressure(
                consultation_id=consultation.id,
                pio_od=payload.pio.pio_od,
                pio_oe=payload.pio.pio_oe,
            )
            db.add(p)

        db.commit()
        db.refresh(consultation)
        # refresh related objects
        for r in consultation.refractions:
            db.refresh(r)
        if consultation.pio:
            db.refresh(consultation.pio)

        return consultation
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
