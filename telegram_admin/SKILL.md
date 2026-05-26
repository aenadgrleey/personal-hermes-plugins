---
name: telegram-admin
description: "Telegram admin tools via MTProto — delete any message, restrict users, promote/demote admins. Requires a Telegram user session string (not a bot token)."
version: 1.0.0
author: aenadgrleey
platforms: [linux, macos]
metadata:
  hermes:
    tags: [telegram, admin, mtproto, delete-messages, moderation]
    homepage: https://github.com/NousResearch/hermes-agent
---

# Telegram Admin Plugin

Provides privileged Telegram admin actions via MTProto (pyrogram) that the Bot API cannot perform:
- **Delete any message** — not just the bot's own messages (requires `can_delete_messages` admin right)
- **Restrict/unrestrict users** — mute or limit user permissions (requires `can_restrict_members` right)
- **Promote/demote admins** — grant or revoke admin rights (requires `can_add_new_admins` right)

## Bot API vs MTProto

| Capability | Bot API | MTProto (this plugin) |
|---|---|---|
| Delete bot's own messages | ✅ | ✅ |
| Delete any user's messages | ❌ | ✅ |
| Restrict users | ❌ | ✅ |
| Promote admins | ❌ | ✅ |
| No 48h limit in groups | ❌ | ✅ (supergroups still enforce 48h) |

## Setup

### 1. Install dependencies

```bash
uv pip install pyrogram tgcrypto --python ~/.hermes/hermes-agent/venv/bin/python
```

Or if you don't have `uv`:

```bash
~/.hermes/hermes-agent/venv/bin/python -m pip install pyrogram tgcrypto
```

### 2. Create a pyrogram session string

> **Why a user account session?** The Bot API token cannot be used for MTProto. You need a **Telegram user account** (your personal account or a dedicated admin account) to authenticate via MTProto.

```bash
python3 -c "import pyrogram; print(pyrogram.SessionString.create())"
```

You'll be prompted for your phone number and verification code — this creates a session string tied to your user account. The string itself is safe to store in `.env`.

### 3. Add to `~/.hermes/.env`

```
TELEGRAM_ADMIN_SESSION=1A2B3C...  # the long session string from step 2
```

### 4. Enable the plugin

```bash
hermes plugins enable telegram_admin
```

Or manually add to `~/.hermes/config.yaml`:

```yaml
plugins:
  enabled:
    - telegram_admin
```

### 5. Restart hermes

```bash
# If running as tmux service:
tmux kill-session -t hermes-gateway
tmux new-session -d -s hermes-gateway 'hermes gateway run'

# Or for CLI mode: exit and restart hermes
```

### 6. Give your bot admin rights

In your Telegram channel/group:
1. Go to **Channel/Group Settings → Administrators → Add Admin**
2. Search for your bot's username
3. Enable at minimum: **Delete messages**
4. Optionally: **Restrict members**, **Add new admins**

## Tools

### `telegram_delete_messages`

Delete one or more messages. Works on any message in the chat.

```json
{
  "chat_id": "-1003872568616",
  "message_ids": [123, 124, 125]
}
```

**Notes:**
- Supergroups: messages older than 48 hours cannot be deleted (Telegram limit)
- Maximum 100 messages per call
- `chat_id` supports numeric IDs (`-1003872568616`) or usernames (`@mychannel`)

### `telegram_restrict_user`

Restrict (mute) or unrestrict a user.

```json
{
  "chat_id": "-1003872568616",
  "user_id": 123456789,
  "restrict": true,
  "until_date": 1735689600
}
```

- `restrict: true` = mute the user
- `restrict: false` = unmute
- `until_date` = Unix timestamp for temporary restriction (max 366 days). Omit or set to `0` for permanent.

### `telegram_promote_member`

Promote a user to admin or demote an existing admin.

```json
{
  "chat_id": "-1003872568616",
  "user_id": 123456789,
  "promote": true,
  "can_delete_messages": true,
  "can_restrict_members": false,
  "can_pin_messages": true
}
```

- `promote: true` → grant admin rights with specified flags
- `promote: false` → remove all admin rights (demote to regular member)

## Getting chat_id and user_id

**chat_id:**
- Channels/supergroups: starts with `-100` (e.g. `-1003872568616`)
- Groups: usually negative number
- Get from `@userinfobot` or forward a message to `@JSON_dump_bot`

**user_id:**
- Forward a message from the user to `@userinfobot`
- Or use Telegram's API: `getUpdates` via Bot API

## Troubleshooting

**" pyrogram could not be resolved":**
```bash
uv pip install pyrogram tgcrypto --python ~/.hermes/hermes-agent/venv/bin/python
```

**"TELEGRAM_ADMIN_SESSION is not set":**
Make sure you added it to `~/.hermes/.env` and restarted hermes after adding it.

**"Not enough rights to delete messages":**
The bot account used for the MTProto session needs to be an admin in that chat with `Delete messages` right. Note: your personal Telegram account (that created the session string) must also be an admin, OR the bot must be an admin. The MTProto session inherits the permissions of the user that created it.

**Session expired:**
Recreate the session string:
```bash
python3 -c "import pyrogram; print(pyrogram.SessionString.create())"
```
Update `TELEGRAM_ADMIN_SESSION` in `~/.hermes/.env` and restart hermes.

## Uninstall

```bash
hermes plugins disable telegram_admin
# Optional: pip uninstall pyrogram tgcrypto
```