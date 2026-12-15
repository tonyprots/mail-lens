"""Одна временная запись AES-256-GCM. Формат — nonce, шифротекст, тег."""
from pathlib import Path
from secrets import token_bytes

_NONCE, _TAG = 12, 16
_GET_TAG, _SET_TAG = 0x10, 0x11  # EVP_CTRL_AEAD_GET_TAG, EVP_CTRL_AEAD_SET_TAG
_ERROR = 'Не удалось защитить или проверить временные данные.'


def _load():
    """Используем только EVP уже установленного расширения Python."""
    try:
        import _ssl
        import ctypes as c
        import sysconfig
        path = Path(_ssl.__file__)
        if not path.is_absolute() or path.resolve().parent != Path(sysconfig.get_config_var('DESTSHARED')).resolve():
            return None
        lib = c.CDLL(_ssl.__file__)
        ptr, num, buf = c.c_void_p, c.c_int, c.c_char_p
        for fn, result, args in (
            (lib.EVP_CIPHER_CTX_new, ptr, ()),
            (lib.EVP_CIPHER_CTX_free, None, (ptr,)),
            (lib.EVP_aes_256_gcm, ptr, ()),
            (lib.EVP_CipherInit_ex, num, (ptr, ptr, ptr, buf, buf, num)),
            (lib.EVP_CipherUpdate, num, (ptr, ptr, c.POINTER(num), buf, num)),
            (lib.EVP_CipherFinal_ex, num, (ptr, ptr, c.POINTER(num))),
            (lib.EVP_CIPHER_CTX_ctrl, num, (ptr, num, num, ptr)),
        ):
            fn.restype, fn.argtypes = result, args
        cipher = lib.EVP_aes_256_gcm()
        ctx = lib.EVP_CIPHER_CTX_new()
        if ctx:
            try:
                if cipher and lib.EVP_CipherInit_ex(ctx, cipher, None, None, None, 1) == 1:
                    return lib
            finally:
                lib.EVP_CIPHER_CTX_free(ctx)
    except (ImportError, AttributeError, OSError, TypeError, ValueError, RuntimeError):
        return None


_EVP = _load()


def available() -> bool:
    return _EVP is not None


def _crypt(key, data, encrypt):
    lib = _EVP
    if lib is None or type(key) is not bytes or len(key) != 32 or type(data) is not bytes:
        raise ValueError(_ERROR)
    size = len(data) if encrypt else len(data) - _NONCE - _TAG
    if not 0 <= size <= 2**31 - 1 - 16:  # EVP_CipherUpdate принимает длину типа int.
        raise ValueError(_ERROR)
    import ctypes as c
    try:
        nonce = token_bytes(_NONCE) if encrypt else data[:_NONCE]
        if type(nonce) is not bytes or len(nonce) != _NONCE:
            raise ValueError(_ERROR)
        payload = data if encrypt else data[_NONCE:-_TAG]
        tag = c.create_string_buffer(_TAG) if encrypt else c.create_string_buffer(data[-_TAG:], _TAG)
        out = c.create_string_buffer(size + 16)
        written, tail = c.c_int(), c.c_int()
        ctx = lib.EVP_CIPHER_CTX_new()
        if not ctx:
            raise ValueError(_ERROR)
        try:
            # У EVP AES-GCM длина nonce по умолчанию равна 12 байтам.
            if (lib.EVP_CipherInit_ex(ctx, lib.EVP_aes_256_gcm(), None, key, nonce, int(encrypt)) != 1
                    or lib.EVP_CipherUpdate(ctx, out, c.byref(written), payload, size) != 1
                    or written.value != size
                    or (not encrypt and lib.EVP_CIPHER_CTX_ctrl(ctx, _SET_TAG, _TAG, tag) != 1)
                    or lib.EVP_CipherFinal_ex(ctx, c.byref(out, written.value), c.byref(tail)) != 1
                    or tail.value != 0):
                raise ValueError(_ERROR)
            # Возвращаем открытые данные только после успешной проверки тега.
            if not encrypt:
                return out[:written.value]
            if lib.EVP_CIPHER_CTX_ctrl(ctx, _GET_TAG, _TAG, tag) != 1:
                raise ValueError(_ERROR)
            return nonce + out[:written.value] + tag.raw
        finally:
            c.memset(out, 0, len(out))
            lib.EVP_CIPHER_CTX_free(ctx)
    except (OSError, OverflowError, c.ArgumentError):
        raise ValueError(_ERROR) from None


def seal(key: bytes, data: bytes) -> bytes:
    return _crypt(key, data, True)


def unseal(key: bytes, data: bytes) -> bytes:
    return _crypt(key, data, False)
