"""Run with python -m app.telegram.transport. Importing is side-effect free."""
import asyncio
import logging
import os
import signal
from contextlib import asynccontextmanager
from pathlib import Path
from app.config import Config
from app.storage.sqlite_store import SQLiteStore
from app.agent.conversation import ConversationManager
from app.agent.runtime import AgentRuntime
from app.agent.tools import HandoffNotSentError
from app.knowledge.rag_v2 import RagV2
from app.llm.llm_client import LLMClient
import unicodedata

def extract_message_text(event) -> str | None:
    if getattr(event, 'action', None) is not None: return None
    raw=getattr(event,'raw_text',None)
    caption=' '.join(str(raw or '').split())
    if not caption and not getattr(event,'media',None): return None
    marker=None
    doc=getattr(event,'document',None)
    attrs=getattr(doc,'attributes',()) or ()
    sticker=next((a for a in attrs if 'DocumentAttributeSticker' in type(a).__name__),None)
    if sticker is not None:
        alt=getattr(sticker,'alt',None)
        marker=f'[Клиент отправил стикер {alt}]' if alt else '[Клиент отправил стикер]'
    else:
        for name,label in (('voice','голосовое сообщение'),('video_note','видеосообщение (кружок)'),('photo','фото'),('gif','GIF'),('video','видео'),('document','документ')):
            if getattr(event,name,False): marker=f'[Клиент отправил {label}]'; break
        if marker is None and getattr(event,'media',None): marker='[Клиент отправил вложение]'
    text=(marker + (' '+caption if caption else '')) if marker else caption
    text=''.join(ch for ch in text if unicodedata.category(ch) != 'Cc')
    # Keep the complete cleaned message for incoming_messages and transcripts.
    # Any model context budget belongs at generation, not at ingestion.
    text=text.strip()
    return text or None

class ProcessLock:
    def __init__(self,path): self.path=Path(path); self.handle=None
    def acquire(self):
        self.path.parent.mkdir(parents=True,exist_ok=True); self.handle=open(self.path,'a+b')
        try:
            self.handle.seek(0); self.handle.write(b'0'); self.handle.flush(); self.handle.seek(0)
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(self.handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except (OSError,BlockingIOError):
            self.handle.close(); self.handle=None
            raise RuntimeError('Another transport is using this Telegram session') from None
        return self
    def release(self):
        if self.handle:
            if os.name=='nt':
                import msvcrt
                self.handle.seek(0); msvcrt.locking(self.handle.fileno(),msvcrt.LK_UNLCK,1)
            self.handle.close(); self.handle=None

class TelegramTransport:
    def __init__(self,config=None):
        self.config=config or Config.from_env()
        self.client=None; self.store=None; self.manager=None; self.llm=None
        self.input_peers={}
        self._verified_manager_peer=None
        self._manager_config_key=None
        self.lock=ProcessLock(str(Path(self.config.telegram_session_path).resolve())+'.transport.lock')

    async def _peer(self,chat_id):
        if chat_id in self.input_peers:
            return self.input_peers[chat_id]
        try:
            peer=await self.client.get_input_entity(chat_id)
        except ValueError:
            peer=None
        if peer is None:
            # Restart recovery may need to populate Telethon's entity cache.
            async for dialog in self.client.iter_dialogs():
                if dialog.id == chat_id:
                    peer=dialog.input_entity
                    break
        if peer is None:
            raise ValueError('Telegram input peer is unavailable')
        self.input_peers[chat_id]=peer
        return peer

    async def send_message(self,chat_id,text):
        return await self.client.send_message(await self._peer(chat_id),text)

    async def _manager_peer(self,chat_id):
        key=(self.config.handoff_chat_id,self.config.handoff_username)
        if key != self._manager_config_key:
            self._verified_manager_peer=None
            self._manager_config_key=key
        # Resolve before sending; username is never trusted without ID verification.
        try:
            if not self.config.handoff_enabled or int(chat_id) != self.config.handoff_chat_id:
                raise ValueError('Handoff recipient is not configured')
            if self._verified_manager_peer is None:
                entity=await self.client.get_entity(self.config.handoff_username or self.config.handoff_chat_id)
                if entity.id != self.config.handoff_chat_id:
                    raise ValueError('Handoff username and ID mismatch')
                peer=await self.client.get_input_entity(entity)
                self._verified_manager_peer=peer
            return self._verified_manager_peer
        except Exception as exc:
            raise HandoffNotSentError('Manager resolution failed') from exc

    @staticmethod
    def _definite_delivery_failure(exc):
        code=getattr(exc,'code',None)
        return (type(code) is int and code in (400,403)) or type(exc).__name__=='PeerFloodError'

    async def notify_manager(self,chat_id,text):
        peer=await self._manager_peer(chat_id)
        try:
            await self.client.send_message(peer,text,parse_mode=None,link_preview=False)
            return 'notified'
        except Exception as exc:
            if self._definite_delivery_failure(exc):
                try:
                    await self.client.send_message('me','[Резервный канал: Saved Messages]\n'+text,parse_mode=None,link_preview=False)
                    return 'saved_fallback'
                except Exception:
                    return 'failed'
            return 'uncertain'

    async def send_file(self,chat_id,path,*,fallback=False):
        """Send the transcript only; card delivery is never repeated here."""
        peer='me' if fallback else await self._manager_peer(chat_id)
        try:
            await self.client.send_file(peer,path,caption='История обращения EdPalm',force_document=True)
            return 'saved_fallback' if fallback else 'sent'
        except Exception as exc:
            if not fallback and self._definite_delivery_failure(exc):
                try:
                    await self.client.send_file('me',path,caption='[Резервный канал: Saved Messages]\nИстория обращения EdPalm',force_document=True)
                    return 'saved_fallback'
                except Exception:
                    return 'failed'
            return 'uncertain'

    @asynccontextmanager
    async def typing_action(self,chat_id,max_seconds=None):
        action=None
        try:
            candidate=self.client.action(await self._peer(chat_id),'typing')
            await candidate.__aenter__()
            action=candidate
        except Exception as exc:
            logging.warning('typing start failed: %s',type(exc).__name__)
        stopped=False
        async def stop():
            nonlocal stopped
            if action is not None and not stopped:
                stopped=True
                try: await action.__aexit__(None,None,None)
                except Exception as exc: logging.warning('typing stop failed: %s',type(exc).__name__)
        async def expire():
            await asyncio.sleep(min(self.config.typing_max_seconds,max_seconds if max_seconds is not None else self.config.typing_max_seconds))
            await stop()
        cap=asyncio.create_task(expire()) if action is not None else None
        try: yield
        finally:
            if cap is not None:
                cap.cancel()
                await asyncio.gather(cap,return_exceptions=True)
            await stop()

    async def read_acknowledge(self,chat_id,batch):
        try:
            max_id=max(message['message_id'] for message in batch)
            await self.client.send_read_acknowledge(await self._peer(chat_id),max_id=max_id)
        except Exception as exc: logging.warning('read acknowledgement failed: %s',type(exc).__name__)

    async def on_message(self,event):
        if event.chat_id == 777000: return
        if self.config.handoff_enabled and event.chat_id == self.config.handoff_chat_id: return
        sender = getattr(event, 'sender', None)
        if getattr(sender, 'bot', False): return
        text=extract_message_text(event)
        if not self.manager.allowed(event.chat_id,event.is_private,bool(getattr(event,'out',False)),text or ''): return
        accepted=await self.manager.handle_event(event,text=text)
        if not accepted: return
        try:
            peer=await event.get_input_chat()
            if peer is not None:
                self.input_peers[event.chat_id]=peer
            else:
                await self._peer(event.chat_id)
        except Exception as exc:
            # Preserve the incoming message even if peer lookup temporarily fails.
            # Optional indicators tolerate failure; actual delivery remains explicit.
            logging.warning('input peer lookup failed chat_id=%s: %s',event.chat_id,type(exc).__name__)
        logging.info('Buffered message from chat_id=%s msg_id=%s', event.chat_id, event.id)

    async def on_typing(self,event):
        if getattr(event,'typing',False): self.manager.notify_typing(event.user_id)

    async def run(self):
        from telethon import TelegramClient,events
        self.lock.acquire()
        try:
            self.client=TelegramClient(self.config.telegram_session_path,self.config.telegram_api_id,self.config.telegram_api_hash)
            self.store=SQLiteStore(self.config.database_path); self.llm=LLMClient(self.config)
            runtime=AgentRuntime(self.store,self.llm,RagV2(),self.config,self.notify_manager,file_sender=self.send_file)
            self.manager=ConversationManager(self.store,runtime,self.send_message,self.config,self.typing_action,self.read_acknowledge)
            self.client.add_event_handler(self.on_message,events.NewMessage(incoming=True)); self.client.add_event_handler(self.on_typing,events.UserUpdate())
            await self.client.start()
            me = await self.client.get_me()
            logging.info('build=%s read_order_enabled=%s generation_timeout_seconds=%s typing_max_seconds=%s max_llm_retries=%s', os.getenv('BUILD_VERSION','unknown'), True, self.config.generation_timeout_seconds, self.config.typing_max_seconds, self.config.max_llm_retries)
            logging.info('EdPalm consultant online as %s (@%s, id=%s)', getattr(me,'first_name',''), getattr(me,'username',''), getattr(me,'id',''))
            self.manager.recover(); await self.client.run_until_disconnected()
        finally: await self.shutdown()

    async def shutdown(self):
        if self.manager: await self.manager.shutdown()
        if self.client: await self.client.disconnect()
        if self.llm: await self.llm.close()
        if self.store: self.store.close(); self.store=None
        self.lock.release()

def main():
    logging.basicConfig(level=logging.INFO)
    async def run():
        task=asyncio.current_task(); previous=signal.getsignal(signal.SIGTERM)
        signal.signal(signal.SIGTERM,lambda *_: task.cancel())
        try: await TelegramTransport().run()
        finally: signal.signal(signal.SIGTERM,previous)
    try: asyncio.run(run())
    except (KeyboardInterrupt,asyncio.CancelledError): pass

if __name__=='__main__': main()
