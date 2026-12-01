"""Drive Google AI Studio's playground with Playwright.

Everything runs in the user's own signed-in browser profile, with no API key
selected, which AI Studio bills as free UI usage.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from playwright.sync_api import BrowserContext, Page, TimeoutError as PWTimeout, sync_playwright

BASE = "https://aistudio.google.com"
HOME = Path(os.environ.get("GVEO_HOME", Path.home() / ".gveo"))
PROFILE_DIR = HOME / "profile"

EXT = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp",
       "video/mp4": "mp4", "video/webm": "webm"}

ERROR_HINTS = re.compile(
    r"quota|rate limit|limit reached|exceeded|try again|failed|error|unavailable|blocked|"
    r"couldn.t|could not|not able|policy|safety", re.I)


class GveoError(RuntimeError):
    pass


class NotSignedIn(GveoError):
    pass


@dataclass
class Result:
    files: list[str] = field(default_factory=list)
    url: str = ""
    message: str = ""


def _launch(p, headless: bool) -> BrowserContext:
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    kwargs = dict(
        user_data_dir=str(PROFILE_DIR),
        headless=headless,
        viewport={"width": 1400, "height": 900},
        accept_downloads=True,
        args=["--disable-blink-features=AutomationControlled"],
        ignore_default_args=["--enable-automation"],
    )
    channel = os.environ.get("GVEO_BROWSER_CHANNEL", "chrome")
    try:
        return p.chromium.launch_persistent_context(channel=channel, **kwargs)
    except Exception:
        # Fall back to Playwright's bundled Chromium.
        return p.chromium.launch_persistent_context(**kwargs)


def _signed_in(page: Page) -> bool:
    return "accounts.google.com" not in page.url and page.url.startswith(BASE)


# ---------------------------------------------------------------- login

def login(timeout_s: int = 600) -> str:
    """Open a visible browser and wait for the user to finish signing in."""
    with sync_playwright() as p:
        ctx = _launch(p, headless=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(f"{BASE}/prompts/new_chat", wait_until="domcontentloaded")
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if _has_session_cookie(ctx) and any(_signed_in(pg) for pg in ctx.pages):
                break
            time.sleep(1)
        else:
            ctx.close()
            raise NotSignedIn("Timed out waiting for sign-in.")
        page = next(pg for pg in ctx.pages if _signed_in(pg))
        try:
            page.goto(f"{BASE}/prompts/new_chat", wait_until="domcontentloaded")
            page.locator("ms-prompt-box textarea").wait_for(timeout=30000)
        except Exception:
            pass
        account = _account(page)
        ctx.close()
        return account


def _has_session_cookie(ctx: BrowserContext) -> bool:
    try:
        names = {c["name"] for c in ctx.cookies("https://aistudio.google.com")}
    except Exception:
        return False
    return bool(names & {"SAPISID", "__Secure-1PSID", "__Secure-3PAPISID"})


def _account(page: Page) -> str:
    loc = page.locator('button[aria-label^="Google Account"]')
    try:
        return (loc.first.get_attribute("aria-label", timeout=5000) or "").replace("Google Account: ", "")
    except PWTimeout:
        return ""


def status(headless: bool = True) -> dict:
    with sync_playwright() as p:
        ctx = _launch(p, headless=headless)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(f"{BASE}/prompts/new_chat", wait_until="domcontentloaded")
        try:
            page.locator("ms-prompt-box textarea").wait_for(timeout=30000)
        except PWTimeout:
            pass
        ok = _signed_in(page)
        info = {"signed_in": ok, "account": _account(page) if ok else "",
                "api_key": _api_key_label(page) if ok else "", "profile": str(PROFILE_DIR)}
        ctx.close()
        return info


# ---------------------------------------------------------------- helpers

def _api_key_label(page: Page) -> str:
    """aria-label of the prompt box's API-key button, e.g. 'No API key selected'."""
    loc = page.locator("ms-prompt-box ms-paid-api-key-button button, ms-paid-api-key-button button")
    try:
        loc.first.wait_for(state="attached", timeout=10000)
        return (loc.first.get_attribute("aria-label") or loc.first.inner_text()).strip()
    except PWTimeout:
        return ""


def _open_settings(page: Page) -> None:
    panel_select = page.locator("ms-right-side-panel mat-select, ms-right-side-panel input")
    if not panel_select.first.is_visible():
        page.locator('button[aria-label="Toggle run settings panel"]').click()
        panel_select.first.wait_for(state="visible", timeout=10000)


def _close_settings(page: Page) -> None:
    btn = page.locator('button[aria-label="Close run settings panel"]')
    if btn.count() and btn.first.is_visible():
        btn.first.click()


def _set_select(page: Page, label: str, value: str) -> None:
    sel = page.locator(f'ms-right-side-panel mat-select[aria-label="{label}"]')
    if not sel.count():
        raise GveoError(f"Setting '{label}' is not available for this model.")
    if sel.first.inner_text().strip() == value:
        return
    sel.first.click()
    opt = page.locator("mat-option").filter(has_text=re.compile(rf"^\s*{re.escape(value)}\s*$"))
    try:
        opt.first.click(timeout=5000)
    except PWTimeout:
        opts = page.locator("mat-option").all_inner_texts()
        page.keyboard.press("Escape")
        raise GveoError(f"'{value}' is not an option for {label}. Options: {[o.strip() for o in opts]}")
    page.wait_for_timeout(300)


def _set_number(page: Page, label: str, value: int | float) -> None:
    box = page.locator(f'ms-right-side-panel input[type=text][aria-label="{label}"]')
    box.first.click(click_count=3)
    page.keyboard.type(str(value))
    page.keyboard.press("Tab")
    page.wait_for_timeout(300)
    got = page.locator(f'ms-right-side-panel input[type=range][aria-label="{label}"]').first.input_value()
    if str(got) != str(value):
        raise GveoError(f"Could not set {label} to {value} (UI shows {got}).")


def _attach(page: Page, files: list[str]) -> None:
    if not files:
        return
    paths = [str(Path(f).resolve()) for f in files]
    for f in paths:
        if not Path(f).is_file():
            raise GveoError(f"File not found: {f}")
    box = page.locator("ms-prompt-box")
    before = box.locator("img, video, ms-file-chunk, [class*=chip]").count()
    page.locator('input[type=file]').first.set_input_files(paths)
    # Some accounts get a one-time acknowledgement dialog on first upload.
    for name in ("Acknowledge", "I agree", "Agree", "Continue", "OK", "Got it"):
        b = page.locator("mat-dialog-container button").filter(has_text=re.compile(rf"^\s*{name}\s*$"))
        if b.count() and b.first.is_visible():
            b.first.click()
            break
    deadline = time.time() + 120
    while time.time() < deadline:
        n = box.locator("img, video, ms-file-chunk, [class*=chip]").count()
        busy = box.locator("mat-progress-spinner, mat-spinner, [role=progressbar]").count()
        if n >= before + len(paths) and not busy:
            return
        time.sleep(0.5)
    raise GveoError("Timed out waiting for the reference upload to finish.")


def _media_in_turns(page: Page, start: int) -> list[str]:
    """Return blob/http URLs of generated media in chat turns from index `start`."""
    return page.evaluate(
        """(start) => {
            const turns = [...document.querySelectorAll('ms-chat-turn')].slice(start);
            const urls = [];
            for (const t of turns) {
              if (!t.querySelector('[data-turn-role="Model"]')) continue;
              for (const el of t.querySelectorAll('ms-image-chunk img, ms-video-generation-gallery-video video, ms-video-chunk video')) {
                const u = el.currentSrc || el.src; if (u && !urls.includes(u)) urls.push(u);
              }
            }
            return urls;
        }""",
        start,
    )


def _fetch(page: Page, url: str) -> tuple[bytes, str]:
    data = page.evaluate(
        """async (url) => {
            const b = await (await fetch(url)).blob();
            const buf = new Uint8Array(await b.arrayBuffer());
            let s = ''; const CH = 0x8000;
            for (let i = 0; i < buf.length; i += CH) s += String.fromCharCode.apply(null, buf.subarray(i, i + CH));
            return {type: b.type, b64: btoa(s)};
        }""",
        url,
    )
    return base64.b64decode(data["b64"]), data["type"]


def _submit(page: Page, turns_before: int, wait_s: int = 120) -> None:
    """Click Run once it is enabled (uploads can keep it disabled) and confirm a turn appears."""
    btn = page.locator("ms-run-button button").first
    deadline = time.time() + wait_s
    while time.time() < deadline:
        if btn.get_attribute("aria-disabled") != "true" and btn.is_enabled():
            btn.click()
            for _ in range(20):
                if page.locator("ms-chat-turn").count() > turns_before:
                    return
                time.sleep(0.5)
        time.sleep(1)
    raise GveoError("Could not submit the prompt (Run stayed disabled).")


def _is_running(page: Page) -> bool:
    txt = page.locator("ms-run-button").first.inner_text()
    return "Stop" in txt


def _slug(text: str, n: int = 40) -> str:
    s = re.sub(r"[^\w\-]+", "_", text.strip(), flags=re.UNICODE).strip("_")
    return (s[:n] or "gveo").rstrip("_")


# ---------------------------------------------------------------- generate

def generate(
    *,
    kind: str,
    model_id: str,
    prompt: str,
    out_dir: Path,
    refs: list[str] | None = None,
    aspect: str | None = None,
    resolution: str | None = None,
    duration: int | None = None,
    headless: bool = True,
    timeout_s: int = 600,
    allow_api_key: bool = False,
    log=print,
) -> Result:
    out_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        ctx = _launch(p, headless=headless)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            log(f"Opening AI Studio ({model_id}) ...")
            page.goto(f"{BASE}/prompts/new_chat?model={model_id}", wait_until="domcontentloaded")
            try:
                page.locator("ms-prompt-box textarea").wait_for(timeout=60000)
            except PWTimeout:
                if not _signed_in(page):
                    raise NotSignedIn("Not signed in. Run `gveo login` first.")
                raise GveoError("AI Studio did not load the prompt box.")
            if not _signed_in(page):
                raise NotSignedIn("Not signed in. Run `gveo login` first.")

            key = _api_key_label(page)
            if key and "No API key" not in key and not allow_api_key:
                raise GveoError(
                    f"An API key is selected in AI Studio ({key}); generations would be billed to it. "
                    "Deselect it in the UI, or pass --allow-api-key.")

            # Settings
            if aspect or resolution or duration:
                _open_settings(page)
                if aspect:
                    _set_select(page, "Aspect ratio", aspect)
                if resolution:
                    _set_select(page, "Video Resolution" if kind == "video" else "Resolution", resolution)
                if duration:
                    _set_number(page, "Video duration in seconds", duration)
            _close_settings(page)

            _attach(page, refs or [])

            turns_before = page.locator("ms-chat-turn").count()
            ta = page.locator("ms-prompt-box textarea")
            ta.click()
            ta.fill(prompt)
            log("Submitting ...")
            _submit(page, turns_before)

            # Wait for the run to start, then to finish.
            started = time.time()
            while time.time() - started < 30 and not _is_running(page):
                if _media_in_turns(page, turns_before):
                    break
                time.sleep(0.5)
            deadline = time.time() + timeout_s
            last_log = 0.0
            while _is_running(page):
                if time.time() > deadline:
                    raise GveoError(f"Timed out after {timeout_s}s; the run is still going in AI Studio.")
                if time.time() - last_log > 15:
                    log(f"  generating ... {int(time.time() - started)}s")
                    last_log = time.time()
                time.sleep(1)
            page.wait_for_timeout(1500)

            # Video elements may need a moment to receive their blob src.
            urls: list[str] = []
            for _ in range(60):
                urls = _media_in_turns(page, turns_before)
                if urls:
                    break
                page.wait_for_timeout(500)

            res = Result(url=page.url)
            last_text = page.evaluate(
                "(s)=>[...document.querySelectorAll('ms-chat-turn')].slice(s).map(t=>t.innerText).join('\\n')",
                turns_before)
            if not urls:
                lines = [l.strip() for l in last_text.splitlines() if l.strip()]
                msg = next((l for l in lines if ERROR_HINTS.search(l)), " / ".join(lines[-5:]))
                raise GveoError(f"No {kind} was returned. AI Studio said: {msg or '(nothing)'}")

            stamp = time.strftime("%Y%m%d-%H%M%S")
            seen: set[str] = set()
            for u in urls:
                data, mime = _fetch(page, u)
                h = hashlib.sha256(data).hexdigest()
                if h in seen:
                    continue
                seen.add(h)
                ext = EXT.get(mime.split(";")[0], "mp4" if kind == "video" else "png")
                path = out_dir / f"{stamp}_{_slug(prompt)}_{len(seen)}.{ext}"
                path.write_bytes(data)
                res.files.append(str(path))
            res.message = "\n".join(
                l for l in last_text.splitlines()
                if l.strip() and l.strip() not in {
                    "more_vert", "thumb_up", "thumb_down", "fullscreen", "download", "drive_export",
                    "play_circle", "edit", "Model", "content_copy"}
                and not re.match(r"^\d+:\d+ / \d+:\d+$", l.strip())
            ).strip()
            return res
        except GveoError:
            _dump(ctx)
            raise
        finally:
            ctx.close()


def _dump(ctx: BrowserContext) -> None:
    """Save a screenshot and the visible text for troubleshooting."""
    try:
        d = HOME / "debug"
        d.mkdir(parents=True, exist_ok=True)
        page = ctx.pages[-1]
        stamp = time.strftime("%Y%m%d-%H%M%S")
        page.screenshot(path=str(d / f"{stamp}.png"), full_page=True)
        (d / f"{stamp}.txt").write_text(page.url + "\n\n" + page.inner_text("body"), encoding="utf-8")
    except Exception:
        pass
