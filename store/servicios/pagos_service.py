from sqlmodel import Session, select
from store.estados import GestorEstadoOrden
from store.modelos import (
    MetodoPago,
    OrdenCompraDB,
    PagoDB,
    PagoEfectivo,
    PagoTarjeta,
    PagoTransferencia,
    StripeIntentRead
)
from store.servicios import ServicioCatalogo
import stripe
from store.config import settings

stripe.api_key = settings.STRIPE_SECRET_KEY


class ServicioPagos:
    def __init__(self, session: Session):
        self.session = session
        self.catalogo = ServicioCatalogo(session)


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

    def reembolsar_orden(self,folio,motivo,idempotency_key):
        stmt = select(PagoDB).where(PagoDB.idempotency_key == idempotency_key)
        idempotency_db = self.session.exec(stmt).first()
        if idempotency_db:
            return (idempotency_db,True)

        folio_norm = folio.strip().upper()
        orden_folio = select(OrdenCompraDB).where(OrdenCompraDB.folio == folio_norm)
        orden_db = self.session.exec(orden_folio).first()
        if not orden_db:
            raise LookupError(f"La orden con el folio {folio} no existe")

        GestorEstadoOrden.validar_transicion(orden_db.estado,"REEMBOLSADA")

        reembolso_db = PagoDB(  
                idempotency_key=idempotency_key,
                folio_orden=orden_db.folio,
                orden_id=orden_db.id,
                metodo="reembolso",
                monto_cobrado=-abs(orden_db.total_pagar),
                referencia=f"REFUND-{orden_db.folio}-{motivo[:20].upper().replace(' ', '_')}" 

        )
        orden_db.estado = "REEMBOLSADA"
        self.catalogo.reponer_stock(orden_db.items)
        self.session.add(reembolso_db)
        self.session.add(orden_db)
        self.session.commit()
        self.session.refresh(reembolso_db)

        return (reembolso_db,False)

    def crear_intento_pago_stripe(self,folio:str,idempotency_key:str) -> dict:

        stmt = select(OrdenCompraDB).where(OrdenCompraDB.folio == folio.strip().upper())
        orden_db = self.session.exec(stmt).first()
        if not orden_db:
            raise LookupError("La orden no existe")

        GestorEstadoOrden.validar_transicion(orden_db.estado,"PAGADA")

        monto_centavos = int(round(orden_db.total_pagar * 100))

        payment = stripe.PaymentIntent.create(
            amount=monto_centavos,
            currency="mxn",
            metadata={"folio":orden_db.folio},
            idempotency_key=idempotency_key

        )

        return {"payment_intent_id":payment.id,
                "client_secret":payment.client_secret,
                "folio_orden":orden_db.folio,
                "monto_mxn":orden_db.total_pagar,
                "moneda":payment.currency}

    def confirmar_webhook_stripe(self,payload_bytes: bytes,signature_header:str) -> tuple[PagoDB | None,bool]:

        event = stripe.Webhook.construct_event(payload_bytes,signature_header,settings.STRIPE_WEBHOOK_SECRET)
        if event["type"] != "payment_intent.succeeded":
            return (None,False)
        else:
            intent = event["data"]["object"]
            payment_intent_id = intent["id"]
            metadata = intent.metadata or {}
            folio = metadata.get("folio") if isinstance(metadata, dict) else metadata.to_dict().get("folio")
            if not folio:
                return (None,False)
            idempotency_db = self.session.exec(select(PagoDB).where(PagoDB.idempotency_key == payment_intent_id)).first()
            if idempotency_db:
                return (idempotency_db,True)
            orden_db = self.session.exec(select(OrdenCompraDB).where(OrdenCompraDB.folio == folio.strip().upper())).first()
            if not orden_db:
                return (None,False)
            GestorEstadoOrden.validar_transicion(orden_db.estado,"PAGADA")
            pago_db = PagoDB(
                idempotency_key=payment_intent_id,
                folio_orden=folio,
                orden_id=orden_db.id,
                metodo="stripe",
                monto_cobrado=orden_db.total_pagar,
                referencia=payment_intent_id
            )
            orden_db.estado = "PAGADA"
            self.session.add(pago_db)
            self.session.add(orden_db)
            self.session.commit()
            self.session.refresh(pago_db)
            return (pago_db,False)

        
            
            
            
        



    

    
