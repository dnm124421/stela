"""OS-backed secret storage (Windows Credential Manager + Windows DPAPI fallback) and log redaction."""

from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wt
import json
import os
import re
from pathlib import Path
from typing import Any

CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2
CRED_PREFIX = "STELA:"

SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9\-_]{16,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9\-._~+/]+=*"),
]


def redact_secrets(text: str, extra_secrets: list[str] | None = None) -> str:
    """Scrub API keys, tokens, and known secret values from strings before logging."""
    if not text:
        return text
    cleaned = text
    for pat in SECRET_PATTERNS:
        cleaned = pat.sub(lambda m: (m.group(1) + "[REDACTED]") if m.lastindex else "[REDACTED]", cleaned)
    if extra_secrets:
        for secret in extra_secrets:
            if secret and len(secret) >= 6:
                cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


def redact_mapping(data: Any, extra_secrets: list[str] | None = None) -> Any:
    if isinstance(data, str):
        return redact_secrets(data, extra_secrets)
    if isinstance(data, list):
        return [redact_mapping(v, extra_secrets) for v in data]
    if isinstance(data, dict):
        out: dict[str, Any] = {}
        for k, v in data.items():
            if any(s in str(k).lower() for s in ("api_key", "secret", "token", "password", "credential")):
                out[k] = "[REDACTED]"
            else:
                out[k] = redact_mapping(v, extra_secrets)
        return out
    return data


if os.name == "nt":
    class _CREDENTIALW(ctypes.Structure):
        _fields_ = [
            ("Flags", wt.DWORD),
            ("Type", wt.DWORD),
            ("TargetName", wt.LPWSTR),
            ("Comment", wt.LPWSTR),
            ("LastWritten", wt.FILETIME),
            ("CredentialBlobSize", wt.DWORD),
            ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
            ("Persist", wt.DWORD),
            ("AttributeCount", wt.DWORD),
            ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wt.LPWSTR),
            ("UserName", wt.LPWSTR),
        ]

    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", wt.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
        ]

    _advapi32 = ctypes.windll.advapi32
    _advapi32.CredWriteW.argtypes = [ctypes.POINTER(_CREDENTIALW), wt.DWORD]
    _advapi32.CredWriteW.restype = wt.BOOL
    _advapi32.CredReadW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.POINTER(ctypes.POINTER(_CREDENTIALW))]
    _advapi32.CredReadW.restype = wt.BOOL
    _advapi32.CredDeleteW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD]
    _advapi32.CredDeleteW.restype = wt.BOOL
    _advapi32.CredFree.argtypes = [ctypes.c_void_p]
    _advapi32.CredFree.restype = None

    _crypt32 = ctypes.windll.crypt32
    _crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        wt.LPCWSTR,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wt.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    _crypt32.CryptProtectData.restype = wt.BOOL
    _crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wt.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    _crypt32.CryptUnprotectData.restype = wt.BOOL
    _kernel32 = ctypes.windll.kernel32
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p


def _dpapi_protect(plaintext: bytes) -> bytes:
    buf = (ctypes.c_ubyte * len(plaintext)).from_buffer_copy(plaintext)
    in_blob = _DATA_BLOB(cbData=len(plaintext), pbData=buf)
    out_blob = _DATA_BLOB()
    if not _crypt32.CryptProtectData(ctypes.byref(in_blob), "STELA_VAULT", None, None, None, 0x1, ctypes.byref(out_blob)):
        raise ctypes.WinError()
    try:
        return bytes(out_blob.pbData[: out_blob.cbData])
    finally:
        _kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(ciphertext: bytes) -> bytes:
    buf = (ctypes.c_ubyte * len(ciphertext)).from_buffer_copy(ciphertext)
    in_blob = _DATA_BLOB(cbData=len(ciphertext), pbData=buf)
    out_blob = _DATA_BLOB()
    if not _crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0x1, ctypes.byref(out_blob)):
        raise ctypes.WinError()
    try:
        return bytes(out_blob.pbData[: out_blob.cbData])
    finally:
        _kernel32.LocalFree(out_blob.pbData)


class SecretVault:
    """Stores credentials in Windows Credential Manager, with Windows DPAPI fallback for restricted hosts."""

    def __init__(self, namespace: str = CRED_PREFIX, dpapi_vault_path: Path | None = None) -> None:
        self._namespace = namespace
        self._dpapi_path = dpapi_vault_path or (Path("data") / ".vault.dpapi.json")
        self._known_values: set[str] = set()
        self._last_backend: str = "none"

    @property
    def last_backend(self) -> str:
        return self._last_backend

    def _target(self, name: str) -> str:
        return f"{self._namespace}{name}"

    def _load_dpapi_map(self) -> dict[str, str]:
        if not self._dpapi_path.exists():
            return {}
        try:
            return json.loads(self._dpapi_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_dpapi_map(self, data: dict[str, str]) -> None:
        self._dpapi_path.parent.mkdir(parents=True, exist_ok=True)
        self._dpapi_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def set_secret(self, name: str, value: str, username: str = "stela") -> bool:
        if not value:
            raise ValueError("Secret value cannot be empty")
        self._known_values.add(value)
        if os.name != "nt":
            raise RuntimeError("Windows secret storage requires Windows")

        raw = value.encode("utf-16-le")
        buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
        cred = _CREDENTIALW(
            Flags=0,
            Type=CRED_TYPE_GENERIC,
            TargetName=self._target(name),
            Comment="STELA credential",
            CredentialBlobSize=len(raw),
            CredentialBlob=buf,
            Persist=CRED_PERSIST_LOCAL_MACHINE,
            AttributeCount=0,
            Attributes=None,
            TargetAlias=None,
            UserName=username,
        )
        if _advapi32.CredWriteW(ctypes.byref(cred), 0):
            self._last_backend = "wincred"
            return True

        # Restricted tokens/sandboxes may deny CredWriteW (WinError 5); fall back to OS-backed Windows DPAPI.
        protected = _dpapi_protect(value.encode("utf-8"))
        data = self._load_dpapi_map()
        data[self._target(name)] = base64.b64encode(protected).decode("ascii")
        self._save_dpapi_map(data)
        self._last_backend = "win_dpapi"
        return True

    def get_secret(self, name: str) -> str | None:
        if os.name != "nt":
            return None

        ptr = ctypes.POINTER(_CREDENTIALW)()
        if _advapi32.CredReadW(self._target(name), CRED_TYPE_GENERIC, 0, ctypes.byref(ptr)):
            try:
                cred = ptr.contents
                size = cred.CredentialBlobSize
                if size == 0 or not cred.CredentialBlob:
                    return ""
                val = bytes(cred.CredentialBlob[:size]).decode("utf-16-le")
                self._known_values.add(val)
                self._last_backend = "wincred"
                return val
            finally:
                _advapi32.CredFree(ptr)

        data = self._load_dpapi_map()
        b64 = data.get(self._target(name))
        if not b64:
            return None
        val = _dpapi_unprotect(base64.b64decode(b64)).decode("utf-8")
        self._known_values.add(val)
        self._last_backend = "win_dpapi"
        return val

    def delete_secret(self, name: str) -> bool:
        if os.name != "nt":
            return False
        deleted_cred = bool(_advapi32.CredDeleteW(self._target(name), CRED_TYPE_GENERIC, 0))
        data = self._load_dpapi_map()
        deleted_dpapi = data.pop(self._target(name), None) is not None
        if deleted_dpapi:
            self._save_dpapi_map(data)
        return deleted_cred or deleted_dpapi

    def has_secret(self, name: str) -> bool:
        return self.get_secret(name) is not None

    @property
    def known_secrets(self) -> list[str]:
        return list(self._known_values)
