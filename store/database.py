from sqlmodel import SQLModel,create_engine,Session
from pathlib import Path
from fastapi import BackgroundTasks

DB_PATH = Path.home() / "ecommerce.db" 
DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(DATABASE_URL,connect_args={"check_same_thread":False})

def crear_tablas() -> None:
    SQLModel.metadata.create_all(engine)

def get_session():

    """Dependencia para FastAPI (Depends): abre una sesión SQL y la cierra al responder."""
    with Session(engine) as session:
        yield session

