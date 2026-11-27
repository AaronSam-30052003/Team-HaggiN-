from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="candidate")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    sessions: Mapped[list["CandidateSession"]] = relationship(back_populates="user")


class Challenge(Base):
    __tablename__ = "challenges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(32), default="Intermediate")
    language: Mapped[str] = mapped_column(String(32), default="python")
    supported_languages: Mapped[list] = mapped_column(JSON, default=lambda: ["python", "javascript", "java", "c", "cpp"])
    description: Mapped[str] = mapped_column(Text, nullable=False)
    starter_code: Mapped[str] = mapped_column(Text, nullable=False)
    reference_solution: Mapped[str] = mapped_column(Text, nullable=False)
    starter_templates: Mapped[dict] = mapped_column(JSON, default=dict)
    reference_solutions: Mapped[dict] = mapped_column(JSON, default=dict)
    function_name: Mapped[str] = mapped_column(String(80), nullable=False)
    bug_target: Mapped[str] = mapped_column(Text, nullable=False)
    bug_replacement: Mapped[str] = mapped_column(Text, nullable=False)
    bug_description: Mapped[str] = mapped_column(Text, nullable=False)
    token_budget: Mapped[int] = mapped_column(Integer, default=4000)
    time_limit_sec: Mapped[int] = mapped_column(Integer, default=1800)
    rubric_weights: Mapped[dict] = mapped_column(
        JSON,
        default=lambda: {"prompt_quality": 40, "prompt_improvement": 10, "test_cases": 30, "debug_tests": 20},
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    test_cases: Mapped[list["TestCase"]] = relationship(back_populates="challenge", cascade="all, delete-orphan")
    sessions: Mapped[list["CandidateSession"]] = relationship(back_populates="challenge", cascade="all, delete-orphan")


class TestCase(Base):
    __tablename__ = "test_cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    challenge_id: Mapped[int] = mapped_column(ForeignKey("challenges.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    input_args: Mapped[list] = mapped_column(JSON, nullable=False)
    expected_output: Mapped[dict | list | int | str | bool | None] = mapped_column(JSON, nullable=True)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    is_debug: Mapped[bool] = mapped_column(Boolean, default=False)

    challenge: Mapped["Challenge"] = relationship(back_populates="test_cases")


class CandidateSession(Base):
    __tablename__ = "candidate_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    candidate_name: Mapped[str] = mapped_column(String(120), nullable=False)
    candidate_email: Mapped[str] = mapped_column(String(160), default="")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    persona_tag: Mapped[str] = mapped_column(String(80), default="Candidate")
    challenge_id: Mapped[int] = mapped_column(ForeignKey("challenges.id", ondelete="CASCADE"), nullable=False)
    language: Mapped[str] = mapped_column(String(32), default="python")
    phase: Mapped[str] = mapped_column(String(32), default="coding")
    status: Mapped[str] = mapped_column(String(32), default="active")
    current_code: Mapped[str] = mapped_column(Text, default="")
    last_ai_code_snapshot: Mapped[str] = mapped_column(Text, default="")
    rolling_summary: Mapped[str] = mapped_column(Text, default="")
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    raw_tokens_total: Mapped[int] = mapped_column(Integer, default=0)
    tokens_saved: Mapped[int] = mapped_column(Integer, default=0)
    flag_count: Mapped[int] = mapped_column(Integer, default=0)
    terminated_reason: Mapped[str] = mapped_column(String(255), default="")
    coding_seconds: Mapped[int] = mapped_column(Integer, default=0)
    prompting_seconds: Mapped[int] = mapped_column(Integer, default=0)
    initial_tests_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    bug_injected: Mapped[bool] = mapped_column(Boolean, default=False)
    bug_fixed: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_saved_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user: Mapped["User | None"] = relationship(back_populates="sessions")
    challenge: Mapped["Challenge"] = relationship(back_populates="sessions")
    interactions: Mapped[list["PromptInteraction"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    revisions: Mapped[list["CodeRevision"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    integrity_logs: Mapped[list["IntegrityLog"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    scorecard: Mapped["Scorecard | None"] = relationship(back_populates="session", cascade="all, delete-orphan", uselist=False)


class PromptInteraction(Base):
    __tablename__ = "prompt_interactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("candidate_sessions.id", ondelete="CASCADE"), nullable=False)
    turn_number: Mapped[int] = mapped_column(Integer, nullable=False)
    phase: Mapped[str] = mapped_column(String(32), default="coding")
    provider: Mapped[str] = mapped_column(String(32), default="assistant")
    model: Mapped[str] = mapped_column(String(80), default="standard")
    user_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    optimized_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    ai_response: Mapped[str] = mapped_column(Text, nullable=False)
    generated_code: Mapped[str] = mapped_column(Text, default="")
    raw_tokens: Mapped[int] = mapped_column(Integer, default=0)
    optimized_tokens: Mapped[int] = mapped_column(Integer, default=0)
    tokens_saved: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    efficiency_hint: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    session: Mapped["CandidateSession"] = relationship(back_populates="interactions")


class CodeRevision(Base):
    __tablename__ = "code_revisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("candidate_sessions.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    code_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    tests_passed: Mapped[int] = mapped_column(Integer, default=0)
    tests_total: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    session: Mapped["CandidateSession"] = relationship(back_populates="revisions")


class IntegrityLog(Base):
    __tablename__ = "integrity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("candidate_sessions.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    session: Mapped["CandidateSession"] = relationship(back_populates="integrity_logs")


class Scorecard(Base):
    __tablename__ = "scorecards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("candidate_sessions.id", ondelete="CASCADE"), unique=True, nullable=False)
    prompt_quality_score: Mapped[float] = mapped_column(Float, default=0.0)
    prompt_improvement_score: Mapped[float] = mapped_column(Float, default=0.0)
    test_cases_score: Mapped[float] = mapped_column(Float, default=0.0)
    debug_tests_score: Mapped[float] = mapped_column(Float, default=0.0)
    total_score: Mapped[float] = mapped_column(Float, default=0.0)
    token_efficiency_pct: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    explanation: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    session: Mapped["CandidateSession"] = relationship(back_populates="scorecard")
