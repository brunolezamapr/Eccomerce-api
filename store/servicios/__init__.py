from sqlmodel import Session
from store.modelos import (
    AuditLogDB,
    MetodoPago,
    OrdenCompra,
    PagoDB,
    ProductoCreate,
    ProductoDB,
    UsuarioCreate,
    UsuarioDB,
    CuponCreate,
    CuponDB
)
from store.servicios.auditoria_service import (
    ServicioAuditoria,
    registrar_evento_auditoria_bg,
)
from store.servicios.auth_service import ServicioAuth
from store.servicios.catalogo_service import ServicioCatalogo
from store.servicios.ordenes_service import ServicioOrdenes
from store.servicios.pagos_service import ServicioPagos
from store.servicios.cupones_service import  ServicioCupones

class GestorOrdenes:
    """Fachada que coordina los servicios especializados del dominio e-commerce."""

    def __init__(self, session: Session):
        self.session = session
        self.auth = ServicioAuth(session)
        self.catalogo = ServicioCatalogo(session)
        self.ordenes = ServicioOrdenes(session)
        self.pagos = ServicioPagos(session)
        self.auditoria = ServicioAuditoria(session)
        self.cupones = ServicioCupones(session)

    # --- Autenticación ---
    def registrar_usuario(self, datos: UsuarioCreate) -> UsuarioDB:
        return self.auth.registrar_usuario(datos)

    def autenticar_usuario(self, email: str, password: str) -> UsuarioDB | None:
        return self.auth.autenticar_usuario(email, password)

    # --- Catálogo ---
    def registrar_producto(self, datos: ProductoCreate) -> ProductoDB:
        return self.catalogo.registrar_producto(datos)

    def listar_productos(self) -> list[ProductoDB]:
        return self.catalogo.listar_productos()

    # --- Órdenes ---
    def agregar_orden(self, orden: OrdenCompra) -> OrdenCompra:
        return self.ordenes.agregar_orden(orden)

    def cambiar_estado_orden(self, folio: str, nuevo_estado: str) -> OrdenCompra | None:
        return self.ordenes.cambiar_estado_orden(folio, nuevo_estado)

    def obtener_por_folio(self, folio: str) -> OrdenCompra | None:
        return self.ordenes.obtener_por_folio(folio)

    def eliminar_por_folio(self, folio: str) -> bool:
        return self.ordenes.eliminar_por_folio(folio)

    def filtrar_ordenes(
        self,
        id_cliente: str | None = None,
        monto_minimo: float | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[OrdenCompra]:
        return self.ordenes.filtrar_ordenes(
            id_cliente=id_cliente,
            monto_minimo=monto_minimo,
            skip=skip,
            limit=limit,
        )

    # --- Pagos ---
    def procesar_pago_orden(
        self, folio: str, datos_pago: MetodoPago, idempotency_key: str
    ) -> tuple[PagoDB, bool]:
        return self.pagos.procesar_pago_orden(folio, datos_pago, idempotency_key)

    # --- Auditoría y Métricas ---
    def listar_auditoria(self, limit: int = 50) -> list[AuditLogDB]:
        return self.auditoria.listar_auditoria(limit=limit)

    @property
    def total_ordenes_validas(self) -> int:
        return self.auditoria.total_ordenes_validas

    @property
    def ingresos_totales(self) -> float:
        return self.auditoria.ingresos_totales

    def __len__(self) -> int:
        return self.total_ordenes_validas

    def __getitem__(self, index: int) -> OrdenCompra:
        return self.ordenes.obtener_por_indice(index)

    def reembolsar_orden(
            self,folio: str,motivo: str,idempotency_key:str 
    ) -> tuple[PagoDB,bool]:
        return self.pagos.reembolsar_orden(folio,motivo,idempotency_key)

    def crear_intento_pago_stripe(self,folio:str,idempotency_key: str):
        return self.pagos.crear_intento_pago_stripe(folio,idempotency_key)

    def confirmar_webhook_stripe(self,payload_bytes: bytes,signature_header:str) -> tuple[PagoDB | None,bool]:
        return self.pagos.confirmar_webhook_stripe(payload_bytes,signature_header)

    def crear_cupon(self, datos: CuponCreate) -> CuponDB:
        return self.cupones.crear_cupon(datos)

    def listar_cupones(self) -> list[CuponDB]:
        return self.cupones.listar_cupones()

__all__ = [
    "GestorOrdenes",
    "ServicioAuth",
    "ServicioCatalogo",
    "ServicioOrdenes",
    "ServicioPagos",
    "ServicioAuditoria",
    "registrar_evento_auditoria_bg",
]