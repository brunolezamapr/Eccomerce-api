from datetime import datetime,timezone
from typing import Optional,Literal,Annotated
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    EmailStr,
    field_validator,
    computed_field,
    model_validator,
)
from sqlmodel import Field as SQLField, SQLModel, Relationship


class Cliente(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    id_cliente: str = Field(pattern=r"^CLI-\d{4}$")
    nombre: str = Field(min_length=2, max_length=60)
    email: EmailStr

class PagoTarjeta(BaseModel):
    metodo: Literal["tarjeta"] = "tarjeta"
    ultimos_4_digitos: str = Field(pattern=r"^\d{4}$")
    autorizacion_banco: str = Field(min_length=4)

class UsuarioCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    rol: Literal["ADMIN","OPERADOR"] = "OPERADOR"


class UsuarioRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr 
    rol: str
    activo: bool

class PagoTransferencia(BaseModel):
    metodo: Literal["transferencia"] = "transferencia"
    clave_rastreo: str = Field(min_length=8)
    banco_origen: str = Field(min_length=2)

class PagoEfectivo(BaseModel):
    metodo: Literal["efectivo"] = "efectivo"
    sucursal_cobro: str = Field(min_length=3)

class LoginRequest(BaseModel):
    email: str
    password: str

class TokenResponse(BaseModel):
    access_token : str
    token_type: str = "bearer"
    rol: str

class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    usuario_email: str
    accion: str
    entidad: str
    entidad_id: str
    detalle: str
    creado_en: datetime

class PagoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    folio_orden: str
    idempotency_key: str
    metodo: str
    monto_cobrado: float
    referencia: str
    fecha_pago: datetime

MetodoPago = Annotated[
    PagoTarjeta | PagoTransferencia | PagoEfectivo,
    Field(discriminator="metodo")
]

class ItemOrden(BaseModel):
    model_config = ConfigDict(frozen=True)

    sku: str = Field(min_length=3)
    precio_unitario: float = Field(gt=0.0)
    cantidad: int = Field(ge=1, le=100)

    @field_validator("sku")
    @classmethod
    def sku_normalizado(cls, value: str) -> str:
        return value.strip().upper()

    @computed_field
    @property
    def subtotal(self) -> float:
        return round(self.precio_unitario * self.cantidad, 2)


class OrdenCompra(BaseModel):
    model_config = ConfigDict(frozen=True)

    folio: str
    cliente: Cliente
    items: list[ItemOrden] = Field(min_length=1)
    descuento_pct: float = Field(default=0.0, ge=0.0, le=50.0)
    fecha_creacion: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    estado: str = "PENDIENTE"
    @model_validator(mode="after")
    def validar_descuento_minimo(self) -> "OrdenCompra":
        subtotal_bruto = sum(item.subtotal for item in self.items)
        if subtotal_bruto < 500.0 and self.descuento_pct > 0.0:
            raise ValueError(
                f"No se permite descuento ({self.descuento_pct}%) en órdenes menores a $500.00 "
                f"(subtotal actual: ${subtotal_bruto:.2f})."
            )
        return self

    @computed_field
    @property
    def total_pagar(self) -> float:
        subtotal_bruto = sum(item.subtotal for item in self.items)
        return round(subtotal_bruto * (1 - self.descuento_pct / 100), 2)

class ProductoCreate(BaseModel):
    sku: str = Field(min_length=3)
    nombre: str = Field(min_length=2)
    precio_unitario: float = Field(gt=0.0)
    stock_disponible: int = Field(ge=0)

    @field_validator("sku")
    @classmethod
    def sku_normalizado(cls,value:str) -> str:
        return value.strip().upper()

class ProductoRead(ProductoCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int



class OrdenEstadoPatch(BaseModel):
    nuevo_estado: Literal["PENDIENTE","PAGADA","ENVIADA","ENTREGADA","CANCELADA"]

class ClienteDB(SQLModel, table=True):
    id: int | None = SQLField(default=None, primary_key=True)
    nombre: str
    email: str
    codigo_cliente: str = SQLField(unique=True, index=True)
    ordenes: list["OrdenCompraDB"] = Relationship(back_populates="cliente")


class OrdenCompraDB(SQLModel, table=True):
    id: int | None = SQLField(default=None, primary_key=True)
    folio: str = SQLField(unique=True, index=True)
    cliente_id: int = SQLField(default=None, foreign_key="clientedb.id")
    cliente: Optional["ClienteDB"] = Relationship(back_populates="ordenes")
    descuento_pct: float | None
    fecha_creacion: datetime
    total_pagar: float
    items: list["ItemOrdenDB"] = Relationship(
        back_populates="orden", cascade_delete=True
    )
    estado: str = SQLField(default="PENDIENTE",index=True)


class ItemOrdenDB(SQLModel, table=True):
    id: int | None = SQLField(default=None, primary_key=True)
    sku: str
    precio_unitario: float
    cantidad: int
    subtotal: float
    orden_id: int = SQLField(foreign_key="ordencompradb.id")
    orden: Optional["OrdenCompraDB"] = Relationship(back_populates="items")


class ProductoDB(SQLModel,table=True):

    id: int  = SQLField(default=None,primary_key=True)
    sku: str  = SQLField(unique=True,index=True)
    nombre: str  
    precio_unitario: float
    stock_disponible: int 


class PagoDB(SQLModel,table=True):

    id: int | None = SQLField(default=None,primary_key=True)
    idempotency_key: str = SQLField(unique=True,index=True)
    folio_orden: str = SQLField(index=True)
    orden_id: int = SQLField(foreign_key="ordencompradb.id")
    metodo: str
    monto_cobrado: float
    referencia: str
    fecha_pago: datetime = SQLField(default_factory=lambda: datetime.now(timezone.utc))
    
class UsuarioDB(SQLModel,table=True):

    id: int | None = SQLField(default=None,primary_key=True)
    email: str = SQLField(unique=True,index=True)
    hashed_password: str
    rol: str = SQLField(default="OPERADOR")
    activo: bool = SQLField(default=True)

class AuditLogDB(SQLModel,table=True):
    id: int | None = SQLField(default=None,primary_key=True)
    usuario_email: str = SQLField(index=True)
    accion: str
    entidad: str
    entidad_id: str
    detalle: str
    creado_en: datetime = SQLField(default_factory=lambda: datetime.now(timezone.utc))
