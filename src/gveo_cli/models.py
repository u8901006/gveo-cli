"""Model catalog as observed in Google AI Studio (2026-12)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Model:
    alias: str
    model_id: str
    kind: str  # "image" | "video"
    name: str


MODELS: list[Model] = [
    # Images (Nano Banana family)
    Model("nano2", "gemini-3.1-flash-image", "image", "Nano Banana 2"),
    Model("nano2-lite", "gemini-3.1-flash-lite-image", "image", "Nano Banana 2 Lite"),
    Model("nano-pro", "gemini-3-pro-image", "image", "Nano Banana Pro"),
    Model("nano21", "gemini-nano-banana-2.1", "image", "Nano Banana 2.1"),
    Model("nano", "gemini-2.5-flash-image", "image", "Nano Banana"),
    # Video (AI Studio's Veo page now points to Gemini Omni)
    Model("omni", "gemini-omni-1.2-flash", "video", "Gemini Omni 1.2 Flash"),
    Model("omni-1.1", "gemini-omni-1.1-flash", "video", "Gemini Omni 1.1 Flash"),
]

DEFAULT_IMAGE = "nano2"
DEFAULT_VIDEO = "omni"

IMAGE_ASPECTS = ["Auto", "1:1", "9:16", "16:9", "3:4", "4:3", "3:2", "2:3", "5:4",
                 "4:5", "21:9", "4:1", "1:4", "8:1", "1:8"]
IMAGE_RESOLUTIONS = ["512", "1K", "2K", "4K"]
VIDEO_ASPECTS = ["Auto", "16:9", "9:16"]
VIDEO_RESOLUTIONS = ["360p", "720p", "1080p", "4k"]
VIDEO_MIN_SEC, VIDEO_MAX_SEC = 3, 15


def resolve(name: str, kind: str) -> str:
    """Return a model id from an alias or a raw model id."""
    for m in MODELS:
        if name in (m.alias, m.model_id):
            if m.kind != kind:
                raise ValueError(f"{name} is a {m.kind} model, not {kind}")
            return m.model_id
    # Unknown: allow raw ids so new models work without a release.
    return name
