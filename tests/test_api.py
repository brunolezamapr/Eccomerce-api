"""
tests/test_api.py - Suite de pruebas de integración para la API E-commerce v5.0
(SQLModel + SQLite + Control de Inventario + Máquina de Estados + Pagos Idempotentes).
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from store.api import app
from store.database import get_session
from store.seguridad import API_KEY_SECRETA


@pytest.fixture(name="session")
def session_fixture():
    """Crea una base de datos SQLite en memoria limpia para cada test."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture(name="client")
def client_fixture(session: Session):
    """Inyecta la sesión de prueba en FastAPI y limpia los overrides al finalizar."""
    def get_session_override():
        return session

    app.dependency_overrides[get_session] = get_session_override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _registrar_producto_base(
    client: TestClient,
    sku: str = "GPU-RTX-4070",
    nombre: str = "Tarjeta Gráfica RTX 4070",
    precio: float = 600.0,
    stock: int = 50,
):
    """Helper para poblar el catálogo antes de crear órdenes."""
    return client.post(
        "/productos",
        json={
            "sku": sku,
            "nombre": nombre,
            "precio_unitario": precio,
            "stock_disponible": stock,
        },
    )


def _payload_orden_valida(
    folio: str = "ORD-2026-001",
    id_cliente: str = "CLI-1001",
    sku: str = "gpu-rtx-4070",
    precio: float = 600.0,
    cantidad: int = 1,
    descuento_pct: float = 10.0,
) -> dict:
    """Helper para construir payloads válidos de OrdenCompra."""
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


def test_crear_y_obtener_orden_exitosa(client: TestClient):
    _registrar_producto_base(client, sku="GPU-RTX-4070", precio=1000.0, stock=10)

    payload = _payload_orden_valida(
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
    _registrar_producto_base(client)

    payload = _payload_orden_valida(folio="ORD-DUP-01")
    res_1 = client.post("/ordenes", json=payload)
    assert res_1.status_code == 201

    res_2 = client.post("/ordenes", json=payload)
    assert res_2.status_code == 409
    assert "ORD-DUP-01" in res_2.json()["detail"]


def test_validacion_descuento_monto_menor_a_500_retorna_422(client: TestClient):
    payload = _payload_orden_valida(
        folio="ORD-ERR-01", precio=200.0, cantidad=1, descuento_pct=10.0
    )
    res = client.post("/ordenes", json=payload)
    assert res.status_code == 422


def test_multiples_ordenes_mismo_cliente_y_filtros(client: TestClient):
    _registrar_producto_base(client, stock=100)

    client.post(
        "/ordenes",
        json=_payload_orden_valida(
            folio="ORD-A1", id_cliente="CLI-2002", precio=300.0, descuento_pct=0.0
        ),
    )
    client.post(
        "/ordenes",
        json=_payload_orden_valida(
            folio="ORD-A2", id_cliente="CLI-2002", precio=1500.0, descuento_pct=0.0
        ),
    )
    client.post(
        "/ordenes",
        json=_payload_orden_valida(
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
    _registrar_producto_base(client)
    client.post("/ordenes", json=_payload_orden_valida(folio="ORD-DEL-01"))

    res_del = client.delete("/ordenes/ORD-DEL-01")
    assert res_del.status_code == 204

    res_get = client.get("/ordenes/ORD-DEL-01")
    assert res_get.status_code == 404


def test_auditoria_metricas_seguridad_y_calculo(client: TestClient):
    _registrar_producto_base(client)

    client.post(
        "/ordenes",
        json=_payload_orden_valida(folio="ORD-M1", precio=1000.0, descuento_pct=0.0),
    )
    client.post(
        "/ordenes",
        json=_payload_orden_valida(folio="ORD-M2", precio=500.0, descuento_pct=0.0),
    )

    res_sin_key = client.get("/auditoria/metricas")
    assert res_sin_key.status_code == 403

    res_con_key = client.get(
        "/auditoria/metricas",
        headers={"X-API-Key": API_KEY_SECRETA},
    )
    assert res_con_key.status_code == 200
    metricas = res_con_key.json()
    assert metricas["total_ordenes_validas"] == 2
    assert metricas["ingresos_totales"] == 1500.0


def test_descuento_stock_y_bloqueo_por_stock_insuficiente(client: TestClient):
    _registrar_producto_base(
        client, sku="SSD-NVME-1TB", nombre="SSD 1TB", precio=120.0, stock=2
    )

    res_ok = client.post(
        "/ordenes",
        json=_payload_orden_valida(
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
        json=_payload_orden_valida(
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
    _registrar_producto_base(
        client, sku="MON-4K", nombre="Monitor 4K", precio=400.0, stock=5
    )

    client.post(
        "/ordenes",
        json=_payload_orden_valida(
            folio="ORD-EST-01",
            sku="MON-4K",
            precio=400.0,
            cantidad=3,
            descuento_pct=0.0,
        ),
    )
    assert client.get("/productos").json()[0]["stock_disponible"] == 2

    res_pagada = client.patch(
        "/ordenes/ORD-EST-01/estado", json={"nuevo_estado": "PAGADA"}
    )
    assert res_pagada.status_code == 200
    assert res_pagada.json()["estado"] == "PAGADA"

    res_invalida = client.patch(
        "/ordenes/ORD-EST-01/estado", json={"nuevo_estado": "ENTREGADA"}
    )
    assert res_invalida.status_code == 409

    res_cancelada = client.patch(
        "/ordenes/ORD-EST-01/estado", json={"nuevo_estado": "CANCELADA"}
    )
    assert res_cancelada.status_code == 200
    assert res_cancelada.json()["estado"] == "CANCELADA"
    assert client.get("/productos").json()[0]["stock_disponible"] == 5

    res_terminal = client.patch(
        "/ordenes/ORD-EST-01/estado", json={"nuevo_estado": "PAGADA"}
    )
    assert res_terminal.status_code == 409


def test_pagos_polimorficos_tarjeta_transferencia_efectivo(client: TestClient):
    _registrar_producto_base(client, sku="LAP-PRO", precio=1000.0, stock=10)

    # 1. Pago con Tarjeta
    client.post(
        "/ordenes",
        json=_payload_orden_valida(
            folio="ORD-P1",
            sku="LAP-PRO",
            precio=1000.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )
    res_tarjeta = client.post(
        "/ordenes/ORD-P1/pagar",
        headers={"Idempotency-Key": "key-tarjeta-001"},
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
        json=_payload_orden_valida(
            folio="ORD-P2",
            sku="LAP-PRO",
            precio=1000.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )
    res_spei = client.post(
        "/ordenes/ORD-P2/pagar",
        headers={"Idempotency-Key": "key-spei-002"},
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
        json=_payload_orden_valida(
            folio="ORD-P3",
            sku="LAP-PRO",
            precio=1000.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )
    res_efectivo = client.post(
        "/ordenes/ORD-P3/pagar",
        headers={"Idempotency-Key": "key-cash-003"},
        json={
            "metodo": "efectivo",
            "sucursal_cobro": "centro",
        },
    )
    assert res_efectivo.status_code == 201
    assert res_efectivo.json()["referencia"] == "CASH-CENTRO"


def test_idempotencia_en_pagos_evita_doble_cobro(client: TestClient):
    _registrar_producto_base(client, sku="KEY-MEC", precio=600.0, stock=5)
    client.post(
        "/ordenes",
        json=_payload_orden_valida(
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

    # Primera petición -> 201 Created
    res_1 = client.post(
        "/ordenes/ORD-IDEMP-01/pagar",
        headers={"Idempotency-Key": "llave-unica-9999"},
        json=payload_pago,
    )
    assert res_1.status_code == 201
    assert "X-Idempotency-Replayed" not in res_1.headers

    # Reintento con la MISMA llave -> 200 OK y header X-Idempotency-Replayed
    res_2 = client.post(
        "/ordenes/ORD-IDEMP-01/pagar",
        headers={"Idempotency-Key": "llave-unica-9999"},
        json=payload_pago,
    )
    assert res_2.status_code == 200
    assert res_2.headers["X-Idempotency-Replayed"] == "true"
    assert res_2.json()["id"] == res_1.json()["id"]


def test_pagar_orden_cancelada_o_ya_pagada_con_otra_llave_retorna_409(client: TestClient):
    _registrar_producto_base(client, sku="MOU-PRO", precio=550.0, stock=5)
    client.post(
        "/ordenes",
        json=_payload_orden_valida(
            folio="ORD-CONF-01",
            sku="MOU-PRO",
            precio=550.0,
            cantidad=1,
            descuento_pct=0.0,
        ),
    )

    # Pagar con llave 1 -> OK
    client.post(
        "/ordenes/ORD-CONF-01/pagar",
        headers={"Idempotency-Key": "llave-inicial-01"},
        json={"metodo": "efectivo", "sucursal_cobro": "norte"},
    )

    # Intentar pagar la misma orden ya PAGADA con una llave distinta -> 409 Conflict
    res_dup = client.post(
        "/ordenes/ORD-CONF-01/pagar",
        headers={"Idempotency-Key": "llave-distinta-02"},
        json={"metodo": "efectivo", "sucursal_cobro": "norte"},
    )
    assert res_dup.status_code == 409