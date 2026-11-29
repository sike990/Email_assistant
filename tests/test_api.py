from api.database import SessionLocal
from api.seed import seed_database


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_seed_loads_mock_inbox_and_is_idempotent(client):
    total = client.get("/emails").json()["total"]
    assert total == 21
    with SessionLocal() as db:
        seed_database(db)  # running it again must not duplicate rows
    assert client.get("/emails").json()["total"] == total


def test_list_emails_pagination_and_order(client):
    page = client.get("/emails", params={"limit": 5, "offset": 0}).json()
    assert page["limit"] == 5 and len(page["items"]) == 5
    times = [e["received_at"] for e in page["items"]]
    assert times == sorted(times, reverse=True)
    nxt = client.get("/emails", params={"limit": 5, "offset": 5}).json()
    assert {e["id"] for e in page["items"]}.isdisjoint({e["id"] for e in nxt["items"]})


def test_filters(client):
    unread = client.get("/emails", params={"unread_only": True, "limit": 100}).json()
    assert all(not e["is_read"] for e in unread["items"])
    # Tag one email through the API so the test doesn't depend on the seed data's tags.
    email_id = client.get("/emails").json()["items"][0]["id"]
    client.post(f"/emails/{email_id}/process")
    tagged = client.get("/emails", params={"tag": "Important", "limit": 100}).json()
    assert email_id in {e["id"] for e in tagged["items"]}
    assert all("Important" in e["tags"] for e in tagged["items"])


def test_get_missing_email_404(client):
    assert client.get("/emails/nope").status_code == 404


def test_mark_read(client):
    email_id = client.get("/emails").json()["items"][0]["id"]
    r = client.patch(f"/emails/{email_id}", json={"is_read": False})
    assert r.status_code == 200 and r.json()["is_read"] is False
    assert client.get(f"/emails/{email_id}").json()["is_read"] is False


def test_process_email_dedupes_tags_and_uses_stored_prompt(client, fake_llm):
    client.put("/prompts/categorization", json={"text": "CUSTOM RULES"})
    email_id = client.get("/emails").json()["items"][0]["id"]
    body = client.post(f"/emails/{email_id}/process").json()
    assert body["tags"] == ["Important", "To-Do"]
    assert body["action_item"] == {"task": "Reply to sender", "deadline": "Friday"}
    assert ("categorize", "CUSTOM RULES") in fake_llm.calls


def test_batch_process_reports_failures_without_stopping(client, fake_llm):
    first = client.get("/emails").json()["items"][0]
    fake_llm.fail_on.add(first["body"][:40])
    result = client.post("/emails/process").json()
    assert result["failed"] == [first["id"]]
    assert result["processed"] == 20


def test_missing_api_key_returns_503(client, fake_llm):
    fake_llm.missing_key = True
    email_id = client.get("/emails").json()["items"][0]["id"]
    assert client.post(f"/emails/{email_id}/reply").status_code == 503
    assert client.post("/emails/process").status_code == 503


def test_provider_error_returns_502(client, fake_llm):
    email = client.get("/emails").json()["items"][0]
    fake_llm.fail_on.add(email["body"][:40])
    assert client.post(f"/emails/{email['id']}/reply").status_code == 502


def test_reply_is_saved(client):
    email_id = client.get("/emails").json()["items"][0]["id"]
    client.post(f"/emails/{email_id}/reply")
    assert client.get(f"/emails/{email_id}").json()["reply"] == "Thanks, will do."


def test_agent_query_passes_inbox_and_history(client, fake_llm):
    r = client.post("/agent/query", json={
        "query": "What is urgent?",
        "history": [{"role": "user", "message": "hi"}, {"role": "assistant", "message": "hello"}],
    })
    assert r.status_code == 200
    assert r.json() == {"answer": "You have 21 emails.", "emails_considered": 21}
    assert ("global", 21, 2) in fake_llm.calls


def test_agent_query_validation(client):
    assert client.post("/agent/query", json={"query": ""}).status_code == 422


def test_prompts_crud(client):
    keys = [p["key"] for p in client.get("/prompts").json()]
    assert keys == ["action_extraction", "auto_reply", "categorization"]
    assert client.put("/prompts/unknown", json={"text": "x"}).status_code == 404


def test_draft_lifecycle(client):
    gen = client.post("/drafts/generate", json={
        "recipient_name": "John", "recipient_email": "john@example.com",
        "subject": "Q3 report", "instruction": "please send the Q3 report",
    }).json()
    assert gen["body"] == "Hi John, please send the Q3 report"
    assert client.get("/drafts").json() == []  # generating does not save

    saved = client.post("/drafts", json={k: gen[k] for k in
                                         ("recipient_name", "recipient_email", "subject", "body")})
    assert saved.status_code == 201
    draft_id = saved.json()["id"]
    assert len(client.get("/drafts").json()) == 1

    assert client.delete(f"/drafts/{draft_id}").status_code == 204
    assert client.delete(f"/drafts/{draft_id}").status_code == 404


def test_draft_rejects_invalid_email(client):
    r = client.post("/drafts", json={"recipient_email": "not-an-email", "subject": "s", "body": "b"})
    assert r.status_code == 422
