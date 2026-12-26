from fastapi import APIRouter, Depends, HTTPException, status
from store.dependencies import get_gestor
from store.modelos import CuponCreate, CuponRead, UsuarioDB
from store.seguridad import requerir_roles
from store.servicios import GestorOrdenes

router = APIRouter(prefix="/cupones", tags=["Cupones"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=CuponRead)
def crear_cupon(
    datos: CuponCreate,
    gestor: GestorOrdenes = Depends(get_gestor),
    usuario: UsuarioDB = Depends(requerir_roles("ADMIN")),
):
    try:
        return gestor.crear_cupon(datos)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))


@router.get("", response_model=list[CuponRead])
def listar_cupones(
    gestor: GestorOrdenes = Depends(get_gestor),
    usuario: UsuarioDB = Depends(requerir_roles("ADMIN", "OPERADOR")),
):
    return gestor.listar_cupones()