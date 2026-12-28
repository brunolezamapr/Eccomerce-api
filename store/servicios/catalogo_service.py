from sqlmodel import Session, select
from store.modelos import ItemOrden, ItemOrdenDB, ProductoCreate, ProductoDB
from sqlalchemy import update

class ServicioCatalogo:
    def __init__(self, session: Session):
        self.session = session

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
        return list(self.session.exec(select(ProductoDB)).all())

    def descontar_stock(self, items: list[ItemOrden]) -> None:
        """Valida existencia y disponibilidad de todos los ítems y descuenta el inventario."""
        for item in items:
            producto_db = self.session.exec(
                select(ProductoDB).where(ProductoDB.sku == item.sku)
            ).first()

            if not producto_db:
                raise ValueError(f"El producto '{item.sku}' no existe en el catálogo.")
            if producto_db.stock_disponible < item.cantidad:
                raise ValueError(
                    f"Stock insuficiente para '{item.sku}' (disponible: {producto_db.stock_disponible})."
                )
            
            version_actual = producto_db.version
            stmt = update(ProductoDB).where(ProductoDB.id == producto_db.id).where(ProductoDB.version == version_actual).where(ProductoDB.stock_disponible >= item.cantidad).values(stock_disponible=ProductoDB.stock_disponible - item.cantidad,version=version_actual + 1)
            resultado = self.session.exec(stmt)
            if resultado.rowcount == 0:
                raise ValueError("Otra petición modifico el mismo producto")

    def reponer_stock(self, items: list[ItemOrdenDB]) -> None:
        """Devuelve al inventario las cantidades de los ítems de una orden cancelada."""
        for item in items:
            producto_db = self.session.exec(
                select(ProductoDB).where(ProductoDB.sku == item.sku)
            ).first()
            if producto_db:
                version_actual = producto_db.version
                stmt = update(ProductoDB).where(ProductoDB.id == producto_db.id).where(ProductoDB.version == version_actual).values(stock_disponible=ProductoDB.stock_disponible + item.cantidad,version=version_actual + 1)
                resultado = self.session.exec(stmt)
                if resultado.rowcount == 0:
                    raise ValueError("Otra petición modifico el mismo producto")