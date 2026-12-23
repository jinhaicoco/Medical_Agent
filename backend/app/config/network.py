"""本机网络地址工具：自动获取局域网 IP，免去手动查看和修改。"""
import socket
from typing import Optional


def get_lan_ip() -> str:
    """
    自动获取本机局域网 IPv4（默认出口网卡地址）。
    原理：建立一个 UDP“连接”到外部地址，系统会据此选出默认路由网卡，
    该操作不会真正发出任何数据包。离线时再从主机名解析结果中兜底。
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip: Optional[str] = s.getsockname()[0]
    except OSError:
        ip = None
    finally:
        s.close()

    if ip:
        return ip

    # 离线兜底：从主机名解析结果里挑一个非回环地址
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            candidate = info[4][0]
            if candidate and not candidate.startswith("127."):
                return candidate
    except OSError:
        pass
    return "127.0.0.1"
