import asyncio
import json
import os
from websockets.asyncio.client import connect


async def main():
    # Set CHATBOT_ACCESS_TOKEN in your terminal for this demo.
    token = os.getenv("CHATBOT_ACCESS_TOKEN")
    if not token:
        raise SystemExit("Set CHATBOT_ACCESS_TOKEN before running the WebSocket demo")
    async with connect("ws://127.0.0.1:8000/ws/client-1") as ws:
        await ws.send(json.dumps({"type": "auth", "token": token}))
        ack = json.loads(await ws.recv())
        if ack != {"type": "auth_ok"}:
            raise RuntimeError("WebSocket authentication failed")
        await ws.send(json.dumps({"message": "Hello"}))
        first = json.loads(await ws.recv())
        print("First:", first)
        conversation_id = first["conversation_id"]
        await ws.send(json.dumps({
            "message": "What is Python?", "conversation_id": conversation_id
        }))
        print("Second:", json.loads(await ws.recv()))


if __name__ == "__main__":
    asyncio.run(main())
