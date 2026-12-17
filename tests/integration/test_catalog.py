from sqlalchemy.exc import OperationalError

SAMPLE = {
    "name": "Signal",
    "organization": "Lab",
    "description": "Forecast energy use",
    "tasks": ["forecast"],
    "inputs": ["time series"],
    "outputs": ["time series"],
    "license": "mit",
    "architecture": "t5",
    "access": "public",
}


def test_create_filter_compare(client):
    result = client.post("/api/models", json=SAMPLE)
    assert result.status_code == 201
    record = result.json()
    assert client.get(f"/api/models/{record['id']}").json() == record
    second = client.post("/api/models", json={"name": "Other", "organization": "Org"}).json()
    for key, value in {
        "q": "ENERGY",
        "task": "forecast",
        "modality": "time series",
        "license": "mit",
        "architecture": "t5",
        "access": "public",
    }.items():
        assert client.get("/api/models", params={key: value}).json() == [record]
    assert client.get("/api/models?q=%25").json() == []
    params = {"left": second["id"], "right": record["id"]}
    assert client.get("/api/compare", params=params).json() == [second, record]
    assert client.get("/api/compare?left=1&right=1").status_code == 422
    assert client.get("/api/models/-1").status_code == 404


def test_validation_and_duplicates(client):
    assert client.post("/api/models", json={**SAMPLE, "name": " "}).status_code == 422
    assert client.post("/api/models", json=SAMPLE).status_code == 201
    assert client.post("/api/models", json=SAMPLE).status_code == 409


def test_probes_and_recovery(client, db, monkeypatch):
    assert client.get("/ready").status_code == 200

    def outage(*args):
        raise OperationalError(None, None, Exception("offline"))

    with monkeypatch.context() as patch:
        patch.setattr(db, "execute", outage)
        assert client.get("/ready").status_code == 503
        assert client.get("/healthz").status_code == 200
    assert client.get("/ready").status_code == 200


def test_catalog_outage_does_not_leak_driver_details(client, db, monkeypatch):
    def outage(*args):
        raise OperationalError(None, None, Exception("private connection details"))

    monkeypatch.setattr(db, "scalars", outage)
    response = client.get("/api/models")
    assert response.status_code == 503
    assert response.headers["retry-after"] == "3"
    assert "private" not in response.text


def test_search_avoids_per_model_queries(client, db):
    """Search should load relationships in batches as result size grows."""
    from sqlalchemy import event

    connection = db.connection()

    def count_reads(term, expected):
        reads = []

        def observe(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                reads.append(statement)

        db.expunge_all()
        event.listen(connection, "before_cursor_execute", observe)
        try:
            result = client.get("/api/models", params={"q": term})
            assert result.status_code == 200
            assert len(result.json()) == expected
            return len(reads)
        finally:
            event.remove(connection, "before_cursor_execute", observe)

    for i in range(24):
        response = client.post("/api/models", json={**SAMPLE, "name": f"Batch-{i:02}"})
        assert response.status_code == 201
    single = count_reads("Batch-00", 1)
    assert single > 0
    assert count_reads("Batch-", 24) == single
