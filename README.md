# Mac Control

用 Telegram 私聊控制这台 Mac。发送 `/start` 后，聊天底部会出现按钮菜单：锁屏、关闭显示器、睡眠、状态、静音、截图、音量，以及需要再点一次确认的重启和关机。

机器人只执行 `.env` 里列出的 Telegram 用户发来的私聊命令。

## 准备

1. 在 Telegram 里打开 [@BotFather](https://t.me/BotFather)，发送 `/newbot`，按提示拿到 token。
2. 复制配置文件并填入 token：

```bash
cp .env.example .env
```

3. 启动：

```bash
python3 bot.py
```

4. 给机器人发送 `/start`。它会回复你的用户 ID。把这个数字填进 `.env`：

```bash
ALLOWED_USER_IDS=123456789
```

5. 停掉机器人后重新运行 `python3 bot.py`。之后就可以发送 `/help` 查看命令。

如果这台 Mac 访问不了 `api.telegram.org`，在 `.env` 里加上本地代理，例如 `TELEGRAM_PROXY=http://127.0.0.1:7890`。

先不连 Telegram、只看本机状态：

```bash
python3 bot.py --check
```

## 权限

- 锁屏优先调用系统登录接口，一般不需要额外授权。
- `/shot` 需要在「系统设置 → 隐私与安全性 → 屏幕录制」中允许当前使用的终端或 Cursor。
- 重启、关机如果被系统拦住，再把同一个应用加到「辅助功能」。

睡眠、关机或重启后，机器人会跟着停住。Mac 唤醒并重新登录后，需要再次运行 `python3 bot.py`。

## 开机后自动运行

把下面保存为 `~/Library/LaunchAgents/local.mac-control.plist`，然后执行 `launchctl load ~/Library/LaunchAgents/local.mac-control.plist`。

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>local.mac-control</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/python3</string>
    <string>/Users/xman/Documents/mac_control/bot.py</string>
  </array>
  <key>WorkingDirectory</key>
  <string>/Users/xman/Documents/mac_control</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>/Users/xman/Documents/mac_control/bot.log</string>
  <key>StandardErrorPath</key>
  <string>/Users/xman/Documents/mac_control/bot.log</string>
</dict>
</plist>
```

不要把 `.env` 发给别人，里面的 token 相当于机器人的密码。
