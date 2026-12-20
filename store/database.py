from sqlmodel import SQLModel,create_engine,Session
from pathlib import Path
from store.config import settings


if settings.DATABASE_URL.startswith("sqlite"):
    engine = create_engine(settings.DATABASE_URL,connect_args={"check_same_thread":False})
else:
    engine = create_engine(settings.DATABASE_URL,connect_args={})

def crear_tablas() -> None:
    SQLModel.metadata.create_all(engine)

def get_session():

    """Dependencia para FastAPI (Depends): abre una sesión SQL y la cierra al responder."""
    with Session(engine) as session:
        yield session 

