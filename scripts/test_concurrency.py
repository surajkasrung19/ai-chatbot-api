
import asyncio
import os
import httpx


BASE_URL = "http://127.0.0.1:8000"


async def main():
    token = os.getenv("CHATBOT_ACCESS_TOKEN")
    if not token:
        raise SystemExit("Set CHATBOT_ACCESS_TOKEN before running the concurrency test")
    async with httpx.AsyncClient(timeout=30, headers={"Authorization": f"Bearer {token}" }) as client:

        # First, create a conversation.
        first = await client.post(
            f"{BASE_URL}/chat",
            json={"message": "Hello"},
        )
        first.raise_for_status()

        cid = first.json()["conversation_id"]

        # Send two requests to the same conversation
        # concurrently.
        responses = await asyncio.gather(
            client.post(
                f"{BASE_URL}/chat",
                json={
                    "message": "Explain Python",
                    "conversation_id": cid,
                },
            ),
            client.post(
                f"{BASE_URL}/chat",
                json={
                    "message": "Explain FastAPI",
                    "conversation_id": cid,
                },
            ),
        )

        print(
            "HTTP statuses:",
            [response.status_code for response in responses]
        )

        for response in responses:
            response.raise_for_status()

        # Read the final persisted conversation.
        saved = await client.get(
            f"{BASE_URL}/conversations/{cid}"
        )
        saved.raise_for_status()

        assert len(saved.json()["messages"]) == 6
        print("Authenticated concurrent writes passed")


if __name__ == "__main__":
    asyncio.run(main())