"""在本机执行的 Mac 控制动作。不接收来自 Telegram 的 shell 字符串。"""

from __future__ import annotations

import ctypes
import os
import platform
import subprocess
import tempfile
import time
from pathlib import Path


class ActionError(RuntimeError):
    pass


def _run(args: list[str], timeout: float = 20) -> str:
    try:
        completed = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ActionError(f"超时：{' '.join(args)}") from exc
    output = (completed.stdout or "").strip()
    error = (completed.stderr or "").strip()
    if completed.returncode != 0:
        raise ActionError(error or output or f"退出码 {completed.returncode}")
    return output


def lock_screen() -> str:
    """调用系统登录框架的锁屏函数；失败时改用默认的 Control-Command-Q。"""
    try:
        lib = ctypes.CDLL("/System/Library/PrivateFrameworks/login.framework/login")
        lib.SACLockScreenImmediate()
        return "已锁屏"
    except (OSError, AttributeError):
        pass

    try:
        _run(
            [
                "osascript",
                "-e",
                'tell application "System Events" to key code 12 using {control down, command down}',
            ]
        )
    except ActionError as exc:
        raise ActionError(
            "锁屏失败。请在「系统设置 → 隐私与安全性 → 辅助功能」里允许运行这个程序的终端或 Cursor。\n"
            f"系统返回：{exc}"
        ) from exc
    return "已发送锁屏快捷键"


def screen_is_locked() -> bool:
    """锁屏时会话字典里才会出现 CGSSessionScreenIsLocked。"""
    core_graphics = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    core_foundation = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    core_graphics.CGSessionCopyCurrentDictionary.restype = ctypes.c_void_p
    core_foundation.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    core_foundation.CFStringCreateWithCString.restype = ctypes.c_void_p
    core_foundation.CFDictionaryGetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    core_foundation.CFDictionaryGetValue.restype = ctypes.c_void_p
    core_foundation.CFBooleanGetValue.argtypes = [ctypes.c_void_p]
    core_foundation.CFBooleanGetValue.restype = ctypes.c_bool
    core_foundation.CFRelease.argtypes = [ctypes.c_void_p]

    session = core_graphics.CGSessionCopyCurrentDictionary()
    if not session:
        raise ActionError("无法读取当前登录会话，已取消解锁")
    key = core_foundation.CFStringCreateWithCString(None, b"CGSSessionScreenIsLocked", 0x08000100)
    try:
        value = core_foundation.CFDictionaryGetValue(session, key)
        if not value:
            return False
        return bool(core_foundation.CFBooleanGetValue(value))
    finally:
        core_foundation.CFRelease(key)
        core_foundation.CFRelease(session)


def _local_password() -> str:
    env_path = Path(__file__).resolve().parent / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            if key.strip() != "MAC_PASSWORD":
                continue
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
                value = value[1:-1]
            return value
    return ""


def _type_text(text: str) -> None:
    core_graphics = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    core_foundation = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    core_graphics.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
    core_graphics.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
    core_graphics.CGEventKeyboardSetUnicodeString.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
    core_graphics.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    core_foundation.CFRelease.argtypes = [ctypes.c_void_p]

    def post(key_code: int, characters: str = "") -> None:
        encoded = characters.encode("utf-16-le")
        buffer = ctypes.create_string_buffer(encoded)
        for is_down in (True, False):
            event = core_graphics.CGEventCreateKeyboardEvent(None, key_code, is_down)
            if characters:
                core_graphics.CGEventKeyboardSetUnicodeString(event, len(encoded) // 2, buffer)
            core_graphics.CGEventPost(0, event)
            core_foundation.CFRelease(event)

    for character in text:
        post(0, character)
        time.sleep(0.03)
    time.sleep(0.1)
    post(36)


def unlock_screen() -> str:
    subprocess.run(["caffeinate", "-u", "-t", "1"], check=False, timeout=5)
    time.sleep(0.4)
    if not screen_is_locked():
        return "屏幕没有锁。如果显示器是关闭的，已经尝试唤醒。"
    password = _local_password()
    if not password:
        raise ActionError(
            "屏幕已锁。请在本机 .env 里写上 MAC_PASSWORD=开机密码，不要把密码发到 Telegram。保存后直接再点一次解锁。"
        )
    _type_text(password)
    time.sleep(0.8)
    if screen_is_locked():
        raise ActionError(
            "解锁按键已发出，但屏幕仍是锁着的。请核对 .env 里的 MAC_PASSWORD，并在「辅助功能」中允许运行机器人的终端。"
        )
    return "已解锁"


def display_off() -> str:
    _run(["pmset", "displaysleepnow"])
    return "已关闭显示器"


def sleep_mac() -> str:
    _run(["pmset", "sleepnow"])
    return "正在进入睡眠"


def _loginwindow_event(event: str, fallback: str) -> None:
    """已登录用户用这个事件重启或关机，不会再弹出管理员密码框。"""
    try:
        _run(["osascript", "-e", f'tell application "loginwindow" to «event {event}»'])
    except ActionError:
        _run(["osascript", "-e", fallback])


def restart_mac() -> str:
    _loginwindow_event("aevtrrst", 'tell application "System Events" to restart')
    return "正在重启"


def shutdown_mac() -> str:
    _loginwindow_event("aevtshut", 'tell application "System Events" to shut down')
    return "正在关机"


def open_rustdesk() -> str:
    _run(["open", "-a", "RustDesk"])
    return "已打开 RustDesk"


def quit_wechat() -> str:
    running = subprocess.run(["pgrep", "-x", "WeChat"], capture_output=True, check=False)
    if running.returncode != 0:
        return "微信没有在运行"
    _run(["osascript", "-e", 'tell application "WeChat" to quit'])
    return "已退出微信"


def mute() -> str:
    _run(["osascript", "-e", "set volume with output muted"])
    return "已静音"


def unmute() -> str:
    _run(["osascript", "-e", "set volume without output muted"])
    return "已取消静音"


def get_volume() -> str:
    raw = _run(["osascript", "-e", "get volume settings"])
    return f"当前音量：{raw}"


def set_volume(level: int) -> str:
    if not 0 <= level <= 100:
        raise ActionError("音量需要是 0 到 100 的整数")
    _run(["osascript", "-e", f"set volume output volume {level}"])
    return f"音量已设为 {level}"


def status() -> str:
    def grab(args: list[str]) -> str:
        try:
            return _run(args) or "（空）"
        except ActionError as exc:
            return f"读取失败：{exc}"

    lines = [
        f"电脑：{grab(['scutil', '--get', 'ComputerName'])}",
        f"用户：{grab(['whoami'])}",
        f"系统：{platform.system()} {grab(['sw_vers', '-productVersion'])}",
        f"运行：{grab(['uptime'])}",
        f"电源：{grab(['pmset', '-g', 'batt'])}",
        grab_volume(),
    ]
    return "\n".join(lines)


def grab_volume() -> str:
    try:
        return get_volume()
    except ActionError as exc:
        return f"音量读取失败：{exc}"


def capture_screen() -> Path:
    fd, name = tempfile.mkstemp(prefix="mac-control-", suffix=".jpg")
    os.close(fd)
    path = Path(name)
    try:
        _run(["screencapture", "-x", "-t", "jpg", str(path)], timeout=30)
    except ActionError as exc:
        path.unlink(missing_ok=True)
        raise ActionError(
            "截图失败。请在「系统设置 → 隐私与安全性 → 屏幕录制」里允许运行这个程序的终端或 Cursor。\n"
            f"系统返回：{exc}"
        ) from exc
    if not path.is_file() or path.stat().st_size == 0:
        path.unlink(missing_ok=True)
        raise ActionError("截图文件是空的")
    return path
