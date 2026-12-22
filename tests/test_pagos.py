"""
tests/test_pagos.py - Pruebas de cobros polimórficos (tarjeta/SPEI/efectivo) e idempotencia.
"""

from fastapi.testclient import TestClient
from tests.helpers import (
    obtener_headers_auth,
    payload_orden_valida,
    registrar_producto_base,
)
from unittest.mock import patch,MagicMock
from sqlmodel import Session, select

def test_pagos_polimorficos_tarjeta_transferencia_efectivo(client: TestClient):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(client, headers_admin, sku="LAP-PRO", precio=1000.0, stock=10)

    # 1. Pago con Tarjeta
    client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-P1",
            sku="LAP-PRO",
            precio=1000.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )
    res_tarjeta = client.post(
        "/ordenes/ORD-P1/pagar",
        headers={**headers_admin, "Idempotency-Key": "key-tarjeta-001"},
        json={
            "metodo": "tarjeta",
            "ultimos_4_digitos": "4242",
            "autorizacion_banco": "AUTH9988",
        },
    )
    assert res_tarjeta.status_code == 201
    assert res_tarjeta.json()["referencia"] == "CARD-****4242-AUTH9988"
    assert client.get("/ordenes/ORD-P1").json()["estado"] == "PAGADA"

    # 2. Pago con Transferencia SPEI
    client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-P2",
            sku="LAP-PRO",
            precio=1000.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )
    res_spei = client.post(
        "/ordenes/ORD-P2/pagar",
        headers={**headers_admin, "Idempotency-Key": "key-spei-002"},
        json={
            "metodo": "transferencia",
            "clave_rastreo": "SPEI12345678",
            "banco_origen": "bbva",
        },
    )
    assert res_spei.status_code == 201
    assert res_spei.json()["referencia"] == "SPEI-BBVA-SPEI12345678"

    # 3. Pago en Efectivo
    client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-P3",
            sku="LAP-PRO",
            precio=1000.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )
    res_efectivo = client.post(
        "/ordenes/ORD-P3/pagar",
        headers={**headers_admin, "Idempotency-Key": "key-cash-003"},
        json={
            "metodo": "efectivo",
            "sucursal_cobro": "centro",
        },
    )
    assert res_efectivo.status_code == 201
    assert res_efectivo.json()["referencia"] == "CASH-CENTRO"


def test_idempotencia_en_pagos_evita_doble_cobro(client: TestClient):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(client, headers_admin, sku="KEY-MEC", precio=600.0, stock=5)
    client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-IDEMP-01",
            sku="KEY-MEC",
            precio=600.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )

    payload_pago = {
        "metodo": "tarjeta",
        "ultimos_4_digitos": "1111",
        "autorizacion_banco": "AUTH1111",
    }

    res_1 = client.post(
        "/ordenes/ORD-IDEMP-01/pagar",
        headers={**headers_admin, "Idempotency-Key": "llave-unica-9999"},
        json=payload_pago,
    )
    assert res_1.status_code == 201
    assert "X-Idempotency-Replayed" not in res_1.headers

    res_2 = client.post(
        "/ordenes/ORD-IDEMP-01/pagar",
        headers={**headers_admin, "Idempotency-Key": "llave-unica-9999"},
        json=payload_pago,
    )
    assert res_2.status_code == 200
    assert res_2.headers["X-Idempotency-Replayed"] == "true"
    assert res_2.json()["id"] == res_1.json()["id"]


def test_pagar_orden_cancelada_o_ya_pagada_con_otra_llave_retorna_409(client: TestClient):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(client, headers_admin, sku="MOU-PRO", precio=550.0, stock=5)
    client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-CONF-01",
            sku="MOU-PRO",
            precio=550.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )

    client.post(
        "/ordenes/ORD-CONF-01/pagar",
        headers={**headers_admin, "Idempotency-Key": "llave-inicial-01"},
        json={"metodo": "efectivo", "sucursal_cobro": "norte"},
    )

    res_dup = client.post(
        "/ordenes/ORD-CONF-01/pagar",
        headers={**headers_admin, "Idempotency-Key": "llave-distinta-02"},
        json={"metodo": "efectivo", "sucursal_cobro": "norte"},
    )
    assert res_dup.status_code == 409


def test_reembolso_repone_stock_y_bloquea_operador(client: TestClient):
    headers_admin = obtener_headers_auth(client, email="admin.ref@ecommerce.com", rol="ADMIN")
    headers_op = obtener_headers_auth(client, email="op.ref@ecommerce.com", rol="OPERADOR")

    registrar_producto_base(client, headers_admin, sku="AUR-PRO", precio=500.0, stock=5)
    client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-REF-01", sku="AUR-PRO", precio=500.0, cantidad=2, descuento_pct=0.0
        ),
    )
    assert client.get("/productos").json()[0]["stock_disponible"] == 3

    # Pagar primero
    client.post(
        "/ordenes/ORD-REF-01/pagar",
        headers={**headers_op, "Idempotency-Key": "pago-ref-0001"},
        json={"metodo": "efectivo", "sucursal_cobro": "centro"},
    )

    # OPERADOR no puede reembolsar -> 403
    res_op = client.post(
        "/ordenes/ORD-REF-01/reembolsar",
        headers={**headers_op, "Idempotency-Key": "refund-op-0001"},
        json={"motivo": "Cliente cambió de opinión"},
    )
    assert res_op.status_code == 403

    # ADMIN sí puede reembolsar -> 201 y stock vuelve a 5
    res_ok = client.post(
        "/ordenes/ORD-REF-01/reembolsar",
        headers={**headers_admin, "Idempotency-Key": "refund-admin-0001"},
        json={"motivo": "Producto defectuoso"},
    )
    assert res_ok.status_code == 201
    assert res_ok.json()["monto_cobrado"] == -1000.0
    assert client.get("/ordenes/ORD-REF-01").json()["estado"] == "REEMBOLSADA"
    assert client.get("/productos").json()[0]["stock_disponible"] == 5

    # Replay idempotente -> 200
    res_replay = client.post(
        "/ordenes/ORD-REF-01/reembolsar",
        headers={**headers_admin, "Idempotency-Key": "refund-admin-0001"},
        json={"motivo": "Producto defectuoso"},
    )
    assert res_replay.status_code == 200
    assert res_replay.headers["X-Idempotency-Replayed"] == "true"