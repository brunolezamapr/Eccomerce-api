"""
tests/test_observabilidad_seguridad.py - Pruebas para Correlation ID (X-Request-ID),
métricas Prometheus (/metrics) y Rate Limiting (429 Too Many Requests) en /auth/login.
"""

from fastapi.testclient import TestClient

from store.rate_limit import limiter


def test_headers_observabilidad_y_propagacion_request_id(client: TestClient):
    # 1. Sin enviar X-Request-ID -> la API genera uno automáticamente
    res_auto = client.get("/health")
    assert res_auto.status_code == 200
    assert "x-request-id" in res_auto.headers
    assert len(res_auto.headers["x-request-id"]) > 10
    assert "x-process-time-ms" in res_auto.headers

    # 2. Enviando un X-Request-ID -> la API lo reutiliza en la respuesta
    id_personalizado = "req-test-ecommerce-001"
    res_custom = client.get("/health", headers={"X-Request-ID": id_personalizado})
    assert res_custom.status_code == 200
    assert res_custom.headers["x-request-id"] == id_personalizado


def test_endpoint_metricas_prometheus(client: TestClient):
    res = client.get("/metrics")
    assert res.status_code == 200
    assert "http_requests_total" in res.text or "http_request_duration" in res.text


def test_rate_limit_login_devuelve_429(client: TestClient):
    # Reactivamos y limpiamos el limitador solo para este test
    limiter.enabled = True
    limiter.reset()

    try:
        for i in range(5):
            res = client.post(
                "/auth/login",
                json={"email": f"bot{i}@ejemplo.com", "password": "wrong"},
            )
            # Los primeros 5 intentos pasan el rate limit y fallan por credenciales (401)
            assert res.status_code == 401

        # El 6.º intento en menos de un minuto debe ser bloqueado (429)
        res_bloqueado = client.post(
            "/auth/login",
            json={"email": "bot6@ejemplo.com", "password": "wrong"},
        )
        assert res_bloqueado.status_code == 429
    finally:
        # Lo dejamos apagado y limpio para no afectar otros tests
        limiter.reset()
        limiter.enabled = False