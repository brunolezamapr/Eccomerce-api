from sqlmodel import SQLModel,Relationship
from sqlmodel import Field as SQLField
from typing import Optional,Literal
from datetime import datetime,timezone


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
    codigo_cupon: str | None = SQLField(default=None)
    tipo_envio: str = SQLField(default="estandar")
    desglose_tarifas_json: str = SQLField(default="[]")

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
    version: int = SQLField(default=1)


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

class CuponDB(SQLModel,table=True):

    id: int | None = SQLField(default=None,primary_key=True)
    codigo: str = SQLField(unique=True,index=True) #index: crea un indice en la base de datos para esa columna
    porcentaje: float 
    monto_minimo_compra: int = SQLField(default=0)
    usos_maximos: int  = SQLField(ge=100)
    usos_actuales: int = SQLField(default=0)
    fecha_expiracion: datetime = SQLField(default_factory=lambda: datetime.now(timezone.utc))
    activo: bool = SQLField(default=True)

class RefreshTokenDB(SQLModel,table=True):

    id: int | None = SQLField(default=None,primary_key=True)
    jti: str = SQLField(unique=True,index=True)
    usuario_id: str = SQLField(foreign_key="usuariodb.id")
    token_hash: str
    revocado: bool = SQLField(default=False)
    expira_en: datetime = SQLField(default_factory=lambda: datetime.now(timezone.utc))
