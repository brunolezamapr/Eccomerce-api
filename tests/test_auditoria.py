"""
tests/test_auditoria.py - Pruebas de métricas financieras y bitácora de auditoría asíncrona.
"""

from fastapi.testclient import TestClient
from tests.helpers import (
    obtener_headers_auth,
    payload_orden_valida,
    registrar_producto_base,
)


def test_auditoria_metricas_seguridad_jwt_y_calculo(client: TestClient):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(client, headers_admin)

    client.post(
        "/ordenes",
        json=payload_orden_valida(folio="ORD-M1", precio=1000.0, descuento_pct=0.0),
    )
    client.post(
        "/ordenes",
        json=payload_orden_valida(folio="ORD-M2", precio=500.0, descuento_pct=0.0),
    )

    # Sin token Bearer -> 401 Unauthorized
    res_sin_token = client.get("/auditoria/metricas")
    assert res_sin_token.status_code == 401

    # Con token de ADMIN -> 200 OK
    res_con_token = client.get("/auditoria/metricas", headers=headers_admin)
    assert res_con_token.status_code == 200
    metricas = res_con_token.json()
    assert metricas["total_ordenes_validas"] == 2
    assert metricas["ingresos_totales"] == 1500.0


def test_auditoria_background_registra_usuario_en_pagos_y_estados(client: TestClient):
    headers_admin = obtener_headers_auth(client, email="auditor@ecommerce.com", rol="ADMIN")
    headers_cajero = obtener_headers_auth(
        client, email="cajero.turno1@ecommerce.com", rol="OPERADOR"
    )

    registrar_producto_base(client, headers_admin, sku="CPU-RYZEN9", precio=800.0, stock=10)
    client.post(
        "/ordenes",
        json=payload_orden_valida(
            folio="ORD-AUD-01",
            sku="CPU-RYZEN9",
            precio=800.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )

    # 1. El cajero cobra la orden -> dispara BackgroundTasks (PAGO_REGISTRADO)
    res_pago = client.post(
        "/ordenes/ORD-AUD-01/pagar",
        headers={**headers_cajero, "Idempotency-Key": "key-auditoria-001"},
        json={"metodo": "efectivo", "sucursal_cobro": "matriz"},
    )
    assert res_pago.status_code == 201

    # 2. El admin actualiza el estado a ENVIADA -> dispara BackgroundTasks (ESTADO_ACTUALIZADO)
    res_envio = client.patch(
        "/ordenes/ORD-AUD-01/estado",
        headers=headers_admin,
        json={"nuevo_estado": "ENVIADA"},
    )
    assert res_envio.status_code == 200

    # 3. Consultar bitácora de auditoría con credenciales de ADMIN
    res_logs = client.get("/auditoria/logs", headers=headers_admin)
    assert res_logs.status_code == 200
    logs = res_logs.json()

    assert len(logs) == 2
    acciones_por_usuario = {(log["accion"], log["usuario_email"]) for log in logs}
    assert ("PAGO_REGISTRADO", "cajero.turno1@ecommerce.com") in acciones_por_usuario
    assert ("ESTADO_ACTUALIZADO", "auditor@ecommerce.com") in acciones_por_usuario