#!/usr/bin/env python3
"""通过 Telegram 控制这台 Mac。只接受白名单用户的私聊命令。"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Callable, Optional

import actions
from telegram_api import TelegramClient, TelegramError

ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"

HELP_TEXT = "点下面的按钮控制这台 Mac。重启和关机会再要求确认一次。也可以发送 /volume 30 设置具体音量。"

MENU_MARKUP = {
    "keyboard": [
        [{"text": "锁屏"}, {"text": "解锁"}, {"text": "关闭显示器"}, {"text": "睡眠"}],
        [{"text": "查看状态"}, {"text": "静音"}, {"text": "取消静音"}, {"text": "截图"}],
        [{"text": "音量"}, {"text": "打开 RustDesk"}, {"text": "退出微信"}],
        [{"text": "重启"}, {"text": "关机"}],
    ],
    "resize_keyboard": True,
    "is_persistent": True,
}

VOLUME_MARKUP = {
    "inline_keyboard": [[
        {"text": "0", "callback_data": "volume:0"},
        {"text": "30", "callback_data": "volume:30"},
        {"text": "60", "callback_data": "volume:60"},
        {"text": "100", "callback_data": "volume:100"},
    ]]
}

BUTTONS = {
    "锁屏": ("lock", ""),
    "解锁": ("unlock", ""),
    "关闭显示器": ("screen", ""),
    "睡眠": ("sleep", ""),
    "查看状态": ("status", ""),
    "静音": ("mute", ""),
    "取消静音": ("unmute", ""),
    "截图": ("shot", ""),
    "音量": ("volume", ""),
    "打开 RustDesk": ("rustdesk", ""),
    "退出微信": ("wechat", ""),
    "重启": ("restart", ""),
    "关机": ("shutdown", ""),
}

BOT_COMMANDS = [
    {"command": "lock", "description": "锁屏"},
    {"command": "unlock", "description": "用本机保存的开机密码解锁"},
    {"command": "screen", "description": "关闭显示器"},
    {"command": "sleep", "description": "睡眠"},
    {"command": "status", "description": "查看状态"},
    {"command": "mute", "description": "静音"},
    {"command": "unmute", "description": "取消静音"},
    {"command": "volume", "description": "设置音量，例如 /volume 30"},
    {"command": "shot", "description": "截取屏幕并发回来"},
    {"command": "rustdesk", "description": "打开 RustDesk"},
    {"command": "wechat", "description": "退出微信"},
    {"command": "restart", "description": "重启（需要确认）"},
    {"command": "shutdown", "description": "关机（需要确认）"},
    {"command": "help", "description": "显示按钮菜单"},
]


class CommandResult:
    def __init__(
        self,
        text: str = "",
        after: Optional[Callable[[], str]] = None,
        shot: bool = False,
        markup: Optional[dict] = None,
    ) -> None:
        self.text = text
        self.after = after
        self.shot = shot
        self.markup = markup


def load_env(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'").strip('"'))


def allowed_users() -> set[int]:
    raw = os.environ.get("ALLOWED_USER_IDS", "")
    users: set[int] = set()
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        if not item.isdigit():
            raise SystemExit(f"ALLOWED_USER_IDS 里有无法识别的值：{item}")
        users.add(int(item))
    return users


def parse_command(text: str) -> Optional[tuple[str, str]]:
    text = text.strip()
    if not text.startswith("/"):
        return None
    head, _, rest = text.partition(" ")
    name = head[1:].split("@", 1)[0].lower()
    if not name:
        return None
    return name, rest.strip()


def resolve_input(text: str) -> Optional[tuple[str, str]]:
    stripped = text.strip()
    if stripped in BUTTONS:
        return BUTTONS[stripped]
    return parse_command(stripped)


def handle(command: str, argument: str) -> CommandResult:
    if command in {"start", "help", "menu"}:
        return CommandResult(HELP_TEXT, markup=MENU_MARKUP)
    if command == "lock":
        return CommandResult("正在锁屏", actions.lock_screen)
    if command == "unlock":
        return CommandResult(actions.unlock_screen())
    if command == "screen":
        return CommandResult("正在关闭显示器", actions.display_off)
    if command == "sleep":
        return CommandResult("正在睡眠", actions.sleep_mac)
    if command == "status":
        return CommandResult(actions.status())
    if command == "mute":
        return CommandResult(actions.mute())
    if command == "unmute":
        return CommandResult(actions.unmute())
    if command == "volume":
        if not argument:
            return CommandResult(f"{actions.get_volume()}\n点一个音量：", markup=VOLUME_MARKUP)
        if not argument.isdigit():
            return CommandResult("用法：/volume 30，或点「音量」后选择。")
        return CommandResult(actions.set_volume(int(argument)))
    if command == "shot":
        return CommandResult(shot=True)
    if command == "rustdesk":
        return CommandResult(actions.open_rustdesk())
    if command == "wechat":
        return CommandResult(actions.quit_wechat())
    if command == "restart":
        return _confirm("重启", argument, actions.restart_mac)
    if command == "shutdown":
        return _confirm("关机", argument, actions.shutdown_mac)
    return CommandResult("点下面的按钮，或发送 /help 重新显示菜单。", markup=MENU_MARKUP)


def _confirm(label: str, argument: str, action: Callable[[], str]) -> CommandResult:
    if argument != "ok":
        action_name = "restart" if label == "重启" else "shutdown"
        markup = {
            "inline_keyboard": [[
                {"text": f"确认{label}", "callback_data": action_name},
                {"text": "取消", "callback_data": "cancel"},
            ]]
        }
        if label == "重启":
            text = "确认要重启吗？完成后会停在登录页面，需要你手动输入开机密码才能进入桌面。"
        else:
            text = f"确认要{label}吗？"
        return CommandResult(text, markup=markup)
    return CommandResult(f"正在{label}", action)


def check_config() -> int:
    load_env(ENV_PATH)
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    print(actions.status())
    print(f"配置文件：{ENV_PATH}（{'已存在' if ENV_PATH.is_file() else '还没有，请复制 .env.example'}）")
    print(f"Bot token：{'已填写' if token else '未填写'}")
    print(f"允许的用户：{sorted(allowed_users()) or '未配置，控制命令不会执行'}")
    return 0


def run_bot() -> int:
    load_env(ENV_PATH)
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("缺少 TELEGRAM_BOT_TOKEN。复制 .env.example 为 .env 并填入 token。", file=sys.stderr)
        return 1
    users = allowed_users()
    if not users:
        print("ALLOWED_USER_IDS 为空。机器人只会回复用户 ID，不会执行控制。")
    proxy = os.environ.get("TELEGRAM_PROXY", "").strip()
    client = TelegramClient(token, proxy=proxy)
    try:
        client.call("deleteWebhook")
        client.call("setMyCommands", commands=json_commands())
    except TelegramError as exc:
        print(f"连接 Telegram 失败：{exc}", file=sys.stderr)
        print("请检查 token。如果网络访问不了 Telegram，在 .env 里设置 TELEGRAM_PROXY。", file=sys.stderr)
        return 1
    for user_id in sorted(users):
        try:
            client.send_message(user_id, HELP_TEXT, reply_markup=MENU_MARKUP)
        except TelegramError as exc:
            print(f"发送菜单给 {user_id} 失败：{exc}", file=sys.stderr)
    print("机器人已启动，等待 Telegram 命令。按 Ctrl+C 停止。")
    offset: Optional[int] = None
    while True:
        try:
            updates = client.call(
                "getUpdates",
                offset=offset,
                timeout=50,
                allowed_updates='["message","callback_query"]',
            )
        except TelegramError as exc:
            print(f"拉取消息失败：{exc}", file=sys.stderr)
            time.sleep(5)
            continue
        except KeyboardInterrupt:
            print("\n已停止")
            return 0
        for update in updates or []:
            offset = int(update["update_id"]) + 1
            try:
                _dispatch(client, users, update)
            except TelegramError as exc:
                print(f"回复失败：{exc}", file=sys.stderr)
            except Exception:
                traceback.print_exc()


def json_commands() -> str:
    return json.dumps(BOT_COMMANDS, ensure_ascii=False)


def _dispatch(client: TelegramClient, users: set[int], update: dict) -> None:
    if "callback_query" in update:
        _dispatch_callback(client, users, update["callback_query"])
        return
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    text = message.get("text") or ""
    if chat.get("type") != "private" or "id" not in sender or "id" not in chat:
        return
    user_id = int(sender["id"])
    chat_id = int(chat["id"])
    parsed = resolve_input(text)
    if parsed is None:
        return
    command, argument = parsed
    if user_id not in users:
        client.send_message(
            chat_id,
            f"未授权，已拒绝执行。\n你的 Telegram 用户 ID：{user_id}\n"
            "把这个 ID 写入 .env 的 ALLOWED_USER_IDS 后，重新启动机器人。",
        )
        print(f"拒绝用户 {user_id} 的 /{command}")
        return
    print(f"用户 {user_id} 发送 /{command}")
    _execute(client, chat_id, command, argument)


def _dispatch_callback(client: TelegramClient, users: set[int], query: dict) -> None:
    sender = query.get("from") or {}
    message = query.get("message") or {}
    chat = message.get("chat") or {}
    if "id" not in sender or chat.get("type") != "private":
        return
    user_id = int(sender["id"])
    chat_id = int(chat["id"])
    data = str(query.get("data") or "")
    if user_id not in users:
        client.call("answerCallbackQuery", callback_query_id=query["id"], text="未授权")
        return
    client.call("answerCallbackQuery", callback_query_id=query["id"])
    print(f"用户 {user_id} 点了 {data}")
    if data == "cancel":
        client.send_message(chat_id, "已取消")
        return
    if data in {"restart", "shutdown"}:
        _execute(client, chat_id, data, "ok")
        return
    if data.startswith("volume:"):
        _execute(client, chat_id, "volume", data.split(":", 1)[1])


def _execute(client: TelegramClient, chat_id: int, command: str, argument: str) -> None:
    try:
        result = handle(command, argument)
        if result.shot:
            _send_screenshot(client, chat_id)
            return
        client.send_message(chat_id, result.text, reply_markup=result.markup)
        if result.after is not None:
            outcome = result.after()
            if outcome and command not in {"sleep", "shutdown", "restart"}:
                client.send_message(chat_id, outcome)
    except actions.ActionError as exc:
        client.send_message(chat_id, str(exc))
    except TelegramError as exc:
        print(f"回复失败：{exc}", file=sys.stderr)
    except Exception:
        traceback.print_exc()
        try:
            client.send_message(chat_id, "执行时出现了未预料的错误，详情在运行机器人的终端里。")
        except TelegramError:
            pass


def _send_screenshot(client: TelegramClient, chat_id: int) -> None:
    path = actions.capture_screen()
    try:
        client.send_photo(chat_id, path, caption="当前屏幕")
    finally:
        path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="用 Telegram 控制这台 Mac")
    parser.add_argument("--check", action="store_true", help="只检查配置和本机状态，不连接 Telegram")
    args = parser.parse_args()
    if args.check:
        return check_config()
    try:
        return run_bot()
    except KeyboardInterrupt:
        print("\n已停止")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
