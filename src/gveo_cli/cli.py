from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from . import __version__, studio
from .models import (DEFAULT_IMAGE, DEFAULT_VIDEO, IMAGE_ASPECTS, IMAGE_RESOLUTIONS, MODELS,
                     VIDEO_ASPECTS, VIDEO_MAX_SEC, VIDEO_MIN_SEC, VIDEO_RESOLUTIONS, resolve)

EXIT_NOT_SIGNED_IN = 3
EXIT_FAILED = 4


def _emit(as_json: bool, payload: dict) -> None:
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=False, indent=2))


def _logger(as_json: bool):
    return (lambda m: click.echo(m, err=True)) if as_json else click.echo


def _common(f):
    opts = [
        click.option("-o", "--out", "out_dir", default="outputs", show_default=True,
                     type=click.Path(file_okay=False), help="Output folder."),
        click.option("--headless", is_flag=True,
                     help="Hide the browser. AI Studio currently refuses headless runs (Permission denied)."),
        click.option("--timeout", default=600, show_default=True, help="Seconds to wait per run."),
        click.option("-n", "--count", default=1, show_default=True, help="Number of runs."),
        click.option("--allow-api-key", is_flag=True,
                     help="Run even if an API key is selected in AI Studio (billed usage)."),
        click.option("--json", "as_json", is_flag=True, help="Print results as JSON."),
    ]
    for o in reversed(opts):
        f = o(f)
    return f


def _run(kind, model, prompt, out_dir, headless, timeout, count, allow_api_key, as_json, **kw):
    model_id = resolve(model, kind)
    log = _logger(as_json)
    all_files, errors = [], []
    for i in range(count):
        if count > 1:
            log(f"[{i + 1}/{count}]")
        try:
            r = studio.generate(kind=kind, model_id=model_id, prompt=prompt, out_dir=Path(out_dir),
                                headless=headless, timeout_s=timeout, allow_api_key=allow_api_key,
                                log=log, **kw)
        except studio.NotSignedIn as e:
            _emit(as_json, {"ok": False, "error": str(e)})
            if not as_json:
                click.secho(str(e), fg="red", err=True)
            sys.exit(EXIT_NOT_SIGNED_IN)
        except studio.GveoError as e:
            errors.append(str(e))
            if not as_json:
                click.secho(f"Error: {e}", fg="red", err=True)
            continue
        all_files += r.files
        if not as_json:
            for f in r.files:
                click.secho(f"Saved {f}", fg="green")
            click.echo(f"  prompt: {r.url}")
    _emit(as_json, {"ok": not errors, "model": model_id, "files": all_files, "errors": errors})
    if errors and not all_files:
        sys.exit(EXIT_FAILED)


@click.group()
@click.version_option(__version__)
def main():
    """gveo: generate images and videos with Google AI Studio's free UI quota."""


@main.command()
@click.option("--timeout", default=600, show_default=True)
def login(timeout):
    """Open a browser window and sign in to Google AI Studio once."""
    click.echo(f"A browser window will open. Sign in, then wait. Profile: {studio.PROFILE_DIR}")
    try:
        acct = studio.login(timeout)
    except studio.GveoError as e:
        click.secho(str(e), fg="red", err=True)
        sys.exit(EXIT_NOT_SIGNED_IN)
    click.secho(f"Signed in{': ' + acct if acct else ''}.", fg="green")


@main.command()
@click.option("--headed", is_flag=True)
@click.option("--json", "as_json", is_flag=True)
def status(headed, as_json):
    """Check the saved session and API-key selection."""
    info = studio.status(headless=not headed)
    if as_json:
        click.echo(json.dumps(info, ensure_ascii=False, indent=2))
    else:
        for k, v in info.items():
            click.echo(f"{k:10} {v}")
        if info["api_key"] and "No API key" not in info["api_key"]:
            click.secho("Warning: an API key is selected; generations would be billed.", fg="yellow")
    sys.exit(0 if info["signed_in"] else EXIT_NOT_SIGNED_IN)


@main.command("models")
def models_cmd():
    """List model aliases."""
    for m in MODELS:
        click.echo(f"{m.kind:6} {m.alias:11} {m.model_id:30} {m.name}")


@main.command()
@click.argument("prompt")
@click.option("-m", "--model", default=DEFAULT_IMAGE, show_default=True, help="Alias or model id.")
@click.option("-a", "--aspect", type=click.Choice(IMAGE_ASPECTS), help="Aspect ratio.")
@click.option("-r", "--resolution", type=click.Choice(IMAGE_RESOLUTIONS), help="Image resolution.")
@click.option("-i", "--ref", "refs", multiple=True, type=click.Path(exists=True, dir_okay=False),
              help="Reference image(s) for editing / image-to-image. Repeatable.")
@_common
def image(prompt, model, aspect, resolution, refs, **common):
    """Generate image(s) from PROMPT (Nano Banana)."""
    _run("image", model, prompt, aspect=aspect, resolution=resolution, refs=list(refs), **common)


@main.command()
@click.argument("prompt")
@click.option("-m", "--model", default=DEFAULT_VIDEO, show_default=True, help="Alias or model id.")
@click.option("-a", "--aspect", type=click.Choice(VIDEO_ASPECTS), help="Aspect ratio.")
@click.option("-r", "--resolution", type=click.Choice(VIDEO_RESOLUTIONS), help="Video resolution.")
@click.option("-d", "--duration", type=click.IntRange(VIDEO_MIN_SEC, VIDEO_MAX_SEC),
              help="Length in seconds (3-15).")
@click.option("-i", "--ref", "refs", multiple=True, type=click.Path(exists=True, dir_okay=False),
              help="Start frame / reference image or video. Repeatable.")
@_common
def video(prompt, model, aspect, resolution, duration, refs, **common):
    """Generate a video from PROMPT (Gemini Omni)."""
    _run("video", model, prompt, aspect=aspect, resolution=resolution, duration=duration,
         refs=list(refs), **common)


@main.command("mcp")
def mcp_cmd():
    """Run the MCP server over stdio (for Claude and other MCP clients)."""
    from .mcp_server import run
    run()


if __name__ == "__main__":
    main()
