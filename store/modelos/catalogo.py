from pydantic  import (
    BaseModel,
    ConfigDict,
    Field,
    EmailStr,
    field_validator,
    computed_field,
    model_validator,
)

class Cliente(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    id_cliente: str = Field(pattern=r"^CLI-\d{4}$")
    nombre: str = Field(min_length=2, max_length=60)
    email: EmailStr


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
    version: int