from fastapi import Depends,APIRouter,Query
from store.modelos import UsuarioDB,AuditLogRead
from store.procesador import GestorOrdenes
from store.seguridad import requerir_roles
from store.dependencies import get_gestor

router = APIRouter(prefix="/auditoria",tags=["Auditoria y Métricas"])

@router.get("/metricas")
def obtener_metricas(
    gestor: GestorOrdenes = Depends(get_gestor),
    usuario:UsuarioDB = Depends(requerir_roles("ADMIN"))
):
    return {
        "total_ordenes_validas": len(gestor),
        "ingresos_totales": round(gestor.ingresos_totales, 2),
    }

@router.get("/logs", response_model=list[AuditLogRead])
def obtener_logs_auditoria(
    limit: int = Query(default=50, ge=1, le=200),
    gestor: GestorOrdenes = Depends(get_gestor),
    usuario: UsuarioDB = Depends(requerir_roles("ADMIN")),
):
    return gestor.listar_auditoria(limit=limit)

