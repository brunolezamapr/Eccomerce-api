from sqlmodel import Session, func, select
from store.database import engine as default_engine
from store.modelos import AuditLogDB, OrdenCompraDB


class ServicioAuditoria:
    def __init__(self, session: Session):
        self.session = session

    def listar_auditoria(self, limit: int = 50) -> list[AuditLogDB]:
        return list(
            self.session.exec(
                select(AuditLogDB).order_by(AuditLogDB.id.desc()).limit(limit)
            ).all()
        )

    @property
    def total_ordenes_validas(self) -> int:
        return self.session.exec(select(func.count(OrdenCompraDB.id))).one()

    @property
    def ingresos_totales(self) -> float:
        return (
            self.session.exec(select(func.sum(OrdenCompraDB.total_pagar))).one()
            or 0.0
        )


def registrar_evento_auditoria_bg(
    usuario_email: str,
    accion: str,
    entidad: str,
    entidad_id: str,
    detalle: str,
    db_engine=default_engine,
) -> None:
    """Ejecuta el guardado de auditoría en segundo plano con su propia sesión."""
    with Session(db_engine) as session:
        log = AuditLogDB(
            usuario_email=usuario_email,
            accion=accion,
            entidad=entidad,
            entidad_id=entidad_id,
            detalle=detalle,
        )
        session.add(log)
        session.commit()

