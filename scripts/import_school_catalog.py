"""Import public tariff cards by their explicit HTML tab/panel relationships.

No account, Telegram, LLM or checkout calls. Conflicting prices stay unknown.
Only an explicitly authorized public-source import marks records retrievable.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

SOURCE_URL = 'https://www.edpalm-school.online/'
ROOT = Path(__file__).resolve().parents[1]
VOID = set('area base br col embed hr img input link meta param source track wbr'.split())
PRICE = re.compile(r'(?P<from>от\s*)?\$\s*(?P<amount>\d+(?:\s\d{3})*)\s*/\s*год(?:\s*\(по\s+(?P<end>май|август)\))?', re.I)
FAMILIES = {'базовый': 'basic', 'классный': 'class', 'персональный': 'personal'}
# Deliberately omit legal/marketing guarantees, exam promises and automatic
# inheritance of every term of another tariff. Retain only educational services.
SERVICE_PREFIXES = (
    'Доступ на платформу', 'Онлайн-гостиные для родителей',
    'Тренажёры для подготовки', 'Виртуальный учитель Эврика',
    'Учебный план', 'Электронная библиотека', 'Живой классный наставник',
    'Онлайн-занятия с наставником', 'Доп. образование:',
    'Профориентация', 'Классный куратор', 'Чат класса',
    'Проверка классного задания', 'Обучение нейросетям', 'Факультеты:',
    'Персональный менеджер по образованию', 'Индивидуальная программа обучения',
)


def clean(text):
    return ' '.join(text.replace('\x00', '').replace('\u200b', '').split())


class Node:
    def __init__(self, tag='', attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.walk()

    def text(self):
        return clean(' '.join(c.text() if isinstance(c, Node) else c for c in self.children))


class DOMParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node()
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if not any(n.tag in ('script', 'style', 'svg') for n in self.stack):
            self.stack[-1].children.append(data)


def parse_cards(html):
    parser = DOMParser()
    parser.feed(html)
    nodes = list(parser.root.walk())
    tabs = {n.attrs.get('id'): n for n in nodes if n.attrs.get('role') == 'tab'}
    cards = []
    for panel in nodes:
        if panel.attrs.get('role') != 'tabpanel':
            continue
        tab = tabs.get(panel.attrs.get('aria-labelledby'))
        if tab is None or not re.fullmatch(r'(?:[1-9]|1[01])', tab.text()):
            continue
        panel_id = tab.attrs.get('aria-controls')
        if not panel_id or not any(n.attrs.get('id') == panel_id for n in panel.walk()):
            raise ValueError('Grade tab does not control its declared tariff panel')
        grade = int(tab.text())
        for card in panel.walk():
            if card.attrs.get('role') != 'listitem':
                continue
            rich = [n.text() for n in card.walk() if n.attrs.get('data-testid') == 'richTextElement']
            names = [t for t in rich if re.search(r'«(?:Базовый|Классный|Персональный)', t, re.I)]
            prices = [t for t in rich if '$' in t]
            if not names and not prices:
                continue
            if len(names) != 1 or len(prices) != 1 or not card.attrs.get('id'):
                raise ValueError('Ambiguous tariff card structure')
            name, price_text = names[0], prices[0]
            family = next(v for k, v in FAMILIES.items() if k in name.lower())
            descriptions = [t for t in rich if t not in (name, price_text) and t]
            if len(descriptions) != 1:
                raise ValueError('Ambiguous tariff description')
            description = descriptions[0]
            gia = 'without_gia' if 'без ГИА' in name else 'with_gia' if 'с ГИА' in name else 'unspecified'
            services = []
            for part in card.text().split('✅')[1:]:
                text = clean(re.split(r'Узнать Больше|КУПИТЬ', part, flags=re.I)[0])
                if any(text.startswith(prefix) for prefix in SERVICE_PREFIXES):
                    # The card itself limits careers guidance to grades 8–11.
                    if text.startswith('Профориентация') and grade < 8:
                        continue
                    services.append(text)
            matches = list(PRICE.finditer(price_text))
            remainder = PRICE.sub('', price_text)
            if not matches or clean(remainder).lower() not in ('', 'или'):
                raise ValueError(f'Unrecognized annual price format in {card.attrs["id"]}')
            for match in matches:
                end = match['end']
                if end is None and family == 'basic':
                    end_match = re.search(r'по\s+(май|август)\b', description, re.I)
                    if end_match:
                        end = end_match[1].lower()
                cards.append({
                    'grade': grade, 'family': family, 'gia': gia,
                    'access_until_month': {'май': 5, 'август': 8}.get(end),
                    'amount': int(re.sub(r'\s', '', match['amount'])),
                    'qualifier': 'from' if match['from'] else 'exact',
                    'name': name, 'description': description, 'services': services,
                    'evidence': {'tab_id': tab.attrs['id'], 'tab_label': tab.text(),
                                 'panel_id': panel_id, 'card_id': card.attrs['id'],
                                 'name_quote': name, 'price_quote': price_text},
                })
    if not cards:
        raise ValueError('No structurally verified grade tariff cards found')
    return cards


def build_catalog(html, retrieved_at, authorized=False):
    groups = defaultdict(list)
    for card in parse_cards(html):
        groups[(card['grade'], card['family'], card['gia'], card['access_until_month'])].append(card)
    result = []
    digest = hashlib.sha256(html.encode('utf-8')).hexdigest()
    for (grade, family, gia, end), cards in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2], kv[0][3] or 0)):
        amounts = {c['amount'] for c in cards}
        qualifiers = {c['qualifier'] for c in cards}
        descriptions = {re.sub(r'\s+по (?:май|август)$', '', c['description']) for c in cards}
        services = sorted(set.intersection(*(set(c['services']) for c in cards)))
        conflict = len(amounts) != 1
        evidence = []
        for card in cards:
            evidence.append({**card['evidence'], 'observed_price': card['amount'],
                             'observed_qualifier': card['qualifier'],
                             'description_quote': card['description'],
                             'observed_service_quotes': card['services']})
        base_name = next(k.capitalize() for k, v in FAMILIES.items() if v == family)
        name = base_name + (' с ГИА' if gia == 'with_gia' else ' без ГИА' if gia == 'without_gia' else '')
        if end == 8:
            name += ' — Весь год (по август)'
        elif end == 5:
            name += ' (по май)'
        result.append({
            'id': f'website-{family}-{grade}-{gia}-{end or "annual"}',
            'name': name, 'tariff_family': family, 'grades': [grade],
            'service_type': 'attestation' if family == 'basic' else 'schooling',
            'gia_variant': gia, 'description': next(iter(descriptions)) if len(descriptions) == 1 else None,
            'description_status': 'consistent' if len(descriptions) == 1 else 'conflicting_public_cards',
            'services': services,
            'services_status': 'consistent' if all(set(c['services']) == set(services) for c in cards) else 'intersection_only_due_to_conflict',
            'price': next(iter(amounts)) if not conflict else None,
            'price_status': 'conflicting_public_cards' if conflict else 'public_website_observed',
            'price_qualifier': None if conflict else 'from' if 'from' in qualifiers else 'exact',
            'qualifier_disagreement': len(qualifiers) > 1,
            'currency': 'USD', 'payment_period': 'annual', 'access_until_month': end,
            'academic_year': None, 'academic_year_status': 'not_stated_in_tariff_card',
            'approval_status': 'approved' if authorized else 'draft',
            'approval_scope': 'user_authorized_public_website' if authorized else 'not_authorized',
            'source_url': SOURCE_URL, 'retrieved_at': retrieved_at, 'source_sha256': digest,
            'evidence': evidence,
            'use_limits': 'Public website snapshot, not an individually approved offer. Academic year unknown. '
                          'Do not promise enrollment, examination arrangements or acceptance. '
                          'Never quote observed conflicting prices as the payable price; verify with staff. '
                          'Preserve USD, annual period, access month and any from qualifier.',
        })
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--html', type=Path, help='Previously fetched public HTML; no network when supplied')
    parser.add_argument('--retrieved-at', help='Actual capture timestamp for --html (ISO 8601 with timezone)')
    parser.add_argument('--output', type=Path, default=ROOT / 'knowledge/product_catalog.json')
    parser.add_argument('--authorize-public-website', action='store_true', help='Only with explicit user authorization')
    args = parser.parse_args()
    if args.html:
        if not args.retrieved_at:
            parser.error('--html requires its actual --retrieved-at timestamp')
        html = args.html.read_text(encoding='utf-8')
        timestamp = datetime.fromisoformat(args.retrieved_at.replace('Z', '+00:00'))
        if timestamp.tzinfo is None:
            parser.error('--retrieved-at must include timezone')
    else:
        with urlopen(Request(SOURCE_URL, headers={'User-Agent': 'EdPalm-public-catalog-import/1.0'}), timeout=60) as response:
            html = response.read(25_000_001).decode('utf-8')
        if len(html.encode('utf-8')) > 25_000_000:
            raise ValueError('Public page exceeds importer size limit')
        timestamp = datetime.now(timezone.utc)
    records = build_catalog(html, timestamp.isoformat(), authorized=args.authorize_public_website)
    # Build and validate completely before replacing the target.
    temporary = args.output.with_suffix(args.output.suffix + '.tmp')
    temporary.write_text(json.dumps(records, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(args.output)
    print(json.dumps({'products': len(records), 'price_conflicts': sum(r['price'] is None for r in records),
                      'output': str(args.output)}, ensure_ascii=True))


if __name__ == '__main__':
    main()
