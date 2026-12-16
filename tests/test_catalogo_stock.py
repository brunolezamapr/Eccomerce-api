"""
tests/test_catalogo_stock.py - Pruebas de control atómico de stock y máquina de estados POO.
"""

from fastapi.testclient import TestClient
from tests.helpers import (
    obtener_headers_auth,
    payload_orden_valida,
    registrar_producto_base,
)


def test_descuento_stock_y_bloqueo_por_stock_insuficiente(client: TestClient):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(
        client, headers_admin, sku="SSD-NVME-1TB", nombre="SSD 1TB", precio=120.0, stock=2
    )

    res_ok = client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-STK-1",
            sku="SSD-NVME-1TB",
            precio=120.0,
            cantidad=2,
            descuento_pct=0.0,
        ),
    )
    assert res_ok.status_code == 201

    productos = client.get("/productos").json()
    assert productos[0]["stock_disponible"] == 0

    res_fail = client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-STK-2",
            sku="SSD-NVME-1TB",
            precio=120.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )
    assert res_fail.status_code == 409
    assert "Stock insuficiente" in res_fail.json()["detail"]


def test_maquina_estados_y_reposicion_stock_al_cancelar(client: TestClient):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(
        client, headers_admin, sku="MON-4K", nombre="Monitor 4K", precio=400.0, stock=5
    )

    client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-EST-01",
            sku="MON-4K",
            precio=400.0,
            cantidad=3,
            descuento_pct=0.0,
        ),
    )
    assert client.get("/productos").json()[0]["stock_disponible"] == 2

    res_pagada = client.patch(
        "/ordenes/ORD-EST-01/estado",
        headers=headers_admin,
        json={"nuevo_estado": "PAGADA"},
    )
    assert res_pagada.status_code == 200
    assert res_pagada.json()["estado"] == "PAGADA"

    res_invalida = client.patch(
        "/ordenes/ORD-EST-01/estado",
        headers=headers_admin,
        json={"nuevo_estado": "ENTREGADA"},
    )
    assert res_invalida.status_code == 409

    res_cancelada = client.patch(
        "/ordenes/ORD-EST-01/estado",
        headers=headers_admin,
        json={"nuevo_estado": "CANCELADA"},
    )
    assert res_cancelada.status_code == 200
    assert res_cancelada.json()["estado"] == "CANCELADA"
    assert client.get("/productos").json()[0]["stock_disponible"] == 5

    res_terminal = client.patch(
        "/ordenes/ORD-EST-01/estado",
        headers=headers_admin,
        json={"nuevo_estado": "PAGADA"},
    )
    assert res_terminal.status_code == 409