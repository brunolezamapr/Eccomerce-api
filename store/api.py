"""
store/api.py - Capa de presentación HTTP (FastAPI) con inyección de sesiones SQLite.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI, status, HTTPException, Depends, Query,Header,Response,BackgroundTasks
from sqlmodel import Session

from store.database import crear_tablas, get_session
from store.middleware import medir_tiempo_respuesta
from store.modelos import (OrdenCompra,ProductoCreate, ProductoRead, OrdenEstadoPatch,MetodoPago,PagoRead,UsuarioRead,
                           UsuarioCreate,TokenResponse,AuditLogRead,LoginRequest,UsuarioDB)
from store.procesador import GestorOrdenes,registrar_evento_auditoria_bg
from store.seguridad import crear_access_token,requerir_roles


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Inicializa las tablas en SQLite al arrancar el servidor."""
    crear_tablas()
    yield


def get_gestor(session: Session = Depends(get_session)) -> GestorOrdenes:
    """Inyecta una instancia de GestorOrdenes conectada a la sesión SQL de la petición."""
    return GestorOrdenes(session)
    

app = FastAPI(
    title="API Pipeline de Órdenes E-commerce",
    version="3.0.0",
    lifespan=lifespan,
)
app.middleware("http")(medir_tiempo_respuesta)

@app.post("/auth/registro",status_code=201,response_model=UsuarioRead)
def registrar_usuario(datos:UsuarioCreate,gestor:GestorOrdenes = Depends(get_gestor)):
    try: 
        return gestor.registrar_usuario(datos)
    except ValueError as e:
        raise HTTPException(409,str(e))

@app.post("/auth/login", response_model=TokenResponse)
def login(credenciales: LoginRequest, gestor: GestorOrdenes = Depends(get_gestor)):
    usuario = gestor.autenticar_usuario(credenciales.email, credenciales.password)
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas",
        )
    token = crear_access_token({"sub": usuario.email, "rol": usuario.rol})
    return TokenResponse(access_token=token, rol=usuario.rol)


@app.post("/productos",status_code=status.HTTP_201_CREATED,response_model=ProductoRead)
def registrar_producto(producto:ProductoCreate,
                       gestor:GestorOrdenes = Depends(get_gestor),
                       usuario:UsuarioDB = Depends(requerir_roles("ADMIN"))):
    try: 
        return gestor.registrar_producto(producto)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail=str(e))


@app.get("/productos",response_model=list[ProductoRead])
def listar_productos(gestor:GestorOrdenes = Depends(get_gestor)):
    return gestor.listar_productos()

@app.patch("/ordenes/{folio}/estado", response_model=OrdenCompra)
def actualizar_orden(
    folio: str,
    body: OrdenEstadoPatch,
    background_tasks: BackgroundTasks,
    usuario: UsuarioDB = Depends(requerir_roles("ADMIN", "OPERADOR")),
    gestor: GestorOrdenes = Depends(get_gestor),
):
    try:
        orden = gestor.cambiar_estado_orden(folio, body.nuevo_estado)
        if not orden:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Folio '{folio}' no encontrado",
            )
        background_tasks.add_task(
            registrar_evento_auditoria_bg,
            usuario_email=usuario.email,
            accion="ESTADO_ACTUALIZADO",
            entidad="OrdenCompra",
            entidad_id=orden.folio,
            detalle=f"Estado cambiado a {orden.estado}",
            db_engine=gestor.session.get_bind(),
        )
        return orden
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e),
        )


@app.get("/ordenes", response_model=list[OrdenCompra])
def listar_ordenes(
    id_cliente: str | None = Query(default=None, pattern=r"^CLI-\d{4}$"),
    monto_minimo: float | None = Query(default=None, ge=0.0),
    skip: int = Query(default=0, ge=0, description="Número de órdenes a omitir"),
    limit: int = Query(
        default=10, ge=1, le=100, description="Cantidad máxima de órdenes a devolver"
    ),
    gestor: GestorOrdenes = Depends(get_gestor),
):
    return gestor.filtrar_ordenes(
        id_cliente=id_cliente,
        monto_minimo=monto_minimo,
        skip=skip,
        limit=limit,
    )


@app.post("/ordenes", status_code=status.HTTP_201_CREATED, response_model=OrdenCompra)
def crear_ordenes(
    orden: OrdenCompra,
    gestor: GestorOrdenes = Depends(get_gestor),
):
    try:
        return gestor.agregar_orden(orden)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e),
        )


@app.get("/ordenes/{folio}", response_model=OrdenCompra)
def obtener_orden_por_folio(
    folio: str,
    gestor: GestorOrdenes = Depends(get_gestor),
):
    orden = gestor.obtener_por_folio(folio)
    if not orden:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Folio '{folio}' no encontrado",
        )
    return orden

@app.post(
    "/ordenes/{folio}/pagar",
    status_code=status.HTTP_201_CREATED,
    response_model=PagoRead,
)
def pagar_orden(
    folio: str,
    datos_pago: MetodoPago,
    response: Response,
    background_tasks: BackgroundTasks,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8),
    usuario: UsuarioDB = Depends(requerir_roles("ADMIN", "OPERADOR")),
    gestor: GestorOrdenes = Depends(get_gestor),
):
    try:
        pago_db, replayed = gestor.procesar_pago_orden(
            folio, datos_pago, idempotency_key
        )
        if replayed:
            response.status_code = status.HTTP_200_OK
            response.headers["X-Idempotency-Replayed"] = "true"
        else:
            background_tasks.add_task(
                registrar_evento_auditoria_bg,
                usuario_email=usuario.email,
                accion="PAGO_REGISTRADO",
                entidad="OrdenCompra",
                entidad_id=pago_db.folio_orden,
                detalle=f"Cobro ${pago_db.monto_cobrado} vía {pago_db.metodo} ({pago_db.referencia})",
                db_engine=gestor.session.get_bind(),
            )
        return pago_db
    except LookupError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e),
        )
    
    
    
@app.delete("/ordenes/{folio}",status_code=status.HTTP_204_NO_CONTENT)
def eliminar_orden(
    folio: str,
    gestor: GestorOrdenes = Depends(get_gestor),
    usuario:UsuarioDB = Depends(requerir_roles("ADMIN"))
):
    eliminado = gestor.eliminar_por_folio(folio)
    if not eliminado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Folio '{folio}' no encontrado",
        )
    return None


@app.get("/auditoria/metricas")
def obtener_metricas(
    gestor: GestorOrdenes = Depends(get_gestor),
    usuario:UsuarioDB = Depends(requerir_roles("ADMIN"))
):
    return {
        "total_ordenes_validas": len(gestor),
        "ingresos_totales": round(gestor.ingresos_totales, 2),
    }

@app.get("/auditoria/logs", response_model=list[AuditLogRead])
def obtener_logs_auditoria(
    limit: int = Query(default=50, ge=1, le=200),
    gestor: GestorOrdenes = Depends(get_gestor),
    usuario: UsuarioDB = Depends(requerir_roles("ADMIN")),
):
    return gestor.listar_auditoria(limit=limit)