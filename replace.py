import argparse
import re
import os

from tqdm import tqdm

import pseudonymize

pseudonymizer = pseudonymize.Pseudonymizer()
encoding = 'utf-8'


def deidentify_entity(entity, original_tag, deid_strategy):
    obscured_entity = obscure_entity(entity, original_tag, strategy=deid_strategy)
    obscured_tokens = obscured_entity.split()
    if len(obscured_tokens) == 1:
        return [obscured_tokens[0]]
    elif len(obscured_tokens) > 1:
        obscured_entity = []
        for j in range(len(obscured_tokens), 0, -1):
            obscured_entity.append(obscured_tokens[len(obscured_tokens) - j])
        return obscured_entity
    else:
        return entity


def deidentify_sentence(sentence, sentence_labels, labels, deid_strategy):
    new_sentence = []
    new_sentence_labels = []
    i = 0
    while i < len(sentence):
        if sentence_labels[i] != 'O' and sentence[i]:
            original_tag: str = re.sub(r'.-', '', sentence_labels[i])
            current_tag = original_tag

            entity = []

            # TODO: Case: HCU + HCU or HCU [special sign] HCU or HCU
            while current_tag == original_tag:
                entity.append(sentence[i])
                if i + 1 < len(sentence):
                    i += 1
                    current_tag = re.sub(r'.-', '', sentence_labels[i])
                else:  # TODO: Test
                    i += 1
                    current_tag = 'O'
            else:
                i -= 1  # To make up for the i += 1 following after forcing iteration too far

            if not labels or original_tag in labels:
                deidentified_word = deidentify_entity(' '.join(entity), original_tag, deid_strategy)

                for j, word in enumerate(deidentified_word):
                    if deidentified_word:
                        new_sentence.append(word)
                        new_sentence_labels.append(original_tag)
            else:
                new_sentence.append(sentence[i])
        else:
            new_sentence.append(sentence[i])
            new_sentence_labels.append('O')
        i += 1
    return new_sentence, new_sentence_labels


def deidentify_document(data, deid_strategy: str = 'mask', labels=[]):
    if 'incon' in deid_strategy:
        global pseudonymizer
        pseudonymizer = pseudonymize.Pseudonymizer(consistent=False)

    new_X = []
    new_y = []
    for sentence, tags in tqdm(data):
        try:
            deidentified_sentence, sentence_labels = deidentify_sentence(sentence, tags, labels, deid_strategy)
            new_X.append(deidentified_sentence)
            new_y.append(sentence_labels)
        except:
            mode = 'a' if os.path.exists('error.sentences.log') else 'w'
            with open('error.sentences.log', mode) as f:
                f.write(' '.join([x for x in sentence]) + '\n')
            with open('error.tags.log', mode) as f:
                f.write(' '.join(tags) + '\n')
    return new_X, new_y


def obscure_entity(entity: str, tag: str, strategy: str = 'other') -> str:
    tag = re.sub(r'.-', '', tag)
    if entity:
        if 'mask' in strategy:
            return re.sub(r'([^ ]+)', 'XXX', entity)
        elif 'tag' in strategy or 'class' in strategy:
            tag_replacements = []
            for _ in entity.split():
                tag_replacements.append('<' + tag + '>')
            return ' '.join(tag_replacements)
        elif 'pseudo' in strategy:
            pseudonym = pseudonymizer.pseudonymize_by_label(entity, tag)
            return pseudonym
        elif 'remove' in strategy:
            return re.sub(r'([^ ]+)', 'XXX', entity)
        else:
            raise NotImplementedError(f'De-identification strategy "{strategy}" not found')
    else:
        return entity


def write(line, line_tags, output_filename, include_tags=True):
    f = open(output_filename, 'w')
    for sentence, tags in zip(line, line_tags):
        if len(tags) == 0 and len(sentence) == 0:
            f.write('\n')
            continue

        out_line = ''
        prev_tag = tags[0]

        if prev_tag != 'O' and include_tags:
            out_line += prev_tag

        for word, tag in zip(sentence, tags):
            if tag != prev_tag and include_tags:
                if prev_tag == 'O':
                    out_line += f'<{tag}>'
                elif tag != 'O':
                    out_line = out_line[:-1] + f'</{prev_tag}> <{tag}>'
                else:
                    out_line = out_line[:-1] + f'</{prev_tag}> '

            out_line += f'{word} '
            prev_tag = tag

        f.write(out_line.strip() + '\n')


def read(input_filename):
    start_tag = re.compile(r'<([\w]+)>')
    end_tag = re.compile(r'</([\w]+)>')

    with open(input_filename, 'r') as f:
        for line in f:
            words = []
            tags = []

            latest_tag = 'O'
            for word in line.strip().split():
                if start_tag.search(word) and end_tag.search(word):
                    preceding, tag, continuation = start_tag.split(word)
                    word, tag, trailing = end_tag.split(continuation)

                    if preceding:
                        words.append(preceding)
                        tags.append(latest_tag)

                    words.append(word)
                    tags.append(tag)

                    if trailing:
                        words.append(trailing)
                        tags.append(latest_tag)

                elif start_tag.search(word):
                    preceding, tag, word = start_tag.split(word)

                    if preceding:
                        words.append(preceding)
                        tags.append(latest_tag)

                    latest_tag = tag
                    words.append(word)
                    tags.append(latest_tag)

                elif end_tag.search(word):
                    word, tag, trailing = end_tag.split(word)

                    words.append(word)
                    tags.append(latest_tag)

                    latest_tag = 'O'
                    if trailing:
                        words.append(trailing)
                        tags.append(latest_tag)

                else:
                    words.append(word)
                    tags.append(latest_tag)

            yield words, tags


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', dest='in_file', required=True)
    parser.add_argument('--output', dest='out_file', required=False)
    parser.add_argument('--strategy', dest='strategy', choices=['mask', 'tag', 'pseudo', 'remove'], default='pseudo')
    parser.add_argument('--deid-only', dest='deid_only', type=bool, default=False)

    args = parser.parse_args()

    deid_lines, deid_tags = deidentify_document(read(args.in_file), deid_strategy=args.strategy, labels=[])

    out_file = args.out_file or (args.in_file + '.replaced')
    write(deid_lines, deid_tags, out_file, include_tags=False)

    if not args.deid_only:
        write(deid_lines, deid_tags, out_file + '.tags', include_tags=True)
