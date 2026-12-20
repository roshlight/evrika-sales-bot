import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

@dataclass
class Config:
    api_key: str = field(default='', repr=False)
    base_url: str = 'https://api.aruhub.com/v1'
    model: str = 'gpt-6-astra'
    strong_model: str = 'gpt-6-sol'
    telegram_api_id: int = 0
    telegram_api_hash: str = field(default='', repr=False)
    telegram_session_path: str = './anon'
    database_path: str = './data/edpalm.sqlite3'
    allowed_chat_ids: set = field(default_factory=set)
    blocked_chat_ids: set = field(default_factory=set)
    restrict_to_allowed_chats: bool = False
    debounce_seconds: float = 3.5
    max_buffer_seconds: float = 20.0
    typing_ttl_seconds: float = 4.0
    read_delay_seconds: float = 0.8
    llm_timeout_seconds: float = 45.0
    max_llm_retries: int = 0
    generation_timeout_seconds: float = 60.0
    typing_max_seconds: float = 12.0
    max_agent_steps: int = 6
    handoff_enabled: bool = False
    handoff_chat_id: int | None = None
    handoff_username: str | None = None
    slow_notice_seconds: float = 12.0
    hold_notice_cooldown_seconds: float = 300.0
    max_generation_attempts: int = 2
    background_retry_attempts: int = 0
    background_retry_seconds: float = 60.0
    active_chat_window_seconds: float = 900.0
    active_read_delay_seconds: float = 0.4
    first_read_delay_seconds: float = 2.5
    typing_per_chunk_max_seconds: float = 3.0
    max_bubbles: int = 3
    # Latency controls: a short turn must not pay for the full catalog loop.
    reasoning_effort: str = ''
    max_completion_tokens: int = 1200
    reset_code_phrase: str = 'СБРОС ДИАЛОГА'

    def __post_init__(self):
        if self.handoff_chat_id is not None:
            self.handoff_chat_id = int(self.handoff_chat_id)
            if self.handoff_chat_id <= 0:
                raise ValueError('Handoff recipient must be a positive Telegram user ID')
        if self.handoff_username:
            self.handoff_username = self.handoff_username.strip().lstrip('@')
            if not self.handoff_username or not all(c.isascii() and (c.isalnum() or c == '_') for c in self.handoff_username):
                raise ValueError('Invalid handoff username')
        if self.handoff_enabled and self.handoff_chat_id:
            self.blocked_chat_ids = self.blocked_chat_ids | {self.handoff_chat_id}

    @classmethod
    def from_env(cls):
        load_dotenv()
        c = cls()
        aliases = {'api_key': ('China_KEY', 'LLM_API_KEY'), 'base_url': ('China_URL', 'LLM_BASE_URL'), 'model': ('LLM_MODEL',)}
        for name in c.__dataclass_fields__:
            value = next((os.environ[k] for k in aliases.get(name, (name.upper(),)) if os.environ.get(k)), None)
            if value is None: continue
            old = getattr(c, name)
            if isinstance(old, bool): value = value.lower() in ('true', '1', 'yes')
            elif isinstance(old, set): value = {int(x.strip()) for x in value.split(',') if x.strip()}
            elif isinstance(old, int): value = int(value)
            elif isinstance(old, float): value = float(value)
            setattr(c, name, value)
        c.__post_init__()
        return c
