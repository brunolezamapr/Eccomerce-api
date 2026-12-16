
from fastapi import APIRouter,Depends,HTTPException,status
from store.modelos import ProductoRead,ProductoCreate,UsuarioDB
from store.dependencies import get_gestor
from store.seguridad import requerir_roles
from store.procesador import GestorOrdenes

router = APIRouter(prefix="/productos",tags=["Catalogo de Productos"])

@router.post("",status_code=status.HTTP_201_CREATED,response_model=ProductoRead)
def registrar_producto(producto:ProductoCreate,
                       gestor:GestorOrdenes = Depends(get_gestor),
                       usuario:UsuarioDB = Depends(requerir_roles("ADMIN"))):
    try: 
        return gestor.registrar_producto(producto)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail=str(e))


@router.get("",response_model=list[ProductoRead])
def listar_productos(gestor:GestorOrdenes = Depends(get_gestor)):
    return gestor.listar_productos()

