from app.agent.runtime import safe_reply


def test_bash_code_block_is_replaced():
    assert '```' not in safe_reply('```bash\nrm -rf /\n```')


def test_shell_command_is_replaced():
    reply=safe_reply('rm -rf /tmp/data')
    assert 'rm -rf' not in reply and 'EdPalm' in reply


def test_price_answer_is_not_filtered():
    assert safe_reply('Тариф стоит 3500 USD в год.')=='Тариф стоит 3500 USD в год.'
