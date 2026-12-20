from types import SimpleNamespace as NS
import asyncio

from app.agent.conversation import ConversationManager
from app.agent.runtime import AgentResult
from app.config import Config
from app.storage.sqlite_store import SQLiteStore
from app.telegram.transport import extract_message_text
from app.telegram.transport import TelegramTransport


class DocumentAttributeSticker:
    def __init__(self, alt=None): self.alt = alt


def media(**kw):
    defaults = dict(action=None, raw_text='', media=object(), document=None)
    defaults.update(kw)
    return NS(**defaults)


def test_sticker_with_alt():
    event = media(document=NS(attributes=[DocumentAttributeSticker('👋')]))
    assert extract_message_text(event) == '[Клиент отправил стикер 👋]'


def test_sticker_without_alt():
    event = media(document=NS(attributes=[DocumentAttributeSticker()]))
    assert extract_message_text(event) == '[Клиент отправил стикер]'


def test_voice_marker():
    assert extract_message_text(media(voice=True)) == '[Клиент отправил голосовое сообщение]'


def test_photo_with_caption():
    assert extract_message_text(media(photo=True, raw_text='Вот фото')) == '[Клиент отправил фото] Вот фото'


def test_photo_without_caption():
    assert extract_message_text(media(photo=True)) == '[Клиент отправил фото]'


def test_document_marker():
    assert extract_message_text(media(document=NS(attributes=[]))) == '[Клиент отправил документ]'


def test_service_event_ignored():
    assert extract_message_text(media(action=object())) is None


def test_controls_removed_and_full_text_preserved_in_history():
    text=extract_message_text(media(raw_text='a\x00\x07'+'x'*500, media=None))
    assert text == 'a'+'x'*500
    store=SQLiteStore(':memory:')
    try:
        store.add_incoming(12, 44, text)
        batch=store.buffered(12)
        assert batch[0]['raw_text'] == text
        turn=store.begin_delivery(12, 1, batch, 'reply')
        store.complete_delivery(turn, 12, 1, batch, 'sent')
        assert store.history(12)[0]['content'] == text
        assert store.full_history(12)[0]['content'] == text
    finally:
        store.close()


async def test_media_marker_passes_allowlist_and_is_persisted():
    class Runtime:
        async def generate(self,*args): return AgentResult('reply')
        async def commit(self,*args): return 'reply'
    store=SQLiteStore(':memory:'); manager=ConversationManager(store,Runtime(),lambda *args:None,Config())
    transport=TelegramTransport(Config()); transport.manager=manager; transport.store=store
    async def get_input_chat(): return None
    incoming=NS(chat_id=12,id=44,action=None,raw_text='',media=object(),photo=True,is_private=True,out=False,sender=None,get_input_chat=get_input_chat)
    await transport.on_message(incoming)
    assert store.rows('SELECT raw_text FROM incoming_messages WHERE chat_id=12')[0]['raw_text']=='[Клиент отправил фото]'
    await manager.shutdown()
