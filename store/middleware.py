from fastapi import Request
import time
import uuid
import logging
import json

logger = logging.getLogger("ecommerce-api")
logging.basicConfig(level=logging.INFO,format="%(message)s")


async def middleware_observabilidad(request:Request,call_next):

    request_id = request.headers.get("X-Request-ID",str(uuid.uuid4()))
    request.state.request_id = request_id

    inicio = time.perf_counter()
    response = await call_next(request)
    duracion_ms =  round((time.perf_counter() - inicio) * 1000,2)

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = str(duracion_ms)

    log_entry =  {
        "request_id": request_id,
        "method": request.method,
        "path": request.url.path,
        "status_code": response.status_code,
        "duracion_ms": duracion_ms
    }
    logger.info(json.dumps(log_entry))
    return response


