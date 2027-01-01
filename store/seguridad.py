
from datetime import datetime,timezone,timedelta
from fastapi.security import APIKeyHeader
from pwdlib import PasswordHash
import jwt
from fastapi.security import HTTPAuthorizationCredentials,HTTPBearer
from fastapi import Depends,HTTPException,status
from sqlmodel import Session,select
from store.database import get_session
from store.modelos import UsuarioDB
import hashlib
api_key_header = APIKeyHeader(name="X-API-KEY",auto_error=False)
import uuid
SECRET_KEY = "clave-super-secreta-ecommerce-jwt-v6"

ALGORITHM = "HS256"

ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 7

password_hasher = PasswordHash.recommended()
bearer_scheme = HTTPBearer()

def hashear_token(token:str) -> str:
    return hashlib.sha256(token).hexdigest()

def hashear_password(password: str) -> str:

    return password_hasher.hash(password)

def verificar_password(password_plano: str, hashed_password:str) -> bool:
    return password_hasher.verify(password_plano,hashed_password)

def crear_access_token(data:dict) -> str:
    to_encode = data.copy()
    to_encode["exp"] = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode["type"] = "access"
    return jwt.encode(to_encode,SECRET_KEY,algorithm=ALGORITHM)

def crear_refresh_token(data:dict) -> tuple[str,str,datetime]:
    jti = str(uuid.uuid4())
    expira_en = datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode = data.copy()
    to_encode["type"] = "refresh"
    to_encode["jti"] = jti
    to_encode["expira_en"] = expira_en
    return jwt.encode(to_encode,jti,expira_en)

def decodificar_refresh_token(token:str) -> dict:
    payload = jwt.decode(token,SECRET_KEY,ALGORITHM)
    type_token = payload.get("type")
    jti = payload.get("jti")
    sub = payload.get("sub")
    if type_token == "access" and jti and sub:
        return {"type_token": type_token,"jti":jti,"sub":sub}
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)

def obtener_usuario_actual(
    credencianles: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    session: Session = Depends(get_session),
) -> UsuarioDB:
    token = credencianles.credentials
    credenciales_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido o expirado",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str | None = payload.get("sub")
        type_token_valido: bool = payload.get("type") == "access"
        if not type_token_valido:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
        if not email:
            raise credenciales_error
    except jwt.InvalidTokenError:
        raise credenciales_error

    usuario = session.exec(
        select(UsuarioDB).where(UsuarioDB.email == email)
    ).first()
    if not usuario or not usuario.activo:
        raise credenciales_error
    return usuario



def requerir_roles(*roles_permitidos: str):
    def validador_rol(usuario: UsuarioDB = Depends(obtener_usuario_actual)) -> UsuarioDB:
        if usuario.rol not in roles_permitidos:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permisos insuficientes. Se requiere rol: {', '.join(roles_permitidos)}",
            )
        return usuario
    return validador_rol







