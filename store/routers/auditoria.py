from fastapi import Depends,APIRouter,Query,Response
from store.modelos import UsuarioDB,AuditLogRead
from store.servicios import GestorOrdenes
from store.seguridad import requerir_roles
from store.dependencies import get_gestor
from store.cache import obtener_cache,guardar_cache

router = APIRouter(prefix="/auditoria",tags=["Auditoria y Métricas"])

CLAVE_METRICAS = "auditoria:metricas"

@router.get("/metricas")
def obtener_metricas(
    response: Response,
    gestor: GestorOrdenes = Depends(get_gestor),
    usuario:UsuarioDB = Depends(requerir_roles("ADMIN")),
    
):
    datos_cache = obtener_cache(CLAVE_METRICAS)
    if datos_cache is not None:
        response.headers["X-Cache"] = "HIT"
        return datos_cache

    resultado = {
        "total_ordenes_validas": len(gestor),
        "ingresos_totales": round(gestor.ingresos_totales, 2),
    }

    guardar_cache(CLAVE_METRICAS,resultado,ttl_segundos=60)
    response.headers["X-Cache"] = "MISS"
    return resultado
         

@router.get("/logs", response_model=list[AuditLogRead])
def obtener_logs_auditoria(
    limit: int = Query(default=50, ge=1, le=200),
    gestor: GestorOrdenes = Depends(get_gestor),
    usuario: UsuarioDB = Depends(requerir_roles("ADMIN")),
):
    return gestor.listar_auditoria(limit=limit)

