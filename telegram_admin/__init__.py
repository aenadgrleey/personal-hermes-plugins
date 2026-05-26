"""telegram-admin plugin — Telegram admin tools via MTProto.

Provides tools that require bot to be an admin with appropriate rights:
  - telegram_delete_messages  — delete ANY message (not just bot's own)
  - telegram_restrict_user   — restrict/unrestrict a user
  - telegram_promote_member  — promote/demote an admin

Setup instructions: see SKILL.md in this directory.
"""

from __future__ import annotations

from .tools import (
    TELEGRAM_DELETE_MESSAGES_SCHEMA,
    TELEGRAM_RESTRICT_USER_SCHEMA,
    TELEGRAM_PROMOTE_MEMBER_SCHEMA,
    _check_requirements,
    _handle_delete_messages,
    _handle_restrict_user,
    _handle_promote_member,
)

_TOOLS = (
    (
        "telegram_delete_messages",
        TELEGRAM_DELETE_MESSAGES_SCHEMA,
        _handle_delete_messages,
        "🗑️",
    ),
    (
        "telegram_restrict_user",
        TELEGRAM_RESTRICT_USER_SCHEMA,
        _handle_restrict_user,
        "🔇",
    ),
    (
        "telegram_promote_member",
        TELEGRAM_PROMOTE_MEMBER_SCHEMA,
        _handle_promote_member,
        "⬆️",
    ),
)


def register(ctx) -> None:
    """Register all telegram-admin tools. Called once by the plugin loader."""
    for name, schema, handler, emoji in _TOOLS:
        ctx.register_tool(
            name=name,
            toolset="telegram_admin",
            schema=schema,
            handler=handler,
            check_fn=_check_requirements,
            emoji=emoji,
        )