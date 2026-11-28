def test_ask_returns_free_room_recommendation(client):
    response = client.post("/api/v1/assistant/ask", json={"question": "Where can I study?"})

    assert response.status_code == 200
    body = response.json()
    assert body["assistant"] == "rule_based"
    assert body["data_sources"] == ["simulated"]
    assert any(r["occupancy"] == "free" for r in body["recommendations"])


def test_ask_finds_ghost_booking(client):
    body = client.post("/api/v1/assistant/ask", json={"question": "Any ghost bookings?"}).json()

    assert [r["room_id"] for r in body["recommendations"]] == ["STUR02"]


def _ask(client, question: str) -> dict:
    return client.post("/api/v1/assistant/ask", json={"question": question}).json()


def test_named_room_feature_comes_from_catalog_inventory(client):
    body = _ask(client, "Does Study Room 2 have a projector?")

    assert [r["room_id"] for r in body["recommendations"]] == ["STUR02"]
    assert "Yes, Study Room 2 has projector" in body["answer"]


def test_feature_search_offers_reserved_room_when_no_free_room_has_it(client):
    body = _ask(client, "Free room with a projector?")

    assert [r["room_id"] for r in body["recommendations"]] == ["STUR02"]
    assert body["recommendations"][0]["occupancy"] == "ghost_booking"


def test_capacity_search_uses_catalog_capacity(client):
    body = _ask(client, "Room for 10 people")

    assert [r["room_id"] for r in body["recommendations"]] == ["STUR01"]


def test_unknown_room_lists_only_existing_rooms(client):
    body = _ask(client, "Is Room 999 free?")

    assert body["recommendations"] == []
    assert body["answer"].startswith("I don't know that room.")


def test_empty_question_is_rejected(client):
    assert client.post("/api/v1/assistant/ask", json={"question": ""}).status_code == 422
