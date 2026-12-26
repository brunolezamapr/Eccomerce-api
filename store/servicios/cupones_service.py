from sqlmodel import Session,select
from store.modelos.tablas_db import CuponDB
from store.modelos.cupones import CuponCreate
from datetime import datetime,timezone

class ServicioCupones:
    def __init__(self, session: Session):
        self.session = session

    def crear_cupon(self, datos: CuponCreate) -> CuponDB:
        stmt = select(CuponDB).where(CuponDB.codigo == datos.codigo)
        if self.session.exec(stmt).first():
            raise ValueError(f"El cupón '{datos.codigo}' ya existe.")

        fecha_exp = datos.fecha_expiracion
        if fecha_exp.tzinfo is None:
            fecha_exp = fecha_exp.replace(tzinfo=timezone.utc)

        cupon_db = CuponDB(
            codigo=datos.codigo,
            porcentaje=datos.porcentaje,
            monto_minimo_compra=datos.monto_minimo_compra,
            usos_maximos=datos.usos_maximos,
            fecha_expiracion=fecha_exp,
        )
        self.session.add(cupon_db)
        self.session.commit()
        self.session.refresh(cupon_db)
        return cupon_db

    def listar_cupones(self) -> list[CuponDB]:
        return list(self.session.exec(select(CuponDB)).all())

    def validar_y_consumir_cupon(self, codigo: str, subtotal_bruto: float) -> float:
        codigo_norm = codigo.strip().upper()
        stmt = select(CuponDB).where(CuponDB.codigo == codigo_norm)
        cupon = self.session.exec(stmt).first()

        if not cupon or not cupon.activo:
            raise ValueError(f"El cupón '{codigo_norm}' no existe o está inactivo.")

        fecha_exp = cupon.fecha_expiracion
        if fecha_exp.tzinfo is None:
            fecha_exp = fecha_exp.replace(tzinfo=timezone.utc)

        if fecha_exp < datetime.now(timezone.utc):
            raise ValueError(f"El cupón '{codigo_norm}' ha expirado.")

        if cupon.usos_actuales >= cupon.usos_maximos:
            raise ValueError(f"El cupón '{codigo_norm}' ya agotó sus usos máximos.")

        if subtotal_bruto < cupon.monto_minimo_compra:
            raise ValueError(
                f"El cupón '{codigo_norm}' requiere una compra mínima de "
                f"${cupon.monto_minimo_compra:.2f} (subtotal actual: ${subtotal_bruto:.2f})."
            )

        # Sin commit() aquí para mantener la atomicidad junto con la orden
        cupon.usos_actuales += 1
        self.session.add(cupon)
        return cupon.porcentaje