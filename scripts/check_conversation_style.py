"""One optional paid synthetic style check; no Telegram or customer data."""
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.config import Config
from app.llm.llm_client import LLMClient


async def main():
    config = Config.from_env()
    config.max_llm_retries = 0
    client = LLMClient(config)
    messages = [
        {'role': 'system', 'content': (ROOT / 'prompts/system.md').read_text(encoding='utf-8')},
        {'role': 'user', 'content': 'Мы пока просто сравниваем школы. Ребёнок в 7 классе.'},
        {'role': 'assistant', 'content': 'Поняла вас. Какие условия вам важнее?'},
        {'role': 'user', 'content': 'Не хотим жёсткое расписание, у сына тренировки. Пока ничего покупать не будем.'},
    ]
    try:
        response = await client.complete_agent_step(messages)
        print('SYNTHETIC_STYLE_CHECK:', response.content)
    finally:
        await client.close()


if __name__ == '__main__':
    asyncio.run(main())
