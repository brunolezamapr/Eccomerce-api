import redis
from store.config import settings
import json

"""Decode responses hace que client.get(clave) devuelva un str o None en lugar de bytes"""
client = redis.from_url(settings.REDIS_URL,decode_responses=True)

def obtener_cache(clave: str) -> dict | None:
    try:

        key = client.get(clave)
        if key is None:
            return None
        return json.loads(key)
    except redis.RedisError as e:
        print("ERROR REDIS:",e)
        return None
     

def guardar_cache(clave:str,datos:dict,ttl_segundos:int = 60) -> None:

    try:
        """Guarda el JSON serializado y le asigna una expiración automática en una sola operación atómica
        """
        client.setex(clave,ttl_segundos,json.dumps(datos))
    except redis.RedisError:
        pass

def invalidar_cache(clave: str) -> None:
    try:
        client.delete(clave)
    except redis.RedisError:
        pass
