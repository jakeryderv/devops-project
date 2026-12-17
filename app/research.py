"""Views over reported evidence. Only explicitly matched units get a shared axis."""

import re
from collections import defaultdict
from typing import TypedDict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import DatasetUse, Evaluation, Model
from app.ingestion.evidence import notes
from app.ingestion.normalization import Metadata


class Measurement(TypedDict):
    task: str
    dataset: str
    protocol: dict[str, str]
    scores: dict[str, float]
    origin: str
    url: str


def measurement(e: Evaluation) -> Measurement:
    return {
        "dataset": e.dataset,
        "task": e.task,
        "protocol": e.protocol,
        "scores": e.scores,
        "url": e.url,
        "origin": e.origin,
    }


def profile(db: Session, model: Model) -> dict:
    source = model.source
    if not source:
        return {}
    raw = source.metadata_snapshot
    extra = notes(Metadata.model_validate(raw))
    papers = [t[6:] for t in raw.get("tags", []) if re.fullmatch(r"arxiv:\d{4}\.\d{4,5}(v\d+)?", t)]
    uses = db.scalars(
        select(DatasetUse)
        .where(DatasetUse.model_id == model.id, DatasetUse.role != "Evaluation")
        .order_by(DatasetUse.role, DatasetUse.dataset)
    )
    results = db.scalars(
        select(Evaluation)
        .where(Evaluation.model_id == model.id)
        .order_by(Evaluation.dataset, Evaluation.id)
    )
    return {
        "revision": raw.get("sha"),
        "papers": papers,
        "reference": extra.get("reference"),
        "limitations": extra.get("limitations"),
        "datasets": [{"name": u.dataset, "role": u.role} for u in uses],
        "evaluations": [measurement(e) for e in results],
    }


def charts(rows: list[dict]) -> list[dict]:
    """Keep raw scores accessible even where reporting conventions are ambiguous."""
    groups = defaultdict(list)
    for m in rows:
        for e in m.get("evaluations", []):
            ds = e["dataset"]
            for metric, value in e["scores"].items():
                if (e["origin"] == "timm results" and metric in ("Top-1 (%)", "Top-5 (%)")) or (
                    e["origin"] == "Qwen3 technical report"
                    and e["protocol"].get("config") in {"Thinking", "Non-thinking"}
                    and metric in {"Mean accuracy (%)", "Strict prompt accuracy (%)"}
                ):
                    label, direction = metric, "Higher"
                elif e["origin"] == "DETR authors" and metric == "box AP":
                    label, direction = "Box AP", "Higher"
                elif (
                    ds == "librispeech_asr"
                    and metric == "wer"
                    and e["protocol"].get("split") == "test"
                    and m["organization"] in ("openai", "facebook")
                ):
                    label, direction = "Word error rate (%)", "Lower"
                elif (
                    ds.startswith("mteb/")
                    and m["organization"] == "BAAI"
                    and m["name"].startswith("bge-")
                    and m["name"].endswith("-en-v1.5")
                    and metric in ("accuracy", "ndcg_at_10", "v_measure", "map", "cos_sim_spearman")
                ):
                    label, direction = metric, "Higher"
                else:
                    continue
                protocol = tuple(sorted(e["protocol"].items()))
                key = ds, e["task"], protocol, label, direction, e["origin"]
                groups[key].append(
                    {"name": m["name"], "id": m["id"], "value": value, "url": e["url"]}
                )
    matched = []
    for (ds, task, protocol, label, direction, origin), points in sorted(groups.items()):
        if len({p["id"] for p in points}) != len(points) or len(points) < 2:
            continue
        peak = max(p["value"] for p in points)
        if peak <= 0 or min(p["value"] for p in points) < 0:
            continue
        matched.append(
            {
                "dataset": ds,
                "task": task,
                "protocol": dict(protocol),
                "label": label,
                "direction": direction,
                "origin": origin,
                "points": sorted(points, key=lambda p: p["value"], reverse=direction == "Higher"),
                "peak": 100 if origin == "Qwen3 technical report" else peak,
            }
        )
    return matched
