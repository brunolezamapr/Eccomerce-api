from sqlmodel import Session, select
from store.estados import GestorEstadoOrden
from store.modelos import (
    MetodoPago,
    OrdenCompraDB,
    PagoDB,
    PagoEfectivo,
    PagoTarjeta,
    PagoTransferencia,
)


class ServicioPagos:
    def __init__(self, session: Session):
        self.session = session

    def procesar_pago_orden(
        self, folio: str, datos_pago: MetodoPago, idempotency_key: str
    ) -> tuple[PagoDB, bool]:
        stmt = select(PagoDB).where(PagoDB.idempotency_key == idempotency_key)
        pago_existente = self.session.exec(stmt).first()
        if pago_existente:
            return (pago_existente, True)

        stmt_orden = select(OrdenCompraDB).where(
            OrdenCompraDB.folio == folio.strip().upper()
        )
        orden_db = self.session.exec(stmt_orden).first()
        if not orden_db:
            raise LookupError(f"Folio '{folio}' no encontrado")

        GestorEstadoOrden.validar_transicion(orden_db.estado, "PAGADA")

        if isinstance(datos_pago, PagoTarjeta):
            referencia = (
                f"CARD-****{datos_pago.ultimos_4_digitos}-{datos_pago.autorizacion_banco}"
            )
        elif isinstance(datos_pago, PagoTransferencia):
            referencia = (
                f"SPEI-{datos_pago.banco_origen.upper()}-{datos_pago.clave_rastreo}"
            )
        elif isinstance(datos_pago, PagoEfectivo):
            referencia = f"CASH-{datos_pago.sucursal_cobro.upper()}"
        else:
            raise ValueError("Método de pago no soportado.")

        pago_db = PagoDB(
            idempotency_key=idempotency_key,
            folio_orden=orden_db.folio,
            orden_id=orden_db.id,
            metodo=datos_pago.metodo,
            monto_cobrado=orden_db.total_pagar,
            referencia=referencia,
        )
        orden_db.estado = "PAGADA"
        self.session.add(pago_db)
        self.session.add(orden_db)
        self.session.commit()
        self.session.refresh(pago_db)

        return (pago_db, False)
