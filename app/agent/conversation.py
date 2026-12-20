import asyncio
import inspect
import logging
import re
import time
import random
from contextlib import asynccontextmanager
from app.config import Config
from app.agent.formatting import split_into_bubbles
from app.agent.runtime import _GREETING_RE
from app.storage.sqlite_store import now as utc_now

log=logging.getLogger(__name__)

_RESET_PHRASES = {'сброс диалога', 'чистка диалога', '/reset_dialog', 'edpalm-reset'}
_HANDOFF_ACKS = {'спасибо', 'спасибо жду', 'ок', 'хорошо', 'понял', 'поняла', 'жду', 'ладно', 'later'}
_FOLLOW_UP_RE = re.compile(
    r'\b(?:расскаж|подскаж|сколько|цен|стоимост|тариф|базов|классн|персональн|'
    r'заочн|аттестац|расписан|урок|платформ|рассроч|скидк|оплат|документ|школ|'
    r'класс|учит|как\s|что\s|какие\b|какой\b|можно\s+ли\b|а\s+если\b)'
)


def _is_post_handoff_question(text: str) -> bool:
    text = text.strip().casefold()
    if _GREETING_RE.fullmatch(text) or ' '.join(re.findall(r'\w+', text)) in _HANDOFF_ACKS:
        return False
    return '?' in text or bool(_FOLLOW_UP_RE.search(text))

class _Superseded(Exception):
    """A newer input revision cancelled model generation, not the chat worker."""


# Transient provider failures eligible for the same bounded retry budget as
# generation timeouts: HTTP 429/5xx, connection and timeout errors. The
# OpenAI SDK types are optional (tests may run without the package installed).
_TRANSIENT_ERROR_NAMES={'InternalServerError','RateLimitError','APIConnectionError','APITimeoutError','APIStatusError'}



def _is_transient_generation_error(exc):
    if isinstance(exc,(TimeoutError,ConnectionError,asyncio.TimeoutError)):
        return True
    status=getattr(exc,'status_code',None)
    if status == 429 or (status is not None and status >= 500):
        return True
    # SDK error types without a parsed status but known as connection/timeout
    # failures (APIConnectionError, APITimeoutError).
    return type(exc).__name__ in ('APIConnectionError','APITimeoutError')


class _TransientGenerationError(Exception):
    """Wrapper marking the original transient provider error for the retry loop."""

    def __init__(self,exc):
        self.exc=exc
        super().__init__(type(exc).__name__)


@asynccontextmanager
async def no_typing(chat_id): yield

class ConversationManager:
    def __init__(self, store, runtime, send_message, config=None, typing_action=None, read_acknowledge=None):
        self.store,self.runtime,self.send_message=store,runtime,send_message
        self.config=config or Config(); self.typing_action=typing_action or no_typing
        self.read_acknowledge=read_acknowledge
        self.generations = {}
        self.tasks={}; self.versions={}; self.first={}; self.last={}; self.typing_until={}; self.last_read={}; self.read_tasks={}; self.notice_sent_revisions=set(); self.closed=False
        # Metadata is deliberately process-local: it describes one generation
        # and is consumed before the corresponding customer send.  It is not
        # conversation content and must not be persisted as a turn.
        self._generation_metadata={}

    def allowed(self, chat_id, is_private=True, out=False, text='x'):
        return bool(is_private and not out and text and text.strip() and chat_id not in self.config.blocked_chat_ids and (not (self.config.allowed_chat_ids or self.config.restrict_to_allowed_chats) or chat_id in self.config.allowed_chat_ids))

    def _is_reset_phrase(self, text):
        phrase = text.strip().casefold()
        configured = (self.config.reset_code_phrase or '').strip().casefold()
        return phrase in _RESET_PHRASES or bool(configured and phrase == configured)

    def _resume_on_follow_up(self, chat_id, texts):
        if self.store.state(chat_id)['bot_paused'] and any(map(_is_post_handoff_question, texts)):
            self.store.pause(chat_id, False, None)
            log.info('auto-resuming paused chat on follow-up question chat=%s', chat_id)

    async def enqueue(self, chat_id, message_id, text, is_private=True, out=False):
        if self.closed or not self.allowed(chat_id,is_private,out,text): return False
        if self._is_reset_phrase(text):
            generation = self.generations.pop(chat_id, None)
            if generation is not None: generation.cancel()
            # The worker may already be delivering a reply or committing a handoff.
            worker = self.tasks.pop(chat_id, None)
            if worker is not None: worker.cancel()
            for task in self.read_tasks.pop(chat_id, []): task.cancel()
            self.store.reset_chat(chat_id)
            self.first.pop(chat_id, None)
            self.last.pop(chat_id, None)
            self.typing_until.pop(chat_id, None)
            self.last_read.pop(chat_id, None)
            self.versions[chat_id] = self.versions.get(chat_id, 0) + 1
            self.notice_sent_revisions.difference_update([key for key in self.notice_sent_revisions if key[0] == chat_id])
            for key in [key for key in self._generation_metadata if key[0] == chat_id]:
                self._generation_metadata.pop(key, None)
            await self.send_message(chat_id, 'По вашему диалогу была проведена чистка: я больше о вас не помню, предыдущих сообщений в чате для меня не существует.')
            log.info('chat memory reset by code phrase chat=%s', chat_id)
            return True
        if not self.store.add_incoming(chat_id,message_id,text): return False
        self._resume_on_follow_up(chat_id, (text,))
        now=time.monotonic(); previous=self.last.get(chat_id); active=previous is not None and now-previous <= self.config.active_chat_window_seconds
        self.versions[chat_id]=self.versions.get(chat_id,0)+1
        generation = self.generations.get(chat_id)
        if generation is not None and not generation.done():
            generation.cancel()
        self.last[chat_id]=now; self.first.setdefault(chat_id,now)
        # Acknowledge each incoming ID immediately; failures never block buffering.
        read_ids=self.last_read.setdefault(chat_id,set())
        if message_id not in read_ids and self.read_acknowledge is not None:
            read_ids.add(message_id)
            async def acknowledge():
                await asyncio.sleep(self.config.active_read_delay_seconds if active else self.config.first_read_delay_seconds)
                try: await self.read_acknowledge(chat_id,[{'message_id':message_id}])
                except Exception as exc: log.warning('read acknowledgement failed chat=%s exception=%s',chat_id,type(exc).__name__)
            self.read_tasks.setdefault(chat_id,[]).append(asyncio.create_task(acknowledge()))
        self._start(chat_id)
        return True

    async def handle_event(self,event,text=None):
        return await self.enqueue(event.chat_id,event.id,event.raw_text if text is None else text,is_private=event.is_private,out=bool(getattr(event,'out',False)))

    def _start(self,chat_id):
        if not self.allowed(chat_id): return
        if not self.closed and not self.store.state(chat_id)['bot_paused'] and (chat_id not in self.tasks or self.tasks[chat_id].done()):
            self.tasks[chat_id]=asyncio.create_task(self._worker(chat_id))

    def recover(self):
        for chat_id in self.store.pending_chats():
            if not self.allowed(chat_id): continue
            self._resume_on_follow_up(chat_id, (m['raw_text'] for m in self.store.buffered(chat_id)))
            self.first[chat_id]=self.last[chat_id]=time.monotonic(); self._start(chat_id)

    def notify_typing(self,chat_id): self.typing_until[chat_id]=time.monotonic()+self.config.typing_ttl_seconds

    def resume_chat(self,chat_id):
        self.store.pause(chat_id,False); self.first[chat_id]=self.last[chat_id]=time.monotonic(); self._start(chat_id)

    async def _wait(self,chat_id):
        while True:
            now=time.monotonic()
            deadline=min(self.first.get(chat_id,now)+self.config.max_buffer_seconds,max(self.last.get(chat_id,now)+self.config.debounce_seconds,self.typing_until.get(chat_id,0)))
            if deadline<=now: return
            await asyncio.sleep(min(deadline-now,0.05))

    async def _worker(self,chat_id):
        immediate=False
        try:
            while not self.closed and not self.store.state(chat_id)['bot_paused']:
                if not self.store.buffered(chat_id): break
                if not immediate: await self._wait(chat_id)
                await self._drain_reads(chat_id)
                batch=self.store.buffered(chat_id); revision=self.versions.get(chat_id,0)
                current=lambda: not self.closed and self.versions.get(chat_id,0)==revision and not self.store.state(chat_id)['bot_paused']
                started=time.monotonic()
                result=await self._generate_recovering(chat_id,batch,revision,current)
                if result is None:
                    self._generation_metadata.pop((chat_id,revision),None)
                    if not current() and not self.closed and not self.store.state(chat_id)['bot_paused']:
                        immediate=True
                        continue
                    break
                generation_meta=self._generation_metadata.pop((chat_id,revision),{})
                generation_meta.setdefault('elapsed_seconds',time.monotonic()-started)
                if generation_meta['elapsed_seconds']>self.config.slow_notice_seconds:
                    generation_meta['slow_generation']=True
                log.info(
                    'generation completed chat=%s revision=%s elapsed_seconds=%.3f attempts=%s '
                    'timeout_retries=%s background_attempts=%s preparation_cache=%s slow_generation=%s',
                    chat_id, revision, generation_meta['elapsed_seconds'],
                    generation_meta.get('attempts',1), generation_meta.get('timeout_retries',0),
                    generation_meta.get('background_attempts',0),
                    generation_meta.get('preparation_cache',False),
                    generation_meta.get('slow_generation',False),
                )
                if not current() or result.stale:
                    immediate=True; continue
                # commit may notify the manager and export a transcript BEFORE
                # the customer send below. Its confirmed_handoff_ack is only a
                # planned reply: _deliver_transcript must omit it from delivered
                # history or explicitly label it as planned until send succeeds.
                answer=await self.runtime.commit(chat_id,batch,revision,result,current)
                # A confirmed external action remains factual when newer input
                # arrives during notification. Only its runtime-authored receipt
                # may cross the revision boundary, never generated prose.
                confirmed_ack=getattr(result,'confirmed_handoff_ack',None)
                if self.closed or self.tasks.get(chat_id) is not asyncio.current_task(): break
                if confirmed_ack is not None:
                    answer=confirmed_ack
                elif not current() or answer is None:
                    immediate=True; continue
                if self.store.state(chat_id)['bot_paused'] and not result.handoffs: break
                handoff=bool(result.handoffs)
                bubbles=[answer] if handoff or getattr(result,'confirmed_handoff_ack',None) else split_into_bubbles(answer,self.config.max_bubbles)
                turn=self.store.begin_delivery(chat_id,revision,batch,answer,bubbles)
                delivered=0; interrupted=False; failed=False
                for index,bubble in enumerate(bubbles):
                    if index>0 and not current(): interrupted=True; break
                    try:
                        delay=0.0 if generation_meta.get('slow_generation') else min(len(bubble)/60.0,self.config.typing_per_chunk_max_seconds)
                        log.info(
                            'outgoing bubble chat=%s revision=%s index=%s artificial_typing_delay_seconds=%.3f '
                            'delay_skipped_after_slow_generation=%s',
                            chat_id, revision, index, delay, bool(generation_meta.get('slow_generation')),
                        )
                        try: typing_context=self.typing_action(chat_id,max_seconds=self.config.typing_per_chunk_max_seconds)
                        except TypeError: typing_context=self.typing_action(chat_id)
                        async with typing_context:
                            if delay>0: await asyncio.sleep(delay)
                            if self.tasks.get(chat_id) is not asyncio.current_task(): return
                            await self.send_message(chat_id,bubble)
                        delivered+=1
                    except asyncio.CancelledError:
                        if self.tasks.get(chat_id) is asyncio.current_task():
                            self.store.complete_delivery(turn,chat_id,revision,batch,'uncertain',delivered)
                        raise
                    except Exception as exc:
                        failed=True
                        log.error('send failed chat=%s exception=%s',chat_id,type(exc).__name__)
                        break
                if self.tasks.get(chat_id) is not asyncio.current_task(): break
                if not failed and not interrupted and delivered==len(bubbles):
                    self.store.complete_delivery(turn,chat_id,revision,batch,'sent',delivered)
                elif interrupted and delivered:
                    # Commit the actually delivered prefix as the completed turn;
                    # new input remains buffered and will be handled next.
                    self.store.complete_delivery(turn,chat_id,revision,batch,'sent',delivered)
                else:
                    self.store.complete_delivery(turn,chat_id,revision,batch,'uncertain',delivered)
                    if interrupted: immediate=True
                immediate=True; self.first[chat_id]=self.last.get(chat_id,time.monotonic())
                # A question can arrive while the manager notification is in flight,
                # just before commit pauses the chat. Consider only newer inputs.
                if handoff:
                    batch_ids = {m['message_id'] for m in batch}
                    self._resume_on_follow_up(chat_id, (m['raw_text'] for m in self.store.buffered(chat_id)
                                                        if m['message_id'] not in batch_ids))
        except asyncio.CancelledError: raise
        except Exception as exc: log.error('worker stopped; buffer preserved chat=%s exception=%s',chat_id,type(exc).__name__)
        finally:
            if self.tasks.get(chat_id) is asyncio.current_task():
                self.first.pop(chat_id,None)

    async def _generate_recovering(self,chat_id,batch,revision,current):
        # Config owns the policy defaults (one initial call plus one retry for
        # timeouts and transient provider errors, with no background retries).
        # Keep reading the values here so deployments/tests can explicitly
        # override them without changing the worker's contract.
        attempts=max(1,int(getattr(self.config,'max_generation_attempts',2)))
        background_attempts=max(0,int(getattr(self.config,'background_retry_attempts',0)))
        backoffs=(2,6,15)
        key=(chat_id,revision)
        metadata=self._generation_metadata.setdefault(key,{
            'attempts':0,'timeout_retries':0,'transient_retries':0,'background_attempts':0,
            'preparation_cache':False,'slow_generation':False,
        })
        preparation_cache={} if self._supports_preparation_cache() else None
        metadata['preparation_cache']=preparation_cache is not None
        for attempt in range(attempts):
            if not current() or self.store.state(chat_id)['bot_paused']: return None
            metadata['attempts']=attempt+1
            try:
                return await self._generate_timed(chat_id,batch,revision,current,preparation_cache,metadata)
            except _Superseded:
                # Newer input arrived: drop this answer instead of waiting for it.
                return None
            except _TransientGenerationError as exc:
                # HTTP 429/5xx and connection failures share the timeout budget:
                # the same bounded attempt loop, no nested retry cycles.
                metadata['transient_retries']+=1
                metadata['slow_generation']=True
                log.warning('transient provider error chat=%s revision=%s attempt=%s exception=%s',
                            chat_id,revision,attempt+1,type(exc.exc).__name__)
                if not current() or self.store.state(chat_id)['bot_paused']: return None
                if attempt+1<attempts and not await self._retry_pause(chat_id,revision,current,backoffs[min(attempt,len(backoffs)-1)]): return None
            except asyncio.TimeoutError:
                metadata['timeout_retries']+=1
                metadata['slow_generation']=True
                log.warning('generation timed out chat=%s revision=%s attempt=%s',chat_id,revision,attempt+1)
                if not current() or self.store.state(chat_id)['bot_paused']: return None
                if attempt+1<attempts and not await self._retry_pause(chat_id,revision,current,backoffs[min(attempt,len(backoffs)-1)]): return None
        for attempt in range(background_attempts):
            if self.closed or self.store.state(chat_id)['bot_paused'] or not current(): return None
            metadata['background_attempts']=attempt+1
            metadata['attempts']+=1
            metadata['slow_generation']=True
            if not await self._retry_pause(chat_id,revision,current,self.config.background_retry_seconds): return None
            try: return await self._generate_timed(chat_id,batch,revision,current,preparation_cache,metadata)
            except _Superseded: return None
            except (_TransientGenerationError,asyncio.TimeoutError): log.warning('background generation failed chat=%s attempt=%s',chat_id,attempt+1)
        if current() and not self.closed and not self.store.state(chat_id)['bot_paused']:
            log.warning(
                'generation exhausted chat=%s revision=%s attempts=%s timeout_retries=%s '
                'transient_retries=%s background_attempts=%s preparation_cache=%s',
                chat_id, revision, metadata.get('attempts', 0),
                metadata.get('timeout_retries', 0), metadata.get('transient_retries', 0),
                metadata.get('background_attempts', 0),
                metadata.get('preparation_cache', False),
            )
            # No promise to return on our own: background retries are disabled by
            # default. The customer's question stays buffered and is answered on
            # the next incoming message.
            failures=('Сейчас на нашей стороне временный сбой и ответить не получилось. Ваш вопрос сохранён — напишите, пожалуйста, любое сообщение, и я продолжу.',
                      'К сожалению, сейчас не получилось оформить ответ из-за технического сбоя. Ваш вопрос сохранён — напишите, пожалуйста, что-нибудь, и я отвечу.')
            try: await self.send_message(chat_id,random.choice(failures))
            except Exception as exc: log.warning('final failure notice failed chat=%s exception=%s',chat_id,type(exc).__name__)
        return None

    def _supports_preparation_cache(self):
        """Only opt in when runtime.generate declares the exact hook.

        A generic ``**kwargs`` is intentionally not enough: the cache is a
        small internal contract between this coordinator and a runtime that
        explicitly supports it.  Older runtimes and test doubles therefore
        continue receiving their original four arguments.
        """
        if not bool(getattr(self.runtime,'supports_preparation_cache',False)):
            return False
        try:
            parameter=inspect.signature(self.runtime.generate).parameters.get('preparation_cache')
        except (TypeError,ValueError,AttributeError):
            return False
        # The hook is intentionally keyword-only: this prevents an older
        # positional runtime API from silently receiving coordinator state.
        return parameter is not None and parameter.kind is inspect.Parameter.KEYWORD_ONLY

    async def _retry_pause(self,chat_id,revision,current,seconds):
        deadline=time.monotonic()+seconds
        while current() and not self.closed and not self.store.state(chat_id)['bot_paused']:
            remaining=deadline-time.monotonic()
            if remaining<=0: return True
            await asyncio.sleep(min(.05,remaining))
        return False

    async def _drain_reads(self,chat_id):
        while self.read_tasks.get(chat_id):
            pending=self.read_tasks.pop(chat_id)
            await asyncio.gather(*pending,return_exceptions=True)

    async def _generate_timed(self,chat_id,batch,revision,current,preparation_cache=None,metadata=None):
        attempt_started=time.monotonic()
        kwargs={} if preparation_cache is None else {'preparation_cache':preparation_cache}
        task=asyncio.create_task(self.runtime.generate(chat_id,batch,revision,current,**kwargs))
        self.generations[chat_id]=task
        notice=asyncio.create_task(self._slow_notice(chat_id,revision,current))
        try:
            return await asyncio.wait_for(task,timeout=self.config.generation_timeout_seconds)
        except asyncio.TimeoutError:
            raise
        except asyncio.CancelledError:
            # A cancelled inner task means newer input arrived; a cancelled worker
            # means shutdown. Only the first case may continue the loop.
            worker=asyncio.current_task()
            if worker is not None and worker.cancelling(): raise
            raise _Superseded()
        except Exception as exc:
            # Distinguish a transient provider error raised INSIDE the generation
            # task (task finished with that exception) from the coordinator's own
            # wait_for timeout, which is handled separately above.
            if task.done() and not task.cancelled() and task.exception() is exc and _is_transient_generation_error(exc):
                raise _TransientGenerationError(exc) from exc
            raise
        finally:
            if metadata is not None:
                elapsed=time.monotonic()-attempt_started
                metadata['slow_generation']=bool(
                    metadata.get('slow_generation')
                    or metadata.get('slow_notice_sent')
                    or elapsed>self.config.slow_notice_seconds
                )
            notice.cancel(); await asyncio.gather(notice,return_exceptions=True)
            if self.generations.get(chat_id) is task: self.generations.pop(chat_id,None)

    async def _slow_notice(self,chat_id,revision,current):
        await asyncio.sleep(self.config.slow_notice_seconds)
        if not current(): return
        token=(chat_id,revision)
        if token in self.notice_sent_revisions: return
        state=self.store.state(chat_id); stamp=time.time()
        last=state.get('hold_notice_at')
        if last is not None and stamp-float(last)<self.config.hold_notice_cooldown_seconds: return
        self.notice_sent_revisions.add(token)
        self._generation_metadata.setdefault(token,{}).update({'slow_notice_sent':True,'slow_generation':True})
        self.store.db.execute('UPDATE chat_state SET hold_notice_at=?,updated_at=? WHERE chat_id=?',(stamp,utc_now(),chat_id)); self.store.db.commit()
        notices=('Секунду, уточняю детали — скоро вернусь с ответом.','Немного времени, проверяю информацию для Вас.','Сейчас уточню детали и отвечу.');
        try: await self.send_message(chat_id,random.choice(notices))
        except Exception as exc: log.warning('slow notice failed chat=%s exception=%s',chat_id,type(exc).__name__)

    async def shutdown(self):
        self.closed=True
        for task in list(self.generations.values()): task.cancel()
        for task in self.tasks.values(): task.cancel()
        await asyncio.gather(*self.tasks.values(),return_exceptions=True)
        pending=[task for tasks in self.read_tasks.values() for task in tasks if not task.done()]
        for task in pending: task.cancel()
        await asyncio.gather(*pending,return_exceptions=True)
