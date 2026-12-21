#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verified, resumable local inputs for the two base game mount archives."""

from concurrent.futures import FIRST_COMPLETED, wait
from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo
from zlib import error as CompressionError

from prepare_hq_models import write_entry

FORMAT = 2
INDEX_LIMIT = 1024 * 1024
MEMBER_LIMIT = 32 * 1024 * 1024
CHECKPOINT_INDEX = "ova-ql-checkpoint.json"
_tool_digests = ContextVar("ql_tool_digests", default=None)
_verify_only = ContextVar("ql_cache_verify_only", default=False)


class CacheNeedsPreparation(Exception):
    """At least one cache output is missing or inconsistent with its inputs."""

CACHE_ERRORS = (OSError, BadZipFile, CompressionError, EOFError, KeyError, ValueError, TypeError)


def digest(data):
    return sha256(data).hexdigest()


def stream_sha256(source):
    result = sha256()
    for block in iter(lambda: source.read(1024 * 1024), b""):
        result.update(block)
    return result.hexdigest()


def fingerprint(path):
    with path.open("rb") as source:
        return stream_sha256(source)


def tool_inputs(*paths):
    cached = _tool_digests.get()
    result = {}
    for path in sorted(set(map(Path, paths))):
        if cached is None:
            result[path.name] = fingerprint(path)
        else:
            key = (path, source_identity(path))
            if key not in cached:
                cached[key] = fingerprint(path)
            result[path.name] = cached[key]
    return result


def source_inputs(source, paths):
    result = {}
    for name in sorted(set(paths)):
        entry = source.NameToInfo.get(name)
        if entry is None:
            result[name] = None
        elif 0 < entry.file_size <= MEMBER_LIMIT:
            with source.open(entry) as payload:
                result[name] = stream_sha256(payload)
        else:
            raise ValueError(f"Local asset exceeds the supported size: {name}")
    return result


def source_identity(path):
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


@contextmanager
def cache_lock(root, *, verify_only=False):
    """Serialize writers. Operating systems release the lock after a crash."""
    if verify_only and not root.is_dir():
        raise CacheNeedsPreparation("Local cache is missing")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / ".prepare.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        token = _verify_only.set(verify_only)
        digest_token = _tool_digests.set({})
        try:
            if not verify_only:
                for pending in root.glob(".ova-ql-pending-*"):
                    if pending.is_file() and not pending.is_symlink():
                        pending.unlink()
            yield
        finally:
            _tool_digests.reset(digest_token)
            _verify_only.reset(token)


@contextmanager
def pending_path(root):
    with NamedTemporaryFile(dir=root, prefix=".ova-ql-pending-", delete=False) as file:
        pending = Path(file.name)
    try:
        yield pending
    finally:
        pending.unlink(missing_ok=True)


def publish(pending, target):
    with pending.open("r+b") as source:
        os.fsync(source.fileno())
    os.replace(pending, target)
    if os.name == "posix":
        with closing_directory(target.parent) as directory:
            os.fsync(directory)


@contextmanager
def closing_directory(path):
    handle = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        yield handle
    finally:
        os.close(handle)


def save_status(root, payload):
    with pending_path(root) as pending:
        pending.write_text(payload, encoding="ascii")
        # Progress can be skipped while the Windows UI has the old file open.
        try:
            os.replace(pending, root / "progress")
        except PermissionError:
            pass


def cache_member(package, name, size_limit):
    info = package.getinfo(name)
    if not 0 < info.file_size <= size_limit:
        raise ValueError(f"Local cache member exceeds bounds: {name}")
    # The mountable PK3 format uses plain stored/deflated records. Reject
    # encryption, patched data and unsupported methods before ZipFile.open().
    if info.compress_type not in (ZIP_STORED, ZIP_DEFLATED) or info.flag_bits & 0x61:
        raise ValueError(f"Unsupported local cache member encoding: {name}")
    return info


def read_index(package, name):
    info = cache_member(package, name, INDEX_LIMIT)
    raw = json.loads(package.read(info))
    if not isinstance(raw, dict):
        raise ValueError("Invalid local cache manifest")
    return raw


def record_matches(package, record, inputs):
    if not isinstance(record, dict) or record.get("inputs") != inputs:
        return False
    entries = record.get("entries")
    detail = record.get("detail")
    if not isinstance(entries, dict) or len(entries) > 20 or not isinstance(detail, dict):
        return False
    if not entries and not isinstance(detail.get("fallback"), str):
        return False
    try:
        for name, expected in entries.items():
            member = cache_member(package, name, MEMBER_LIMIT)
            if not isinstance(expected, dict):
                return False
            with package.open(member) as data:
                if (member.comment.decode("ascii") != expected["binding"]
                        or stream_sha256(data) != expected["sha256"]):
                    return False
    except CACHE_ERRORS:
        return False
    return True


def generate_checkpoint(checkpoint, inputs, build):
    """Keep generated member buffers within a single job lifetime."""
    members, detail = build()
    record = {"inputs": inputs, "entries": {}, "detail": detail}
    with pending_path(checkpoint.parent) as pending:
        with ZipFile(pending, "w") as package:
            for name, payload, binding in members:
                if not 0 < len(payload) <= MEMBER_LIMIT:
                    raise ValueError(f"Local generated member exceeds bounds: {name}")
                record["entries"][name] = {"sha256": digest(payload),
                                            "binding": binding.decode("ascii")}
                write_entry(package, name, payload, binding)
            write_entry(package, CHECKPOINT_INDEX, json.dumps(record, sort_keys=True).encode())
        publish(pending, checkpoint)
    return record


def cache_package(output, manifest, jobs, validate_source, report, extras=None, *, previous_inputs=None,
                  executor=None, workers=1):
    """Update only job outputs whose inputs or verified bytes have changed."""
    root = output.parent
    old = None
    verify_only = _verify_only.get()
    records, files, reused, generated = {}, {}, 0, 0
    checkpoints = []
    in_flight = {}

    def collect_finished():
        finished, _ = wait(in_flight, return_when=FIRST_COMPLETED)
        for future in finished:
            asset = in_flight.pop(future)
            records[asset] = future.result()
            report("finished", asset)

    try:
        raw = {}
        old_records = {}
        try:
            old = ZipFile(output)
            raw = read_index(old, manifest)
            if raw.get("format") == FORMAT and isinstance(raw.get("assets"), dict):
                old_records = raw["assets"]
        except CACHE_ERRORS:
            pass
        for asset, inputs, build in jobs:
            checkpoint = root / f".{output.stem}-{asset}.checkpoint"
            checkpoints.append(checkpoint)
            previous = old_records.get(asset)
            if old and (record_matches(old, previous, inputs) or
                        (previous_inputs and any(record_matches(old, previous, compatible)
                                                 for compatible in previous_inputs(inputs)))):
                records[asset] = previous if verify_only else {**previous, "inputs": inputs}
                files[asset] = None
                reused += 1
            else:
                if verify_only:
                    raise CacheNeedsPreparation(f"Unverified local cache entry: {asset}")
                try:
                    with ZipFile(checkpoint) as entry:
                        previous = read_index(entry, CHECKPOINT_INDEX)
                        if not record_matches(entry, previous, inputs):
                            raise ValueError("Stale checkpoint")
                except CACHE_ERRORS:
                    report("generating", asset)
                    generated += 1
                    if executor is not None:
                        # Reserve archive order before jobs can complete out of order.
                        records[asset], files[asset] = None, checkpoint
                        in_flight[executor.submit(generate_checkpoint, checkpoint, inputs, build)] = asset
                        if len(in_flight) >= workers:
                            collect_finished()
                        continue
                    previous = generate_checkpoint(checkpoint, inputs, build)
                else:
                    reused += 1
                records[asset], files[asset] = previous, checkpoint
            report("finished", asset)

        while in_flight:
            collect_finished()

        expected = {name for record in records.values() for name in record["entries"]}
        metadata = {"format": FORMAT, "assets": records, **(extras or {})}
        complete = (old is not None and metadata == raw and not any(files.values())
                    and len(old.infolist()) == 1 + len(expected)
                    and set(old.namelist()) == expected | {manifest})
        report("validating", "")
        validate_source()
        if not complete:
            if verify_only:
                raise CacheNeedsPreparation("Local cache archive is incomplete")
            report("saving", "")
            with pending_path(root) as pending:
                with ZipFile(pending, "w") as dest:
                    for asset, record in records.items():
                        path = files[asset]
                        if path is None:
                            copy_members(old, dest, record)
                        else:
                            with ZipFile(path) as entry:
                                copy_members(entry, dest, record)
                    encoded = json.dumps(metadata, sort_keys=True).encode()
                    if len(encoded) > INDEX_LIMIT:
                        raise ValueError("Generated manifest exceeds bounds")
                    write_entry(dest, manifest, encoded)
                with ZipFile(pending) as package:
                    if (len(package.infolist()) != 1 + len(expected)
                            or not all(record_matches(package, entry, entry["inputs"])
                                       for entry in records.values())):
                        raise ValueError("Generated local cache failed validation")
                validate_source()
                if old:
                    old.close()
                    old = None
                publish(pending, output)
        if not verify_only:
            for checkpoint in checkpoints:
                checkpoint.unlink(missing_ok=True)
        return {"cache": "reused" if complete else "updated", "reused": reused, "generated": generated,
                "exports": {asset: row["detail"] for asset, row in records.items()}}
    finally:
        for future in in_flight:
            future.cancel()
        if old:
            old.close()


def copy_members(source, target, record):
    for name, known in record["entries"].items():
        checksum = sha256()
        entry = ZipInfo(name)
        entry.comment = known["binding"].encode("ascii")
        entry.compress_type = ZIP_DEFLATED
        with source.open(name) as reader, target.open(entry, "w") as writer:
            while chunk := reader.read(256 * 1024):
                checksum.update(chunk)
                writer.write(chunk)
        if checksum.hexdigest() != known["sha256"]:
            raise ValueError(f"Local cache changed while assembling: {name}")
