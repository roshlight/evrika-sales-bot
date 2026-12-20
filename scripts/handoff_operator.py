"""Inspect handoffs, resume a chat, or explicitly retry only its transcript.

--resume changes durable pause state; pending input is picked up on the next
incoming event or transport recovery. --retry-file uses the existing Telegram
session and process lock, so stop the running transport first. Inspection and
resume never connect to Telegram. No action prints credentials or file bodies.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.storage.sqlite_store import SQLiteStore
from app.config import Config
from app.agent.tools import HandoffNotSentError


def _parser():
    parser = argparse.ArgumentParser(description='Inspect persisted EdPalm handoff delivery state')
    parser.add_argument('--database', default='./data/edpalm.sqlite3', help='SQLite database path')
    parser.add_argument('--chat-id', type=int, required=True)
    parser.add_argument('--handoff-key')
    parser.add_argument('--json', action='store_true', dest='as_json')
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--resume', action='store_true', help='Unpause this customer chat')
    actions.add_argument('--retry-file', action='store_true', help='Retry only failed/not-configured transcript delivery')
    parser.add_argument(
        '--confirm-test-route',
        action='store_true',
        help='Reserved for a separately wired synthetic route; never enables live Telegram delivery',
    )
    return parser


def inspect_handoffs(store, chat_id, handoff_key=None):
    sql = 'SELECT handoff_key,status,card_status,file_status,transcript_path,source_message_ids,updated_at FROM handoffs WHERE chat_id=?'
    args = [chat_id]
    if handoff_key:
        sql += ' AND handoff_key=?'
        args.append(handoff_key)
    sql += ' ORDER BY id'
    return store.rows(sql, args)


async def retry_handoff_file_delivery(store, config, chat_id, handoff_key=None, file_sender=None):
    """Retry eligible documents only; uncertain outcomes require reconciliation.

    An injected sender has the same signature as TelegramTransport.send_file.
    Persist uncertainty before awaiting it to prevent concurrent/crash retries.
    """
    if not config.handoff_enabled or not config.handoff_chat_id:
        raise ValueError('Handoff delivery is not configured')
    candidates = [row for row in inspect_handoffs(store, chat_id, handoff_key)
                  if row['card_status'] in ('notified', 'saved_fallback')
                  and row['file_status'] in ('failed', 'not_configured')]
    if not candidates:
        return inspect_handoffs(store, chat_id, handoff_key)
    if file_sender is None:
        from telethon import TelegramClient
        from app.telegram.transport import TelegramTransport

        transport = TelegramTransport(config)
        transport.lock.acquire()
        try:
            transport.client = TelegramClient(config.telegram_session_path, config.telegram_api_id, config.telegram_api_hash)
            await transport.client.connect()
            if not await transport.client.is_user_authorized():
                raise ValueError('Existing Telegram session is not authorized')
            # Verify the configured manager even when the original card used
            # Saved Messages; never trust a username without checking its ID.
            await transport._manager_peer(config.handoff_chat_id)
            return await retry_handoff_file_delivery(store, config, chat_id, handoff_key, transport.send_file)
        finally:
            await transport.shutdown()
    for row in candidates:
        path = row.get('transcript_path')
        if not path or not Path(path).is_file():
            store.update_handoff(chat_id, row['handoff_key'], file_status='failed')
            continue
        with store.db:
            claimed = store.db.execute(
                "UPDATE handoffs SET file_status='uncertain' WHERE chat_id=? AND handoff_key=? "
                "AND card_status IN ('notified','saved_fallback') AND file_status IN ('failed','not_configured')",
                (chat_id, row['handoff_key']),
            ).rowcount
        if not claimed:
            continue
        try:
            outcome = await file_sender(config.handoff_chat_id, path, fallback=row['card_status'] == 'saved_fallback')
            status = outcome if outcome in ('sent', 'saved_fallback', 'failed', 'uncertain') else 'uncertain'
        except HandoffNotSentError:
            status = 'failed'
        except Exception:
            status = 'uncertain'
        store.update_handoff(chat_id, row['handoff_key'], file_status=status)
    return inspect_handoffs(store, chat_id, handoff_key)


def main(argv=None, *, config=None, file_sender=None):
    args = _parser().parse_args(argv)
    if args.confirm_test_route:
        raise SystemExit('--confirm-test-route is reserved; use the synthetic test harness, not this CLI')
    store = SQLiteStore(args.database)
    try:
        if args.resume:
            store.pause(args.chat_id, False, None)
            result = {'chat_id': args.chat_id, 'bot_paused': store.state(args.chat_id)['bot_paused']}
            print(json.dumps(result) if args.as_json else f"chat_id={args.chat_id} bot_paused={result['bot_paused']}")
            return result
        if args.retry_file:
            try:
                asyncio.run(retry_handoff_file_delivery(store, config or Config.from_env(), args.chat_id, args.handoff_key, file_sender))
            except Exception as exc:
                # Exception strings from RPC/configuration may contain secrets.
                raise SystemExit(f'File retry could not complete ({type(exc).__name__})') from None
        rows = inspect_handoffs(store, args.chat_id, args.handoff_key)
        if args.as_json:
            print(json.dumps(rows, ensure_ascii=False))
        else:
            for row in rows:
                print(
                    f"{row['handoff_key'][:12]} status={row['status']} "
                    f"card={row['card_status']} file={row['file_status']} "
                    f"source_ids={row['source_message_ids'] or '[]'}"
                )
            if not rows:
                print('no handoffs')
    finally:
        store.close()


if __name__ == '__main__':
    main()
