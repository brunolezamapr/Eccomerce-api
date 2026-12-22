# 🛒 API E-Commerce — Órdenes, Pagos y Webhooks con Stripe

API RESTful modular construida con **FastAPI**, **Pydantic v2**, **SQLModel**, **PostgreSQL** y **Stripe**, diseñada para la gestión de órdenes de compra, control de inventario, autenticación JWT/RBAC y procesamiento de pagos idempotentes con webhooks.

## 🛠️ Stack Tecnológico

* **Python 3.13+**
* **FastAPI** (`APIRouter`, `Depends`, `BackgroundTasks`, `lifespan`, Middleware HTTP)
* **Pydantic v2** (`frozen=True`, `@field_validator`, `@model_validator`, `@computed_field`, uniones discriminadas)
* **SQLModel & PostgreSQL 17** (migraciones gestionadas con **Alembic**)
* **Stripe API (`stripe-python`) & Stripe CLI** (`PaymentIntent`, verificación de firma HMAC `Stripe-Signature`, idempotencia)
* **Docker & Docker Compose** (orquestación de `db`, `api` y `stripe`)
* **Pytest & TestClient** (`unittest.mock` para pruebas sin conexión a internet)

## 📂 Estructura del Proyecto

```text
ecommerce_project/
├── alembic/                 # Migraciones de base de datos
├── store/
│   ├── __init__.py
│   ├── api.py               # Ensamblador principal (FastAPI, middleware, routers)
│   ├── config.py            # Configuración centralizada y variables de entorno
│   ├── database.py          # Motor SQLModel y sesiones de PostgreSQL/SQLite
│   ├── dependencies.py      # Dependencia compartida get_gestor()
│   ├── estados.py           # Máquina de estados (GestorEstadoOrden)
│   ├── middleware.py        # Medición de latencia (X-Process-Time-Ms)
│   ├── seguridad.py         # JWT y control de acceso por roles (RBAC)
│   ├── modelos/             # Esquemas Pydantic v2 y tablas SQLModel por dominio
│   │   ├── __init__.py
│   │   ├── catalogo.py
│   │   ├── ordenes.py
│   │   ├── pagos.py
│   │   ├── seguridad.py
│   │   └── tablas_db.py
│   ├── routers/             # Endpoints divididos con APIRouter
│   │   ├── __init__.py
│   │   ├── auditoria.py
│   │   ├── auth.py
│   │   ├── health.py
│   │   ├── ordenes.py
│   │   ├── productos.py
│   │   └── webhooks.py
│   └── servicios/           # Lógica de negocio por dominio
│       ├── __init__.py
│       ├── auditoria_service.py
│       ├── auth_service.py
│       ├── catalogo_service.py
│       ├── ordenes_service.py
│       └── pagos_service.py
├── tests/
│   ├── conftest.py
│   ├── helpers.py
│   ├── test_api.py
│   └── test_pagos_stripe.py # Tests unitarios/integración de Stripe con mocks
├── .env.example
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── README.md

## 🔐 Variables de Entorno (`.env`)

Crea un archivo `.env` en la raíz del proyecto tomando como base `.env.example`:

```env
DATABASE_URL=postgresql+psycopg://usuario:password@db:5432/ecommerce
POSTGRES_USER=usuario
POSTGRES_PASSWORD=password
POSTGRES_DB=ecommerce
SECRET_KEY=tu_clave_secreta_jwt
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
```

> **Nota:** Nunca subas tu archivo `.env` real a GitHub.

## 🐳 Ejecución con Docker Compose

1. Levanta los servicios (`db`, `api` y `stripe`):
   ```bash
   docker compose up --build
   ```
2. Consulta el *webhook signing secret* (`whsec_...`) que imprime el contenedor de Stripe:
   ```bash
   docker compose logs -f stripe
   ```
   Si el valor `whsec_...` cambió, actualízalo en tu `.env` y reinicia solo la API:
   ```bash
   docker compose up -d api
   ```
3. Documentación interactiva (Swagger UI): `http://localhost:8000/docs`

### Probar Webhooks de Stripe en Local

En otra terminal, dispara un evento simulado con Stripe CLI:

```bash
stripe trigger payment_intent.succeeded
```

En los logs del contenedor `stripe` deberías ver:

```text
<-- [200] POST http://api:8000/webhooks/stripe
```

## 🔌 Principales Endpoints

| Método | Ruta | Descripción |
| :--- | :--- | :--- |
| `POST` | `/auth/registro` | Registra un nuevo usuario |
| `POST` | `/auth/login` | Inicia sesión y devuelve un token JWT |
| `POST` / `GET` | `/productos` | Crea y lista productos del catálogo |
| `POST` / `GET` | `/ordenes` | Crea órdenes (con validaciones Pydantic) y lista con paginación |
| `GET` / `DELETE` | `/ordenes/{folio}` | Consulta o elimina una orden por folio |
| `PATCH` | `/ordenes/{folio}/estado` | Actualiza estado respetando la máquina de estados |
| `POST` | `/ordenes/{folio}/pagar` | Procesa pago local polimórfico con `Idempotency-Key` |
| `POST` | `/ordenes/{folio}/stripe-intent` | Crea un `PaymentIntent` en Stripe (requiere rol `ADMIN` u `OPERADOR` y header `Idempotency-Key`) |
| `POST` | `/webhooks/stripe` | Recibe eventos de Stripe, verifica `Stripe-Signature`, confirma el pago de forma idempotente y audita en segundo plano |
| `GET` | `/auditoria/metricas` | Métricas agregadas de órdenes e ingresos |
| `GET` | `/auditoria/logs` | Bitácora de eventos de auditoría |

## 🧪 Pruebas Automatizadas

Ejecuta toda la suite de pruebas (incluyendo las pruebas de Stripe con `unittest.mock` sin necesidad de conexión a internet):

```bash
pytest -v
```

Para correr únicamente los tests de Stripe:

```bash
pytest tests/test_pagos_stripe.py -v
```