from fastapi import Depends
from sqlmodel import Session
from store.database import get_session
from store.procesador import GestorOrdenes

def get_gestor(session: Session = Depends(get_session)) -> GestorOrdenes:
    """Inyecta una instancia de GestorOrdenes conectada a la sesión SQL de la petición."""
    return GestorOrdenes(session)