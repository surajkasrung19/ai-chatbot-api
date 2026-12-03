def test_auth_flow_and_ownership(client):
    assert client.post("/chat", json={"message": "Hello"}).status_code == 401

    alice = {"username": "alice", "password": "ExamplePassword123!"}
    bob = {"username": "bob", "password": "AnotherPassword123!"}
    assert client.post("/auth/register", json=alice).status_code == 201
    assert client.post("/auth/register", json=bob).status_code == 201
    assert client.post("/auth/register", json=alice).status_code == 409
    assert client.post(
        "/auth/login", json={"username": "alice", "password": "incorrect"}
    ).status_code == 401

    alice_token = client.post("/auth/login", json=alice).json()["access_token"]
    bob_token = client.post("/auth/login", json=bob).json()["access_token"]
    ah = {"Authorization": f"Bearer {alice_token}"}
    bh = {"Authorization": f"Bearer {bob_token}"}
    invalid = {"Authorization": "Bearer invalid"}
    assert client.post("/chat", json={"message": "Hello"}, headers=invalid).status_code == 401

    create = client.post("/chat", json={"message": "Hello"}, headers=ah)
    assert create.status_code == 200
    cid = create.json()["conversation_id"]
    assert client.get(f"/conversations/{cid}", headers=ah).status_code == 200
    assert client.get(f"/conversations/{cid}", headers=bh).status_code == 404
    assert client.post(
        "/chat", headers=bh,
        json={"message": "Steal history", "conversation_id": cid}
    ).status_code == 404
    assert client.delete(f"/conversations/{cid}", headers=bh).status_code == 404
    assert client.get(f"/conversations/{cid}", headers=ah).status_code == 200
    assert client.delete(f"/conversations/{cid}", headers=ah).status_code == 204


def test_websocket_enforces_conversation_ownership(client):
    alice = {"username": "alice", "password": "ExamplePassword123!"}
    bob = {"username": "bob", "password": "AnotherPassword123!"}
    assert client.post("/auth/register", json=alice).status_code == 201
    assert client.post("/auth/register", json=bob).status_code == 201
    alice_token = client.post("/auth/login", json=alice).json()["access_token"]
    bob_token = client.post("/auth/login", json=bob).json()["access_token"]
    created = client.post(
        "/chat", json={"message": "Private conversation"},
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert created.status_code == 200
    cid = created.json()["conversation_id"]
    with client.websocket_connect("/ws/bob-client") as ws:
        ws.send_json({"type": "auth", "token": bob_token})
        assert ws.receive_json() == {"type": "auth_ok"}
        ws.send_json({"message": "Read secret", "conversation_id": cid})
        answer = ws.receive_json()
        assert answer["type"] == "error"
        assert answer["status_code"] == 404
