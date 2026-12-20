def split_into_bubbles(text, max_parts=3, short_limit=180):
    text = (text or '').strip()
    if not text:
        return ['']
    if len(text) <= short_limit:
        return [text]
    parts = [part.strip() for part in text.split('\n\n') if part.strip()]
    if len(parts) <= max_parts:
        return parts or [text]
    head = parts[:max_parts - 1]
    head.append('\n\n'.join(parts[max_parts - 1:]))
    return head
