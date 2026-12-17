from pydantic import BaseModel, Field

from app.catalog import Entry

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
}


class Metadata(BaseModel):
    id: str = Field(pattern=r"^[\w.-]+/[\w.-]+$")
    sha: str | None = None
    pipeline_tag: str | None = None
    tags: list[str] = []
    gated: bool | str | None = None
    private: bool | None = None
    config: dict = {}
    safetensors: dict = {}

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
