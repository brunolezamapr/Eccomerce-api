"""
tests/test_pagos_stripe.py - Pruebas unitarias/integración de Stripe con mocks.
"""

from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from store.modelos import AuditLogDB, PagoDB
from tests.helpers import (
    obtener_headers_auth,
    payload_orden_valida,
    registrar_producto_base,
)


def _crear_mock_payment_intent(intent_id: str, folio: str) -> MagicMock:
    """Simula un objeto PaymentIntent de stripe-python (con acceso [] y .to_dict())."""
    mock_intent = MagicMock()
    data_dict = {
        "id": intent_id,
        "metadata": {"folio": folio},
    }
    mock_intent.__getitem__.side_effect = lambda key: data_dict[key]
    mock_intent.to_dict.return_value = data_dict
    mock_intent.metadata = {"folio": folio}
    return mock_intent


def test_crear_stripe_intent_exitoso(client: TestClient):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(
        client, headers_admin, sku="GPU-RTX-4070", precio=1000.0, stock=10
    )

    payload = payload_orden_valida(
        folio="ORD-STR-01", precio=1000.0, cantidad=2, descuento_pct=10.0
    )
    res_orden = client.post("/ordenes", json=payload)
    assert res_orden.status_code == 201
    total_pagar = res_orden.json()["total_pagar"]

    mock_intent = MagicMock()
    mock_intent.id = "pi_test_123456"
    mock_intent.client_secret = "pi_test_123456_secret_abc"
    mock_intent.currency = "mxn"

    with patch("stripe.PaymentIntent.create", return_value=mock_intent) as mock_create:
        res = client.post(
            "/ordenes/ORD-STR-01/stripe-intent",
            headers={**headers_admin, "Idempotency-Key": "idem-stripe-001"},
        )

    assert res.status_code == 201
    data = res.json()
    assert data["payment_intent_id"] == "pi_test_123456"
    assert data["client_secret"] == "pi_test_123456_secret_abc"
    assert data["folio_orden"] == "ORD-STR-01"
    assert data["monto_mxn"] == total_pagar
    assert data["moneda"] == "mxn"

    mock_create.assert_called_once()
    kwargs = mock_create.call_args.kwargs
    assert kwargs["amount"] == int(round(total_pagar * 100))
    assert kwargs["currency"] == "mxn"
    assert kwargs["metadata"] == {"folio": "ORD-STR-01"}
    assert kwargs["idempotency_key"] == "idem-stripe-001"


def test_webhook_stripe_confirma_pago_y_es_idempotente(
    client: TestClient, session: Session
):
    headers_admin = obtener_headers_auth(client)
    registrar_producto_base(
        client, headers_admin, sku="GPU-RTX-4070", precio=1000.0, stock=10
    )
    res_orden = client.post(
        "/ordenes", json=payload_orden_valida(folio="ORD-WH-01", precio=1000.0)
    )
    assert res_orden.status_code == 201

    mock_intent = _crear_mock_payment_intent("pi_webhook_999", "ORD-WH-01")
    evento_simulado = {
        "type": "payment_intent.succeeded",
        "data": {"object": mock_intent},
    }

    with patch("stripe.Webhook.construct_event", return_value=evento_simulado):
        # 1. Primer webhook: confirma el pago y pasa la orden a PAGADA
        res_1 = client.post(
            "/webhooks/stripe",
            content=b"{}",
            headers={"Stripe-Signature": "t=123,v1=fake"},
        )
        assert res_1.status_code == 200
        assert res_1.json() == {"status": "ok"}

        res_get = client.get("/ordenes/ORD-WH-01")
        assert res_get.status_code == 200
        assert res_get.json()["estado"] == "PAGADA"

        # 2. Replay del mismo webhook: idempotente, no duplica cobro ni falla
        res_2 = client.post(
            "/webhooks/stripe",
            content=b"{}",
            headers={"Stripe-Signature": "t=123,v1=fake"},
        )
        assert res_2.status_code == 200
        assert res_2.json() == {"status": "ok"}

    pagos = session.exec(
        select(PagoDB).where(PagoDB.idempotency_key == "pi_webhook_999")
    ).all()
    assert len(pagos) == 1
    assert pagos[0].metodo == "stripe"
    assert pagos[0].folio_orden == "ORD-WH-01"

    logs = session.exec(
        select(AuditLogDB).where(
            AuditLogDB.accion == "PAGO_STRIPE_CONFIRMADO",
            AuditLogDB.entidad_id == "ORD-WH-01",
        )
    ).all()
    assert len(logs) == 1


def test_webhook_stripe_sin_firma_retorna_400(client: TestClient):
    res = client.post("/webhooks/stripe", content=b"{}")
    assert res.status_code == 400