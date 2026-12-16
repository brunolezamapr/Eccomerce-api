from sqlmodel import Session, select, func,desc
from store.modelos import (
    OrdenCompra,
    Cliente,
    ItemOrden,
    OrdenCompraDB,
    ClienteDB,
    ItemOrdenDB,
    ProductoCreate,
    ProductoDB,
    PagoDB,
    MetodoPago,
    PagoEfectivo,
    PagoTarjeta,
    PagoTransferencia,
    UsuarioDB,
    UsuarioCreate,
    AuditLogDB
    
)
from store.estados import GestorEstadoOrden
from store.seguridad import hashear_password,verificar_password
from store.database import engine as default_engine 

class GestorOrdenes:
    def __init__(self, session: Session):
        self.session = session

    def _convertir_a_pydantic(self, orden_db: OrdenCompraDB) -> OrdenCompra:
        cliente = Cliente(
            id_cliente=orden_db.cliente.codigo_cliente,
            nombre=orden_db.cliente.nombre,
            email=orden_db.cliente.email,
        )

        items = [
            ItemOrden(
                sku=item.sku,
                precio_unitario=item.precio_unitario,
                cantidad=item.cantidad,
            )
            for item in orden_db.items
        ]

        return OrdenCompra(
            folio=orden_db.folio,
            cliente=cliente,
            items=items,
            descuento_pct=orden_db.descuento_pct or 0.0,
            fecha_creacion=orden_db.fecha_creacion,
            estado=orden_db.estado,
        )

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

    def listar_auditoria(self,limit: int = 50) -> list[AuditLogDB]:
        return list(self.session.exec(select(AuditLogDB).order_by(AuditLogDB.id.desc()).limit(limit)).all())
         
        

    def registrar_producto(self, datos: ProductoCreate) -> ProductoDB:
        stmt = select(ProductoDB).where(ProductoDB.sku == datos.sku)
        existente = self.session.exec(stmt).first()

        if existente is not None:
            raise ValueError(f"El producto con SKU '{datos.sku}' ya está registrado.")

        producto_db = ProductoDB(
            sku=datos.sku,
            nombre=datos.nombre,
            precio_unitario=datos.precio_unitario,
            stock_disponible=datos.stock_disponible,
        )
        self.session.add(producto_db)
        self.session.commit()
        self.session.refresh(producto_db)
        return producto_db

    def listar_productos(self) -> list[ProductoDB]:
        stmt = select(ProductoDB)
        return list(self.session.exec(stmt).all())

    def cambiar_estado_orden(self, folio: str, nuevo_estado: str) -> OrdenCompra | None:
        stmt = select(OrdenCompraDB).where(
            OrdenCompraDB.folio == folio.strip().upper()
        )
        orden_db = self.session.exec(stmt).first()
        if not orden_db:
            return None

        # Validar transición mediante la máquina de estados POO
        GestorEstadoOrden.validar_transicion(orden_db.estado, nuevo_estado)

        # Devolver stock al inventario si la orden se cancela
        if nuevo_estado == "CANCELADA":
            for item in orden_db.items:
                producto_db = self.session.exec(
                    select(ProductoDB).where(ProductoDB.sku == item.sku)
                ).first()
                if producto_db:
                    producto_db.stock_disponible += item.cantidad
                    self.session.add(producto_db)

        orden_db.estado = nuevo_estado
        self.session.add(orden_db)
        self.session.commit()
        self.session.refresh(orden_db)
        return self._convertir_a_pydantic(orden_db)

    def agregar_orden(self, orden: OrdenCompra) -> OrdenCompra:
        """Valida folio, cliente y stock disponible; persiste orden e ítems."""
        folio_existente = self.session.exec(
            select(OrdenCompraDB).where(OrdenCompraDB.folio == orden.folio)
        ).first()
        if folio_existente:
            raise ValueError(f"El folio '{orden.folio}' ya se encuentra registrado.")

        cliente_db = self.session.exec(
            select(ClienteDB).where(
                ClienteDB.codigo_cliente == orden.cliente.id_cliente
            )
        ).first()

        if not cliente_db:
            cliente_db = ClienteDB(
                nombre=orden.cliente.nombre,
                email=orden.cliente.email,
                codigo_cliente=orden.cliente.id_cliente,
            )
            self.session.add(cliente_db)
            self.session.flush()

        # Validar y descontar stock para TODOS los ítems de la orden
        for item in orden.items:
            producto_db = self.session.exec(
                select(ProductoDB).where(ProductoDB.sku == item.sku)
            ).first()

            if not producto_db:
                raise ValueError(f"El producto '{item.sku}' no existe en el catálogo.")
            if producto_db.stock_disponible < item.cantidad:
                raise ValueError(
                    f"Stock insuficiente para '{item.sku}' (disponible: {producto_db.stock_disponible})."
                )

            producto_db.stock_disponible -= item.cantidad
            self.session.add(producto_db)

        items_db = [
            ItemOrdenDB(
                sku=item.sku,
                precio_unitario=item.precio_unitario,
                cantidad=item.cantidad,
                subtotal=item.subtotal,
            )
            for item in orden.items
        ]

        orden_db = OrdenCompraDB(
            folio=orden.folio,
            cliente_id=cliente_db.id,
            descuento_pct=orden.descuento_pct,
            fecha_creacion=orden.fecha_creacion,
            total_pagar=orden.total_pagar,
            items=items_db,
        )

        self.session.add(orden_db)
        self.session.commit()
        self.session.refresh(orden_db)
        return self._convertir_a_pydantic(orden_db)

    def obtener_por_folio(self, folio: str) -> OrdenCompra | None:
        stmt = select(OrdenCompraDB).where(
            OrdenCompraDB.folio == folio.strip().upper()
        )
        orden_db = self.session.exec(stmt).first()
        if orden_db:
            return self._convertir_a_pydantic(orden_db)
        return None

    def eliminar_por_folio(self, folio: str) -> bool:
        stmt = select(OrdenCompraDB).where(
            OrdenCompraDB.folio == folio.strip().upper()
        )
        orden_db = self.session.exec(stmt).first()
        if not orden_db:
            return False
        self.session.delete(orden_db)
        self.session.commit()
        return True

    def filtrar_ordenes(
        self,
        id_cliente: str | None = None,
        monto_minimo: float | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[OrdenCompra]:
        stmt = select(OrdenCompraDB)
        if id_cliente:
            stmt = stmt.join(ClienteDB).where(
                ClienteDB.codigo_cliente == id_cliente.strip().upper()
            )

        if monto_minimo is not None:
            stmt = stmt.where(OrdenCompraDB.total_pagar >= monto_minimo)

        stmt = stmt.offset(skip).limit(limit)
        resultados = self.session.exec(stmt).all()
        return [self._convertir_a_pydantic(orden) for orden in resultados]

    def procesar_pago_orden(self,folio:str,datos_pago:MetodoPago,idempotency_key:str) -> tuple[PagoDB,bool]:
        stmt = select(PagoDB).where(PagoDB.idempotency_key == idempotency_key)
        pago_existente = self.session.exec(stmt).first()
        if pago_existente:
            return (pago_existente,True)

        stmt_orden = select(OrdenCompraDB).where(OrdenCompraDB.folio == folio.strip().upper())
        orden_db = self.session.exec(stmt_orden).first()
        if not orden_db:
            raise LookupError(f"Folio  '{folio} no encontrado'")
        GestorEstadoOrden.validar_transicion(orden_db.estado, "PAGADA")
        
        if isinstance(datos_pago,PagoTarjeta):
            referencia = f"CARD-****{datos_pago.ultimos_4_digitos}-{datos_pago.autorizacion_banco}"
        elif isinstance(datos_pago,PagoTransferencia):
           referencia = f"SPEI-{datos_pago.banco_origen.upper()}-{datos_pago.clave_rastreo}"
        elif isinstance(datos_pago,PagoEfectivo):
            referencia = f"CASH-{datos_pago.sucursal_cobro.upper()}"

        pago_db = PagoDB(idempotency_key=idempotency_key,
                         folio_orden=orden_db.folio,
                         orden_id=orden_db.id,
                         metodo=datos_pago.metodo,
                         monto_cobrado=orden_db.total_pagar,
                         referencia=referencia)
        orden_db.estado = "PAGADA"
        self.session.add(pago_db)
        self.session.add(orden_db)
        self.session.commit()
        self.session.refresh(pago_db)

        return (pago_db,False)
    
    @property
    def total_ordenes_validas(self):
        return self.session.exec(select(func.count(OrdenCompraDB.id))).one()

    @property
    def ingresos_totales(self) -> float:
        return (
            self.session.exec(select(func.sum(OrdenCompraDB.total_pagar))).one()
            or 0.0
        )

    

    def __len__(self) -> int:
        return self.total_ordenes_validas

    def __getitem__(self, index: int) -> OrdenCompra:
        if index < 0:
            raise IndexError("El indice no puede ser negativo")
        orden_db = self.session.exec(
            select(OrdenCompraDB).offset(index).limit(1)
        ).first()
        if not orden_db:
            raise IndexError("Indice fuera de rango")
        return self._convertir_a_pydantic(orden_db)


def registrar_evento_auditoria_bg(
        usuario_email: str,
        accion: str,
        entidad: str,
        entidad_id: str,
        detalle: str,
        db_engine=default_engine
) -> None:

    with Session(db_engine) as session:
        log = AuditLogDB(
            usuario_email=usuario_email,
            accion=accion,
            entidad=entidad,
            entidad_id=entidad_id,
            detalle=detalle
        )
        session.add(log)
        session.commit()