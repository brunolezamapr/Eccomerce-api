"""
store/api.py - Capa de presentación HTTP (FastAPI) con inyección de sesiones SQLite.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI, status, HTTPException, Depends, Query,Header,Response
from sqlmodel import Session

from store.database import crear_tablas, get_session
from store.middleware import medir_tiempo_respuesta
from store.modelos import OrdenCompra,  ProductoCreate, ProductoRead, OrdenEstadoPatch,MetodoPago,PagoRead
from store.procesador import GestorOrdenes
from store.seguridad import verificar_api_key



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

@app.post("/productos",status_code=status.HTTP_201_CREATED,response_model=ProductoRead)
def registrar_producto(producto:ProductoCreate,gestor:GestorOrdenes = Depends(get_gestor)):
    try: 
        return gestor.registrar_producto(producto)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail=str(e))


@app.get("/productos",response_model=list[ProductoRead])
def listar_productos(gestor:GestorOrdenes = Depends(get_gestor)):
    return gestor.listar_productos()

@app.patch("/ordenes/{folio}/estado",response_model=OrdenCompra)
def actualizar_orden(folio:str,body: OrdenEstadoPatch,gestor:GestorOrdenes = Depends(get_gestor)):
    try:
        orden = gestor.cambiar_estado_orden(folio,body.nuevo_estado)
        if not orden:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail=f"Folio '{folio}' no encontrado")
        return orden
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail=str(e))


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

@app.post("/ordenes/{folio}/pagar",status_code=status.HTTP_201_CREATED,response_model=PagoRead)
def pagar_orden(
    folio:str,
    datos_pago: MetodoPago,
    response:Response,
    idempotency_key: str = Header(alias="Idempotency-Key",min_length=8),
    gestor:GestorOrdenes = Depends(get_gestor)
):  
    try:
        pago_db,replayed = gestor.procesar_pago_orden(folio,datos_pago,idempotency_key)
        if replayed:
            response.status_code = status.HTTP_200_OK
            response.headers["X-Idempotency-Replayed"] = "true"
        return pago_db
        
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail=str(e))

    
    
    
@app.delete("/ordenes/{folio}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_orden(
    folio: str,
    gestor: GestorOrdenes = Depends(get_gestor),
):
    eliminado = gestor.eliminar_por_folio(folio)
    if not eliminado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Folio '{folio}' no encontrado",
        )
    return None


@app.get("/auditoria/metricas", dependencies=[Depends(verificar_api_key)])
def obtener_metricas(
    gestor: GestorOrdenes = Depends(get_gestor),
):
    return {
        "total_ordenes_validas": len(gestor),
        "ingresos_totales": round(gestor.ingresos_totales, 2),
    }