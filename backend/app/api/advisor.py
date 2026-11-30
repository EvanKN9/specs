"""Gemini-powered natural-language build advisor API."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..application.advisor import AdvisorRequest, AdvisorResponse, GeminiAdvisorService
from ..db.session import get_session

router = APIRouter(prefix="/advisor", tags=["advisor"])
advisor_service = GeminiAdvisorService()


@router.post("", response_model=AdvisorResponse)
def advise_build(request: AdvisorRequest, session: Session = Depends(get_session)) -> AdvisorResponse:
    return advisor_service.advise(request.prompt, session)
