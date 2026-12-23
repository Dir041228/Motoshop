"""Single-instance lock shared by the launcher and the restore command.

On Windows a named mutex is used. It is released automatically when the
process exits, even after a crash, so a stale lock cannot block startup.
Other systems use an advisory lock file in the temporary folder.
"""

from __future__ import annotations

import ctypes
import os
import tempfile

# Unique to MotoShop. "Local\" covers the current Windows logon session.
INSTANCE_MUTEX_NAME = "Local\\MotoShopPortableInstance-6f3b8c2d7a1e"
_ERROR_ALREADY_EXISTS = 183


class InstanceLock:
    """Handle for an acquired single-instance lock."""

    def __init__(self, handle=None, fd=None, path=None):
        self._handle = handle
        self._fd = fd
        self._path = path

    def release(self):
        if os.name == "nt":
            if self._handle:
                try:
                    ctypes.windll.kernel32.CloseHandle(self._handle)
                except Exception:
                    pass
                self._handle = None
        else:
            if self._fd is not None:
                try:
                    os.close(self._fd)
                except OSError:
                    pass
                self._fd = None
            if self._path:
                try:
                    os.unlink(self._path)
                except OSError:
                    pass
                self._path = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False

    def __del__(self):
        self.release()


def _kernel32():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.OpenMutexW.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_wchar_p]
    kernel32.OpenMutexW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_bool
    return kernel32


def _temp_lock_path(name):
    safe = "".join(ch if ch.isalnum() else "-" for ch in name)
    return os.path.join(tempfile.gettempdir(), f"{safe}.lock")


def acquire_instance_lock(name=INSTANCE_MUTEX_NAME):
    """Try to acquire the lock. Returns ``InstanceLock`` or ``None`` if held."""
    if os.name == "nt":
        kernel32 = _kernel32()
        handle = kernel32.CreateMutexW(None, False, name)
        if not handle:
            raise OSError("Could not create the MotoShop single-instance lock.")
        if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            return None
        return InstanceLock(handle=handle)

    import fcntl  # pragma: no cover - non-Windows fallback

    path = _temp_lock_path(name)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    os.write(fd, str(os.getpid()).encode("ascii"))
    return InstanceLock(fd=fd, path=path)


def is_instance_running(name=INSTANCE_MUTEX_NAME):
    """Return True when another process currently holds the MotoShop lock."""
    if os.name == "nt":
        kernel32 = _kernel32()
        # SYNCHRONIZE access is enough to open an existing mutex.
        handle = kernel32.OpenMutexW(0x00100000, False, name)
        if not handle:
            return False
        kernel32.CloseHandle(handle)
        return True

    lock = acquire_instance_lock(name)  # pragma: no cover - non-Windows fallback
    if lock is None:
        return True
    lock.release()
    return False
