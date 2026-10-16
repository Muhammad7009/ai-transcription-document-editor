"""
Hash utility for opaque refresh tokens.

Refresh tokens are high-entropy random strings. We store only their
SHA-256 hex digest so a database leak cannot yield usable tokens.
"""

import hashlib


def hash_refresh_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest of a refresh token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()