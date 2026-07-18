"""Deprecated shared-security import path."""

from fire_agent_demo.compatibility import warn_deprecated_import

warn_deprecated_import("fire_agent_demo.security", "fire_agent_demo.shared.security")

from fire_agent_demo.shared.security import (
    AuditLogger,
    CryptoAuth,
    KeyManager,
    append_audit_event,
    build_audit_event,
    build_public_key_registry,
    create_encrypted_signed_message,
    create_signed_message,
    decrypt_and_verify_message,
    decrypt_encrypted_signed_message,
    ensure_demo_key_material,
    generate_key_pair_pem,
    hash_json,
    load_demo_identities,
    load_identity_key_pair,
    load_public_key_registry,
    public_key_fingerprint,
    sha256_hex,
    tamper_audit_log_for_demo,
    tamper_ciphertext_for_demo,
    tamper_payload_for_demo,
    verify_audit_chain,
    verify_signed_message,
)

__all__ = [
    "AuditLogger",
    "CryptoAuth",
    "KeyManager",
    "append_audit_event",
    "build_audit_event",
    "build_public_key_registry",
    "create_encrypted_signed_message",
    "create_signed_message",
    "decrypt_and_verify_message",
    "decrypt_encrypted_signed_message",
    "ensure_demo_key_material",
    "generate_key_pair_pem",
    "hash_json",
    "load_demo_identities",
    "load_identity_key_pair",
    "load_public_key_registry",
    "public_key_fingerprint",
    "sha256_hex",
    "tamper_audit_log_for_demo",
    "tamper_ciphertext_for_demo",
    "tamper_payload_for_demo",
    "verify_audit_chain",
    "verify_signed_message",
]
