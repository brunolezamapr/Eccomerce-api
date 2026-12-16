"""
tests/test_auth_rbac.py - Pruebas de registro, login JWT y control de acceso por roles (RBAC).
"""

from fastapi.testclient import TestClient
from tests.helpers import (
    obtener_headers_auth,
    payload_orden_valida,
    registrar_producto_base,
)


def test_auth_registro_login_y_rechazo_credenciales_invalidas(client: TestClient):
    res_reg = client.post(
        "/auth/registro",
        json={
            "email": "operador1@ecommerce.com",
            "password": "PasswordSegura1",
            "rol": "OPERADOR",
        },
    )
    assert res_reg.status_code == 201
    assert res_reg.json()["email"] == "operador1@ecommerce.com"
    assert res_reg.json()["rol"] == "OPERADOR"
    assert "hashed_password" not in res_reg.json()

    # Registro duplicado -> 409 Conflict
    res_dup = client.post(
        "/auth/registro",
        json={
            "email": "operador1@ecommerce.com",
            "password": "PasswordSegura1",
            "rol": "OPERADOR",
        },
    )
    assert res_dup.status_code == 409

    # Login con contraseña errónea -> 401 Unauthorized
    res_bad = client.post(
        "/auth/login",
        json={"email": "operador1@ecommerce.com", "password": "ClaveIncorrecta"},
    )
    assert res_bad.status_code == 401

    # Login exitoso -> 200 OK + access_token
    res_ok = client.post(
        "/auth/login",
        json={"email": "operador1@ecommerce.com", "password": "PasswordSegura1"},
    )
    assert res_ok.status_code == 200
    data = res_ok.json()
    assert data["token_type"] == "bearer"
    assert data["rol"] == "OPERADOR"
    assert len(data["access_token"]) > 20


def test_rbac_operador_bloqueado_en_rutas_admin_pero_puede_cobrar(client: TestClient):
    headers_admin = obtener_headers_auth(client, email="jefe@ecommerce.com", rol="ADMIN")
    headers_operador = obtener_headers_auth(
        client, email="cajero@ecommerce.com", rol="OPERADOR"
    )

    # El OPERADOR no puede registrar productos (403 Forbidden)
    res_prod_op = client.post(
        "/productos",
        headers=headers_operador,
        json={
            "sku": "RAM-32GB",
            "nombre": "Memoria RAM 32GB",
            "precio_unitario": 700.0,
            "stock_disponible": 10,
        },
    )
    assert res_prod_op.status_code == 403

    # El ADMIN sí puede registrar productos
    registrar_producto_base(client, headers_admin, sku="RAM-32GB", precio=700.0, stock=10)

    client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-RBAC-01",
            sku="RAM-32GB",
            precio=700.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )

    # El OPERADOR SÍ puede procesar el pago de la orden (201 Created)
    res_pago = client.post(
        "/ordenes/ORD-RBAC-01/pagar",
        headers={**headers_operador, "Idempotency-Key": "key-rbac-operador-01"},
        json={"metodo": "efectivo", "sucursal_cobro": "sur"},
    )
    assert res_pago.status_code == 201

    # El OPERADOR NO puede eliminar órdenes ni leer logs de auditoría (403 Forbidden)
    assert (
        client.delete("/ordenes/ORD-RBAC-01", headers=headers_operador).status_code == 403
    )
    assert client.get("/auditoria/logs", headers=headers_operador).status_code == 403