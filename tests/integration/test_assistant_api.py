def test_ask_returns_free_room_recommendation(client):
    response = client.post("/api/v1/assistant/ask", json={"question": "Where can I study?"})

    assert response.status_code == 200
    body = response.json()
    assert body["assistant"] == "rule_based"
    assert body["data_sources"] == ["simulated"]
    assert any(r["occupancy"] == "free" for r in body["recommendations"])


def test_ask_finds_ghost_booking(client):
    body = client.post("/api/v1/assistant/ask", json={"question": "Any ghost bookings?"}).json()

    assert [r["room_id"] for r in body["recommendations"]] == ["HS-101"]


def test_empty_question_is_rejected(client):
    assert client.post("/api/v1/assistant/ask", json={"question": ""}).status_code == 422
