from sqlmodel import Session,select
from store.modelos import UsuarioDB,UsuarioCreate
from store.seguridad import verificar_password,hashear_password

class ServicioAuth:

    def __init__(self,session:Session):
        self.session = session


    def registrar_usuario(self,datos:UsuarioCreate) -> UsuarioDB:
         email_norm = datos.email.strip().lower()
         stmt = select(UsuarioDB).where(UsuarioDB.email == email_norm)
         existente = self.session.exec(stmt).first()
         if existente is not None:
             raise ValueError("El usuario ya existe")

         usuario_db = UsuarioDB(email=email_norm,hashed_password=hashear_password(datos.password),rol=datos.rol)
         self.session.add(usuario_db)
         self.session.commit()
         self.session.refresh(usuario_db)
         return usuario_db

    def autenticar_usuario(self,email:str,password:str) -> UsuarioDB | None:
        stmt = select(UsuarioDB).where(UsuarioDB.email == email.strip().lower())
        usuario = self.session.exec(stmt).first()
        if not usuario or not verificar_password(password,usuario.hashed_password):
            return None

        return usuario
