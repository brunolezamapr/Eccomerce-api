from sqlmodel import Field,SQLModel
from datetime import datetime,timezone
from pydantic import BaseModel,Field,ConfigDict,field_validator



class CuponCreate(BaseModel):
    codigo: str = Field(min_length=3, max_length=30)
    porcentaje: float = Field(gt=0.0, le=50.0)
    monto_minimo_compra: float = Field(default=0.0, ge=0.0)
    usos_maximos: int = Field(default=100, ge=1)
    fecha_expiracion: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @field_validator("codigo")
    @classmethod
    def normalizar_codigo(cls, value: str) -> str:
        return value.strip().upper()


class CuponRead(CuponCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    usos_actuales: int
    activo: bool