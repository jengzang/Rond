from __future__ import annotations

import base64
import gzip
import json
import os
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


PBKDF2_ITERATIONS = 1_200_000


def derive_key(password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(password.encode())


def encrypt_bytes(data: bytes, password: str, salt: bytes | None = None, *, gzip_data: bool = False) -> dict[str, str]:
    salt = salt or os.urandom(16)
    iv = os.urandom(12)
    key = derive_key(password, salt)
    plaintext = gzip.compress(data, compresslevel=9) if gzip_data else data
    ciphertext = AESGCM(key).encrypt(iv, plaintext, None)
    return {
        "salt": base64.b64encode(salt).decode(),
        "iv": base64.b64encode(iv).decode(),
        "ciphertext": base64.b64encode(ciphertext).decode(),
        "gzip": gzip_data,
    }


def encrypt_json(data: Any, password: str, salt: bytes | None = None) -> dict[str, str]:
    return encrypt_bytes(
        json.dumps(data, ensure_ascii=False).encode(),
        password,
        salt,
        gzip_data=True,
    )


def encrypt_file_to_binary(src: Path, dst: Path, password: str, salt: bytes | None = None) -> dict[str, str | int]:
    salt = salt or os.urandom(16)
    iv = os.urandom(12)
    key = derive_key(password, salt)
    ciphertext = AESGCM(key).encrypt(iv, src.read_bytes(), None)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(ciphertext)
    return {
        "salt": base64.b64encode(salt).decode(),
        "iv": base64.b64encode(iv).decode(),
        "bytes": len(ciphertext),
    }


def encrypt_files_to_binary_batch(
    jobs: list[tuple[Path, Path]],
    password: str,
    salt: bytes | None = None,
) -> dict[Path, dict[str, str | int]]:
    """Encrypt many files with one PBKDF2-derived key and per-file AES-GCM IVs."""
    salt = salt or os.urandom(16)
    key = derive_key(password, salt)
    salt_b64 = base64.b64encode(salt).decode()
    out: dict[Path, dict[str, str | int]] = {}

    for src, dst in jobs:
        iv = os.urandom(12)
        ciphertext = AESGCM(key).encrypt(iv, src.read_bytes(), None)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(ciphertext)
        out[src] = {
            "salt": salt_b64,
            "iv": base64.b64encode(iv).decode(),
            "bytes": len(ciphertext),
        }

    return out
