"""Public SSH keys of local users: check what was pasted or uploaded, and bring it to one form."""
import warnings
from dataclasses import dataclass

with warnings.catch_warnings():
    warnings.simplefilter("ignore")     # newer `cryptography` warns when asyncssh is imported
    import asyncssh

MAX_TEXT = 16 * 1024
MAX_COMMENT = 64
RSA_BITS = (2048, 8192)
TYPES = {"ssh-ed25519": "Ed25519", "ssh-rsa": "RSA", "ecdsa-sha2-nistp256": "ECDSA", "ecdsa-sha2-nistp384": "ECDSA",
         "ecdsa-sha2-nistp521": "ECDSA", "sk-ssh-ed25519@openssh.com": "Ed25519 security key",
         "sk-ecdsa-sha2-nistp256@openssh.com": "ECDSA security key"}


@dataclass(frozen=True)
class PublicKey:
    data: str           # "<type> <base64>", without comment: what is compared at login
    fingerprint: str    # SHA256:...
    kind: str           # "Ed25519", "RSA 3072", ...
    comment: str


def _rsa_bits(blob: bytes) -> int:
    """Size of n in an ssh-rsa key: three fields (type, e, n), each with its length in front."""
    fields, i = [], 0
    while i < len(blob):
        n = int.from_bytes(blob[i:i + 4], "big")
        fields.append(blob[i + 4:i + 4 + n])
        i += 4 + n
    return int.from_bytes(fields[2], "big").bit_length()


def describe(key) -> PublicKey:
    """An asyncssh key, also one that a client offers at login. ValueError if its type is not allowed."""
    name = key.get_algorithm()
    if name not in TYPES:
        raise ValueError("This type of key is not supported. Use Ed25519, ECDSA or RSA")
    kind = TYPES[name]
    if name == "ssh-rsa":
        bits = _rsa_bits(key.public_data)
        if not RSA_BITS[0] <= bits <= RSA_BITS[1]:
            raise ValueError(f"An RSA key must have {RSA_BITS[0]} to {RSA_BITS[1]} bits, this one has {bits}")
        kind = f"RSA {bits}"
    words = key.export_public_key("openssh").decode("ascii", "replace").split()
    comment = key.get_comment_bytes() or b""
    comment = "".join(c for c in comment.decode("utf-8", "replace") if c.isprintable()).strip()[:MAX_COMMENT]
    return PublicKey(" ".join(words[:2]), key.get_fingerprint(), kind, comment)


def parse(text: str) -> PublicKey:
    """One public key: a line as in id_ed25519.pub, or the file PuTTYgen saves. ValueError has a message for the user."""
    text = (text or "").strip().lstrip("\ufeff")
    if not text:
        raise ValueError("Choose a file or paste a public key")
    if len(text) > MAX_TEXT:
        raise ValueError("That is too long for a public key")
    if "PRIVATE KEY" in text or text.startswith("PuTTY-User-Key-File"):
        raise ValueError("That is a private key. Never share it. Use the public key, the file that ends in .pub")
    if not text.startswith("---- BEGIN SSH2 PUBLIC KEY ----"):
        if len([line for line in text.splitlines() if line.strip()]) != 1:
            raise ValueError("One key at a time, on one line")
        if text.split()[0] not in TYPES:
            raise ValueError("That is not a supported public key. It should start with ssh-ed25519, ecdsa-sha2 or ssh-rsa")
    try:
        key = asyncssh.import_public_key(text)
    except (asyncssh.KeyImportError, ValueError):
        raise ValueError("The key cannot be read. Copy the whole line or use the file") from None
    return describe(key)
