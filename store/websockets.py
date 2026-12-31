from fastapi import WebSocket


class ConnectionManager:

    def __init__(self):

        self.conexiones_activas: list[WebSocket] = []

    async def connect(self,websocket:WebSocket):

        await websocket.accept()
        self.conexiones_activas.append(websocket)

    def disconnect(self,websocket):
        self.conexiones_activas.remove(websocket)

    async def broadcast(self,mensaje:dict):

        for conn in list(self.conexiones_activas):
                try:
                     await conn.send_json(mensaje)
                except Exception:
                     self.disconnect(conn)

manager = ConnectionManager()