from pydantic import BaseModel, Field

from app.schemas import Entry

# A primary pipeline expresses only one supported use of the model.
CHANNELS = {
    "text-generation": ("text", "text"),
    "text2text-generation": ("text", "text"),
    "text-classification": ("text", "label"),
    "fill-mask": ("text", "text"),
    "question-answering": ("text", "text"),
    "sentence-similarity": ("text", "score"),
    "feature-extraction": ("text", "embedding"),
    "image-classification": ("image", "label"),
    "image-feature-extraction": ("image", "embedding"),
    "object-detection": ("image", "boxes"),
    "zero-shot-image-classification": ("image text", "label"),
    "image-to-text": ("image", "text"),
    "text-to-image": ("text", "image"),
    "automatic-speech-recognition": ("audio", "text"),
    "audio-classification": ("audio", "label"),
    "text-to-speech": ("text", "audio"),
    "video-classification": ("video", "label"),
    "time-series-forecasting": ("time-series", "time-series"),
    "token-classification": ("text", "labels"),
    "image-segmentation": ("image", "mask"),
    "zero-shot-classification": ("text", "label"),
    "text-to-video": ("text", "video"),
    "depth-estimation": ("image", "depth"),
    "image-to-image": ("image", "image"),
    "translation": ("text", "text"),
    "summarization": ("text", "text"),
    "visual-question-answering": ("image text", "text"),
    "document-question-answering": ("document text", "text"),
    "text-to-audio": ("text", "audio"),
    "audio-to-audio": ("audio", "audio"),
    "image-text-to-text": ("image text", "text"),
    "table-question-answering": ("table text", "text"),
    "tabular-classification": ("table", "label"),
    "text-ranking": ("text", "scores"),
    "video-text-to-text": ("video text", "text"),
    "image-to-video": ("image", "video"),
    "robotics": ("observation", "action"),
    "text-to-3d": ("text", "3D"),
    "keypoint-detection": ("image", "keypoints"),
}


def strings(value: object) -> list[str]:
    items = value if isinstance(value, list) else [value]
    return list(
        dict.fromkeys(s.strip() for s in items if isinstance(s, str) and s.strip() and len(s) < 250)
    )


class Metadata(BaseModel):
    id: str = Field(pattern=r"^[\w.-]+/[\w.-]+$")
    sha: str | None = None
    pipeline_tag: str | None = None
    tags: list[str] = []
    gated: bool | str | None = None
    private: bool | None = None
    config: dict = {}
    safetensors: dict = {}

    library_name: str | None = None
    createdAt: str | None = None
    cardData: dict = {}

    def normalize(self) -> Entry:
        org, name = self.id.split("/")
        task = self.pipeline_tag or next((t for t in self.tags if t in CHANNELS), None)
        inputs, outputs = CHANNELS.get(task or "", ("", ""))
        license_id = next((tag[8:] for tag in self.tags if tag.startswith("license:")), None)
        access = "unknown"
        if self.private:
            access = "private"
        elif self.gated:
            access = "gated"
        elif self.private is False and self.gated is False:
            access = "public"
        specs = {}
        total = self.safetensors.get("total")
        if type(total) is int and total > 0:
            specs["Safetensors parameters"] = total
        if self.library_name:
            specs["Library"] = self.library_name
        if self.createdAt:
            specs["Registry creation"] = self.createdAt[:10]
        for key, label in [("language", "Languages"), ("base_model", "Base model")]:
            values = strings(self.cardData.get(key))
            if values:
                specs[label] = ", ".join(values)
        for key, label in (
            ("torch_dtype", "Weight dtype"),
            ("max_position_embeddings", "Position limit"),
            ("image_size", "Image size"),
        ):
            value = self.config.get(key)
            if isinstance(value, (str, int)):
                specs[label] = value
        return Entry(
            name=name,
            organization=org,
            architecture=self.config.get("model_type"),
            tasks=[task] if task else [],
            inputs=inputs.split(),
            outputs=outputs.split(),
            license=license_id,
            access=access,
            specs=specs,
        )
