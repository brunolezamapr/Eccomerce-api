"""
tests/test_api.py - Suite de pruebas de integración para la API E-commerce v6.0
(SQLModel + SQLite + Inventario + Máquina de Estados + Pagos Idempotentes + JWT/RBAC + Auditoría).
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from store.api import app
from store.database import get_session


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


def _obtener_headers_auth(
    client: TestClient,
    email: str = "admin@ecommerce.com",
    password: str = "AdminPass123",
    rol: str = "ADMIN",
) -> dict[str, str]:
    """Registra un usuario (si no existe), inicia sesión y retorna el header Authorization Bearer."""
    client.post(
        "/auth/registro",
        json={"email": email, "password": password, "rol": rol},
    )
    res_login = client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )
    assert res_login.status_code == 200
    token = res_login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _registrar_producto_base(
    client: TestClient,
    headers_admin: dict[str, str],
    sku: str = "GPU-RTX-4070",
    nombre: str = "Tarjeta Gráfica RTX 4070",
    precio: float = 600.0,
    stock: int = 50,
):
    """Helper para poblar el catálogo usando credenciales de ADMIN."""
    return client.post(
        "/productos",
        headers=headers_admin,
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
    headers_admin = _obtener_headers_auth(client)
    _registrar_producto_base(client, headers_admin, sku="GPU-RTX-4070", precio=1000.0, stock=10)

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
    headers_admin = _obtener_headers_auth(client)
    _registrar_producto_base(client, headers_admin)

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
    headers_admin = _obtener_headers_auth(client)
    _registrar_producto_base(client, headers_admin, stock=100)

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
    headers_admin = _obtener_headers_auth(client)
    _registrar_producto_base(client, headers_admin)
    client.post("/ordenes", json=_payload_orden_valida(folio="ORD-DEL-01"))

    res_del = client.delete("/ordenes/ORD-DEL-01", headers=headers_admin)
    assert res_del.status_code == 204

    res_get = client.get("/ordenes/ORD-DEL-01")
    assert res_get.status_code == 404


def test_auditoria_metricas_seguridad_jwt_y_calculo(client: TestClient):
    headers_admin = _obtener_headers_auth(client)
    _registrar_producto_base(client, headers_admin)

    client.post(
        "/ordenes",
        json=_payload_orden_valida(folio="ORD-M1", precio=1000.0, descuento_pct=0.0),
    )
    client.post(
        "/ordenes",
        json=_payload_orden_valida(folio="ORD-M2", precio=500.0, descuento_pct=0.0),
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


def test_descuento_stock_y_bloqueo_por_stock_insuficiente(client: TestClient):
    headers_admin = _obtener_headers_auth(client)
    _registrar_producto_base(
        client, headers_admin, sku="SSD-NVME-1TB", nombre="SSD 1TB", precio=120.0, stock=2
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
    headers_admin = _obtener_headers_auth(client)
    _registrar_producto_base(
        client, headers_admin, sku="MON-4K", nombre="Monitor 4K", precio=400.0, stock=5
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


def test_pagos_polimorficos_tarjeta_transferencia_efectivo(client: TestClient):
    headers_admin = _obtener_headers_auth(client)
    _registrar_producto_base(client, headers_admin, sku="LAP-PRO", precio=1000.0, stock=10)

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
        headers={**headers_admin, "Idempotency-Key": "key-cash-003"},
        json={
            "metodo": "efectivo",
            "sucursal_cobro": "centro",
        },
    )
    assert res_efectivo.status_code == 201
    assert res_efectivo.json()["referencia"] == "CASH-CENTRO"


def test_idempotencia_en_pagos_evita_doble_cobro(client: TestClient):
    headers_admin = _obtener_headers_auth(client)
    _registrar_producto_base(client, headers_admin, sku="KEY-MEC", precio=600.0, stock=5)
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
    headers_admin = _obtener_headers_auth(client)
    _registrar_producto_base(client, headers_admin, sku="MOU-PRO", precio=550.0, stock=5)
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


# =====================================================================
# PRUEBAS v6.0: AUTENTICACIÓN JWT, ROLES RBAC Y AUDITORÍA EN BACKGROUND
# =====================================================================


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
    headers_admin = _obtener_headers_auth(client, email="jefe@ecommerce.com", rol="ADMIN")
    headers_operador = _obtener_headers_auth(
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
    _registrar_producto_base(client, headers_admin, sku="RAM-32GB", precio=700.0, stock=10)

    client.post(
        "/ordenes",
        json=_payload_orden_valida(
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


def test_auditoria_background_registra_usuario_en_pagos_y_estados(client: TestClient):
    headers_admin = _obtener_headers_auth(client, email="auditor@ecommerce.com", rol="ADMIN")
    headers_cajero = _obtener_headers_auth(
        client, email="cajero.turno1@ecommerce.com", rol="OPERADOR"
    )

    _registrar_producto_base(client, headers_admin, sku="CPU-RYZEN9", precio=800.0, stock=10)
    client.post(
        "/ordenes",
        json=_payload_orden_valida(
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