"""
main.py
FastAPI application exposing API endpoints for patients, history, consultations,
appointments, analytics and financials.
Run with: uvicorn main:app --reload
"""
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, conint, confloat, constr
from typing import List, Optional
from datetime import datetime, date, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func, and_, or_

from database import (
    SessionLocal,
    engine,
    Base,
    Patient,
    Consultation,
    Refraction,
    IntraocularPressure,
    EyeSide,
    Appointment,
    AppointmentStatus,
    FinancialTransaction,
    FinancialStatus,
)

# Create DB tables on import if they don't exist
Base.metadata.create_all(bind=engine)

app = FastAPI(title="MedEyes EHR (Expanded)")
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


# --- Pydantic Schemas ---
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


# Appointment Schemas
class AppointmentIn(BaseModel):
    patient_id: int
    scheduled_time: datetime
    type: str = 'routine'
    payment_type: Optional[str] = None
    status: Optional[AppointmentStatus] = AppointmentStatus.AGENDADO
    notes: Optional[str] = None


class AppointmentOut(BaseModel):
    id: int
    patient_id: int
    scheduled_time: datetime
    type: str
    payment_type: Optional[str]
    status: AppointmentStatus
    notes: Optional[str]

    class Config:
        orm_mode = True


# Financial Schemas
class FinancialIn(BaseModel):
    patient_id: Optional[int]
    appointment_id: Optional[int]
    description: str
    amount: float
    due_date: Optional[date]
    payment_method: Optional[str]


class FinancialOut(BaseModel):
    id: int
    patient_id: Optional[int]
    appointment_id: Optional[int]
    description: str
    amount: float
    due_date: Optional[date]
    status: FinancialStatus
    payment_method: Optional[str]
    created_at: datetime

    class Config:
        orm_mode = True


# --- Basic patient endpoints ---
@app.get("/api/patients", response_model=List[PatientOut])
def list_patients(db: Session = Depends(get_db)):
    patients = db.query(Patient).order_by(Patient.name).all()
    return patients


@app.get("/api/patients/search", response_model=List[PatientOut])
def search_patients(q: Optional[str] = None, page: int = 1, per_page: int = 20, db: Session = Depends(get_db)):
    query = db.query(Patient)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Patient.name.ilike(like), Patient.cpf.ilike(like)))
    patients = query.order_by(Patient.name).offset((page - 1) * per_page).limit(per_page).all()
    return patients


@app.get("/api/patients/{patient_id}/profile")
def patient_profile(patient_id: int, db: Session = Depends(get_db)):
    p = db.query(Patient).filter(Patient.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")
    # load related
    consultations = db.query(Consultation).filter(Consultation.patient_id == patient_id).order_by(Consultation.date.desc()).all()
    appointments = db.query(Appointment).filter(Appointment.patient_id == patient_id).order_by(Appointment.scheduled_time.desc()).all()
    transactions = db.query(FinancialTransaction).filter(FinancialTransaction.patient_id == patient_id).order_by(FinancialTransaction.due_date.desc()).all()
    # convert to serializable dict
    return {
        'patient': p,
        'consultations': consultations,
        'appointments': appointments,
        'transactions': transactions,
    }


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
    for c in consultations:
        _ = c.refractions
        _ = c.pio
    return consultations


@app.post("/api/consultations", response_model=ConsultationOut, status_code=201)
def create_consultation(payload: ConsultationIn, db: Session = Depends(get_db)):
    patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    try:
        consultation = Consultation(
            patient_id=payload.patient_id,
            anamnese=payload.anamnese,
            biomicroscopia=payload.biomicroscopia,
        )
        db.add(consultation)
        db.flush()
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
        if payload.pio:
            p = IntraocularPressure(
                consultation_id=consultation.id,
                pio_od=payload.pio.pio_od,
                pio_oe=payload.pio.pio_oe,
            )
            db.add(p)
        db.commit()
        db.refresh(consultation)
        for r in consultation.refractions:
            db.refresh(r)
        if consultation.pio:
            db.refresh(consultation.pio)
        return consultation
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


# --- Appointments endpoints ---
@app.get("/api/appointments", response_model=List[AppointmentOut])
def list_appointments(date: Optional[date] = None, db: Session = Depends(get_db)):
    q = db.query(Appointment)
    if date:
        start = datetime.combine(date, datetime.min.time())
        end = datetime.combine(date, datetime.max.time())
        q = q.filter(Appointment.scheduled_time >= start, Appointment.scheduled_time <= end)
    q = q.order_by(Appointment.scheduled_time)
    return q.all()


@app.post("/api/appointments", response_model=AppointmentOut, status_code=201)
def create_appointment(payload: AppointmentIn, db: Session = Depends(get_db)):
    # verify patient
    if not db.query(Patient).filter(Patient.id == payload.patient_id).first():
        raise HTTPException(status_code=404, detail="Patient not found")
    appt = Appointment(
        patient_id=payload.patient_id,
        scheduled_time=payload.scheduled_time,
        type=payload.type,
        payment_type=payload.payment_type,
        status=payload.status,
        notes=payload.notes,
    )
    db.add(appt)
    db.commit()
    db.refresh(appt)
    return appt


@app.patch("/api/appointments/{appointment_id}", response_model=AppointmentOut)
def update_appointment(appointment_id: int, payload: AppointmentIn, db: Session = Depends(get_db)):
    appt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")
    appt.scheduled_time = payload.scheduled_time or appt.scheduled_time
    appt.type = payload.type or appt.type
    appt.payment_type = payload.payment_type or appt.payment_type
    appt.status = payload.status or appt.status
    appt.notes = payload.notes or appt.notes
    db.commit()
    db.refresh(appt)
    return appt


@app.post("/api/appointments/{appointment_id}/start", response_model=AppointmentOut)
def start_appointment(appointment_id: int, db: Session = Depends(get_db)):
    appt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")
    appt.status = AppointmentStatus.EM_ATENDIMENTO
    db.commit()
    db.refresh(appt)
    return appt


# --- Analytics endpoints ---
@app.get("/api/analytics/daily")
def analytics_daily(date: Optional[date] = None, db: Session = Depends(get_db)):
    # default to today
    if not date:
        date = datetime.utcnow().date()
    start = datetime.combine(date, datetime.min.time())
    end = datetime.combine(date, datetime.max.time())
    # counts by status
    status_counts = dict(db.query(Appointment.status, func.count(Appointment.id)).filter(Appointment.scheduled_time >= start, Appointment.scheduled_time <= end).group_by(Appointment.status).all())
    payment_counts = dict(db.query(Appointment.payment_type, func.count(Appointment.id)).filter(Appointment.scheduled_time >= start, Appointment.scheduled_time <= end).group_by(Appointment.payment_type).all())
    total = db.query(func.count(Appointment.id)).filter(Appointment.scheduled_time >= start, Appointment.scheduled_time <= end).scalar()
    return {
        'date': date.isoformat(),
        'total': total or 0,
        'by_status': {k.value if hasattr(k,'value') else k: int(v) for k,v in status_counts.items()},
        'by_payment_type': {k: int(v) for k,v in payment_counts.items()}
    }


@app.get("/api/analytics/weekly")
def analytics_weekly(end_date: Optional[date] = None, db: Session = Depends(get_db)):
    if not end_date:
        end_date = datetime.utcnow().date()
    start_date = end_date - timedelta(days=6)
    start = datetime.combine(start_date, datetime.min.time())
    end = datetime.combine(end_date, datetime.max.time())
    # group by day where status == CONCLUIDO
    rows = db.query(func.date(Appointment.scheduled_time), func.count(Appointment.id)).filter(Appointment.scheduled_time >= start, Appointment.scheduled_time <= end, Appointment.status == AppointmentStatus.CONCLUIDO).group_by(func.date(Appointment.scheduled_time)).all()
    # build map for the 7 days
    counts = { (start_date + timedelta(days=i)).isoformat(): 0 for i in range(0,7) }
    for day, cnt in rows:
        counts[str(day)] = int(cnt)
    return [{'date': d, 'completed': counts[d]} for d in sorted(counts.keys())]


# --- Financials ---
@app.get("/api/financials/pending", response_model=List[FinancialOut])
def list_pending_financials(db: Session = Depends(get_db)):
    rows = db.query(FinancialTransaction).filter(FinancialTransaction.status == FinancialStatus.PENDENTE).order_by(FinancialTransaction.due_date).all()
    return rows


@app.post("/api/financials", response_model=FinancialOut, status_code=201)
def create_financial(payload: FinancialIn, db: Session = Depends(get_db)):
    ft = FinancialTransaction(
        patient_id=payload.patient_id,
        appointment_id=payload.appointment_id,
        description=payload.description,
        amount=payload.amount,
        due_date=payload.due_date,
        payment_method=payload.payment_method,
    )
    db.add(ft)
    db.commit()
    db.refresh(ft)
    return ft


@app.patch("/api/financials/{financial_id}/pay", response_model=FinancialOut)
def pay_financial(financial_id: int, db: Session = Depends(get_db)):
    ft = db.query(FinancialTransaction).filter(FinancialTransaction.id == financial_id).first()
    if not ft:
        raise HTTPException(status_code=404, detail="Transaction not found")
    try:
        ft.status = FinancialStatus.PAGO
        db.commit()
        db.refresh(ft)
        return ft
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
