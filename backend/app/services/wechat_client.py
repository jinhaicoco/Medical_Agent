"""微信接口客户端：封装微信登录、手机号获取等开放接口的 HTTP 调用。
"""
import httpx

from app.config.config import settings
from app.services.wechat_token import get_wechat_access_token


class WechatServiceError(Exception):
    """WechatServiceError 业务异常类：微信Service错误异常类。"""
    pass


async def code2session(code: str) -> dict:
    """编码2会话。

    参数：
        code (str)：验证码/授权码。

    返回：
        dict：处理后的 payload（编码2会话 的结果）。

    异常：
        WechatServiceError：微信登录未配置 AppID/AppSecret。
        WechatServiceError：微信服务暂时不可用。
        WechatServiceError。
    """
    if not settings.WECHAT_APPID or not settings.WECHAT_SECRET:
        raise WechatServiceError("微信登录未配置 AppID/AppSecret")
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(
                "https://api.weixin.qq.com/sns/jscode2session",
                params={
                    "appid": settings.WECHAT_APPID,
                    "secret": settings.WECHAT_SECRET,
                    "js_code": code,
                    "grant_type": "authorization_code",
                },
            )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise WechatServiceError("微信服务暂时不可用") from exc
    if not payload.get("openid"):
        raise WechatServiceError(str(payload.get("errmsg", "code无效或已过期"))[:120])
    return payload


async def get_phone_number(code: str) -> str:
    """Exchange a getPhoneNumber code for the WeChat-bound phone number."""
    if not settings.WECHAT_APPID or not settings.WECHAT_SECRET:
        raise WechatServiceError("微信登录未配置 AppID/AppSecret")
    try:
        access_token = await get_wechat_access_token()
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                "https://api.weixin.qq.com/wxa/business/getuserphonenumber",
                params={"access_token": access_token},
                json={"code": code},
            )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError, RuntimeError) as exc:
        raise WechatServiceError("微信手机号服务暂时不可用") from exc
    if not isinstance(payload, dict) or payload.get("errcode", 0) != 0:
        message = payload.get("errmsg", "手机号授权码无效或已过期") if isinstance(payload, dict) else "手机号授权失败"
        raise WechatServiceError(str(message)[:120])
    phone_info = payload.get("phone_info") or {}
    watermark = phone_info.get("watermark") or {}
    if watermark.get("appid") and watermark["appid"] != settings.WECHAT_APPID:
        raise WechatServiceError("手机号数据 AppID 不匹配")
    phone = phone_info.get("purePhoneNumber") or phone_info.get("phoneNumber")
    if not phone:
        raise WechatServiceError("微信未返回手机号")
    return str(phone)
