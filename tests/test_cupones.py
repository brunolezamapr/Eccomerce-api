from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from tests.helpers import (
    obtener_headers_auth,
    payload_orden_valida,
    registrar_producto_base,
)


def _crear_cupon(
    client: TestClient,
    headers: dict[str, str],
    codigo: str = "DESC10",
    porcentaje: float = 10.0,
    monto_minimo: float = 500.0,
    usos_maximos: int = 5,
    dias_expiracion: int = 7,
):
    fecha_exp = (datetime.now(timezone.utc) + timedelta(days=dias_expiracion)).isoformat()
    return client.post(
        "/cupones",
        headers=headers,
        json={
            "codigo": codigo,
            "porcentaje": porcentaje,
            "monto_minimo_compra": monto_minimo,
            "usos_maximos": usos_maximos,
            "fecha_expiracion": fecha_exp,
        },
    )


def test_rbac_crear_cupon(client: TestClient):
    headers_admin = obtener_headers_auth(client, rol="ADMIN")
    headers_op = obtener_headers_auth(
        client, email="op@ecommerce.com", password="OpPass123", rol="OPERADOR"
    )

    res_admin = _crear_cupon(client, headers_admin, codigo="  desc10 ")
    assert res_admin.status_code == 201
    assert res_admin.json()["codigo"] == "DESC10"

    res_op = _crear_cupon(client, headers_op, codigo="OP10")
    assert res_op.status_code == 403


def test_orden_aplica_cupon_y_suma_uso(client: TestClient):
    headers_admin = obtener_headers_auth(client, rol="ADMIN")
    registrar_producto_base(client, headers_admin, sku="GPU-RTX-4070", precio=600.0, stock=10)
    _crear_cupon(client, headers_admin, codigo="DESC20", porcentaje=20.0, monto_minimo=500.0)

    payload = payload_orden_valida(folio="ORD-CUP-001", precio=600.0, cantidad=1, descuento_pct=0.0)
    payload["codigo_cupon"] = "desc20"

    res = client.post("/ordenes", json=payload)
    assert res.status_code == 201
    assert res.json()["total_pagar"] == 480.0  # 600 - 20%

    cupones = client.get("/cupones", headers=headers_admin).json()
    assert cupones[0]["usos_actuales"] == 1


def test_cupon_expirado_o_monto_insuficiente(client: TestClient):
    headers_admin = obtener_headers_auth(client, rol="ADMIN")
    registrar_producto_base(client, headers_admin, sku="GPU-RTX-4070", precio=600.0, stock=10)
    _crear_cupon(client, headers_admin, codigo="VENCIDO", dias_expiracion=-1)
    _crear_cupon(client, headers_admin, codigo="MIN1000", monto_minimo=1000.0)

    payload_vencido = payload_orden_valida(folio="ORD-CUP-002", precio=600.0, descuento_pct=0.0)
    payload_vencido["codigo_cupon"] = "VENCIDO"
    assert client.post("/ordenes", json=payload_vencido).status_code == 409

    payload_minimo = payload_orden_valida(folio="ORD-CUP-003", precio=600.0, descuento_pct=0.0)
    payload_minimo["codigo_cupon"] = "MIN1000"
    assert client.post("/ordenes", json=payload_minimo).status_code == 409


def test_cupon_no_se_consume_si_falla_stock(client: TestClient):
    headers_admin = obtener_headers_auth(client, rol="ADMIN")
    registrar_producto_base(client, headers_admin, sku="GPU-RTX-4070", precio=600.0, stock=1)
    _crear_cupon(client, headers_admin, codigo="ATOMICO10", porcentaje=10.0, monto_minimo=500.0)

    payload = payload_orden_valida(folio="ORD-CUP-004", precio=600.0, cantidad=5, descuento_pct=0.0)
    payload["codigo_cupon"] = "ATOMICO10"

    res = client.post("/ordenes", json=payload)
    assert res.status_code == 409

    cupones = client.get("/cupones", headers=headers_admin).json()
    assert cupones[0]["usos_actuales"] == 0