def post_process(classifications):
    if len(classifications) == 0:
        return []

    merged = []

    classifications[-1]['word'] = classifications[-1]['word'].replace('[PAD]', '').strip()
    for i in range(0, len(classifications)):
        if classifications[i]['word'][:2] != '##' or len(merged) == 0:
            merged.append(classifications[i])
            continue

        previous = merged[-1]
        previous_words = previous['word'].split(' ')
        if len(previous_words) > 1:
            merged[-1]['word'] = ' '.join(previous_words[:-1])
            merged[-1]['end'] -= (len(previous_words[-1]) + 1)  # Don't forget the space

            classifications[i]['word'] = previous_words[-1] + classifications[i]['word'][2:]
            classifications[i]['start'] -= len(previous_words[-1])

            merged.append(classifications[i])
        else:
            merged[-1]['word'] += classifications[i]['word'][2:]
            merged[-1]['end'] += len(classifications[i]['word'][2:])
            if merged[-1]['entity_group'] == 'O':
                merged[-1]['entity_group'] = classifications[i]['entity_group']

    return merged


def convert_to_sgml(classifications, original):
    last_idx = 0
    processed = ''
    for c in classifications:
        if c['entity_group'] == 'O':
            continue

        processed += original[last_idx:c['start']]
        processed += f'<{c["entity_group"]}>{original[c["start"]:c["end"]]}</{c["entity_group"]}>'
        last_idx = c['end']
    processed += original[last_idx:]

    return processed