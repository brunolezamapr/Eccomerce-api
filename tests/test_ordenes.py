"""
tests/test_ordenes.py - Pruebas del ciclo de vida CRUD, validaciones y filtros de órdenes.
"""

from fastapi.testclient import TestClient
from tests.helpers import (
    obtener_headers_auth,
    payload_orden_valida,
    registrar_producto_base,
)


def test_crear_y_obtener_orden_exitosa(client: TestClient):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(client, headers_admin, sku="GPU-RTX-4070", precio=1000.0, stock=10)

    payload = payload_orden_valida(
        folio="ORD-100", precio=1000.0, cantidad=2, descuento_pct=10.0
    )
    res_post = client.post("/ordenes", json=payload)

    assert res_post.status_code == 201
    data = res_post.json()
    assert data["folio"] == "ORD-100"
    assert data["estado"] == "PENDIENTE"
    assert data["items"][0]["sku"] == "GPU-RTX-4070"
    assert data["items"][0]["subtotal"] == 2000.0
    assert data["total_pagar"] == 1800.0

    res_get = client.get("/ordenes/ORD-100")
    assert res_get.status_code == 200
    assert res_get.json()["folio"] == "ORD-100"


def test_crear_orden_folio_duplicado_retorna_409(client: TestClient):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(client, headers_admin)

    payload = payload_orden_valida(folio="ORD-DUP-01")
    res_1 = client.post("/ordenes", json=payload)
    assert res_1.status_code == 201

    res_2 = client.post("/ordenes", json=payload)
    assert res_2.status_code == 409
    assert "ORD-DUP-01" in res_2.json()["detail"]


def test_validacion_descuento_monto_menor_a_500_retorna_422(client: TestClient):
    payload = payload_orden_valida(
        folio="ORD-ERR-01", precio=200.0, cantidad=1, descuento_pct=10.0
    )
    res = client.post("/ordenes", json=payload)
    assert res.status_code == 422


def test_multiples_ordenes_mismo_cliente_y_filtros(client: TestClient):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(client, headers_admin, stock=100)

    client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-A1", id_cliente="CLI-2002", precio=300.0, descuento_pct=0.0
        ),
    )
    client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-A2", id_cliente="CLI-2002", precio=1500.0, descuento_pct=0.0
        ),
    )
    client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-B1", id_cliente="CLI-3003", precio=2000.0, descuento_pct=0.0
        ),
    )

    res_cli = client.get("/ordenes", params={"id_cliente": "CLI-2002"})
    assert res_cli.status_code == 200
    assert len(res_cli.json()) == 2

    res_monto = client.get("/ordenes", params={"monto_minimo": 1000.0})
    assert res_monto.status_code == 200
    folios = [o["folio"] for o in res_monto.json()]
    assert set(folios) == {"ORD-A2", "ORD-B1"}


def test_eliminar_orden_y_404_posterior(client: TestClient):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(client, headers_admin)
    client.post("/ordenes", json=payload_orden_valida(folio="ORD-DEL-01"))

    res_del = client.delete("/ordenes/ORD-DEL-01", headers=headers_admin)
    assert res_del.status_code == 204

    res_get = client.get("/ordenes/ORD-DEL-01")
    assert res_get.status_code == 404