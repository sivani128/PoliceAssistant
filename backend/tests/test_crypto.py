import base64
import os

import pytest
from cryptography.exceptions import InvalidTag

from app.core import crypto


def kp():
    return crypto.LocalKeyProvider(base64.b64encode(os.urandom(32)).decode())


def test_roundtrip_with_aad():
    dek = crypto.new_dek()
    blob = crypto.encrypt(dek, "मेरी मोटरसाइकिल चोरी हो गई", "c1:segment")
    assert crypto.decrypt(dek, blob, "c1:segment") == "मेरी मोटरसाइकिल चोरी हो गई"


def test_aad_binding_prevents_row_swap():
    dek = crypto.new_dek()
    blob = crypto.encrypt(dek, "secret", "c1:segment")
    with pytest.raises(InvalidTag):
        crypto.decrypt(dek, blob, "c2:segment")


def test_wrap_unwrap_and_context():
    k = kp()
    dek = crypto.new_dek()
    w = k.wrap(dek, "c1:working")
    assert k.unwrap(w, "c1:working") == dek
    with pytest.raises(InvalidTag):
        k.unwrap(w, "c1:final")


def test_crypto_shred_makes_data_unreadable():
    k = kp()
    dek = crypto.new_dek()
    wrapped = k.wrap(dek, "c1:working")
    blob = crypto.encrypt_json(dek, {"blocks": [{"text": "x"}]}, "c1:draft")
    # purge: wrapped key deleted, in-memory dek gone. A backup holding `blob`
    # cannot be decrypted with any other key.
    del dek, wrapped
    with pytest.raises(InvalidTag):
        crypto.decrypt_json(crypto.new_dek(), blob, "c1:draft")
