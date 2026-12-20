# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.agent.runtime import _handoff_consent_evidence

cases = [
    ('Давайте оформлять, что делать?', [], 'direct enrollment request'),
    ('Подключите живого человека', [], 'direct human request'),
    ('да', [{'role': 'assistant', 'content': 'Могу передать ваш запрос консультанту. Передать?'}], 'affirm after offer'),
    ('да', [{'role': 'assistant', 'content': 'Про документы скажу отдельно.'}], 'affirm without prior offer'),
    ('Подскажите про лицензию', [], 'neutral question'),
    ('ок, передавайте', [{'role': 'assistant', 'content': 'Хотите, подключу специалиста?'}], 'affirm offer'),
]
for text, hist, label in cases:
    print(label, '->', _handoff_consent_evidence(text, hist))
