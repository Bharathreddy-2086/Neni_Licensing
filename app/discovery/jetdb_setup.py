"""Install the pinned jetdb CLI release when no executable is configured."""
from __future__ import annotations

import hashlib
import os
import platform
import shutil
import stat
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path


JETDB_VERSION = "0.4.0"
MAX_ARCHIVE_BYTES = 20 * 1024 * 1024
MAX_EXECUTABLE_BYTES = 50 * 1024 * 1024
USER_AGENT = "OMES-jetdb-bootstrap/1.0"

RELEASES = {
    "windows-amd64": (
        "jetdb-x86_64-pc-windows-msvc.zip",
        "dd6fba19169f83dfcfb4c00f387aa378234d30e55f895ca1590540b755b74a87",
    ),
    "linux-amd64": (
        "jetdb-x86_64-unknown-linux-gnu.tar.gz",
        "f3368296620a2ce7775de8a34920b46b42bd5385e546aa60fccd2fec69b5a911",
    ),
    "linux-arm64": (
        "jetdb-aarch64-unknown-linux-gnu.tar.gz",
        "8bca09c23867f77d2ddbc28add8d90c65e20e25f3fb5b3eb0cb0d2f4db41b596",
    ),
}


def _platform_key() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    architecture = {
        "x86_64": "amd64",
        "amd64": "amd64",
        "aarch64": "arm64",
        "arm64": "arm64",
    }.get(machine)
    key = f"{system}-{architecture}" if architecture else ""
    if key not in RELEASES:
        raise RuntimeError(
            f"Automatic jetdb installation is unsupported on {system}/{machine}; "
            "install jetdb-cli 0.4.0 manually and set JETDB to its executable."
        )
    return key


def _usable_executable(path: str | Path) -> Path | None:
    candidate = Path(path).expanduser()
    if not candidate.is_file():
        return None
    try:
        result = subprocess.run(
            [str(candidate), "--help"], capture_output=True, text=True,
            timeout=10, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0 and "jetdb" in (result.stdout + result.stderr).lower():
        return candidate.resolve()
    return None


def _existing_executable() -> Path | None:
    configured = os.environ.get("JETDB")
    if configured:
        executable = _usable_executable(configured)
        if executable:
            return executable
        raise RuntimeError(f"JETDB points to an unusable executable: {configured}")
    discovered = shutil.which("jetdb")
    return _usable_executable(discovered) if discovered else None


def _download_archive(url: str, expected_digest: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    digest = hashlib.sha256()
    total = 0
    with urllib.request.urlopen(request, timeout=60) as response, destination.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_ARCHIVE_BYTES:
                raise RuntimeError("The jetdb release archive exceeded the allowed size.")
            digest.update(chunk)
            output.write(chunk)
    if digest.hexdigest() != expected_digest:
        destination.unlink(missing_ok=True)
        raise RuntimeError("The downloaded jetdb release failed SHA-256 verification.")


def _copy_archive_binary(archive: Path, binary_path: Path, is_zip: bool) -> None:
    license_names = ("LICENSE-MIT", "LICENSE-APACHE")
    if is_zip:
        with zipfile.ZipFile(archive) as source:
            entries = {Path(entry.filename).name: entry for entry in source.infolist()}
            member = entries.get("jetdb.exe")
            if member is None or member.file_size > MAX_EXECUTABLE_BYTES:
                raise RuntimeError("The Windows jetdb archive has no valid jetdb.exe.")
            with source.open(member) as input_file, binary_path.open("wb") as output:
                shutil.copyfileobj(input_file, output)
            for name in license_names:
                license_entry = entries.get(name)
                if license_entry is None:
                    raise RuntimeError(f"The jetdb release archive is missing {name}.")
                with source.open(license_entry) as input_file, (binary_path.parent / name).open("wb") as output:
                    shutil.copyfileobj(input_file, output)
        return

    with tarfile.open(archive, "r:gz") as source:
        entries = {Path(entry.name).name: entry for entry in source.getmembers() if entry.isfile()}
        member = entries.get("jetdb")
        if member is None or member.size > MAX_EXECUTABLE_BYTES:
            raise RuntimeError("The Linux jetdb archive has no valid jetdb executable.")
        input_file = source.extractfile(member)
        if input_file is None:
            raise RuntimeError("Could not read the jetdb binary from its release archive.")
        with input_file, binary_path.open("wb") as output:
            shutil.copyfileobj(input_file, output)
        for name in license_names:
            license_entry = entries.get(name)
            if license_entry is None:
                raise RuntimeError(f"The jetdb release archive is missing {name}.")
            input_file = source.extractfile(license_entry)
            if input_file is None:
                raise RuntimeError(f"Could not read {name} from the jetdb release archive.")
            with input_file, (binary_path.parent / name).open("wb") as output:
                shutil.copyfileobj(input_file, output)
    binary_path.chmod(binary_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def ensure_jetdb(install_dir: str | Path) -> Path:
    """Return a usable jetdb CLI, installing the verified pinned release if needed."""
    existing = _existing_executable()
    if existing:
        return existing

    platform_key = _platform_key()
    archive_name, expected_digest = RELEASES[platform_key]
    install_dir = Path(install_dir).expanduser().resolve()
    install_dir.mkdir(parents=True, exist_ok=True)
    executable_name = "jetdb.exe" if platform_key.startswith("windows-") else "jetdb"
    installed = install_dir / executable_name
    usable = _usable_executable(installed)
    if usable:
        return usable

    release_url = (
        f"https://github.com/dominion525/jetdb/releases/download/"
        f"v{JETDB_VERSION}/{archive_name}"
    )
    with tempfile.TemporaryDirectory(prefix="omes-jetdb-", dir=install_dir) as work_dir:
        work = Path(work_dir)
        archive = work / archive_name
        staged_binary = work / executable_name
        _download_archive(release_url, expected_digest, archive)
        _copy_archive_binary(archive, staged_binary, archive_name.endswith(".zip"))
        if not _usable_executable(staged_binary):
            raise RuntimeError("The verified jetdb binary failed its startup check.")
        try:
            os.replace(staged_binary, installed)
            for name in ("LICENSE-MIT", "LICENSE-APACHE"):
                os.replace(work / name, install_dir / name)
        except OSError:
            usable = _usable_executable(installed)
            if usable:
                return usable
            raise

    executable = _usable_executable(installed)
    if not executable:
        raise RuntimeError(f"jetdb installation did not produce a usable executable at {installed}")
    return executable