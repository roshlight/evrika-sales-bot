"""Preview a customer broadcast, or send it using the existing Telegram session.

Stop the running transport before using --send. The preview never connects
to Telegram or writes to the customer database.
"""
import argparse
import asyncio
import inspect
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Config
from app.storage.sqlite_store import SQLiteStore, now


def list_broadcast_chats(store, config, *, explicit_chat_ids=None, only_active=False) -> list[int]:
    if explicit_chat_ids is None:
        ids = {row['chat_id'] for row in store.rows(
            'SELECT chat_id FROM chat_state UNION SELECT chat_id FROM incoming_messages '
            'UNION SELECT chat_id FROM conversation_turns'
        )}
    else:
        ids = {int(chat_id) for chat_id in explicit_chat_ids}
    excluded = config.blocked_chat_ids | {config.handoff_chat_id}
    if only_active:
        excluded |= {row['chat_id'] for row in store.rows('SELECT chat_id FROM chat_state WHERE bot_paused=1')}
    # Positive IDs address private Telegram user chats, not groups or channels.
    return sorted(chat_id for chat_id in ids - excluded if chat_id is not None and chat_id > 0)


async def run_broadcast(store, config, message, *, chat_ids=None, only_active=False,
                        send=False, record_in_history=True, sender=None) -> dict:
    if not message.strip():
        raise ValueError('Broadcast text must not be empty')
    targets = list_broadcast_chats(store, config, explicit_chat_ids=chat_ids, only_active=only_active)
    report = {'dry_run': not send, 'target_chat_ids': targets, 'count': len(targets), 'sent': [], 'failed': []}
    if not send or not targets:
        return report

    async def deliver(send_message):
        for chat_id in targets:
            try:
                outcome = send_message(chat_id, message)
                if inspect.isawaitable(outcome):
                    await outcome
            except Exception as exc:
                report['failed'].append({'chat_id': chat_id, 'stage': 'send', 'error': type(exc).__name__})
                continue
            report['sent'].append(chat_id)
            if record_in_history:
                try:
                    with store.db:
                        store.db.execute(
                            "INSERT INTO conversation_turns(chat_id,role,content,delivery_status,batch_message_ids,"
                            "created_at,sent_chunks,fragments_json) VALUES (?,'assistant',?,'sent','[]',?,1,?)",
                            (chat_id, message, now(), json.dumps([message], ensure_ascii=False)),
                        )
                except sqlite3.Error as exc:
                    # Delivery succeeded; do not resend to repair a history failure.
                    report['failed'].append({'chat_id': chat_id, 'stage': 'history', 'error': type(exc).__name__})

    if sender is not None:
        await deliver(sender)
        return report

    from telethon import TelegramClient
    from app.telegram.transport import TelegramTransport

    transport = TelegramTransport(config)
    transport.lock.acquire()
    try:
        transport.client = TelegramClient(config.telegram_session_path, config.telegram_api_id, config.telegram_api_hash)
        await transport.client.connect()
        if not await transport.client.is_user_authorized():
            raise ValueError('Existing Telegram session is not authorized')
        await deliver(transport.send_message)
    finally:
        try:
            await transport.shutdown()
        finally:
            transport.lock.release()
    return report


def _parser():
    parser = argparse.ArgumentParser(description='Preview or send an EdPalm customer broadcast')
    parser.add_argument('--database', default='./data/edpalm.sqlite3')
    message = parser.add_mutually_exclusive_group(required=True)
    message.add_argument('--message')
    message.add_argument('--message-file', type=Path)
    parser.add_argument('--chat-id', action='append', help='Recipient IDs, repeated or comma-separated')
    recipients = parser.add_mutually_exclusive_group()
    recipients.add_argument('--include-paused', action='store_false', dest='only_active', default=False)
    recipients.add_argument('--only-active', action='store_true')
    history = parser.add_mutually_exclusive_group()
    history.add_argument('--record-in-history', action='store_true', default=True)
    history.add_argument('--no-record-in-history', action='store_false', dest='record_in_history')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--send', action='store_true', help='Actually send via Telegram')
    mode.add_argument('--dry-run', action='store_false', dest='send', default=False, help='Preview only (default)')
    return parser


def main(argv=None, *, config=None, sender=None):
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        ids = None if args.chat_id is None else [int(item) for group in args.chat_id for item in group.split(',')]
    except ValueError:
        parser.error('--chat-id requires integer Telegram IDs')
    try:
        message = args.message_file.read_text(encoding='utf-8-sig') if args.message_file else args.message
    except (OSError, UnicodeError) as exc:
        parser.error(f'Cannot read --message-file ({type(exc).__name__})')
    if not message.strip():
        parser.error('Broadcast text must not be empty')
    try:
        store = SQLiteStore.open_existing(args.database, read_only=not args.send or not args.record_in_history)
        try:
            report = asyncio.run(run_broadcast(
                store, config or Config.from_env(), message, chat_ids=ids,
                only_active=args.only_active, send=args.send,
                record_in_history=args.record_in_history, sender=sender,
            ))
        finally:
            store.close()
    except Exception as exc:
        raise SystemExit(f'Broadcast could not complete ({type(exc).__name__})') from None
    print(json.dumps(report, ensure_ascii=False))
    if report['dry_run']:
        print(message)
    return report


if __name__ == '__main__':
    sys.exit(bool(main()['failed']))
