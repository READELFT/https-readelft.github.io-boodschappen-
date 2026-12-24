"""Zet de prijsgeschiedenis op slot met een wachtwoord, zodat niemand anders er iets aan heeft.

Het wachtwoord staat in GitHub Secrets als HISTORIE_SLEUTEL. Staat het er niet, dan blijft alles open zoals het was.
Een bestand op slot ziet er zo uit: {"slot": 1, "x": "..."}  (AES-256-GCM, met een sleutel die met scrypt uit het wachtwoord komt)

Zelf openen (het wachtwoord wordt gevraagd en nergens bewaard):
    pip install cryptography
    python -m scraper.slot map-met-bestanden map-voor-het-resultaat
"""
import base64
import functools
import json
import os
import sys
import zlib

KORT = 12   # een korter wachtwoord is te makkelijk te raden


class OpSlot(ValueError):
    """Het bestand is op slot en we hebben het goede wachtwoord niet."""


def wachtwoord():
    w = (os.environ.get("HISTORIE_SLEUTEL") or "").strip()
    return w if len(w) >= KORT else ""


def te_kort():
    return 0 < len((os.environ.get("HISTORIE_SLEUTEL") or "").strip()) < KORT


@functools.lru_cache(maxsize=64)
def _sleutel(w, zout):
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=zout, length=32, n=2 ** 15, r=8, p=1).derive(w.encode("utf-8"))


def is_dicht(d):
    return isinstance(d, dict) and d.get("slot") == 1


def dicht(d, w=None):
    """Zet gegevens op slot. Zonder wachtwoord komen ze gewoon open terug."""
    w = wachtwoord() if w is None else w
    if not w:
        return d
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    zout, nonce = os.urandom(16), os.urandom(12)
    data = zlib.compress(json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9)
    return {"slot": 1, "x": base64.b64encode(zout + nonce + AESGCM(_sleutel(w, zout)).encrypt(nonce, data, None)).decode()}


def los(d, w=None):
    """Haalt gegevens van het slot. Wat niet op slot is, komt gewoon terug."""
    if not is_dicht(d):
        return d
    w = wachtwoord() if w is None else w
    if not w:
        raise OpSlot("de prijsgeschiedenis is op slot, maar HISTORIE_SLEUTEL ontbreekt in GitHub Secrets")
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    b = base64.b64decode(d["x"])
    try:
        return json.loads(zlib.decompress(AESGCM(_sleutel(w, b[:16])).decrypt(b[16:28], b[28:], None)))
    except InvalidTag:
        raise OpSlot("HISTORIE_SLEUTEL is niet het wachtwoord waarmee de prijsgeschiedenis op slot is gezet") from None


def main(van, naar):
    import getpass
    w = getpass.getpass("Wachtwoord: ").strip()
    os.makedirs(naar, exist_ok=True)
    for f in sorted(os.listdir(van)):
        if f.endswith(".json"):
            with open(os.path.join(van, f), encoding="utf-8") as g:
                d = los(json.load(g), w)
            with open(os.path.join(naar, f), "w", encoding="utf-8") as g:
                json.dump(d, g, ensure_ascii=False, separators=(",", ":"))
            print(f"{f}: {len(d.get('p') or {})} producten")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        main(*sys.argv[1:])
    except OpSlot:
        sys.exit("Dit wachtwoord klopt niet.")
