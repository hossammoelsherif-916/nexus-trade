"""التحديثات: بيشوف لو فيه نسخة أحدث على GitLab، ويحدّث البرنامج بدوسة واحدة.

رقم النسخة في ملف VERSION. لو المشروع على GitLab private، محتاج توكن قراءة
(Personal Access Token بصلاحية read_api) بيتحفظ على جهازك بس في nexus_secrets.json.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / "VERSION"
SECRETS = ROOT / "nexus_secrets.json"
PROJECT_ID = "90234239"
API = f"https://gitlab.com/api/v4/projects/{PROJECT_ID}/repository"
BRANCH = "main"

# حاجات على جهازك مش بنلمسها وقت التحديث
KEEP = {".venv", "venv", "nexus_secrets.json", "alerts_config.json", ".alerts_state.json", ".git"}


def local_version() -> str:
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return "0"


def _parse(v: str) -> tuple:
    try:
        return tuple(int(x) for x in v.strip().split("."))
    except ValueError:
        return (0,)


def is_newer(remote: str, local: str) -> bool:
    return _parse(remote) > _parse(local)


def load_token() -> str:
    try:
        return json.loads(SECRETS.read_text(encoding="utf-8")).get("gitlab_token", "").strip()
    except (OSError, ValueError):
        return ""


def save_token(token: str) -> None:
    data = {}
    if SECRETS.exists():
        try:
            data = json.loads(SECRETS.read_text(encoding="utf-8"))
        except ValueError:
            data = {}
    data["gitlab_token"] = token.strip()
    SECRETS.write_text(json.dumps(data), encoding="utf-8")


def _get(url: str, timeout: float) -> bytes:
    headers = {"User-Agent": "nexus-trade-updater"}
    token = load_token()
    if token:
        headers["PRIVATE-TOKEN"] = token
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
        return r.read()


def remote_version(timeout: float = 8) -> str | None:
    """رقم آخر نسخة على GitLab، أو None لو مش قادر يوصل (مفيش نت أو محتاج توكن)."""
    try:
        return _get(f"{API}/files/VERSION/raw?ref={BRANCH}", timeout).decode("utf-8").strip()
    except Exception:  # noqa: BLE001
        return None


def check() -> dict:
    local = local_version()
    remote = remote_version()
    return {"local": local, "remote": remote, "available": bool(remote) and is_newer(remote, local)}


def apply_update(timeout: float = 300) -> str:
    """ينزّل آخر نسخة ويحطها مكان القديمة (من غير ما يلمس .venv والإعدادات والمفاتيح)."""
    data = _get(f"{API}/archive.zip?sha={BRANCH}", timeout)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        prefix = names[0].split("/")[0] + "/"
        for name in names:
            rel = name[len(prefix):]
            if not rel or rel.split("/")[0] in KEEP:
                continue
            dest = ROOT / rel
            if name.endswith("/"):
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(name) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
    # مكتبات جديدة لو اتضافت
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")],
                   cwd=ROOT, check=False)
    return local_version()


def restart_app() -> bool:
    """على ويندوز: يقفل البرنامج ويفتحه تاني بالنسخة الجديدة."""
    if sys.platform != "win32":
        return False
    win = ROOT / "windows"
    cmd = (f"Start-Sleep 2; & '{win / 'stop.ps1'}'; Start-Sleep 2; & '{win / 'launch.ps1'}'")
    subprocess.Popen(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass", "-Command", cmd],
        creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        close_fds=True,
    )
    return True
