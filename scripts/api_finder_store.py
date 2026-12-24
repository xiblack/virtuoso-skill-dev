#!/usr/bin/env python3
"""Encrypted container for a locally-installed IC 6.1.7 SKILL API Finder.

The public skill deliberately ships **no API Finder data**. After install,
the user can supply a doc/finder/SKILL tree (for example an uploaded folder)
or ask this module to discover one in a local installation or Docker VM; it
is stored in an encrypted local snapshot. `api_lookup.py` decrypts it in
memory and searches it directly. This module can re-encrypt a plaintext
Finder tree and export it again for local maintenance.

Container (v1): magic line, uint32 header length, JSON header, 32-byte
HMAC-SHA256 tag, ciphertext. Ciphertext is a gzip-compressed tar of `.fnd`
files XORed with a SHA-256-HMAC counter stream. The tag covers the prefix and
ciphertext (encrypt-then-MAC). The default key is embedded in this public
source so every installation can decrypt transparently; this is obfuscation,
not access control. Set VSD_API_FINDER_KEY_HEX only if you re-encrypt with a
different key.

Examples:
    python scripts/api_finder_store.py discover
    python scripts/api_finder_store.py install --from-docker
    python scripts/api_finder_store.py install --from-dir /path/to/doc/finder/SKILL
    python scripts/api_finder_store.py info
    python scripts/api_finder_store.py encrypt /path/to/doc/finder/SKILL \
        --source-label /opt/cadence/IC617/doc/finder/SKILL --force
    python scripts/api_finder_store.py decrypt /tmp/exported-finder
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import hmac
import io
import json
import os
import secrets
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SNAPSHOT = SKILL_ROOT / "api-finder" / "IC617-SKILL-API-Finder.enc"
MAGIC = b"VSDSKILLAPIFINDER1\n"
FORMAT = "vsd-api-finder-enc-v1"
PAYLOAD_FORMAT = "gzip tar of doc/finder/SKILL/**/*.fnd"

# Public embedded key: obfuscation only. Anyone with the repository can read it.
_DEFAULT_KEY_HEX = "8f9273fa49bb1e4da11082d764b3cec146a4ed947329c2cafedb623d7146eb81"
_KEY_ENV = "VSD_API_FINDER_KEY_HEX"


def get_key() -> bytes:
    value = os.environ.get(_KEY_ENV, "").strip()
    if value:
        try:
            key = bytes.fromhex(value)
        except ValueError as exc:
            raise ValueError("%s must be a hex string" % _KEY_ENV) from exc
        if len(key) < 16:
            raise ValueError("%s must contain at least 16 bytes" % _KEY_ENV)
        return key
    return bytes.fromhex(_DEFAULT_KEY_HEX)


def _subkeys(key: bytes) -> Tuple[bytes, bytes]:
    enc_key = hmac.new(key, b"vsd-api-finder/enc", hashlib.sha256).digest()
    mac_key = hmac.new(key, b"vsd-api-finder/mac", hashlib.sha256).digest()
    return enc_key, mac_key


def _xor_stream(data: bytes, enc_key: bytes, nonce: bytes) -> bytes:
    out = bytearray(len(data))
    block = hashlib.sha256().digest_size
    for offset in range(0, len(data), block):
        counter = (offset // block).to_bytes(8, "big")
        stream = hmac.new(enc_key, nonce + counter, hashlib.sha256).digest()
        chunk = data[offset : offset + block]
        out[offset : offset + len(chunk)] = bytes(a ^ b for a, b in zip(chunk, stream))
    return bytes(out)


def _pack_fnd_files(source: Path) -> Tuple[bytes, Dict[str, Any]]:
    source = source.expanduser().resolve()
    paths = sorted(source.rglob("*.fnd"))
    if not paths:
        raise ValueError("no .fnd files under %s" % source)

    tar_buffer = io.BytesIO()
    total_bytes = 0
    with tarfile.open(fileobj=tar_buffer, mode="w") as archive:
        for path in paths:
            data = path.read_bytes()
            total_bytes += len(data)
            info = tarfile.TarInfo(str(path.relative_to(source)).replace(os.sep, "/"))
            info.size = len(data)
            info.mode = 0o644
            info.mtime = 0
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            archive.addfile(info, io.BytesIO(data))
    raw_tar = tar_buffer.getvalue()
    compressed = gzip.compress(raw_tar, compresslevel=9, mtime=0)
    meta = {
        "file_count": len(paths),
        "raw_fnd_bytes": total_bytes,
        "raw_tar_bytes": len(raw_tar),
        "payload_bytes": len(compressed),
    }
    return compressed, meta


def _header_bytes(header: Dict[str, Any]) -> bytes:
    return json.dumps(
        header, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def encrypt_snapshot(
    source: Path,
    output: Path = DEFAULT_SNAPSHOT,
    *,
    virtuoso_version: str = "6.1.7-64b",
    source_label: str = "/opt/cadence/IC617/doc/finder/SKILL",
    force: bool = False,
) -> Dict[str, Any]:
    """Encrypt a doc/finder/SKILL tree into one .enc snapshot."""
    output = output.expanduser()
    if output.exists() and not force:
        raise FileExistsError("refusing to overwrite %s (use --force)" % output)
    payload, meta = _pack_fnd_files(source)
    nonce = secrets.token_bytes(16)
    header: Dict[str, Any] = {
        "format": FORMAT,
        "payload": PAYLOAD_FORMAT,
        "virtuoso_version": virtuoso_version,
        "source": source_label,
        "file_count": meta["file_count"],
        "raw_fnd_bytes": meta["raw_fnd_bytes"],
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "nonce": nonce.hex(),
        "cipher": "HMAC-SHA256 counter stream + HMAC-SHA256 tag",
        "key": "embedded-public (obfuscation; not access control)",
    }
    hbytes = _header_bytes(header)
    prefix = MAGIC + struct.pack(">I", len(hbytes)) + hbytes
    enc_key, mac_key = _subkeys(get_key())
    ciphertext = _xor_stream(payload, enc_key, nonce)
    tag = hmac.new(mac_key, prefix + ciphertext, hashlib.sha256).digest()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(prefix + tag + ciphertext)
    return {
        "path": str(output),
        "size": output.stat().st_size,
        "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "header": header,
    }


def _split_container(data: bytes) -> Tuple[bytes, Dict[str, Any], bytes, bytes]:
    if not data.startswith(MAGIC):
        raise ValueError("not a vsd-api-finder-enc-v1 snapshot")
    start = len(MAGIC)
    if len(data) < start + 4:
        raise ValueError("truncated snapshot header")
    (header_len,) = struct.unpack(">I", data[start : start + 4])
    hstart = start + 4
    hend = hstart + header_len
    if hend + 32 > len(data):
        raise ValueError("truncated snapshot")
    header = json.loads(data[hstart:hend].decode("utf-8"))
    if header.get("format") != FORMAT:
        raise ValueError("unsupported snapshot format")
    prefix = data[:hend]
    tag = data[hend : hend + 32]
    ciphertext = data[hend + 32 :]
    return prefix, header, tag, ciphertext


def snapshot_header(snapshot: Path = DEFAULT_SNAPSHOT) -> Dict[str, Any]:
    data = snapshot.expanduser().read_bytes()
    _prefix, header, _tag, _ciphertext = _split_container(data)
    return header


def _decrypt_payload(snapshot: Path = DEFAULT_SNAPSHOT) -> Tuple[bytes, Dict[str, Any]]:
    snapshot = snapshot.expanduser()
    data = snapshot.read_bytes()
    prefix, header, tag, ciphertext = _split_container(data)
    enc_key, mac_key = _subkeys(get_key())
    expected = hmac.new(mac_key, prefix + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise ValueError("snapshot authentication failed (wrong key or modified file)")
    payload = _xor_stream(ciphertext, enc_key, bytes.fromhex(header["nonce"]))
    if hashlib.sha256(payload).hexdigest() != header.get("payload_sha256"):
        raise ValueError("snapshot payload checksum mismatch")
    return payload, header


def snapshot_files(snapshot: Path = DEFAULT_SNAPSHOT) -> Dict[str, bytes]:
    """Return the decrypted {relative .fnd path: bytes} contents."""
    payload, _header = _decrypt_payload(snapshot)
    files: Dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(payload)), mode="r:") as archive:
        for member in archive.getmembers():
            if not member.isfile() or not member.name.endswith(".fnd"):
                continue
            name = member.name
            if name.startswith("/") or ".." in Path(name).parts:
                raise ValueError("unsafe path in snapshot: %s" % name)
            stream = archive.extractfile(member)
            if stream is None:
                continue
            files[name] = stream.read()
    return files


def decrypt_snapshot(snapshot: Path, dest: Path, *, force: bool = False) -> List[Path]:
    """Write plaintext .fnd files to DEST for local maintenance only."""
    dest = dest.expanduser()
    files = snapshot_files(snapshot)
    if dest.exists() and any(dest.rglob("*.fnd")) and not force:
        raise FileExistsError("refusing to overwrite existing .fnd tree under %s (use --force)" % dest)
    written: List[Path] = []
    for name, data in files.items():
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        written.append(target)
    return written


def _print_info(info: Dict[str, Any]) -> None:
    header = info["header"]
    print("snapshot: %s" % info.get("path", ""))
    print("size: %s bytes" % info.get("size", ""))
    print("sha256: %s" % info.get("sha256", ""))
    print("format: %s" % header.get("format"))
    print("virtuoso: %s" % header.get("virtuoso_version"))
    print("source: %s" % header.get("source"))
    print("files: %s" % header.get("file_count"))
    print("cipher: %s" % header.get("cipher"))
    print("key: %s" % header.get("key"))


def _dotenv_value(name: str, starts: Optional[List[Path]] = None) -> Optional[str]:
    """Read NAME from .env in cwd/skill ancestors without importing dotenv."""
    seen = set()
    for start in (starts or [Path.cwd(), SKILL_ROOT]):
        for parent in [start, *start.parents]:
            if parent in seen:
                continue
            seen.add(parent)
            env_file = parent / ".env"
            if not env_file.is_file():
                continue
            try:
                for raw in env_file.read_text(encoding="utf-8").splitlines():
                    line = raw.strip()
                    if line.startswith("export "):
                        line = line[len("export ") :].strip()
                    if line.startswith(name + "="):
                        value = line.split("=", 1)[1].strip().strip("\"'")
                        if value:
                            return value
            except OSError:
                continue
    return None


def _docker_names() -> List[str]:
    """Names of Docker containers to inspect (env first, otherwise running)."""
    chosen = os.environ.get("VSD_API_FINDER_DOCKER_CONTAINER") or os.environ.get(
        "VB_DOCKER_CONTAINER"
    )
    chosen = chosen or _dotenv_value("VB_DOCKER_CONTAINER")
    if chosen:
        return [chosen]
    if not shutil.which("docker"):
        return []
    try:
        result = subprocess.run(
            ["docker", "ps", "--format", "{{.Names}}"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _docker_finder_paths(container: str) -> List[str]:
    """Find doc/finder/SKILL trees inside one running Docker container."""
    command = (
        'for r in /opt /cadence /eda /tools /usr/local /home; do '
        '[ -d "$r" ] || continue; '
        'find "$r" -maxdepth 9 -type d -path "*/doc/finder/SKILL" 2>/dev/null; '
        'done | sort -u | head -20'
    )
    try:
        result = subprocess.run(
            ["docker", "exec", container, "sh", "-c", command],
            capture_output=True,
            text=True,
            timeout=45,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return [
        line.strip()
        for line in result.stdout.splitlines()
        if line.strip().startswith("/")
    ]


def _walk_local_finder_trees(root: Path, max_depth: int = 7) -> List[Path]:
    """Search a host directory for */doc/finder/SKILL directories."""
    root = root.expanduser()
    if not root.is_dir():
        return []
    found: List[Path] = []
    base = root.resolve()
    try:
        walker = os.walk(base)
        for dirpath, dirnames, _filenames in walker:
            current = Path(dirpath)
            try:
                depth = len(current.relative_to(base).parts)
            except ValueError:
                depth = 0
            if (
                current.name == "SKILL"
                and current.parent.name == "finder"
                and current.parent.parent.name == "doc"
            ):
                found.append(current)
                dirnames[:] = []
                continue
            if depth >= max_depth:
                dirnames[:] = []
                continue
            dirnames[:] = [
                name
                for name in dirnames
                if not name.startswith(".") and name not in ("node_modules", "proc", "sys")
            ]
    except OSError:
        pass
    return found


def _local_finder_trees() -> List[Path]:
    roots: List[Path] = []
    for variable in ("VSD_API_FINDER_SOURCE", "CDS_INST_DIR", "CDSHOME"):
        value = os.environ.get(variable)
        if not value:
            continue
        path = Path(value).expanduser()
        if path.name == "SKILL" and path.parent.name == "finder":
            roots.append(path)
        elif (path / "doc" / "finder" / "SKILL").is_dir():
            roots.append(path / "doc" / "finder" / "SKILL")
        else:
            roots.append(path)

    common = [
        Path("/opt/cadence"),
        Path("/cadence"),
        Path("/eda"),
        Path("/tools"),
        Path("/usr/local/cadence"),
        Path.home() / "cadence",
        Path.cwd(),
    ]
    roots.extend(common)

    candidates: List[Path] = []
    seen = set()

    def add(paths: List[Path]) -> None:
        for path in paths:
            resolved = path.resolve()
            if resolved not in seen and (resolved / "Core_SKILL").is_dir():
                seen.add(resolved)
                candidates.append(resolved)

    for root in roots:
        if root.is_dir():
            add(_walk_local_finder_trees(root))
    # Only fall back to scanning /opt when the usual Cadence prefix missed.
    if not candidates and Path("/opt").is_dir():
        add(_walk_local_finder_trees(Path("/opt")))
    return candidates


def discover_api_finder(include_docker: bool = True) -> List[Dict[str, str]]:
    """Return local and Docker Finder candidates without installing anything."""
    candidates: List[Dict[str, str]] = []
    seen = set()
    for path in _local_finder_trees():
        key = ("local", str(path))
        if key not in seen:
            seen.add(key)
            candidates.append({"kind": "local", "path": str(path)})
    if include_docker:
        for container in _docker_names():
            for path in _docker_finder_paths(container):
                key = ("docker", container, path)
                if key not in seen:
                    seen.add(key)
                    candidates.append(
                        {"kind": "docker", "container": container, "path": path}
                    )
    return candidates


def _count_entries(snapshot: Path) -> Tuple[int, int]:
    """Count Finder entries and names for a freshly built local snapshot."""
    script_dir = str(Path(__file__).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    try:
        import api_lookup

        entries = api_lookup.load_entries(snapshot)
    except Exception:
        return 0, 0
    names = {name for entry in entries for name in entry["names"]}
    return len(entries), len(names)


def write_manifest(snapshot: Path, header: Dict[str, Any]) -> Path:
    """Write metadata beside a local snapshot (not part of the public repo)."""
    snapshot = snapshot.expanduser()
    entries, names = _count_entries(snapshot)
    manifest = {
        "format": header.get("format"),
        "snapshot": snapshot.name,
        "virtuoso_version": header.get("virtuoso_version"),
        "source": header.get("source"),
        "file_count": header.get("file_count"),
        "raw_fnd_bytes": header.get("raw_fnd_bytes"),
        "entry_count": entries,
        "distinct_name_count": names,
        "encrypted_bytes": snapshot.stat().st_size,
        "encrypted_sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest(),
        "payload_sha256": header.get("payload_sha256"),
        "encryption": header.get("cipher"),
        "key": header.get("key"),
        "local_only": True,
        "read": "scripts/api_lookup.py <name> (decrypts in memory)",
        "write": "scripts/api_finder_store.py install --from-dir <dir>",
    }
    target = snapshot.parent / "manifest.json"
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def install_snapshot(source: Path, output: Path = DEFAULT_SNAPSHOT, *, force: bool = False,
                     virtuoso_version: str = "6.1.7-64b",
                     source_label: Optional[str] = None) -> Dict[str, Any]:
    """Install from an uploaded plaintext directory or an existing .enc file."""
    source = source.expanduser()
    output = output.expanduser()
    if source.suffix == ".enc" and source.is_file():
        # Validate before replacing an installed snapshot.
        snapshot_files(source)
        if output.exists() and not force:
            raise FileExistsError("refusing to overwrite %s (use --force)" % output)
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, output)
        header = snapshot_header(output)
        return {
            "path": str(output),
            "size": output.stat().st_size,
            "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "header": header,
        }
    if not source.is_dir():
        raise ValueError("source must be a doc/finder/SKILL directory or a .enc file")
    info = encrypt_snapshot(
        source,
        output,
        virtuoso_version=virtuoso_version,
        source_label=source_label or str(source),
        force=force,
    )
    return info


def install_from_docker(
    container: Optional[str] = None,
    container_path: Optional[str] = None,
    output: Path = DEFAULT_SNAPSHOT,
    *,
    force: bool = False,
    virtuoso_version: str = "6.1.7-64b",
) -> Dict[str, Any]:
    """Find a doc/finder/SKILL tree in a Docker VM and install it locally."""
    if container_path:
        containers = [container] if container else _docker_names()
        candidates = [{"kind": "docker", "container": name, "path": container_path} for name in containers]
    else:
        containers = [container] if container else _docker_names()
        candidates = []
        for name in containers:
            candidates.extend(
                {"kind": "docker", "container": name, "path": path}
                for path in _docker_finder_paths(name)
            )
    if not candidates:
        raise ValueError(
            "no doc/finder/SKILL tree found in Docker containers; name a container or use --from-dir"
        )
    if len(candidates) > 1 and container_path is None:
        # The user asked for IC 6.1.7; do not make them choose between the
        # IC617 tree and an unrelated product tree (for example MMSIM151).
        preferred = [
            item
            for item in candidates
            if "IC617" in item["path"] or "IC6.1.7" in item["path"]
        ]
        if len(preferred) == 1:
            candidates = preferred
    if len(candidates) > 1 and container_path is None:
        lines = ["found multiple Finder trees; choose one with --from-docker NAME --container-path PATH:"]
        lines.extend("  %s:%s" % (item["container"], item["path"]) for item in candidates)
        raise ValueError("\n".join(lines))
    chosen = candidates[0]
    with tempfile.TemporaryDirectory(prefix="vsd_api_finder_") as tmp:
        result = subprocess.run(
            [
                "docker",
                "cp",
                "%s:%s/." % (chosen["container"], chosen["path"]),
                tmp,
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            raise OSError("docker cp failed: " + (result.stderr or result.stdout).strip())
        return install_snapshot(
            Path(tmp),
            output,
            force=force,
            virtuoso_version=virtuoso_version,
            source_label="%s:%s" % (chosen["container"], chosen["path"]),
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read, encrypt and export the local SKILL API Finder snapshot."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="show encrypted snapshot metadata")
    p_info.add_argument("snapshot", nargs="?", type=Path, default=DEFAULT_SNAPSHOT)

    p_enc = sub.add_parser("encrypt", help="encrypt a doc/finder/SKILL .fnd tree")
    p_enc.add_argument("source", type=Path, help="directory containing .fnd files")
    p_enc.add_argument("--output", type=Path, default=DEFAULT_SNAPSHOT)
    p_enc.add_argument("--virtuoso-version", default="6.1.7-64b")
    p_enc.add_argument("--source-label", default="/opt/cadence/IC617/doc/finder/SKILL")
    p_enc.add_argument("--force", action="store_true")

    p_dec = sub.add_parser("decrypt", help="export plaintext .fnd files locally")
    p_dec.add_argument("dest", type=Path)
    p_dec.add_argument("snapshot", nargs="?", type=Path, default=DEFAULT_SNAPSHOT)
    p_dec.add_argument("--force", action="store_true")

    p_discover = sub.add_parser(
        "discover", help="search local installations and Docker VMs for Finder trees"
    )
    p_discover.add_argument("--json", action="store_true")

    p_install = sub.add_parser(
        "install", help="install a local encrypted snapshot from a folder or a Docker VM"
    )
    src = p_install.add_mutually_exclusive_group(required=True)
    src.add_argument("--from-dir", type=Path, help="uploaded doc/finder/SKILL .fnd tree or .enc file")
    src.add_argument(
        "--from-docker",
        nargs="?",
        const="",
        metavar="CONTAINER",
        help="discover in Docker (optionally name the container)",
    )
    p_install.add_argument("--container-path", help="Finder .fnd directory inside the container")
    p_install.add_argument("--output", type=Path, default=DEFAULT_SNAPSHOT)
    p_install.add_argument("--virtuoso-version", default="6.1.7-64b")
    p_install.add_argument("--force", action="store_true")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "info":
        data = args.snapshot.expanduser().read_bytes()
        prefix, header, tag, ciphertext = _split_container(data)
        info = {
            "path": str(args.snapshot),
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "header": header,
        }
        _print_info(info)
        return 0
    if args.command == "encrypt":
        try:
            info = encrypt_snapshot(
                args.source,
                args.output,
                virtuoso_version=args.virtuoso_version,
                source_label=args.source_label,
                force=args.force,
            )
        except (OSError, ValueError) as exc:
            print("encrypt failed: %s" % exc, file=sys.stderr)
            return 2
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0
    if args.command == "decrypt":
        try:
            written = decrypt_snapshot(args.snapshot, args.dest, force=args.force)
        except (OSError, ValueError) as exc:
            print("decrypt failed: %s" % exc, file=sys.stderr)
            return 2
        print("wrote %d .fnd files under %s (local only; do not commit)" % (len(written), args.dest))
        return 0
    if args.command == "discover":
        candidates = discover_api_finder(include_docker=True)
        if args.json:
            print(json.dumps(candidates, ensure_ascii=False, indent=2))
        else:
            if not candidates:
                print("No doc/finder/SKILL candidates found locally or in Docker.")
            for item in candidates:
                if item["kind"] == "docker":
                    print("docker %s:%s" % (item["container"], item["path"]))
                else:
                    print("local  %s" % item["path"])
        return 0 if candidates else 1
    if args.command == "install":
        try:
            if args.from_docker is not None:
                info = install_from_docker(
                    args.from_docker or None,
                    args.container_path,
                    args.output,
                    force=args.force,
                    virtuoso_version=args.virtuoso_version,
                )
            else:
                info = install_snapshot(
                    args.from_dir,
                    args.output,
                    force=args.force,
                    virtuoso_version=args.virtuoso_version,
                )
            manifest = write_manifest(args.output, info["header"])
            print("installed %s" % args.output)
            print("manifest: %s" % manifest)
            print(json.dumps(info, ensure_ascii=False, indent=2))
        except (OSError, ValueError) as exc:
            print("install failed: %s" % exc, file=sys.stderr)
            return 2
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
