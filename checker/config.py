"""Paths and settings. Everything can be overridden with environment variables (see README)."""
import os
import platform
from pathlib import Path

ROOT = Path(os.environ.get("CHECKER_ROOT", Path(__file__).resolve().parent.parent))
DATA = ROOT / "data"
REPORTS = Path(os.environ.get("CHECKER_REPORTS", ROOT / "reports"))
CACHE = DATA / "cache"
ROBOT = Path(os.environ.get("ROBOT_JAR", ROOT / "tools" / "robot.jar"))

# PMDco versions to test against, oldest first: (label, file)
PMDCO_VERSIONS = [(v, DATA / "pmdco" / f"{v}.ttl")
                  for v in os.environ.get("PMDCO_VERSIONS", "3.0.0 3.1.0 3.1.1 3.1.2").split()]
# older PMDco versions: only used to recognise and remove a bundled PMDco copy, not tested against
PMDCO_ARCHIVE = sorted((DATA / "pmdco" / "archive").glob("*.ttl"))
# version used as the common basis for pairwise comparison with other application ontologies
PAIR_BASE = os.environ.get("PAIR_BASE_VERSION", "3.1.2")
UNRELEASED = set(os.environ.get("UNRELEASED_VERSIONS", "").split())

MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "50"))
KONCLUDE_THREADS = os.environ.get("KONCLUDE_THREADS", "AUTO")
# Konclude occasionally hangs (observed: ~15 min for inputs it normally classifies in 10 s). Each run is limited
# to KONCLUDE_TIMEOUT seconds and repeated up to KONCLUDE_RETRIES times.
KONCLUDE_TIMEOUT = int(os.environ.get("KONCLUDE_TIMEOUT", "300"))
KONCLUDE_RETRIES = int(os.environ.get("KONCLUDE_RETRIES", "2"))
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")


def konclude_binary() -> Path:
    """Pick the Konclude build for this CPU by ELF header (file names of the FIZ builds are unreliable)."""
    if os.environ.get("KONCLUDE"):
        return Path(os.environ["KONCLUDE"])
    want = {"x86_64": 0x3E, "amd64": 0x3E, "aarch64": 0xB7, "arm64": 0xB7}.get(platform.machine().lower())
    for f in sorted((ROOT / "tools").glob("Konclude*")):
        head = f.read_bytes()[:20]
        if head[:4] == b"\x7fELF" and int.from_bytes(head[18:20], "little") == want:
            f.chmod(f.stat().st_mode | 0o111)
            return f
    raise FileNotFoundError(f"no Konclude binary for {platform.machine()} in {ROOT / 'tools'}")
