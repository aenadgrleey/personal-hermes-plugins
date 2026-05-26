"""Native Telegram admin tools for Hermes (registered via plugins/telegram-admin).

Uses MTProto (pyrogram) to perform admin actions that the Bot API cannot:
  - Delete ANY message (not just bot's own), requires can_delete_messages
  - Restrict/unrestrict users
  - Promote/demote members

Requirements:
  - pyrogram (pip install pyrogram)
  - A Telegram user account session (string session in .env as TELEGRAM_ADMIN_SESSION)
    OR a bot token with MTProto support (future: use @BotFather bot as user)

Setup:
  1. pip install pyrogram tgcrypto
  2. Create a session string:
     python -c "import pyrogram; print(pyrogram.SessionString.create())"
     (login with your user account when prompted)
  3. Add to ~/.hermes/.env:
     TELEGRAM_ADMIN_SESSION=<session_string>
  4. Restart hermes agent
  5. Give the bot admin rights in target channels with can_delete_messages
"""

from __future__ import annotations

import json
import logging
from typing import Any

from tools.registry import tool_error, tool_result

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Schema definitions
# ---------------------------------------------------------------------------

TELEGRAM_DELETE_MESSAGES_SCHEMA = {
    "name": "telegram_delete_messages",
    "description": (
        "Delete one or more messages from a Telegram chat. "
        "Requires the bot to be an admin with 'Delete messages' right. "
        "Can delete ANY message (not just the bot's own). "
        "In supergroups, messages older than 48 hours cannot be deleted."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "chat_id": {
                "type": "string",
                "description": (
                    "Telegram chat ID (e.g. -1003872568616 for channels/groups, "
                    "or @username for public chats)."
                ),
            },
            "message_ids": {
                "type": "array",
                "items": {"type": "integer"},
                "description": "List of message IDs to delete (max 100 per call).",
            },
        },
        "required": ["chat_id", "message_ids"],
    },
}

TELEGRAM_RESTRICT_USER_SCHEMA = {
    "name": "telegram_restrict_user",
    "description": (
        "Restrict or unrestrict a user in a Telegram chat. "
        "Requires the bot to be an admin with 'Restrict members' right. "
        "Use to mute, kick, or limit user permissions."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "chat_id": {
                "type": "string",
                "description": "Telegram chat ID.",
            },
            "user_id": {
                "type": "integer",
                "description": "Telegram user ID to restrict.",
            },
            "restrict": {
                "type": "boolean",
                "description": "True to restrict (mute), False to unrestrict.",
            },
            "until_date": {
                "type": "integer",
                "description": (
                    "Unix timestamp for temporary restriction. "
                    "Omit or 0 for permanent. Max 366 days from now."
                ),
            },
        },
        "required": ["chat_id", "user_id", "restrict"],
    },
}

TELEGRAM_PROMOTE_MEMBER_SCHEMA = {
    "name": "telegram_promote_member",
    "description": (
        "Promote or demote a user as admin in a Telegram chat. "
        "Requires the bot to have 'Add new admins' right. "
        "Specify which rights to grant/remove via flags."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "chat_id": {
                "type": "string",
                "description": "Telegram chat ID.",
            },
            "user_id": {
                "type": "integer",
                "description": "Telegram user ID to promote/demote.",
            },
            "promote": {
                "type": "boolean",
                "description": "True to promote (add admin), False to demote.",
            },
            "can_delete_messages": {
                "type": "boolean",
                "description": "Grant 'Delete messages' right (only when promoting).",
            },
            "can_restrict_members": {
                "type": "boolean",
                "description": "Grant 'Restrict members' right (only when promoting).",
            },
            "can_pin_messages": {
                "type": "boolean",
                "description": "Grant 'Pin messages' right (only when promoting).",
            },
        },
        "required": ["chat_id", "user_id", "promote"],
    },
}

# ---------------------------------------------------------------------------
# Client lifecycle
# ---------------------------------------------------------------------------

_pyrogram_client: Any = None


def _get_pyrogram_client() -> Any:
    """Lazily create and authenticate a pyrogram Client using the session string."""
    global _pyrogram_client
    if _pyrogram_client is not None:
        return _pyrogram_client

    import os

    session_str = os.environ.get("TELEGRAM_ADMIN_SESSION", "").strip()
    if not session_str:
        raise RuntimeError(
            "TELEGRAM_ADMIN_SESSION is not set in ~/.hermes/.env. "
            "Create a pyrogram session string first: "
            "python -c \"import pyrogram; print(pyrogram.SessionString.create())\""
        )

    from pyrogram import Client

    _pyrogram_client = Client(
        name="telegram-admin",
        session_string=session_str,
        in_memory=True,
        encrypt=False,  # no file encryption for session-string-based sessions
    )
    _pyrogram_client.start()
    logger.info("[telegram-admin] MTProto session connected")
    return _pyrogram_client


def _check_requirements() -> bool:
    """Return True when pyrogram is installed and a session is configured."""
    try:
        import pyrogram  # noqa: F401
        import os
        return bool(os.environ.get("TELEGRAM_ADMIN_SESSION", "").strip())
    except ImportError:
        return False


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------


def _handle_delete_messages(args: dict, task_id: str = None) -> str:
    """Delete one or more messages via channels.deleteMessages."""
    chat_id = args.get("chat_id", "")
    message_ids = args.get("message_ids", [])

    if not chat_id:
        return tool_error("'chat_id' is required")
    if not message_ids:
        return tool_error("'message_ids' is required")

    try:
        client = _get_pyrogram_client()
    except RuntimeError as e:
        return tool_error(str(e))

    try:
        from pyrogram.raw.functions.channels import DeleteMessages

        response = client.invoke(
            DeleteMessages(
                channel=chat_id,  # pyrogram resolves peer automatically
                id=[msg for msg in message_ids],
            )
        )
        # Response contains pts_count (update counter)
        deleted = len(message_ids)
        return json.dumps({
            "success": True,
            "deleted_count": deleted,
            "pts": getattr(response, "pts", None),
        })
    except Exception as e:
        logger.warning("[telegram-admin] delete_messages failed: %s", e)
        return tool_error(f"Failed to delete messages: {e}")


def _handle_restrict_user(args: dict, task_id: str = None) -> str:
    """Restrict or unrestrict a user via Messages.EditChatPermissions."""
    chat_id = args.get("chat_id", "")
    user_id = args.get("user_id", 0)
    restrict = args.get("restrict", True)
    until_date = args.get("until_date", 0)

    if not chat_id:
        return tool_error("'chat_id' is required")
    if not user_id:
        return tool_error("'user_id' is required")

    try:
        client = _get_pyrogram_client()
    except RuntimeError as e:
        return tool_error(str(e))

    try:
        from pyrogram.raw.functions.messages import EditChatPermissions
        from pyrogram.raw.types import ChatPermissions

        permissions = ChatPermissions(
            can_send_messages=not restrict,
            can_send_media_messages=not restrict,
            can_send_other_messages=not restrict,
            can_add_web_page_previews=not restrict,
            can_change_info=not restrict,
            can_invite_users=not restrict,
            can_pin_messages=not restrict,
        )

        result = client.invoke(
            EditChatPermissions(
                peer=chat_id,
                user_id=user_id,
                permissions=permissions,
                until_date=until_date or 0,
            )
        )
        return json.dumps({
            "success": True,
            "user_id": user_id,
            "restricted": restrict,
            "until_date": until_date,
        })
    except Exception as e:
        logger.warning("[telegram-admin] restrict_user failed: %s", e)
        return tool_error(f"Failed to restrict user: {e}")


def _handle_promote_member(args: dict, task_id: str = None) -> str:
    """Promote or demote a user as admin via Messages.EditChatAdmin."""
    chat_id = args.get("chat_id", "")
    user_id = args.get("user_id", 0)
    promote = args.get("promote", True)
    can_delete_messages = args.get("can_delete_messages", False)
    can_restrict_members = args.get("can_restrict_members", False)
    can_pin_messages = args.get("can_pin_messages", False)

    if not chat_id:
        return tool_error("'chat_id' is required")
    if not user_id:
        return tool_error("'user_id' is required")

    try:
        client = _get_pyrogram_client()
    except RuntimeError as e:
        return tool_error(str(e))

    try:
        from pyrogram.raw.functions.messages import EditChatAdmin
        from pyrogram.raw.types import InputUser

        # Demote: call EditChatAdmin with is_admin=False
        # Promote: channels.EditAdmin or messages.EditChatAdmin
        if not promote:
            client.invoke(
                EditChatAdmin(
                    peer=chat_id,
                    user_id=InputUser(user_id=user_id, access_hash=0),
                    is_admin=False,
                )
            )
        else:
            from pyrogram.raw.functions.channels import EditAdmin

            client.invoke(
                EditAdmin(
                    channel=chat_id,
                    user_id=InputUser(user_id=user_id, access_hash=0),
                    admin_rights=(
                        # Build minimal admin rights
                        __import__("pyrogram.raw.types", fromlist=["ChatAdminRights"])
                        .ChatAdminRights(
                            can_delete_messages=can_delete_messages,
                            can_restrict_members=can_restrict_members,
                            can_pin_messages=can_pin_messages,
                            can_change_info=False,
                            can_invite_users=False,
                            can_post_messages=False,
                            can_edit_messages=False,
                            can_manage_calls=False,
                            is_anonymous=False,
                        )
                    ),
                    rank="",  # empty rank = default "Admin"
                )
            )

        return json.dumps({
            "success": True,
            "user_id": user_id,
            "promoted": promote,
            "rights": {
                "can_delete_messages": can_delete_messages if promote else False,
                "can_restrict_members": can_restrict_members if promote else False,
                "can_pin_messages": can_pin_messages if promote else False,
            },
        })
    except Exception as e:
        logger.warning("[telegram-admin] promote_member failed: %s", e)
        return tool_error(f"Failed to promote/demote member: {e}")