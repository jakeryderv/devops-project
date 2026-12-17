def test_catalog_pages(client):
    for path in ("/", "/add", "/compare"):
        assert client.get(path).status_code == 200
    data = {"name": "Probe", "organization": "Example", "inputs": "text, image", "outputs": "text"}
    detail = client.post("/add", data=data)
    assert "Manual entry" in detail.text
    assert "Probe" in detail.text
    assert client.post("/add", data=data).status_code == 409
    assert "Probe" in client.get("/?modality=image").text
    partial = client.get("/?q=missing", headers={"HX-Request": "true"})
    assert "No matching models" in partial.text
    assert "<html" not in partial.text
    second = client.post("/api/models", json={"name": "Another", "organization": "Lab"}).json()
    first = str(detail.url).split("/")[-1]
    comparison = client.get(f"/compare?left={first}&right={second['id']}")
    assert "Specification" in comparison.text
    assert "Another" in comparison.text


def test_reported_comparison_and_directories(client, db):
    import json
    from pathlib import Path

    from app.ingestion.huggingface import ingest
    from app.research import charts

    selected = {"openai/whisper-base", "openai/whisper-tiny", "google/vit-base-patch16-224"}
    ids = {
        row["metadata"]["id"]: ingest(db, row).id
        for row in json.loads(Path("data/seed/models.json").read_text())
        if row["metadata"]["id"] in selected
    }
    assert len(ids) == 3
    path = f"/compare?left={ids['openai/whisper-base']}&right={ids['openai/whisper-tiny']}"
    assert "Word error rate" in client.get(path).text
    pair = client.get("/api" + path).json()
    assert len(charts(pair)) == 2
    pair[0]["evaluations"][0]["protocol"]["split"] = "validation"
    assert len(charts(pair)) == 1
    assert "Fine-tuning" in client.get("/datasets?name=imagenet-1k").text
    assert "lower is better" in client.get("/tasks?name=automatic-speech-recognition").text.lower()
    assert "whisper-tiny" in client.get("/benchmarks?name=librispeech_asr").text
    assert "whisper-base" in client.get("/benchmarks?name=librispeech_asr").text
    assert "vit-base" not in client.get("/?evidence=Reported%20scores").text
    assert client.get("/tasks?name=unknown").status_code == 404


def test_paginated_search(client):
    for i in range(19):
        client.post("/api/models", json={"name": f"Row {i:02}", "organization": "Lab"})
    first = client.get("/?q=Row").text
    assert "Row 18" not in first
    assert "Page 1 of 2" in first
    assert "Row 18" in client.get("/?q=Row&page=2").text
