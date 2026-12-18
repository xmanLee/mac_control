"""Telegram Bot API 的最小长轮询客户端，只使用标准库。"""

from __future__ import annotations

import json
import mimetypes
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any


class TelegramError(RuntimeError):
    pass


class TelegramClient:
    def __init__(self, token: str, proxy: str = "", timeout: float = 70) -> None:
        self._base = f"https://api.telegram.org/bot{token}/"
        self._timeout = timeout
        handlers: list[urllib.request.BaseHandler] = []
        if proxy:
            handlers.append(
                urllib.request.ProxyHandler({"http": proxy, "https": proxy})
            )
        self._opener = urllib.request.build_opener(*handlers)

    def call(self, method: str, **params: Any) -> Any:
        payload = {key: value for key, value in params.items() if value is not None}
        data = urllib.parse.urlencode(payload).encode()
        request = urllib.request.Request(self._base + method, data=data)
        return self._read(request)

    def send_message(self, chat_id: int, text: str, reply_markup: dict | None = None) -> None:
        markup = json.dumps(reply_markup, ensure_ascii=False) if reply_markup else None
        self.call("sendMessage", chat_id=chat_id, text=text[:4000], reply_markup=markup)

    def send_photo(self, chat_id: int, path: Path, caption: str = "") -> None:
        boundary = uuid.uuid4().hex
        file_bytes = path.read_bytes()
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        body = b"".join(
            [
                _field(boundary, "chat_id", str(chat_id)),
                _field(boundary, "caption", caption[:1000]),
                _file(boundary, "photo", path.name, mime, file_bytes),
                f"--{boundary}--\r\n".encode(),
            ]
        )
        request = urllib.request.Request(
            self._base + "sendPhoto",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        self._read(request)

    def _read(self, request: urllib.request.Request) -> Any:
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                raw = response.read().decode()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")
            raise TelegramError(f"HTTP {exc.code}: {detail[:500]}") from exc
        except urllib.error.URLError as exc:
            raise TelegramError(f"网络错误：{exc.reason}") from exc
        except OSError as exc:
            raise TelegramError(f"网络错误：{exc}") from exc
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise TelegramError("Telegram 返回了无法解析的内容") from exc
        if not parsed.get("ok"):
            raise TelegramError(str(parsed.get("description") or parsed))
        return parsed.get("result")


def _field(boundary: str, name: str, value: str) -> bytes:
    return (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
        f"{value}\r\n"
    ).encode()


def _file(boundary: str, name: str, filename: str, mime: str, content: bytes) -> bytes:
    header = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode()
    return header + content + b"\r\n"
