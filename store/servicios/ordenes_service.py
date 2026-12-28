from sqlmodel import Session, select
from store.estados import GestorEstadoOrden
from store.modelos import (
    Cliente,
    ClienteDB,
    ItemOrden,
    ItemOrdenDB,
    OrdenCompra,
    OrdenCompraDB,
)
from store.servicios.catalogo_service import ServicioCatalogo
from store.servicios.cupones_service import ServicioCupones

from store.dominio.tarifas import (
    CotizacionBase,
    CuponDecorador,
    EnvioEstandar,
    EnvioExpress,
    EnvioGratisDecorador,
    ImpuestoDecorador,
    RecogerEnTienda,
)
import json

ESTRATEGIAS_ENVIO = {
    "estandar": EnvioEstandar,
    "express": EnvioExpress,
    "tienda": RecogerEnTienda,
}

class ServicioOrdenes:
    def __init__(self, session: Session):
        self.session = session
        self.catalogo = ServicioCatalogo(session)
        self.cupones = ServicioCupones(session)

    def _convertir_a_pydantic(self, orden_db: OrdenCompraDB) -> OrdenCompra:
        cliente = Cliente(
            id_cliente=orden_db.cliente.codigo_cliente,
            nombre=orden_db.cliente.nombre,
            email=orden_db.cliente.email,
        )
        items = [
            ItemOrden(
                sku=item.sku,
                precio_unitario=item.precio_unitario,
                cantidad=item.cantidad,
            )
            for item in orden_db.items
        ]
        return OrdenCompra(
            folio=orden_db.folio,
            cliente=cliente,
            items=items,
            descuento_pct=orden_db.descuento_pct or 0.0,
            fecha_creacion=orden_db.fecha_creacion,
            estado=orden_db.estado,
            tipo_envio=orden_db.tipo_envio,
            desglose_tarifas=json.loads(orden_db.desglose_tarifas_json or "[]"),
            total_pagar_calculado=orden_db.total_pagar
        )

    def agregar_orden(self, orden: OrdenCompra) -> OrdenCompra:
        folio_existente = self.session.exec(
            select(OrdenCompraDB).where(OrdenCompraDB.folio == orden.folio)
        ).first()
        if folio_existente:
            raise ValueError(f"El folio '{orden.folio}' ya se encuentra registrado.")

        cliente_db = self.session.exec(
            select(ClienteDB).where(
                ClienteDB.codigo_cliente == orden.cliente.id_cliente
            )
        ).first()

        if not cliente_db:
            cliente_db = ClienteDB(
                nombre=orden.cliente.nombre,
                email=orden.cliente.email,
                codigo_cliente=orden.cliente.id_cliente,
            )
            self.session.add(cliente_db)
            self.session.flush()

        # Delega validación y descuento de inventario al ServicioCatalogo
        self.catalogo.descontar_stock(orden.items)

        # 1. Insumos base desde los items validados
        subtotal_bruto = sum(item.subtotal for item in orden.items)
        cantidad_items = sum(item.cantidad for item in orden.items)

        # 2. Validar y consumir cupón ANTES de cotizar
        descuento_aplicado = orden.descuento_pct
        if orden.codigo_cupon:
            descuento_aplicado = self.cupones.validar_y_consumir_cupon(
                orden.codigo_cupon, subtotal_bruto
            )

        # 3. Elegir estrategia y encadenar decoradores del motor de tarifas
        estrategia_cls = ESTRATEGIAS_ENVIO.get(orden.tipo_envio, EnvioEstandar)
        estrategia = estrategia_cls()

        cotizacion = CotizacionBase(subtotal_bruto, cantidad_items, estrategia)
        cotizacion = EnvioGratisDecorador(
            cotizacion,
            subtotal_bruto=subtotal_bruto,
            costo_envio=cotizacion.costo_envio,
            umbral_minimo=1000.0,
        )
        if descuento_aplicado > 0:
            cotizacion = CuponDecorador(cotizacion, porcentaje=descuento_aplicado)

        cotizacion = ImpuestoDecorador(cotizacion, tasa_iva=0.16)

        total_calculado = cotizacion.calcular_total()
        desglose = cotizacion.obtener_desglose()

        items_db = [
            ItemOrdenDB(
                sku=item.sku,
                precio_unitario=item.precio_unitario,
                cantidad=item.cantidad,
                subtotal=item.subtotal,
            )
            for item in orden.items
        ]

        # 4. Guardar en BD usando total_calculado y descuento_aplicado
        orden_db = OrdenCompraDB(
            folio=orden.folio,
            cliente_id=cliente_db.id,
            descuento_pct=descuento_aplicado,
            fecha_creacion=orden.fecha_creacion,
            total_pagar=total_calculado,
            items=items_db,
            codigo_cupon=orden.codigo_cupon,
            tipo_envio=orden.tipo_envio,
            desglose_tarifas_json=json.dumps(desglose,ensure_ascii=False)
        )

        self.session.add(orden_db)
        self.session.commit()
        self.session.refresh(orden_db)
        return self._convertir_a_pydantic(orden_db)

    def cambiar_estado_orden(self, folio: str, nuevo_estado: str) -> OrdenCompra | None:
        stmt = select(OrdenCompraDB).where(
            OrdenCompraDB.folio == folio.strip().upper()
        )
        orden_db = self.session.exec(stmt).first()
        if not orden_db:
            return None

        GestorEstadoOrden.validar_transicion(orden_db.estado, nuevo_estado)

        if nuevo_estado == "CANCELADA":
            self.catalogo.reponer_stock(orden_db.items)

        orden_db.estado = nuevo_estado
        self.session.add(orden_db)
        self.session.commit()
        self.session.refresh(orden_db)
        return self._convertir_a_pydantic(orden_db)

    def obtener_por_folio(self, folio: str) -> OrdenCompra | None:
        stmt = select(OrdenCompraDB).where(
            OrdenCompraDB.folio == folio.strip().upper()
        )
        orden_db = self.session.exec(stmt).first()
        return self._convertir_a_pydantic(orden_db) if orden_db else None

    def eliminar_por_folio(self, folio: str) -> bool:
        stmt = select(OrdenCompraDB).where(
            OrdenCompraDB.folio == folio.strip().upper()
        )
        orden_db = self.session.exec(stmt).first()
        if not orden_db:
            return False
        self.session.delete(orden_db)
        self.session.commit()
        return True

    def filtrar_ordenes(
        self,
        id_cliente: str | None = None,
        monto_minimo: float | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[OrdenCompra]:
        stmt = select(OrdenCompraDB)
        if id_cliente:
            stmt = stmt.join(ClienteDB).where(
                ClienteDB.codigo_cliente == id_cliente.strip().upper()
            )
        if monto_minimo is not None:
            stmt = stmt.where(OrdenCompraDB.total_pagar >= monto_minimo)

        stmt = stmt.offset(skip).limit(limit)
        resultados = self.session.exec(stmt).all()
        return [self._convertir_a_pydantic(orden) for orden in resultados]

    def obtener_por_indice(self, index: int) -> OrdenCompra:
        if index < 0:
            raise IndexError("El índice no puede ser negativo")
        orden_db = self.session.exec(
            select(OrdenCompraDB).offset(index).limit(1)
        ).first()
        if not orden_db:
            raise IndexError("Índice fuera de rango")
        return self._convertir_a_pydantic(orden_db)