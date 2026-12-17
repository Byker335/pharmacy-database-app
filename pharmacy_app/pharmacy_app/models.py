from sqlalchemy import (
    create_engine, Column, Integer, String, Boolean,
    Date, DateTime, Numeric, ForeignKey, func
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
from config import DATABASE_URL

engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


class Apteka(Base):
    __tablename__ = "apteka"

    id = Column(Integer, primary_key=True)
    name = Column(String(150), nullable=False, unique=True)
    address = Column(String(255), nullable=False)
    phone = Column(String(30), nullable=False)

    sotrudniki = relationship("Sotrudnik", back_populates="apteka")
    ostatki = relationship("Ostatok", back_populates="apteka")


class Sotrudnik(Base):
    __tablename__ = "sotrudnik"

    id = Column(Integer, primary_key=True)
    apteka_id = Column(Integer, ForeignKey("apteka.id"))
    fio = Column(String(150), nullable=False)
    position = Column(String(100), nullable=False)
    login = Column(String(60), nullable=False, unique=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False)
    is_blocked = Column(Boolean, default=False, nullable=False)

    apteka = relationship("Apteka", back_populates="sotrudniki")


class Postavshchik(Base):
    __tablename__ = "postavshchik"

    id = Column(Integer, primary_key=True)
    name = Column(String(150), nullable=False)
    inn = Column(String(12), nullable=False, unique=True)
    phone = Column(String(30), nullable=False)


class Proizvoditel(Base):
    __tablename__ = "proizvoditel"

    id = Column(Integer, primary_key=True)
    name = Column(String(150), nullable=False, unique=True)
    country = Column(String(100), nullable=False)


class Mnn(Base):
    __tablename__ = "mnn"

    id = Column(Integer, primary_key=True)
    name = Column(String(150), nullable=False, unique=True)


class LekarstvennayaForma(Base):
    __tablename__ = "lekarstvennaya_forma"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False, unique=True)


class Preparat(Base):
    __tablename__ = "preparat"

    id = Column(Integer, primary_key=True)
    mnn_id = Column(Integer, ForeignKey("mnn.id"), nullable=False)
    forma_id = Column(Integer, ForeignKey("lekarstvennaya_forma.id"), nullable=False)
    proizvoditel_id = Column(Integer, ForeignKey("proizvoditel.id"), nullable=False)
    trade_name = Column(String(200), nullable=False)
    dosage = Column(String(50), nullable=False)
    is_prescription = Column(Boolean, default=False, nullable=False)

    mnn = relationship("Mnn")
    forma = relationship("LekarstvennayaForma")
    proizvoditel = relationship("Proizvoditel")
    serii = relationship("SeriyaPreparata", back_populates="preparat")


class SeriyaPreparata(Base):
    __tablename__ = "seriya_preparata"

    id = Column(Integer, primary_key=True)
    preparat_id = Column(Integer, ForeignKey("preparat.id"), nullable=False)
    series_number = Column(String(50), nullable=False)
    expiration_date = Column(Date, nullable=False)
    purchase_price = Column(Numeric(10, 2), nullable=False)
    sale_price = Column(Numeric(10, 2), nullable=False)

    preparat = relationship("Preparat", back_populates="serii")


class Postavka(Base):
    __tablename__ = "postavka"

    id = Column(Integer, primary_key=True)
    postavshchik_id = Column(Integer, ForeignKey("postavshchik.id"), nullable=False)
    apteka_id = Column(Integer, ForeignKey("apteka.id"), nullable=False)
    delivery_date = Column(Date, nullable=False)
    document_number = Column(String(60), nullable=False, unique=True)

    postavshchik = relationship("Postavshchik")
    apteka = relationship("Apteka")
    # Связь многие-ко-многим с сериями через ассоциативную сущность StrokaPostavki
    stroki = relationship("StrokaPostavki", back_populates="postavka", cascade="all, delete-orphan")


class StrokaPostavki(Base):
    __tablename__ = "stroka_postavki"

    id = Column(Integer, primary_key=True)
    postavka_id = Column(Integer, ForeignKey("postavka.id"), nullable=False)
    seriya_id = Column(Integer, ForeignKey("seriya_preparata.id"), nullable=False)
    quantity = Column(Integer, nullable=False)

    postavka = relationship("Postavka", back_populates="stroki")
    seriya = relationship("SeriyaPreparata")


class Ostatok(Base):
    __tablename__ = "ostatok"

    id = Column(Integer, primary_key=True)
    apteka_id = Column(Integer, ForeignKey("apteka.id"), nullable=False)
    seriya_id = Column(Integer, ForeignKey("seriya_preparata.id"), nullable=False)
    quantity = Column(Integer, nullable=False)

    apteka = relationship("Apteka", back_populates="ostatki")
    seriya = relationship("SeriyaPreparata")


class Retsept(Base):
    __tablename__ = "retsept"

    id = Column(Integer, primary_key=True)
    recipe_number = Column(String(50), nullable=False, unique=True)
    issue_date = Column(Date, nullable=False)
    doctor_name = Column(String(150), nullable=False)
    patient_name = Column(String(150), nullable=False)


class Chek(Base):
    __tablename__ = "chek"

    id = Column(Integer, primary_key=True)
    apteka_id = Column(Integer, ForeignKey("apteka.id"), nullable=False)
    sotrudnik_id = Column(Integer, ForeignKey("sotrudnik.id"), nullable=False)
    retsept_id = Column(Integer, ForeignKey("retsept.id"), unique=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    total_sum = Column(Numeric(12, 2), default=0, nullable=False)

    apteka = relationship("Apteka")
    sotrudnik = relationship("Sotrudnik")
    retsept = relationship("Retsept")
    # Связь многие-ко-многим с сериями через PozitsiyaCheka
    pozitsii = relationship("PozitsiyaCheka", back_populates="chek", cascade="all, delete-orphan")


class PozitsiyaCheka(Base):
    __tablename__ = "pozitsiya_cheka"

    id = Column(Integer, primary_key=True)
    chek_id = Column(Integer, ForeignKey("chek.id"), nullable=False)
    seriya_id = Column(Integer, ForeignKey("seriya_preparata.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    item_sum = Column(Numeric(12, 2), default=0, nullable=False)

    chek = relationship("Chek", back_populates="pozitsii")
    seriya = relationship("SeriyaPreparata")


class Peremeshenie(Base):
    __tablename__ = "peremeshenie"

    id = Column(Integer, primary_key=True)
    from_apteka_id = Column(Integer, ForeignKey("apteka.id"), nullable=False)
    to_apteka_id = Column(Integer, ForeignKey("apteka.id"), nullable=False)
    seriya_id = Column(Integer, ForeignKey("seriya_preparata.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    move_date = Column(DateTime, server_default=func.now(), nullable=False)

