from __future__ import annotations

import os
import base64
import copy
import hashlib
import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa


ENVELOPE_VERSION = "crypto_auth_v1"
SIGNATURE_ALGORITHM = "RSA-PSS-SHA256"
PAYLOAD_HASH_ALGORITHM = "SHA-256"
ENCRYPTED_ENVELOPE_VERSION = "crypto_auth_v1_1"
KEY_WRAP_ALGORITHM = "RSA-OAEP-SHA256"
CONTENT_ENCRYPTION_ALGORITHM = "A256GCM"
ENCRYPTION_ALGORITHM = "RSA-OAEP-SHA256+A256GCM"

def canonical_json_bytes(data: Any) -> bytes:
    """
    Convert a JSON-serializable object into deterministic UTF-8 JSON bytes.

    This is important because signatures must be generated and verified over
    exactly the same byte representation.
    """
    return json.dumps(
        data,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def sha256_hex(data: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(data)).hexdigest()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def generate_key_pair_pem(key_size: int = 3072) -> dict[str, str]:
    """
    Generate an RSA private/public key pair in PEM text format.

    Demo note:
    - private_key_pem must stay local and must not be committed.
    - public_key_pem can be shared for verification.
    """
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=key_size,
    )

    private_key_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")

    public_key_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")

    return {
        "private_key_pem": private_key_pem,
        "public_key_pem": public_key_pem,
    }


def load_private_key(private_key_pem: str):
    return serialization.load_pem_private_key(
        private_key_pem.encode("utf-8"),
        password=None,
    )


def load_public_key(public_key_pem: str):
    return serialization.load_pem_public_key(
        public_key_pem.encode("utf-8"),
    )


def build_signed_content(envelope: dict[str, Any]) -> dict[str, Any]:
    """
    Only these fields are signed.

    If payload, signer_id, message_id, created_at, payload_hash, or algorithm
    metadata is changed after signing, verification will fail.
    """
    return {
        "envelope_version": envelope["envelope_version"],
        "message_id": envelope["message_id"],
        "signer_id": envelope["signer_id"],
        "created_at": envelope["created_at"],
        "payload_hash_alg": envelope["payload_hash_alg"],
        "signature_alg": envelope["signature_alg"],
        "payload_hash": envelope["payload_hash"],
        "payload": envelope["payload"],
    }


def sign_bytes(data: bytes, private_key_pem: str) -> str:
    private_key = load_private_key(private_key_pem)

    signature = private_key.sign(
        data,
        padding.PSS(
            mgf=padding.MGF1(hashes.SHA256()),
            salt_length=padding.PSS.MAX_LENGTH,
        ),
        hashes.SHA256(),
    )

    return base64.b64encode(signature).decode("utf-8")


def verify_bytes_signature(
    data: bytes,
    signature_b64: str,
    public_key_pem: str,
) -> bool:
    public_key = load_public_key(public_key_pem)
    signature = base64.b64decode(signature_b64.encode("utf-8"))

    try:
        public_key.verify(
            signature,
            data,
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.MAX_LENGTH,
            ),
            hashes.SHA256(),
        )
        return True
    except InvalidSignature:
        return False


def create_signed_message(
    payload: dict[str, Any],
    signer_id: str,
    private_key_pem: str,
    message_id: str | None = None,
    created_at: str | None = None,
) -> dict[str, Any]:
    """
    Create a signed envelope.

    The envelope contains:
    - payload
    - payload hash
    - signer identity
    - signature
    """
    envelope: dict[str, Any] = {
        "envelope_version": ENVELOPE_VERSION,
        "message_id": message_id or str(uuid4()),
        "signer_id": signer_id,
        "created_at": created_at or utc_now_iso(),
        "payload_hash_alg": PAYLOAD_HASH_ALGORITHM,
        "signature_alg": SIGNATURE_ALGORITHM,
        "payload_hash": sha256_hex(payload),
        "payload": payload,
    }

    signed_content = build_signed_content(envelope)
    envelope["signature"] = sign_bytes(
        canonical_json_bytes(signed_content),
        private_key_pem=private_key_pem,
    )

    return envelope


def verify_signed_message(
    envelope: dict[str, Any],
    public_key_pem: str,
    expected_signer_id: str | None = None,
) -> dict[str, Any]:
    """
    Verify a signed envelope.

    Returns a structured verification result instead of raising exceptions.
    """
    try:
        if envelope.get("envelope_version") != ENVELOPE_VERSION:
            return {
                "valid": False,
                "reason": "unsupported_envelope_version",
                "payload": None,
            }

        if envelope.get("signature_alg") != SIGNATURE_ALGORITHM:
            return {
                "valid": False,
                "reason": "unsupported_signature_algorithm",
                "payload": None,
            }

        if envelope.get("payload_hash_alg") != PAYLOAD_HASH_ALGORITHM:
            return {
                "valid": False,
                "reason": "unsupported_payload_hash_algorithm",
                "payload": None,
            }

        signer_id = envelope.get("signer_id")
        if expected_signer_id is not None and signer_id != expected_signer_id:
            return {
                "valid": False,
                "reason": "unexpected_signer_id",
                "payload": None,
                "actual_signer_id": signer_id,
                "expected_signer_id": expected_signer_id,
            }

        payload = envelope.get("payload")
        actual_payload_hash = sha256_hex(payload)
        expected_payload_hash = envelope.get("payload_hash")

        if actual_payload_hash != expected_payload_hash:
            return {
                "valid": False,
                "reason": "payload_hash_mismatch",
                "payload": None,
                "actual_payload_hash": actual_payload_hash,
                "expected_payload_hash": expected_payload_hash,
            }

        signature = envelope.get("signature")
        if not isinstance(signature, str):
            return {
                "valid": False,
                "reason": "missing_signature",
                "payload": None,
            }

        signed_content = build_signed_content(envelope)
        signature_valid = verify_bytes_signature(
            canonical_json_bytes(signed_content),
            signature_b64=signature,
            public_key_pem=public_key_pem,
        )

        if not signature_valid:
            return {
                "valid": False,
                "reason": "invalid_signature",
                "payload": None,
                "signer_id": signer_id,
                "message_id": envelope.get("message_id"),
            }

        return {
            "valid": True,
            "reason": "ok",
            "payload": payload,
            "signer_id": signer_id,
            "message_id": envelope.get("message_id"),
            "created_at": envelope.get("created_at"),
            "payload_hash": expected_payload_hash,
            "signature_alg": envelope.get("signature_alg"),
        }

    except Exception as exc:
        return {
            "valid": False,
            "reason": "verification_error",
            "error": str(exc),
            "payload": None,
        }


def tamper_payload_for_demo(
    envelope: dict[str, Any],
    key: str,
    value: Any,
) -> dict[str, Any]:
    """
    Return a tampered copy of an envelope for demo/testing.

    This simulates an attacker modifying the payload after signing.
    """
    tampered = copy.deepcopy(envelope)

    if not isinstance(tampered.get("payload"), dict):
        tampered["payload"] = {}

    tampered["payload"][key] = value
    return tampered

def _b64encode(data: bytes) -> str:
    return base64.b64encode(data).decode("utf-8")


def _b64decode(data: str) -> bytes:
    return base64.b64decode(data.encode("utf-8"))


def wrap_content_key(
    content_key: bytes,
    recipient_public_key_pem: str,
) -> str:
    public_key = load_public_key(recipient_public_key_pem)

    encrypted_key = public_key.encrypt(
        content_key,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )

    return _b64encode(encrypted_key)


def unwrap_content_key(
    encrypted_key_b64: str,
    recipient_private_key_pem: str,
) -> bytes:
    private_key = load_private_key(recipient_private_key_pem)

    return private_key.decrypt(
        _b64decode(encrypted_key_b64),
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )


def build_encryption_header(
    message_id: str,
    sender_id: str,
    recipient_id: str,
    created_at: str,
) -> dict[str, Any]:
    return {
        "encrypted_envelope_version": ENCRYPTED_ENVELOPE_VERSION,
        "message_id": message_id,
        "sender_id": sender_id,
        "recipient_id": recipient_id,
        "created_at": created_at,
        "encryption_alg": ENCRYPTION_ALGORITHM,
        "key_wrap_alg": KEY_WRAP_ALGORITHM,
        "content_encryption_alg": CONTENT_ENCRYPTION_ALGORITHM,
        "plaintext_type": "signed_envelope",
    }


def create_encrypted_signed_message(
    payload: dict[str, Any],
    signer_id: str,
    signer_private_key_pem: str,
    recipient_id: str,
    recipient_public_key_pem: str,
    message_id: str | None = None,
    created_at: str | None = None,
) -> dict[str, Any]:
    """
    Create an encrypted signed message.

    Flow:
    1. Build signed envelope with signer private key.
    2. Serialize signed envelope as canonical JSON.
    3. Encrypt signed envelope using AES-256-GCM.
    4. Wrap AES key using recipient RSA public key with OAEP-SHA256.

    This is sign-then-encrypt:
    - signature proves who created the message
    - encryption ensures only the recipient can read it
    """
    encrypted_message_id = message_id or str(uuid4())
    encrypted_created_at = created_at or utc_now_iso()

    signed_envelope = create_signed_message(
        payload=payload,
        signer_id=signer_id,
        private_key_pem=signer_private_key_pem,
        message_id=encrypted_message_id,
        created_at=encrypted_created_at,
    )

    plaintext = canonical_json_bytes(signed_envelope)

    content_key = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)

    header = build_encryption_header(
        message_id=encrypted_message_id,
        sender_id=signer_id,
        recipient_id=recipient_id,
        created_at=encrypted_created_at,
    )
    associated_data = canonical_json_bytes(header)

    aesgcm = AESGCM(content_key)
    ciphertext = aesgcm.encrypt(
        nonce,
        plaintext,
        associated_data,
    )

    encrypted_key = wrap_content_key(
        content_key=content_key,
        recipient_public_key_pem=recipient_public_key_pem,
    )

    return {
        **header,
        "encrypted_key": encrypted_key,
        "nonce": _b64encode(nonce),
        "ciphertext": _b64encode(ciphertext),
    }


def decrypt_encrypted_signed_message(
    encrypted_envelope: dict[str, Any],
    recipient_private_key_pem: str,
) -> dict[str, Any]:
    """
    Decrypt encrypted envelope and return the inner signed envelope.

    This function only decrypts. Signature verification is handled separately
    by decrypt_and_verify_message().
    """
    if encrypted_envelope.get("encrypted_envelope_version") != ENCRYPTED_ENVELOPE_VERSION:
        return {
            "decrypted": False,
            "reason": "unsupported_encrypted_envelope_version",
            "signed_envelope": None,
        }

    if encrypted_envelope.get("encryption_alg") != ENCRYPTION_ALGORITHM:
        return {
            "decrypted": False,
            "reason": "unsupported_encryption_algorithm",
            "signed_envelope": None,
        }

    try:
        header = build_encryption_header(
            message_id=encrypted_envelope["message_id"],
            sender_id=encrypted_envelope["sender_id"],
            recipient_id=encrypted_envelope["recipient_id"],
            created_at=encrypted_envelope["created_at"],
        )
        associated_data = canonical_json_bytes(header)

        content_key = unwrap_content_key(
            encrypted_key_b64=encrypted_envelope["encrypted_key"],
            recipient_private_key_pem=recipient_private_key_pem,
        )

        aesgcm = AESGCM(content_key)
        plaintext = aesgcm.decrypt(
            _b64decode(encrypted_envelope["nonce"]),
            _b64decode(encrypted_envelope["ciphertext"]),
            associated_data,
        )

        signed_envelope = json.loads(plaintext.decode("utf-8"))

        return {
            "decrypted": True,
            "reason": "ok",
            "signed_envelope": signed_envelope,
            "message_id": encrypted_envelope.get("message_id"),
            "sender_id": encrypted_envelope.get("sender_id"),
            "recipient_id": encrypted_envelope.get("recipient_id"),
        }

    except InvalidTag:
        return {
            "decrypted": False,
            "reason": "invalid_authentication_tag",
            "signed_envelope": None,
        }
    except Exception as exc:
        return {
            "decrypted": False,
            "reason": "decryption_error",
            "error": str(exc),
            "signed_envelope": None,
        }


def decrypt_and_verify_message(
    encrypted_envelope: dict[str, Any],
    recipient_private_key_pem: str,
    sender_public_key_pem: str,
    expected_sender_id: str | None = None,
    expected_recipient_id: str | None = None,
) -> dict[str, Any]:
    """
    Decrypt an encrypted signed envelope and verify the sender signature.

    This is the main v1.1 receiver-side API.
    """
    actual_recipient_id = encrypted_envelope.get("recipient_id")

    if expected_recipient_id is not None and actual_recipient_id != expected_recipient_id:
        return {
            "valid": False,
            "decrypted": False,
            "signature_valid": False,
            "reason": "unexpected_recipient_id",
            "payload": None,
            "actual_recipient_id": actual_recipient_id,
            "expected_recipient_id": expected_recipient_id,
        }

    decrypt_result = decrypt_encrypted_signed_message(
        encrypted_envelope=encrypted_envelope,
        recipient_private_key_pem=recipient_private_key_pem,
    )

    if not decrypt_result.get("decrypted"):
        return {
            "valid": False,
            "decrypted": False,
            "signature_valid": False,
            "reason": decrypt_result.get("reason"),
            "payload": None,
            "decrypt_result": decrypt_result,
        }

    signed_envelope = decrypt_result["signed_envelope"]

    verify_result = verify_signed_message(
        envelope=signed_envelope,
        public_key_pem=sender_public_key_pem,
        expected_signer_id=expected_sender_id,
    )

    if not verify_result.get("valid"):
        return {
            "valid": False,
            "decrypted": True,
            "signature_valid": False,
            "reason": verify_result.get("reason"),
            "payload": None,
            "decrypt_result": decrypt_result,
            "verify_result": verify_result,
        }

    return {
        "valid": True,
        "decrypted": True,
        "signature_valid": True,
        "reason": "ok",
        "payload": verify_result.get("payload"),
        "sender_id": verify_result.get("signer_id"),
        "recipient_id": encrypted_envelope.get("recipient_id"),
        "message_id": encrypted_envelope.get("message_id"),
        "created_at": encrypted_envelope.get("created_at"),
        "payload_hash": verify_result.get("payload_hash"),
        "signature_alg": verify_result.get("signature_alg"),
        "encryption_alg": encrypted_envelope.get("encryption_alg"),
        "signed_envelope": signed_envelope,
    }


def tamper_ciphertext_for_demo(
    encrypted_envelope: dict[str, Any],
) -> dict[str, Any]:
    """
    Return a tampered copy of encrypted envelope.

    This simulates ciphertext modification after encryption.
    AES-GCM authentication should detect it.
    """
    tampered = copy.deepcopy(encrypted_envelope)

    ciphertext = bytearray(_b64decode(tampered["ciphertext"]))
    if ciphertext:
        ciphertext[0] ^= 1

    tampered["ciphertext"] = _b64encode(bytes(ciphertext))
    return tampered


class CryptoAuth:
    def generate_key_pair(self, key_size: int = 3072) -> dict[str, str]:
        return generate_key_pair_pem(key_size=key_size)

    def sign(
        self,
        payload: dict[str, Any],
        signer_id: str,
        private_key_pem: str,
    ) -> dict[str, Any]:
        return create_signed_message(
            payload=payload,
            signer_id=signer_id,
            private_key_pem=private_key_pem,
        )

    def verify(
        self,
        envelope: dict[str, Any],
        public_key_pem: str,
        expected_signer_id: str | None = None,
    ) -> dict[str, Any]:
        return verify_signed_message(
            envelope=envelope,
            public_key_pem=public_key_pem,
            expected_signer_id=expected_signer_id,
        )
        
    def encrypt_and_sign(
        self,
        payload: dict[str, Any],
        signer_id: str,
        signer_private_key_pem: str,
        recipient_id: str,
        recipient_public_key_pem: str,
    ) -> dict[str, Any]:
        return create_encrypted_signed_message(
            payload=payload,
            signer_id=signer_id,
            signer_private_key_pem=signer_private_key_pem,
            recipient_id=recipient_id,
            recipient_public_key_pem=recipient_public_key_pem,
        )

    def decrypt_and_verify(
        self,
        encrypted_envelope: dict[str, Any],
        recipient_private_key_pem: str,
        sender_public_key_pem: str,
        expected_sender_id: str | None = None,
        expected_recipient_id: str | None = None,
    ) -> dict[str, Any]:
        return decrypt_and_verify_message(
            encrypted_envelope=encrypted_envelope,
            recipient_private_key_pem=recipient_private_key_pem,
            sender_public_key_pem=sender_public_key_pem,
            expected_sender_id=expected_sender_id,
            expected_recipient_id=expected_recipient_id,
        )