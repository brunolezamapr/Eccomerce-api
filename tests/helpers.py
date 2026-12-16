"""
tests/helpers.py - Funciones auxiliares reutilizables para construir payloads y tokens JWT.
"""

from fastapi.testclient import TestClient


def obtener_headers_auth(
    client: TestClient,
    email: str = "admin@ecommerce.com",
    password: str = "AdminPass123",
    rol: str = "ADMIN",
) -> dict[str, str]:
    """Registra un usuario (si no existe), inicia sesión y retorna el header Authorization Bearer."""
    client.post(
        "/auth/registro",
        json={"email": email, "password": password, "rol": rol},
    )
    res_login = client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )
    assert res_login.status_code == 200
    token = res_login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def registrar_producto_base(
    client: TestClient,
    headers_admin: dict[str, str],
    sku: str = "GPU-RTX-4070",
    nombre: str = "Tarjeta Gráfica RTX 4070",
    precio: float = 600.0,
    stock: int = 50,
):
    """Registra un producto en el catálogo usando credenciales de ADMIN."""
    return client.post(
        "/productos",
        headers=headers_admin,
        json={
            "sku": sku,
            "nombre": nombre,
            "precio_unitario": precio,
            "stock_disponible": stock,
        },
    )


def payload_orden_valida(
    folio: str = "ORD-2026-001",
    id_cliente: str = "CLI-1001",
    sku: str = "gpu-rtx-4070",
    precio: float = 600.0,
    cantidad: int = 1,
    descuento_pct: float = 10.0,
) -> dict:
    """Construye un payload JSON válido para crear una OrdenCompra."""
    return {
        "folio": folio,
        "cliente": {
            "id_cliente": id_cliente,
            "nombre": "Bruno Lezama",
            "email": "bruno@ejemplo.com",
        },
        "items": [
            {
                "sku": sku,
                "precio_unitario": precio,
                "cantidad": cantidad,
            }
        ],
        "descuento_pct": descuento_pct,
    }