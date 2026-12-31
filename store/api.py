"""
store/api.py - Capa de presentación HTTP (FastAPI) con inyección de sesiones SQLite.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI, status, HTTPException, Depends, Query,Header,Response,BackgroundTasks,APIRouter
from sqlmodel import Session

from store.routers import auth,productos,auditoria,ordenes,health,webhooks,cupones,websockets
from store.middleware import middleware_observabilidad
from store.database import crear_tablas
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from prometheus_fastapi_instrumentator import Instrumentator
from store.rate_limit import limiter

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

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded,_rate_limit_exceeded_handler)
Instrumentator().instrument(app).expose(app,endpoint="/metrics")
app.middleware("http")(middleware_observabilidad)
app.include_router(auth.router)
app.include_router(productos.router)
app.include_router(ordenes.router)
app.include_router(auditoria.router)
app.include_router(health.router)
app.include_router(webhooks.router)
app.include_router(cupones.router)
app.include_router(websockets.router)



