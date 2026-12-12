"""Owner-controlled local-use eligibility for the modeled pilot."""

import hashlib
import os
from pathlib import Path
import stat

from citymind.bounded_json import decode

REVIEW_SHA256 = "88faf60994bef6e27422596134875becea37f6f92a3053f76bd7692ac5b1f09f"


def private_root():
    root = Path.home() / ".citymind-local"
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("Private CityMind state directory required")
    return root


def review_digest(root):
    path = root / "p12-open-meteo-review.md"
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 16384):
            raise PermissionError("Invalid review file")
        digest = hashlib.sha256(stream.read(16385)).hexdigest()
    if digest != REVIEW_SHA256:
        raise PermissionError("Review differs from the reviewed version")
    return digest


def terms(root):
    """Require a private Owner receipt identifying the reviewed terms record."""
    fd = os.open(root / "p12-open-meteo-terms.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 1024):
            raise PermissionError("Invalid terms receipt")
        receipt = decode(stream.read(1025), limit=1024)
    if (set(receipt) != {"review_sha256", "noncommercial_eligibility", "attribution", "cams_reuse", "provider_terms"}
            or any(receipt[key] is not True for key in receipt if key != "review_sha256")
            or receipt["review_sha256"] != review_digest(root)):
        raise PermissionError("Terms review incomplete")
    return receipt["review_sha256"]
