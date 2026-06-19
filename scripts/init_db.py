"""
scripts/init_db.py
Initialize the SQLite database (medeyes.db) and seed placeholder patients.
Run: python scripts/init_db.py
"""
from datetime import date
from database import engine, Base, SessionLocal, Patient


def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # Add placeholder patients if none exist
        existing = db.query(Patient).count()
        if existing == 0:
            samples = [
                Patient(name="Ana Silva", cpf="000.000.000-00", birth_date=date(1980, 5, 12), phone="+5511999999999", convenio="Particular"),
                Patient(name="Bruno Costa", cpf="111.111.111-11", birth_date=date(1974, 9, 3), phone="+5511988888888", convenio="Unimed"),
                Patient(name="Carla Souza", cpf="222.222.222-22", birth_date=date(1992, 12, 1), phone="+5511977777777", convenio="Particular"),
            ]
            db.add_all(samples)
            db.commit()
            print("Seeded sample patients")
        else:
            print(f"Database already has {existing} patients; skipping seed.")
    finally:
        db.close()


if __name__ == "__main__":
    init_db()
