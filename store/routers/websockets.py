from fastapi import APIRouter,WebSocket,WebSocketDisconnect
from store.websockets import manager

router = APIRouter(tags=["Websockets"])

@router.websocket("/ws/ordenes")
async def websocket_ordenes(websocket:WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)

