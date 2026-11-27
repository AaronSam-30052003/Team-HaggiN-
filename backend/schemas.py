from typing import Any
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=4, max_length=160)
    password: str = Field(min_length=6, max_length=128)
    role: str = Field(default="candidate", pattern="^(candidate|evaluator|admin)$")


class LoginRequest(BaseModel):
    email: str
    password: str


class TestCaseCreate(BaseModel):
    name: str
    input_args: list[Any]
    expected_output: Any
    is_hidden: bool = False
    is_debug: bool = False


class ChallengeCreate(BaseModel):
    title: str
    slug: str
    difficulty: str = "Intermediate"
    language: str = "python"
    supported_languages: list[str] = Field(default_factory=lambda: ["python", "javascript"])
    description: str
    starter_code: str
    reference_solution: str
    function_name: str
    bug_target: str
    bug_replacement: str
    bug_description: str
    token_budget: int = 4000
    time_limit_sec: int = 1800
    rubric_weights: dict[str, int] = Field(
        default_factory=lambda: {"prompt_quality": 40, "prompt_improvement": 10, "test_cases": 30, "debug_tests": 20}
    )
    test_cases: list[TestCaseCreate] = Field(default_factory=list)


class ChallengeUpdate(BaseModel):
    title: str | None = None
    difficulty: str | None = None
    description: str | None = None
    token_budget: int | None = None
    time_limit_sec: int | None = None
    bug_target: str | None = None
    bug_replacement: str | None = None
    bug_description: str | None = None


class SessionStartRequest(BaseModel):
    challenge_id: int
    language: str = "python"


class LanguageSwitchRequest(BaseModel):
    language: str
    code: str = ""
    target_code: str = ""


class AutosaveRequest(BaseModel):
    code: str
    event_type: str | None = None
    details: str = ""
    coding_seconds_delta: int = 0
    prompting_seconds_delta: int = 0


class PromptLintRequest(BaseModel):
    prompt: str


class ChatPromptRequest(BaseModel):
    prompt: str
    provider: str = "gemini"
    model: str | None = None
    current_code: str = ""
    use_optimization: bool = True
    coding_seconds_delta: int = 0
    prompting_seconds_delta: int = 0


class RunTestsRequest(BaseModel):
    code: str
    include_debug: bool = False
    coding_seconds_delta: int = 0
    prompting_seconds_delta: int = 0


class SubmitSessionRequest(BaseModel):
    code: str
    auto_timeout: bool = False
    coding_seconds_delta: int = 0
    prompting_seconds_delta: int = 0


class IntegrityEventRequest(BaseModel):
    event_type: str
    details: str = ""


class EvaluatorQueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
