from app.agent.formatting import split_into_bubbles


def test_short_answer_is_single_bubble():
    assert split_into_bubbles('Короткий ответ') == ['Короткий ответ']


def test_long_answer_is_at_most_three_bubbles():
    result=split_into_bubbles('\n\n'.join('Абзац '+str(i) for i in range(7)))
    assert len(result) <= 3 and all(result)


def test_empty_paragraphs_are_discarded():
    assert split_into_bubbles(('Первый '+('а'*90))+'\n\n\n\n'+('Второй '+('б'*90))) == ['Первый '+('а'*90),'Второй '+('б'*90)]


def test_confirmed_handoff_ack_is_not_split():
    # Integration-level guarantee is exercised by conversation delivery path.
    from app.agent.runtime import AgentResult
    result=AgentResult('Длинный текст', confirmed_handoff_ack='Запрос передан специалисту')
    assert result.confirmed_handoff_ack and split_into_bubbles(result.confirmed_handoff_ack) == ['Запрос передан специалисту']
