import json
from base64 import b64decode
from typing import Optional

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def decrypt_wechat_data(
    session_key: str,
    encrypted_data: str,
    iv: str,
    expected_appid: Optional[str] = None,
) -> dict:
    try:
        key = b64decode(session_key, validate=True)
        encrypted = b64decode(encrypted_data, validate=True)
        iv_bytes = b64decode(iv, validate=True)
    except Exception as exc:
        raise ValueError("微信加密数据不是有效的 Base64") from exc
    if len(key) != 16 or len(iv_bytes) != 16:
        raise ValueError("session_key 或 IV 长度无效")
    if not encrypted or len(encrypted) % 16:
        raise ValueError("加密数据长度无效")
    decryptor = Cipher(algorithms.AES(key), modes.CBC(iv_bytes)).decryptor()
    plain = decryptor.update(encrypted) + decryptor.finalize()
    if not plain:
        raise ValueError("解密结果为空")
    padding = plain[-1]
    if padding < 1 or padding > 16 or plain[-padding:] != bytes([padding]) * padding:
        raise ValueError("解密数据填充校验失败")
    try:
        payload = json.loads(plain[:-padding].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("解密数据不是有效 JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("解密数据格式无效")
    if expected_appid:
        watermark = payload.get("watermark")
        if watermark and watermark.get("appid") != expected_appid:
            raise ValueError("解密数据 AppID 不匹配")
    return payload
