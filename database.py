"""
database.py
SQLAlchemy engine, session, and model definitions for medeyes EHR.
Expanded with Appointment and FinancialTransaction models.
"""
from datetime import datetime
import enum
from sqlalchemy import (
    Column,
    Integer,
    String,
    Date,
    DateTime,
    ForeignKey,
    Float,
    Enum,
    create_engine,
    Text,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

DATABASE_URL = "sqlite:///medeyes.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


class EyeSide(str, enum.Enum):
    OD = "OD"
    OE = "OE"


class AppointmentStatus(str, enum.Enum):
    AGENDADO = "Agendado"
    CANCELADO = "Cancelado"
    AGUARDANDO = "Aguardando"
    EM_ATENDIMENTO = "Em Atendimento"
    CONCLUIDO = "Concluído"


class FinancialStatus(str, enum.Enum):
    PENDENTE = "Pendente"
    PAGO = "Pago"


class Patient(Base):
    __tablename__ = "patients"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    cpf = Column(String, nullable=True)
    birth_date = Column(Date, nullable=True)
    phone = Column(String, nullable=True)
    convenio = Column(String, nullable=True)
    alerts = Column(Text, nullable=True)  # simple CSV/JSON text

    consultations = relationship("Consultation", back_populates="patient", cascade="all, delete-orphan")
    appointments = relationship("Appointment", back_populates="patient", cascade="all, delete-orphan")
    transactions = relationship("FinancialTransaction", back_populates="patient", cascade="all, delete-orphan")


class Consultation(Base):
    __tablename__ = "consultations"
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)
    date = Column(DateTime, default=datetime.utcnow)
    anamnese = Column(String, nullable=True)
    biomicroscopia = Column(String, nullable=True)

    patient = relationship("Patient", back_populates="consultations")
    refractions = relationship("Refraction", back_populates="consultation", cascade="all, delete-orphan")
    pio = relationship("IntraocularPressure", uselist=False, back_populates="consultation", cascade="all, delete-orphan")


class Refraction(Base):
    __tablename__ = "refractions"
    id = Column(Integer, primary_key=True, index=True)
    consultation_id = Column(Integer, ForeignKey("consultations.id"), nullable=False)
    eye_side = Column(Enum(EyeSide), nullable=False)
    esferico = Column(Float, nullable=True)
    cilindrico = Column(Float, nullable=True)
    eixo = Column(Integer, nullable=True)
    adicao = Column(Float, nullable=True)
    acuidade = Column(String, nullable=True)

    consultation = relationship("Consultation", back_populates="refractions")


class IntraocularPressure(Base):
    __tablename__ = "intraocular_pressures"
    id = Column(Integer, primary_key=True, index=True)
    consultation_id = Column(Integer, ForeignKey("consultations.id"), nullable=False, unique=True)
    pio_od = Column(Integer, nullable=True)
    pio_oe = Column(Integer, nullable=True)

    consultation = relationship("Consultation", back_populates="pio")


class Appointment(Base):
    __tablename__ = "appointments"
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)
    scheduled_time = Column(DateTime, nullable=False)
    type = Column(String, nullable=False, default="routine")  # 'routine' | 'surgery'
    payment_type = Column(String, nullable=True)  # 'Particular' | 'Convênio'
    status = Column(Enum(AppointmentStatus), nullable=False, default=AppointmentStatus.AGENDADO)
    notes = Column(Text, nullable=True)

    patient = relationship("Patient", back_populates="appointments")


class FinancialTransaction(Base):
    __tablename__ = "financial_transactions"
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id"), nullable=True)
    description = Column(String, nullable=False)
    amount = Column(Float, nullable=False)
    due_date = Column(Date, nullable=True)
    status = Column(Enum(FinancialStatus), nullable=False, default=FinancialStatus.PENDENTE)
    payment_method = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="transactions")
    appointment = relationship("Appointment")
