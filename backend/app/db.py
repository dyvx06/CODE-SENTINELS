from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, create_engine, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from .config import DATABASE_URL

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(engine)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Login(Base):
    __tablename__ = "logins"
    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime]


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    scans: Mapped[list["Scan"]] = relationship(order_by="Scan.id")


class Scan(Base):
    __tablename__ = "scans"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    filename: Mapped[str]
    language: Mapped[str]
    code: Mapped[str]
    status: Mapped[str] = mapped_column(default="scanning")  # scanning, done, failed
    error: Mapped[str] = mapped_column(default="")
    score: Mapped[int | None]
    functions: Mapped[list] = mapped_column(JSON, default=list)
    ai_status: Mapped[str] = mapped_column(default="waiting")  # waiting, running, done, off, failed
    ai_note: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    findings: Mapped[list["Finding"]] = relationship(order_by="Finding.id")
    project: Mapped[Project] = relationship(viewonly=True)


class Finding(Base):
    __tablename__ = "findings"
    id: Mapped[int] = mapped_column(primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id"), index=True)
    source: Mapped[str]
    rule: Mapped[str]
    title: Mapped[str]
    severity: Mapped[str]
    category: Mapped[str]
    line: Mapped[int]
    message: Mapped[str]
    evidence: Mapped[str]
    cwe: Mapped[int | None]
    why: Mapped[str] = mapped_column(default="")
    beginner: Mapped[str] = mapped_column(default="")
    fixes: Mapped[list["Fix"]] = relationship(order_by="Fix.id")


class Fix(Base):
    __tablename__ = "fixes"
    id: Mapped[int] = mapped_column(primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    code: Mapped[str]
    rationale: Mapped[str]
    resolved: Mapped[bool | None]  # None: an AI finding, which the scanners cannot confirm
    new_findings: Mapped[list] = mapped_column(JSON, default=list)
    tests: Mapped[str] = mapped_column(default="")
    results: Mapped[dict | None] = mapped_column(JSON)
    accepted_scan_id: Mapped[int | None] = mapped_column(ForeignKey("scans.id"))
