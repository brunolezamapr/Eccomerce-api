from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    EmailStr,
    field_validator,
    computed_field,
    model_validator,
)
from typing import Literal
from datetime import datetime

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



class LoginRequest(BaseModel):
    email: str
    password: str

class TokenResponse(BaseModel):
    access_token : str
    token_type: str = "bearer"
    refresh_token: str
    rol: str

class RefreshTokenRequest(BaseModel):
    refresh_token: str

class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    usuario_email: str
    accion: str
    entidad: str
    entidad_id: str
    detalle: str
    creado_en: datetime

