from fastapi import status,APIRouter,HTTPException,Request,Depends,Header,BackgroundTasks
from store.modelos import UsuarioDB,StripeIntentRead
from store.seguridad import requerir_roles
from store.dependencies import get_gestor
import stripe
from store.servicios import GestorOrdenes,registrar_evento_auditoria_bg
from store.cache import invalidar_cache

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])

CLAVE_METRICAS = "auditoria:metricas"

@router.post("/stripe")
async def webhook_stripe(request:Request,background_tasks:BackgroundTasks,
                         gestor: GestorOrdenes = Depends(get_gestor)):
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")
    if not sig_header:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST)
    try:
        pago_db,replayed = gestor.confirmar_webhook_stripe(payload,sig_header)
    except stripe.SignatureVerificationError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST)

    if pago_db is not None and not replayed:
        background_tasks.add_task(registrar_evento_auditoria_bg,usuario_email="stripe@webhook",
                                  accion="PAGO_STRIPE_CONFIRMADO",
                                  entidad="OrdenCompra",
                                  entidad_id=pago_db.folio_orden,
                                  detalle="Pago confirmado",
                                  db_engine=gestor.session.get_bind())
        invalidar_cache(CLAVE_METRICAS)
    return {"status":"ok"}