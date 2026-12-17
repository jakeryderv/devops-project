"""Extract a narrow, public subset of registry metadata and model-index scores."""

import json
import math
import re
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.database import DatasetUse, Evaluation, Model
from app.ingestion.normalization import Metadata, strings

SUPPLEMENT = json.loads(Path("data/seed/supplement.json").read_text())


def clean_snapshot(raw: dict) -> dict:
    """Never copy arbitrary card text, widget payloads, or verification tokens."""
    card = raw.get("cardData") or {}
    config = raw.get("config") or {}
    fields = {
        key: raw[key]
        for key in ("id", "sha", "pipeline_tag", "gated", "private", "library_name", "createdAt")
        if key in raw
    }
    fields["tags"] = [
        t
        for t in strings(raw.get("tags"))
        if t.startswith(("license:", "arxiv:")) or t == "text2text-generation"
    ]
    fields["config"] = {
        k: config[k]
        for k in ("model_type", "torch_dtype", "max_position_embeddings", "image_size")
        if k in config and isinstance(config[k], (int, str))
    }
    fields["safetensors"] = {"total": (raw.get("safetensors") or {}).get("total")}
    fields["cardData"] = {k: strings(card.get(k)) for k in ("datasets", "base_model", "language")}
    results = []
    for index in raw.get("model-index") or card.get("model-index") or []:
        for result in index.get("results") or []:
            task = (result.get("task") or {}).get("type")
            ds = result.get("dataset") or {}
            dataset = ds.get("type") or ds.get("name")
            if not isinstance(task, str) or not isinstance(dataset, str) or not dataset:
                continue
            protocol = {k: str(ds[k]) for k in ("config", "split", "revision") if ds.get(k)}
            args = ds.get("args") or {}
            if isinstance(args, str):
                protocol["args"] = args
                args = {}
            for k, v in args.items():
                if k in ("language", "subset", "version") and isinstance(v, (str, int)):
                    protocol[k] = str(v)
            if result.get("name"):
                protocol["run"] = str(result["name"])[:150]
            scores = {}
            for metric in result.get("metrics") or []:
                key = metric.get("type")
                value = metric.get("value")
                if (
                    not isinstance(key, str)
                    or type(value) not in (float, int)
                    or not math.isfinite(value)
                ):
                    continue
                # Preserve repeated measurements under their original display names.
                if key in scores:
                    key = metric.get("name") or key
                if key not in scores:
                    scores[key] = value
            if scores:
                results.append(
                    {"task": task, "dataset": dataset, "protocol": protocol, "scores": scores}
                )
    fields["results"] = results
    return fields


def notes(meta: Metadata) -> dict:
    extra = SUPPLEMENT.get(meta.id, {})
    return extra if extra.get("revision") == meta.sha else {}


def record(db: Session, model: Model, meta: Metadata, raw: dict) -> None:
    for cls in (DatasetUse, Evaluation):
        db.execute(delete(cls).where(cls.model_id == model.id))
    extra = notes(meta)
    uses = {(dataset, role) for dataset, role in extra.get("training", [])}
    confirmed = {d for d, _ in uses}
    uses.update(
        (d, "Card reference") for d in strings(meta.cardData.get("datasets")) if d not in confirmed
    )
    url = f"https://huggingface.co/{meta.id}"
    if meta.sha and re.fullmatch("[a-f0-9]{40}", meta.sha):
        url += f"/blob/{meta.sha}/README.md"
    for result in raw.get("results", []) + extra.get("results", []):
        uses.add((result["dataset"], "Evaluation"))
        db.add(Evaluation(model_id=model.id, **{"origin": "Model card", "url": url, **result}))
    db.add_all(DatasetUse(model_id=model.id, dataset=d, role=r) for d, r in sorted(uses))
