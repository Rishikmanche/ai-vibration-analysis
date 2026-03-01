import asyncio
import websockets
import traceback

async def test():
    try:
        async with websockets.connect("ws://localhost:8000/ws/stream") as ws:
            print("Connected to ws://localhost:8000/ws/stream")
            msg = await ws.recv()
            print("Received first message length:", len(msg))
    except Exception as e:
        print("Full Error:")
        traceback.print_exc()

asyncio.run(test())
