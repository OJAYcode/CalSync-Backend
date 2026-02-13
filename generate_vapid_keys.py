#!/usr/bin/env python3
"""Generate VAPID keys for Web Push notifications"""
from py_vapid import Vapid
import base64
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, PrivateFormat, NoEncryption

v = Vapid()
v.generate_keys()

# Private key in base64url
priv_bytes = v.private_key.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())
# Actually we need the raw 32-byte private number for VAPID
priv_nums = v.private_key.private_numbers()
priv_raw = priv_nums.private_value.to_bytes(32, 'big')
priv_b64 = base64.urlsafe_b64encode(priv_raw).rstrip(b'=').decode()

# Public key - uncompressed point (65 bytes)
pub_bytes = v.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
pub_b64 = base64.urlsafe_b64encode(pub_bytes).rstrip(b'=').decode()

print(f"VAPID_PRIVATE_KEY={priv_b64}")
print(f"VAPID_PUBLIC_KEY={pub_b64}")
print(f"\nAdd these to your config.env file")
