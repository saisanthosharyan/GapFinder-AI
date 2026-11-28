from pydantic import BaseModel, Field


class AskQuestionRequest(BaseModel):
    question: str = Field(
        min_length=1,
        max_length=2000,
    )


class SourceCitation(BaseModel):
    page_number: int


class AskQuestionResponse(BaseModel):
    answer: str
    sources: list[SourceCitation] = Field(default_factory=list)
