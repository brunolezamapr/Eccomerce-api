"""
tests/test_catalogo_stock.py - Pruebas de control atómico de stock y máquina de estados POO.
"""

from fastapi.testclient import TestClient
from tests.helpers import (
    obtener_headers_auth,
    payload_orden_valida,
    registrar_producto_base,
)
from store.servicios.catalogo_service import ServicioCatalogo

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

from sqlmodel import Session, select
from store.modelos import ItemOrden, ProductoDB
from store.servicios.catalogo_service import ServicioCatalogo


def test_bloqueo_optimista_incrementa_version_y_bloquea_conflicto(
    client: TestClient, session: Session
):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(
        client,
        headers_admin,
        sku="GPU-OPT-01",
        nombre="GPU Optimistic Test",
        precio=1000.0,
        stock=2,
    )

    # 1. Confirmar estado inicial: stock=2 y version=1
    producto_inicial = session.exec(
        select(ProductoDB).where(ProductoDB.sku == "GPU-OPT-01")
    ).first()
    assert producto_inicial is not None
    assert producto_inicial.stock_disponible == 2
    assert producto_inicial.version == 1

    # 2. Crear una orden válida por 1 unidad -> stock baja a 1 y version sube a 2
    res_ok = client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-OPT-01",
            sku="GPU-OPT-01",
            precio=1000.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )
    assert res_ok.status_code == 201

    session.expire_all()
    producto_actualizado = session.exec(
        select(ProductoDB).where(ProductoDB.sku == "GPU-OPT-01")
    ).first()
    assert producto_actualizado.stock_disponible == 1
    assert producto_actualizado.version == 2

    # 3. Simular conflicto: otra petición que intentó descontar usando una version obsoleta (version=1)
    from sqlalchemy import update

    resultado = session.exec(
        update(ProductoDB)
        .where(
            ProductoDB.id == producto_actualizado.id,
            ProductoDB.version == 1,  # Versión vieja (ya no coincide con 2)
            ProductoDB.stock_disponible >= 1,
        )
        .values(
            stock_disponible=ProductoDB.stock_disponible - 1,
            version=2,
        )
    )
    assert resultado.rowcount == 0  # Bloqueado por bloqueo optimista

    # Verificar que el stock NO se modificó y sigue en 1
    session.expire_all()
    producto_final = session.exec(
        select(ProductoDB).where(ProductoDB.sku == "GPU-OPT-01")
    ).first()
    assert producto_final.stock_disponible == 1
    assert producto_final.version == 2