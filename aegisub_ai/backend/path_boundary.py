"""Filesystem capability checks for app-owned backend paths.

Startup configuration chooses the trusted root; request values can select
only a single portable component below that root. Never follow redirects,
including Windows junctions/reparse points, even when the target is inside
the same service. These checks are not an OS sandbox against a local
administrator racing filesystem replacement.
"""

import os
import re
import stat
import time
from pathlib import Path, PureWindowsPath


class PathBoundaryError(OSError):
    """Unsafe or unavailable path below an authorized filesystem root."""


def component(value):
    # Normalize neither a separator nor a drive away: identity must match.
    # basename is an additional defense across host path conventions.
    if not isinstance(value, str) or not value or value in (".", ".."):
        raise PathBoundaryError("Invalid path component")
    name = os.path.basename(value)
    if (name != value or re.search(r'[\\/:*?"<>|\x00-\x1f\x7f]', name)
            or name.endswith((" ", ".")) or PureWindowsPath(name).is_reserved()):
        raise PathBoundaryError("Invalid path component")
    return name


def is_link(path):
    info = path.lstat()
    return _redirected(info)


def _redirected(info):
    return (stat.S_ISLNK(info.st_mode) or
            bool(getattr(info, "st_file_attributes", 0) &
                 getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)))


def _check_entry(path, kind, missing_ok, allow_hardlinks=True):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if missing_ok:
            return
        raise
    if _redirected(info):
        raise PathBoundaryError("Linked or redirected path")
    if kind == "file" and not stat.S_ISREG(info.st_mode):
        raise PathBoundaryError("Expected a regular file")
    if not allow_hardlinks and stat.S_ISREG(info.st_mode) and info.st_nlink > 1:
        raise PathBoundaryError("Aliased owned file")
    if kind == "dir" and not stat.S_ISDIR(info.st_mode):
        raise PathBoundaryError("Expected a directory")
    if kind is None and not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise PathBoundaryError("Unsupported filesystem entry")
    return info


def configured_root(path):
    """Resolve explicitly authorized startup root before app-owned traversal."""
    try:
        return Path(path).resolve()
    except (OSError, RuntimeError, ValueError):
        raise PathBoundaryError("Invalid configured root") from None


def exact_path(path, *, kind=None, missing_ok=False, allow_hardlinks=True):
    """Require exact canonical path for internally selected configured files."""
    path = Path(path).absolute()
    try:
        canonical = path.resolve()
        # Path equality ignores case on Windows. Require the requested
        # spelling too: an alternate case or short-name alias is not the
        # registered storage/manifest identity.
        if str(canonical) != str(path):
            raise PathBoundaryError("Noncanonical path")
        # Check each existing ancestor, including Windows reparse points
        # that resolve to an identical spelling. A configured root can be
        # canonicalized once, but later replacement is never permitted.
        for parent in reversed(path.parents):
            _check_entry(parent, "dir", missing_ok)
        _check_entry(path, kind, missing_ok, allow_hardlinks)
        return canonical
    except (RuntimeError, ValueError):
        raise PathBoundaryError("Invalid owned path") from None


def owned_path(root, *parts, kind=None, missing_ok=False, allow_hardlinks=False):
    """A portable-component path confined to the exact authorized root."""
    root = exact_path(root, kind="dir")
    path = root.joinpath(*(component(part) for part in parts))
    canonical = exact_path(path, kind=kind, missing_ok=missing_ok,
                           allow_hardlinks=allow_hardlinks)
    if canonical != path or not canonical.is_relative_to(root):
        raise PathBoundaryError("Path outside authorized root")
    return canonical


# Only SQLite-managed transient sidecars need absence-aware resolution.
_SQLITE_SIDECARS = frozenset(("jobs.sqlite3-wal", "jobs.sqlite3-shm",
                             "jobs.sqlite3-journal"))


def sqlite_sidecar(root, name):
    """Guard an optional fixed SQLite sidecar through normal WAL cleanup.

    Unlike a persisted artifact, a sidecar can disappear while another
    connection closes. Resolve the stable parent separately, never ask
    non-strict realpath to infer the spelling of a missing leaf, and
    retry only an observed leaf transition. Existing aliases and redirects
    must pass exactly the same entry and canonical checks as owned files.
    """
    if name not in _SQLITE_SIDECARS:
        raise PathBoundaryError("Invalid SQLite sidecar")
    root = exact_path(root, kind="dir")
    path = root / component(name)
    for attempt in range(4):
        exact_path(root, kind="dir")
        before = _check_entry(path, "file", True, False)
        if before is None:
            exact_path(root, kind="dir")
            if _check_entry(path, "file", True, False) is None:
                return path
            continue
        try:
            canonical = path.resolve(strict=True)
        except FileNotFoundError:
            # A disappearance is not evidence that the path may be
            # redirected; repeat all entry and parent checks.
            exact_path(root, kind="dir")
            continue
        except PermissionError as exc:
            # Windows strict realpath can receive a short native access or
            # sharing denial while SQLite closes/reopens its own sidecar.
            # Only this fixed leaf is eligible for bounded retry. Persistent
            # or unrelated denial still propagates; no unchecked path returns.
            if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == 3:
                raise
            exact_path(root, kind="dir")
            time.sleep(0.01 * (attempt + 1))
            continue
        after = _check_entry(path, "file", True, False)
        if after is None:
            # Do not judge a disappearing leaf by a stale resolved spelling.
            exact_path(root, kind="dir")
            continue
        if str(canonical) != str(path) or not canonical.is_relative_to(root):
            raise PathBoundaryError("Noncanonical SQLite sidecar")
        exact_path(root, kind="dir")
        # If a different regular entry appeared in the meantime, repeat
        # canonical verification rather than relying on the old identity.
        if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
            continue
        return path
    raise PathBoundaryError("Unstable SQLite sidecar")


def media_filename(value):
    # The uploaded display name never becomes the storage name.
    from ..batch import MEDIA
    name = component(value)
    if name not in {"media." + extension for extension in MEDIA}:
        raise PathBoundaryError("Invalid stored media name")
    return name
