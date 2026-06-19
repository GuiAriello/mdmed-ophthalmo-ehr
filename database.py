"""
database.py
SQLAlchemy engine, session, and model definitions for medeyes EHR.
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
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

DATABASE_URL = "sqlite:///medeyes.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


class EyeSide(str, enum.Enum):
    OD = "OD"
    OE = "OE"


class Patient(Base):
    __tablename__ = "patients"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    cpf = Column(String, nullable=True)
    birth_date = Column(Date, nullable=True)
    phone = Column(String, nullable=True)
    convenio = Column(String, nullable=True)

    consultations = relationship("Consultation", back_populates="patient", cascade="all, delete-orphan")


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
