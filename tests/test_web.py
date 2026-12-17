def test_catalog_pages(client):
    for path in ("/", "/add", "/compare"):
        assert client.get(path).status_code == 200
    data = {"name": "Probe", "organization": "Example", "inputs": "text, image", "outputs": "text"}
    detail = client.post("/add", data=data)
    assert "Manual entry" in detail.text and "Probe" in detail.text
    assert client.post("/add", data=data).status_code == 409
    assert "Probe" in client.get("/?modality=image").text
    partial = client.get("/?q=missing", headers={"HX-Request": "true"})
    assert "No matching models" in partial.text and "<html" not in partial.text
    second = client.post("/api/models", json={"name": "Another", "organization": "Lab"}).json()
    first = str(detail.url).split("/")[-1]
    comparison = client.get(f"/compare?left={first}&right={second['id']}")
    assert "Specification" in comparison.text and "Another" in comparison.text
