"""
store/api.py - Capa de presentación HTTP (FastAPI) con inyección de sesiones SQLite.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI, status, HTTPException, Depends, Query,Header,Response,BackgroundTasks,APIRouter
from sqlmodel import Session

from store.routers import auth,productos,auditoria,ordenes,health,webhooks,cupones
from store.middleware import medir_tiempo_respuesta
from store.database import crear_tablas



@asynccontextmanager
async def lifespan(app: FastAPI):
    """Inicializa las tablas en SQLite al arrancar el servidor."""
    crear_tablas()
    yield



    

app = FastAPI(
    title="API Pipeline de Órdenes E-commerce",
    version="3.0.0",
    lifespan=lifespan,
)
app.middleware("http")(medir_tiempo_respuesta)
app.include_router(auth.router)
app.include_router(productos.router)
app.include_router(ordenes.router)
app.include_router(auditoria.router)
app.include_router(health.router)
app.include_router(webhooks.router)
app.include_router(cupones.router)




