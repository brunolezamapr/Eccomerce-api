
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    EmailStr,
    field_validator,
    computed_field,
    model_validator,
)
from typing import Literal,Annotated
from datetime import datetime


class PagoTarjeta(BaseModel):
    metodo: Literal["tarjeta"] = "tarjeta"
    ultimos_4_digitos: str = Field(pattern=r"^\d{4}$")
    autorizacion_banco: str = Field(min_length=4)

class PagoTransferencia(BaseModel):
    metodo: Literal["transferencia"] = "transferencia"
    clave_rastreo: str = Field(min_length=8)
    banco_origen: str = Field(min_length=2)

class PagoEfectivo(BaseModel):
    metodo: Literal["efectivo"] = "efectivo"
    sucursal_cobro: str = Field(min_length=3)

MetodoPago = Annotated[
    PagoTarjeta | PagoTransferencia | PagoEfectivo,
    Field(discriminator="metodo")
]

class PagoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    folio_orden: str
    idempotency_key: str
    metodo: str
    monto_cobrado: float
    referencia: str
    fecha_pago: datetime

class StripeIntentRead(BaseModel):

    payment_intent_id: str
    client_secret: str
    folio_orden: str
    monto_mxn: float
    moneda: str = "mxn"

    

