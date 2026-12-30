from fastapi import APIRouter, HTTPException

from app.infrastructure.ai_client import AIServiceError, call_ai

router = APIRouter(prefix="/model", tags=["model"])


@router.get("")
def get_model() -> dict:
    """Description and test scores of the loaded model, from the AI service."""
    try:
        return call_ai("GET", "/model-info")
    except AIServiceError as error:
        raise HTTPException(error.status, str(error)) from error
