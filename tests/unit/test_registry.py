import httpx
import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.ingestion import huggingface as hub
from app.ingestion.normalization import strings

URL = "https://huggingface.co/api/models/org/model"


@given(st.lists(st.text() | st.none() | st.integers()))
def test_labels_are_stable_and_unique(values):
    labels = strings(values)
    assert strings(labels) == labels
    assert len(set(labels)) == len(labels)
    assert all(label.strip() == label and 0 < len(label) < 250 for label in labels)


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_retry_then_success(status, respx_mock, monkeypatch):
    sleeps = []
    monkeypatch.setattr(hub.time, "sleep", sleeps.append)
    route = respx_mock.get(URL).mock(
        side_effect=[
            httpx.Response(status),
            httpx.ReadTimeout("timeout"),
            httpx.Response(200, json={"id": "org/model", "privateField": "unused"}),
        ]
    )
    snapshot = hub.fetch("org/model")
    assert route.call_count == 3
    assert sleeps == [1, 2]
    assert snapshot["metadata"]["id"] == "org/model"
    assert "privateField" not in snapshot["metadata"]


@pytest.mark.parametrize(("status", "attempts"), [(404, 1), (429, 3)])
def test_http_errors_are_bounded(status, attempts, respx_mock, monkeypatch):
    monkeypatch.setattr(hub.time, "sleep", lambda _: None)
    route = respx_mock.get(URL).respond(status)
    with pytest.raises(httpx.HTTPStatusError):
        hub.fetch("org/model")
    assert route.call_count == attempts


def test_reject_different_model(respx_mock):
    respx_mock.get(URL).respond(200, json={"id": "other/model"})
    with pytest.raises(ValueError, match="different identifier"):
        hub.fetch("org/model")


def test_reject_invalid_batch(monkeypatch):
    monkeypatch.setattr("sys.argv", ["import", "--refresh", "--limit", "0"])
    with pytest.raises(SystemExit) as error:
        hub.main()
    assert error.value.code == 2
