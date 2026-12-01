"""MCP server exposing gveo to Claude and other MCP clients (stdio).

stdout carries the MCP protocol, so all progress goes to stderr.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Literal

import anyio
try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP

from . import studio
from .models import DEFAULT_IMAGE, DEFAULT_VIDEO, MODELS, resolve

OUT_DIR = Path(os.environ.get("GVEO_OUT", studio.HOME / "outputs"))

mcp = FastMCP(
    "gveo",
    instructions=(
        "Generate images (Nano Banana) and videos (Gemini Omni) with Google AI Studio's free web "
        "quota on the user's signed-in account. Each call opens a visible Chrome window for "
        "~20 s (image) to ~1-2 min (video). Results are saved locally; the tool returns file paths. "
        "If a tool reports the user is not signed in, ask them to run `gveo login` in a terminal."
    ),
)

# One browser profile can only be open once at a time.
_lock = anyio.Lock()


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


async def _generate(kind: str, model: str, prompt: str, out_dir: str | None, **kw) -> dict:
    model_id = resolve(model, kind)
    target = Path(out_dir).expanduser() if out_dir else OUT_DIR
    async with _lock:
        try:
            r = await anyio.to_thread.run_sync(
                lambda: studio.generate(kind=kind, model_id=model_id, prompt=prompt,
                                        out_dir=target, headless=False, log=_log, **kw))
        except studio.NotSignedIn as e:
            return {"ok": False, "error": f"{e} (run `gveo login` in a terminal)"}
        except studio.GveoError as e:
            return {"ok": False, "error": str(e), "debug_dir": str(studio.HOME / "debug")}
    return {"ok": True, "model": model_id,
            "files": [str(Path(f).resolve()) for f in r.files], "prompt_url": r.url}


@mcp.tool()
async def generate_image(
    prompt: str,
    model: str = DEFAULT_IMAGE,
    aspect_ratio: Literal["Auto", "1:1", "9:16", "16:9", "3:4", "4:3", "3:2", "2:3", "5:4",
                          "4:5", "21:9", "4:1", "1:4", "8:1", "1:8"] | None = None,
    resolution: Literal["512", "1K", "2K", "4K"] | None = None,
    reference_images: list[str] | None = None,
    out_dir: str | None = None,
) -> dict:
    """Generate one image with a Nano Banana model in Google AI Studio (free UI quota).

    model: alias (nano2, nano2-lite, nano-pro, nano21, nano) or a raw model id.
    reference_images: absolute paths of local images to edit or use as references.
    out_dir: folder to save into (default ~/.gveo/outputs). Returns saved file paths.
    """
    return await _generate("image", model, prompt, out_dir, aspect=aspect_ratio,
                           resolution=resolution, refs=reference_images or [])


@mcp.tool()
async def generate_video(
    prompt: str,
    model: str = DEFAULT_VIDEO,
    aspect_ratio: Literal["Auto", "16:9", "9:16"] | None = None,
    resolution: Literal["360p", "720p", "1080p", "4k"] | None = None,
    duration_seconds: int | None = None,
    reference_files: list[str] | None = None,
    out_dir: str | None = None,
) -> dict:
    """Generate a video (mp4 with audio) with Gemini Omni in Google AI Studio (free UI quota).

    model: alias (omni = Omni 1.2 Flash, omni-1.1) or a raw model id.
    duration_seconds: 3-15. reference_files: absolute paths of a start-frame image or
    reference images/videos. Takes about 1-2 minutes. Returns saved file paths.
    """
    if duration_seconds is not None and not 3 <= duration_seconds <= 15:
        return {"ok": False, "error": "duration_seconds must be between 3 and 15"}
    return await _generate("video", model, prompt, out_dir, aspect=aspect_ratio,
                           resolution=resolution, duration=duration_seconds,
                           refs=reference_files or [])


@mcp.tool()
def list_models() -> list[dict]:
    """List the image and video model aliases gveo knows."""
    return [{"alias": m.alias, "model_id": m.model_id, "kind": m.kind, "name": m.name}
            for m in MODELS]


@mcp.tool()
async def check_status() -> dict:
    """Check whether the saved AI Studio session is signed in and no API key is selected."""
    async with _lock:
        return await anyio.to_thread.run_sync(lambda: studio.status(headless=True))


def run() -> None:
    mcp.run()


if __name__ == "__main__":
    run()
