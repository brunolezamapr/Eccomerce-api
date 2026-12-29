# 🛒 E-Commerce Orders API (FastAPI + PostgreSQL + Docker)

API RESTful modular de nivel producción para la gestión de catálogo, órdenes de compra, pagos polimórficos idempotentes, reembolsos, motor de tarifas/impuestos y auditoría asíncrona.

Diseñada aplicando principios de **arquitectura limpia**, **Programación Orientada a Objetos (POO) avanzada**, **control de concurrencia en base de datos** y **desarrollo guiado por pruebas (TDD)**.

---

## ✨ Características Principales

* **Arquitectura Modular por Capas:** Separación estricta de responsabilidades entre dominio puro (`store/dominio/`), modelos/contratos (`store/modelos/`), servicios transaccionales (`store/servicios/`), rutas HTTP (`store/routers/`) y utilidades transversales (`config.py`, `middleware.py`, `seguridad.py`).
* **Motor de Tarifas, Envío e Impuestos (`Strategy` + `Decorator`):**
  * Estrategias intercambiables de envío (`estandar`, `express`, `tienda`).
  * Decoradores encadenables para reglas de negocio apilables: Subtotal → Envío gratis por monto mínimo → Cupón de descuento → IVA (16%).
  * Persistencia del `tipo_envio` y del desglose línea por línea (`desglose_tarifas_json`) sincronizado con el `total_pagar` real.
* **Control de Concurrencia (Bloqueo Optimista):**
  * Columna `version` en `ProductoDB` con `UPDATE` atómico condicional (`WHERE id = ... AND version = ... AND stock_disponible >= cantidad`).
  * Previene condiciones de carrera (*race conditions*) y sobreventa de inventario devolviendo un conflicto controlado cuando dos peticiones compiten por la misma unidad.
* **Pagos Polimórficos e Idempotencia:**
  * Esquemas discriminados (`tarjeta`, `transferencia`, `efectivo`) validados con Pydantic v2.
  * Soporte de cabecera `Idempotency-Key` para cobros y reembolsos seguros ante reintentos de red.
* **Seguridad JWT + Control de Acceso por Roles (RBAC):**
  * Registro y login con contraseñas cifradas, tokens JWT y permisos diferenciados (`ADMIN` vs `OPERADOR`).
* **Auditoría en Segundo Plano:** Registro de eventos críticos mediante `BackgroundTasks` sin bloquear la respuesta HTTP.
* **Persistencia Relacional y Migraciones:** SQLModel + PostgreSQL (con soporte SQLite para pruebas aisladas) y migraciones versionadas con **Alembic**.

---

## 🛠️ Stack Tecnológico

* **Lenguaje:** Python 3.13+
* **Framework Web:** FastAPI (APIRouter, Dependency Injection, Lifespan, Middleware HTTP, BackgroundTasks)
* **Validación y ORM:** Pydantic v2 + SQLModel / SQLAlchemy 2.x
* **Base de Datos y Migraciones:** PostgreSQL (Driver `psycopg[binary]`) + Alembic
* **Infraestructura:** Docker & Docker Compose
* **Testing:** `pytest` + `TestClient` (**27/27 tests en verde**)

---

## 📂 Estructura del Proyecto

```text
ecommerce_project/
├── alembic/                    # Migraciones de esquema de base de datos
│   └── versions/
├── store/
│   ├── __init__.py
│   ├── api.py                  # Ensamblaje de FastAPI, lifespan, middlewares y routers
│   ├── config.py               # Configuración centralizada y variables de entorno
│   ├── database.py             # Motor SQL, sesiones e inyección get_session
│   ├── dependencies.py         # Dependencias compartidas para routers
│   ├── middleware.py           # Medición de latencia HTTP (X-Process-Time-Ms)
│   ├── seguridad.py            # Hashing, tokens JWT y RBAC (requerir_roles)
│   ├── dominio/                # Lógica de negocio pura (sin dependencias HTTP/SQL)
│   │   ├── estados.py          # Máquina de estados de la orden
│   │   └── tarifas.py          # Motor Strategy + Decorator de envíos e impuestos
│   ├── modelos/                # Contratos Pydantic y tablas SQLModel
│   │   ├── __init__.py         # Fachada de re-exportación
│   │   ├── tablas_db.py        # Tablas SQLModel (OrdenCompraDB, ProductoDB, etc.)
│   │   ├── catalogo.py         # Esquemas de Cliente y Producto (incluye version)
│   │   ├── ordenes.py          # Esquemas de OrdenCompra, ítems y estados
│   │   ├── pagos.py            # Uniones discriminadas de pago y reembolso
│   │   └── seguridad.py        # Esquemas de autenticación y auditoría
│   ├── servicios/              # Capa de casos de uso y transacciones
│   │   ├── auth_service.py
│   │   ├── catalogo_service.py # Descuento y reposición de stock con bloqueo optimista
│   │   ├── ordenes_service.py  # Orquestación de órdenes, tarifas y desglose JSON
│   │   ├── pagos_service.py
│   │   └── auditoria_service.py
│   └── routers/                # Endpoints REST separados por dominio (APIRouter)
│       ├── auth.py
│       ├── productos.py
│       ├── ordenes.py
│       └── auditoria.py
├── tests/                      # Suite automatizada con pytest (SQLite en memoria)
│   ├── conftest.py
│   ├── test_auth_rbac.py
│   ├── test_catalogo_stock.py  # Incluye pruebas de bloqueo optimista
│   ├── test_ordenes.py
│   ├── test_pagos_stripe.py
│   ├── test_tarifas.py
│   └── test_auditoria.py
├── alembic.ini
├── Dockerfile
├── docker-compose.yaml
├── .env.example
├── requirements.txt
└── README.md
```

---

## 🌐 Endpoints Principales

| Método | Endpoint | Rol Requerido | Descripción |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Público | Verifica estado de la API y conexión a la BD. |
| `POST` | `/auth/registro` | Público | Registra un usuario (`ADMIN` u `OPERADOR`). |
| `POST` | `/auth/login` | Público | Autentica credenciales y devuelve token JWT. |
| `POST` | `/productos` | `ADMIN` | Registra un nuevo producto en el catálogo. |
| `GET` | `/productos` | Público | Lista el catálogo y su `version` actual. |
| `POST` | `/ordenes` | Público | Crea una orden, calcula tarifas/IVA y descuenta stock. |
| `GET` | `/ordenes` | Público | Lista órdenes con filtros (`id_cliente`, `monto_minimo`) y paginación. |
| `GET` | `/ordenes/{folio}` | Público | Consulta orden con `tipo_envio`, `desglose_tarifas` y `total_pagar`. |
| `PATCH` | `/ordenes/{folio}/estado` | `ADMIN` / `OPERADOR` | Avanza la máquina de estados y audita en segundo plano. |
| `POST` | `/ordenes/{folio}/pagar` | `ADMIN` / `OPERADOR` | Cobra con `Idempotency-Key` y método polimórfico. |
| `POST` | `/ordenes/{folio}/reembolsar` | `ADMIN` | Ejecuta reembolso idempotente y repone inventario. |
| `DELETE` | `/ordenes/{folio}` | `ADMIN` | Elimina una orden (`204 No Content`). |
| `GET` | `/auditoria/metricas` | `ADMIN` | Total de órdenes válidas e ingresos acumulados. |
| `GET` | `/auditoria/logs` | `ADMIN` | Bitácora histórica de acciones críticas. |

---

## 🚀 Cómo Ejecutar el Proyecto

### Opción 1: Con Docker Compose (Recomendado — FastAPI + PostgreSQL)

1. Copia la plantilla de variables de entorno:
   ```bash
   cp .env.example .env
   ```
2. Construye y levanta los servicios:
   ```bash
   docker compose up --build
   ```
   *(El contenedor ejecuta automáticamente `alembic upgrade head` antes de iniciar FastAPI).*
3. Abre la documentación interactiva en Swagger UI:
   * **`http://127.0.0.1:8000/docs`**

### Opción 2: En Local (Entorno Virtual)

```bash
python -m venv venv
source venv/bin/activate  # En Windows: venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
fastapi dev store/api.py
```

---

## 🧪 Ejecutar Pruebas Automatizadas

La suite utiliza **SQLite en memoria (`StaticPool`)** para aislar completamente las pruebas de la base de datos real:

```bash
pytest -v
```

Estado actual: **27/27 tests pasando en verde** (autenticación JWT/RBAC, motor de tarifas `Strategy` + `Decorator`, persistencia del desglose JSON, pagos idempotentes, bloqueo optimista en inventario y auditoría).

![CI Pipeline](https://github.com/brunolezamapr/Eccomerce-api/actions/workflows/ci.yml/badge.svg)
🚀 **Demo en vivo (Swagger UI):** [https://eccomerce-api-ulwu.onrender.com/docs](https://eccomerce-api-ulwu.onrender.com/docs)