from fastapi.testclient import TestClient

from tests.helpers import obtener_headers_auth


def test_websocket_notifica_cambio_estado_orden(client: TestClient):
    headers_admin = obtener_headers_auth(client, rol="ADMIN")

    # 1. Crear producto y orden
    client.post(
        "/productos",
        json={"sku": "WS-SKU-01", "nombre": "Teclado WS", "precio_unitario": 800.0, "stock_disponible": 5},
        headers=headers_admin,
    )
    payload_orden = {
        "folio": "ORD-WS-01",
        "cliente": {
            "id_cliente": "CLI-9001",
            "nombre": "Cliente WS",
            "email": "ws@ejemplo.com",
        },
        "items": [{"sku": "WS-SKU-01", "precio_unitario": 800.0, "cantidad": 1}],
    }
    res_orden = client.post("/ordenes", json=payload_orden)
    assert res_orden.status_code == 201

    # 2. Abrir canal WebSocket y disparar el cambio de estado
    with client.websocket_connect("/ws/ordenes") as ws:
        res_patch = client.patch(
            "/ordenes/ORD-WS-01/estado",
            json={"nuevo_estado": "PAGADA"},
            headers=headers_admin,
        )
        assert res_patch.status_code == 200

        evento = ws.receive_json()
        assert evento["evento"] == "ESTADO_ACTUALIZADO"
        assert evento["folio"] == "ORD-WS-01"
        assert evento["nuevo_estado"] == "PAGADA"