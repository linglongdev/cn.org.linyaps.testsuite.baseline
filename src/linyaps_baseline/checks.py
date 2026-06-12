from __future__ import annotations

import os
import shutil
import stat
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from .models import CheckResult


CheckFunc = Callable[[], CheckResult]


def _mode(path: Path) -> int | None:
    try:
        return stat.S_IMODE(path.stat().st_mode)
    except OSError:
        return None


def _format_mode(mode: int | None) -> str | None:
    return None if mode is None else oct(mode)


def _path_type(path: Path) -> str:
    if path.is_symlink():
        return "symlink"
    if path.is_dir():
        return "directory"
    if path.is_file():
        return "file"
    if path.exists():
        return "other"
    return "missing"


def check_filesystem_structure() -> CheckResult:
    result = CheckResult.create("filesystem_structure")
    expected = ["/", "/usr", "/etc", "/tmp", "/proc", "/dev"]
    entries = []
    missing = []

    for raw_path in expected:
        path = Path(raw_path)
        path_type = _path_type(path)
        mode = _mode(path)
        entries.append(
            {
                "path": raw_path,
                "type": path_type,
                "mode": _format_mode(mode),
            }
        )
        if path_type == "missing":
            missing.append(raw_path)

    if missing:
        return result(
            "fail",
            f"Missing expected paths: {', '.join(missing)}",
            {"paths": entries},
        )

    return result(
        "pass",
        "Expected container filesystem paths are present.",
        {"paths": entries},
    )


def check_filesystem_permissions() -> CheckResult:
    result = CheckResult.create("filesystem_permissions")
    checks = []
    failures = []
    warnings = []

    tmp_mode = _mode(Path("/tmp"))
    tmp_ok = tmp_mode is not None and bool(tmp_mode & stat.S_IWOTH) and bool(tmp_mode & stat.S_ISVTX)
    checks.append(
        {
            "path": "/tmp",
            "expectation": "world-writable sticky directory",
            "mode": _format_mode(tmp_mode),
            "ok": tmp_ok,
        }
    )
    if not tmp_ok:
        failures.append("/tmp is expected to be world-writable and sticky")

    for raw_path in ["/", "/usr", "/etc"]:
        mode = _mode(Path(raw_path))
        ok = mode is not None and not bool(mode & stat.S_IWOTH)
        checks.append(
            {
                "path": raw_path,
                "expectation": "not world-writable",
                "mode": _format_mode(mode),
                "ok": ok,
            }
        )
        if not ok:
            warnings.append(f"{raw_path} is world-writable or unavailable")

    if failures:
        return result(
            "fail",
            "Critical filesystem permission checks failed.",
            {"checks": checks, "failures": failures, "warnings": warnings},
        )

    if warnings:
        return result(
            "warn",
            "Some filesystem permissions differ from the baseline.",
            {"checks": checks, "warnings": warnings},
        )

    return result(
        "pass",
        "Filesystem permissions match the baseline.",
        {"checks": checks},
    )


def check_builtin_commands() -> CheckResult:
    result = CheckResult.create("builtin_commands")
    required = ["sh", "python3", "ls", "cat", "mount", "findmnt", "date"]
    resolved = {name: shutil.which(name) for name in required}
    missing = [name for name, path in resolved.items() if path is None]

    path_commands = []
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory:
            continue
        path = Path(directory)
        if not path.is_dir():
            continue
        try:
            for item in path.iterdir():
                if item.is_file() and os.access(item, os.X_OK):
                    path_commands.append(item.name)
        except OSError:
            continue

    details = {
        "required": resolved,
        "path": os.environ.get("PATH", ""),
        "command_count": len(set(path_commands)),
        "commands": sorted(set(path_commands)),
    }

    if missing:
        return result(
            "fail",
            f"Missing required commands: {', '.join(missing)}",
            details,
        )

    return result(
        "pass",
        "Required built-in commands are available.",
        details,
    )


def check_timezone() -> CheckResult:
    result = CheckResult.create("timezone")
    localtime = Path("/etc/localtime")
    timezone_file = Path("/etc/timezone")
    details = {
        "TZ": os.environ.get("TZ"),
        "time.tzname": time.tzname,
        "time.timezone": time.timezone,
        "/etc/localtime": {
            "exists": localtime.exists(),
            "type": _path_type(localtime),
            "target": os.readlink(localtime) if localtime.is_symlink() else None,
        },
        "/etc/timezone": None,
    }

    if timezone_file.is_file():
        try:
            details["/etc/timezone"] = timezone_file.read_text(encoding="utf-8").strip()
        except OSError as exc:
            details["/etc/timezone"] = f"unreadable: {exc}"

    if not localtime.exists() and not os.environ.get("TZ"):
        return result(
            "warn",
            "No timezone source found through /etc/localtime or TZ.",
            details,
        )

    return result(
        "pass",
        "Timezone information is available.",
        details,
    )


def _parse_mountinfo() -> list[dict[str, str]]:
    mountinfo = Path("/proc/self/mountinfo")
    mounts = []
    try:
        lines = mountinfo.read_text(encoding="utf-8").splitlines()
    except OSError:
        return mounts

    for line in lines:
        parts = line.split()
        if len(parts) < 10 or "-" not in parts:
            continue
        separator = parts.index("-")
        mounts.append(
            {
                "mount_id": parts[0],
                "parent_id": parts[1],
                "root": parts[3],
                "mount_point": parts[4],
                "options": parts[5],
                "filesystem": parts[separator + 1],
                "source": parts[separator + 2] if len(parts) > separator + 2 else "",
            }
        )
    return mounts


def check_mount_points() -> CheckResult:
    result = CheckResult.create("mount_points")
    mounts = _parse_mountinfo()
    mount_points = {item["mount_point"] for item in mounts}
    expected = ["/", "/proc", "/dev"]
    missing = [mount for mount in expected if mount not in mount_points]

    details = {
        "expected": expected,
        "mount_count": len(mounts),
        "mounts": mounts,
    }

    if not mounts:
        return result(
            "fail",
            "Unable to read /proc/self/mountinfo.",
            details,
        )

    if missing:
        return result(
            "fail",
            f"Missing expected mount points: {', '.join(missing)}",
            details,
        )

    return result(
        "pass",
        "Expected mount points are present.",
        details,
    )


def check_media_mount_propagation() -> CheckResult:
    result = CheckResult.create("media_mount_propagation")
    mounts = _parse_mountinfo()
    media_mount = next((item for item in mounts if item["mount_point"] == "/media"), None)
    details = {
        "mount": media_mount,
        "expected_propagation": "private,slave",
        "command": ["findmnt", "-n", "-o", "PROPAGATION", "/media"],
    }

    if media_mount is None:
        return result(
            "pass",
            "/media is not mounted.",
            details,
        )

    findmnt = shutil.which("findmnt")
    details["findmnt"] = findmnt
    if findmnt is None:
        return result(
            "fail",
            "Unable to check /media propagation because findmnt is unavailable.",
            details,
        )

    try:
        completed = subprocess.run(
            [findmnt, "-n", "-o", "PROPAGATION", "/media"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        details["exception"] = exc.__class__.__name__
        return result(
            "fail",
            f"Unable to check /media propagation: {exc}",
            details,
        )

    propagation = completed.stdout.strip()
    details.update(
        {
            "returncode": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
            "propagation": propagation,
        }
    )

    if completed.returncode != 0:
        return result(
            "fail",
            "findmnt failed while checking /media propagation.",
            details,
        )

    if propagation != "private,slave":
        return result(
            "fail",
            f"/media propagation is {propagation!r}, expected 'private,slave'.",
            details,
        )

    return result(
        "pass",
        "/media propagation is private,slave.",
        details,
    )


REGISTRY: dict[str, CheckFunc] = {
    "filesystem_structure": check_filesystem_structure,
    "filesystem_permissions": check_filesystem_permissions,
    "builtin_commands": check_builtin_commands,
    "media_mount_propagation": check_media_mount_propagation,
    "timezone": check_timezone,
    "mount_points": check_mount_points,
}
