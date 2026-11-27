from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.auth import get_current_user, require_evaluator
from backend.database import get_db
from backend.models import Challenge, TestCase, User
from backend.schemas import ChallengeCreate, ChallengeUpdate

router = APIRouter(prefix="/api/challenges", tags=["Admin Challenges"])


DIFFICULTY_ORDER = {"Basic": 1, "Intermediate": 2, "Advanced": 3}


@router.get("")
def list_challenges(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    challenges = sorted(
        db.query(Challenge).all(),
        key=lambda c: (DIFFICULTY_ORDER.get(c.difficulty, 9), c.id),
    )
    return [
        {
            "id": ch.id,
            "slug": ch.slug,
            "title": ch.title,
            "difficulty": ch.difficulty,
            "language": ch.language,
            "supported_languages": ch.supported_languages,
            "description": ch.description,
            "function_name": ch.function_name,
            "token_budget": ch.token_budget,
            "time_limit_sec": ch.time_limit_sec,
            "rubric_weights": ch.rubric_weights,
            "bug_description": ch.bug_description,
            "public_test_count": sum(1 for t in ch.test_cases if not t.is_hidden and not t.is_debug),
            "debug_test_count": sum(1 for t in ch.test_cases if t.is_debug),
            "total_test_count": len(ch.test_cases),
        }
        for ch in challenges
    ]


@router.get("/{challenge_id}")
def get_challenge(challenge_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ch = db.get(Challenge, challenge_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Challenge not found")
    return {
        "id": ch.id,
        "slug": ch.slug,
        "title": ch.title,
        "difficulty": ch.difficulty,
        "language": ch.language,
        "supported_languages": ch.supported_languages,
        "description": ch.description,
        "starter_code": ch.starter_code,
        "function_name": ch.function_name,
        "bug_description": ch.bug_description,
        "token_budget": ch.token_budget,
        "time_limit_sec": ch.time_limit_sec,
        "rubric_weights": ch.rubric_weights,
        "public_tests": [
            {"id": t.id, "name": t.name, "input_args": t.input_args, "expected_output": t.expected_output, "is_debug": t.is_debug}
            for t in ch.test_cases
            if not t.is_hidden
        ],
    }


@router.post("", status_code=201)
def create_challenge(payload: ChallengeCreate, _admin: User = Depends(require_evaluator), db: Session = Depends(get_db)):
    if db.query(Challenge).filter(Challenge.slug == payload.slug).first():
        raise HTTPException(status_code=400, detail="Challenge slug already exists")
    data = payload.model_dump(exclude={"test_cases"})
    ch = Challenge(**data)
    db.add(ch)
    db.flush()
    for tc in payload.test_cases:
        db.add(TestCase(challenge_id=ch.id, **tc.model_dump()))
    db.commit()
    db.refresh(ch)
    return {"id": ch.id, "slug": ch.slug, "title": ch.title}


@router.patch("/{challenge_id}")
def update_challenge(challenge_id: int, payload: ChallengeUpdate, _admin: User = Depends(require_evaluator), db: Session = Depends(get_db)):
    ch = db.get(Challenge, challenge_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Challenge not found")
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(ch, field, val)
    db.commit()
    return {"id": ch.id, "title": ch.title, "token_budget": ch.token_budget, "time_limit_sec": ch.time_limit_sec}


@router.delete("/{challenge_id}")
def delete_challenge(challenge_id: int, _admin: User = Depends(require_evaluator), db: Session = Depends(get_db)):
    ch = db.get(Challenge, challenge_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Challenge not found")
    db.delete(ch)
    db.commit()
    return {"deleted": challenge_id}
