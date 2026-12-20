from fastapi import APIRouter,BackgroundTasks,Depends,Header,HTTPException,Query,Response,status
from store.modelos import OrdenCompra,OrdenEstadoPatch,MetodoPago,PagoRead,UsuarioDB,ReembolsoRequest
from store.servicios import GestorOrdenes,registrar_evento_auditoria_bg
from store.dependencies import get_gestor
from store.seguridad import requerir_roles

router = APIRouter(prefix="/ordenes", tags=["Órdenes y Pagos"])

@router.get("", response_model=list[OrdenCompra])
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


@router.post("", status_code=status.HTTP_201_CREATED, response_model=OrdenCompra)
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


@router.get("/{folio}", response_model=OrdenCompra)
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

@router.post(
    "/{folio}/pagar",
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
    
@router.patch("/{folio}/estado", response_model=OrdenCompra)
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
    
    
@router.delete("/{folio}",status_code=status.HTTP_204_NO_CONTENT)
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

@router.post("/{folio}/reembolsar",status_code=status.HTTP_201_CREATED)
def reembolsar_orden(
    folio: str,
    body: ReembolsoRequest,
    response: Response,
    background_tasks: BackgroundTasks,
    idempotency_key: str = Header(...,alias="Idempotency-Key",min_length=8),
    usuario: UsuarioDB = Depends(requerir_roles("ADMIN")),
    gestor: GestorOrdenes = Depends(get_gestor),

):
    try:
        reembolso_db,replayed = gestor.reembolsar_orden(
            folio,body.motivo,idempotency_key
        )
        if replayed:
            response.status_code = status.HTTP_200_OK
            response.headers["X-Idempotency-Replayed"] = "true"
        else:
            background_tasks.add_task(
                registrar_evento_auditoria_bg,
                usuario_email=usuario.email,
                accion="REEMBOLSO_REGISTRADO",
                entidad="OrdenCompra",
                entidad_id=reembolso_db.folio_orden,
                detalle=f"Reembolso ${abs(reembolso_db.monto_cobrado)}",
                db_engine= gestor.session.get_bind()
            )
            return reembolso_db
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail=str(e))