"""Local protocol codec. Requires a configured device key."""


def decrypt(key: bytes, encrypted_response: bytes) -> bytes:
    key_len = len(key)
    decrypted: list[int] = []
    for i, byte in enumerate(encrypted_response):
        decrypted.append(byte ^ key[i % key_len])
    return bytes(decrypted)


def _xor_encrypt(plaintext: str, key: str) -> str:
    """Encrypt plaintext string using sliding XOR key and return uppercase hex string."""
    pt_bytes = plaintext.encode("utf-8")
    k_bytes = key.encode("utf-8")
    encrypted = bytes(
        [pt_bytes[i] ^ k_bytes[i % len(k_bytes)] for i in range(len(pt_bytes))]
    )
    return encrypted.hex().upper()
