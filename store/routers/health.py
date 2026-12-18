from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, text

from store.database import get_session

router = APIRouter(tags=["Salud del Sistema"])


@router.get("/health", status_code=status.HTTP_200_OK)
def verificar_salud(session: Session = Depends(get_session)):
    try:
        session.exec(text("SELECT 1"))
        return {"status": "ok", "database": "connected", "version": "6.0.0"}
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Base de datos no disponible",
        )


