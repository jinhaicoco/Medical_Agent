"""微信数据加解密模块：对微信开放平台推送的数据进行签名校验、解密与加密。
"""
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
    """解密微信数据。

    功能说明：解密微信数据。

    参数：
        session_key（str）：数据库会话对象。
        encrypted_data（str）：请求数据。
        iv（str）：入参 iv。
        expected_appid（Optional[str]，str）：入参 expected_appid。

    返回：
        dict：函数处理结果。

    异常：
        ValueError：参数取值不合法时抛出。
    """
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
