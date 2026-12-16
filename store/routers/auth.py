from fastapi import APIRouter,Depends,HTTPException,status,FastAPI
from store.modelos import UsuarioCreate,UsuarioRead,LoginRequest,TokenResponse
from store.procesador import GestorOrdenes
from store.dependencies import get_gestor
from store.seguridad import crear_access_token

app = FastAPI()
router = APIRouter(prefix="/auth",tags=["Autenticacion"])

@router.post("/registro",status_code=201,response_model=UsuarioRead)
def registrar_usuario(datos:UsuarioCreate,gestor:GestorOrdenes = Depends(get_gestor)):
    try: 
        return gestor.registrar_usuario(datos)
    except ValueError as e:
        raise HTTPException(409,str(e))

@router.post("/login", response_model=TokenResponse)
def login(credenciales: LoginRequest, gestor: GestorOrdenes = Depends(get_gestor)):
    usuario = gestor.autenticar_usuario(credenciales.email, credenciales.password)
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas",
        )
    token = crear_access_token({"sub": usuario.email, "rol": usuario.rol})
    return TokenResponse(access_token=token, rol=usuario.rol)
