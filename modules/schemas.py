"""Every model reply is strict JSON validated here. The UI adds all labels and disclaimers."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Figure(Strict):
    claim: str = Field(description="the draft's words for a figure it derives")
    expression: str = Field(description="numbers and + - * / only, using the draft's inputs, in base units")
    stated_text: str = Field(description="the result copied exactly as the draft writes it, e.g. '187 crore'")


class CoachTurn(Strict):
    derived_figures: list[Figure] = Field(default_factory=list, description="every figure the draft calculates")
    invented_facts: list[str] = Field(default_factory=list, description="claims the case does not give")
    calculation_errors: list[str] = Field(default_factory=list, description="wrong arithmetic, revenue called profit")
    reply: str = Field("", description="if the message asks about your question (why it matters, rephrase it, where "
                                       "to start), answer it here in plain words without giving the analysis; else empty")
    strength: str = Field("", description="one concrete strength of the student's analysis, or empty")
    gap: str = Field(min_length=3, description="addressed to the student as 'you'")
    rubric_code: str
    reasoning: str = Field(description="why you ask, addressed to the student as 'you'")
    question: str = Field(min_length=3, description="one question")
    open_gaps: list[str] = Field(description="rubric codes not yet resolved")
    repeated_misconception: bool = False


class FeedbackTurn(Strict):
    feedback: str = Field("", description="one line on the last answer; empty for the opening question")
    rubric_code: str = ""
    needs_practice: bool = False
    question: str = Field(min_length=3)


class EvaluatorNote(Strict):
    rubric_code: str = ""
    observation: str = ""
    needs_practice: bool = False


class InterviewTurn(Strict):
    evaluator_note: EvaluatorNote = Field(default_factory=EvaluatorNote, description="private, never shown")
    reply: str = Field("", description="to the candidate: answer a clarification or acknowledge. No evaluation.")
    question: str
    phase_complete: bool = False
    exhibit_id: str = ""

    @field_validator("question")
    @classmethod
    def ends_with_question(cls, v):
        if not v.rstrip().endswith("?"):
            raise ValueError("question must end with '?'")
        return v


class Note(Strict):
    rubric_code: str
    strength: str = ""
    practise: str = ""


class Notes(Strict):
    notes: list[Note]


class Score(Strict):
    rubric_code: str
    score: int = Field(ge=1, le=5)
    reason: str


class Grade(Strict):
    scores: list[Score]


class Scenario(Strict):
    name: Literal["low", "base", "high"]
    order_value_rs: float = Field(gt=0)
    margin_pct_before_delivery: float = Field(gt=0, lt=100)
    delivery_cost_rs: float = Field(ge=0)
    monthly_fixed_cost_rs: float = Field(gt=0, description="running cost plus capex recovery")


class ModelAnswer(Strict):
    objective: str
    assumptions: list[str] = Field(description="each as: The case doesn't give X, so I assume Y because Z.")
    scenarios: list[Scenario]
    risks: list[str]
    recommendation: str

    @field_validator("scenarios")
    @classmethod
    def low_base_high(cls, v):
        if sorted(s.name for s in v) != ["base", "high", "low"]:
            raise ValueError("need exactly one low, one base and one high scenario")
        return v


class Statement(Strict):
    text: str = Field(min_length=3, description="one or two plain sentences")
    cites: list[str] = Field(min_length=1, description="ids of the facts this rests on, e.g. F2")


class Narrative(Strict):
    statements: list[Statement] = Field(min_length=1, max_length=8)


class Condition(Strict):
    field: str
    op: Literal["eq", "ne", "lt", "lte", "gt", "gte", "contains"]
    value: str


class DataQuery(Strict):
    """What to fetch from the student table before answering."""
    needs_students: bool = Field(description="false for advice or batch questions that need no student rows")
    filters: list[Condition] = Field(default_factory=list, max_length=8, description="all must hold")
    sort_by: str = ""
    descending: bool = False
    limit: int = Field(20, ge=1, le=100)
    group_by: str = ""
    show: list[str] = Field(default_factory=list, max_length=8, description="fields wanted in the answer")


class DataAnswer(Strict):
    answer: str = Field(min_length=3, description="direct answer and explanation, short markdown")
    action: str = Field("", description="what to do next, or empty")


class QueryPlan(Strict):
    intent: str = Field(description="one of the listed intents, or unknown")
    focus: str = Field("", description="a listed focus word, or empty")
    second_focus: str = Field("", description="the weak area when the question contrasts two, or empty")
    track: str = Field("", description="a listed career track id, or empty")
    count: int = Field(0, ge=0, le=200)
    days: int = Field(0, ge=0, le=730)


class Part(Strict):
    name: str
    present: bool
    evidence: str = Field("", description="the student's own words that show it, copied exactly, or empty")


class AnswerPart(Strict):
    name: str
    text: str = Field(min_length=2, description="first person, from the candidate's facts, with [blanks] for gaps")


class StructuredAnswer(Strict):
    framework: Literal["STAR", "PREP", "Pyramid", "None"]
    parts: list[AnswerPart]
    add: list[str] = Field(default_factory=list, description="up to three missing details to prepare")


class SpeechReview(Strict):
    framework: Literal["STAR", "PREP", "Pyramid", "None"]
    parts: list[Part]
    relevance: int = Field(ge=1, le=5)
    relevance_reason: str
    clarity: int = Field(ge=1, le=5, description="how easy the answer is to follow")
    professional: int = Field(ge=1, le=5, description="vocabulary and language suited to a job interview")
    completeness: int = Field(ge=1, le=5, description="whether every part of the question is dealt with")
    gave_example: bool = Field(description="gives a specific example from their own experience")
    measurable_outcome: bool = Field(description="states a result with a number or clear measure")
    asked_clarifying: bool = Field(description="asks the interviewer a relevant clarifying question")
    challenged: bool = Field(description="the question pushed back on or doubted an earlier answer")
    adapted: bool = Field(description="if challenged: the answer responds to the challenge instead of repeating")
    improve: str = Field(description="one thing to practise, without rewriting the answer")
