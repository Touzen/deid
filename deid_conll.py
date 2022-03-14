from argparse import ArgumentParser

from tqdm import tqdm
from transformers import BertTokenizerFast, pipeline

from common import post_process


def merge_sample(sample, labels):
    text = sample[0]
    spans = [{'label': labels[0], 'start': 0}]

    for token, label in zip(sample[1:], labels[1:]):
        if label != spans[-1]['label']:
            spans[-1]['end'] = len(text) - 1
            spans.append({'label': label, 'start': len(text) + 1})

        if token[:2] == '##':
            text += token[2:]
        else:
            text += ' ' + token
    spans[-1]['end'] = len(text)

    return text, spans


def tokenize_conll(conll_location, tokenizer):
    with open(conll_location, 'r') as f:
        sample = []
        labels = []
        for line in tqdm(f):
            if line.strip() == '':
                if len(sample) > 0:
                    yield merge_sample(sample, labels)
                sample = []
                labels = []

                continue

            data, label = line.split()

            tokens = tokenizer.tokenize(data)

            sample += tokens
            labels += [label if token not in '?!.,:' else 'O' for token in tokens]

        if len(sample) > 0:
            yield merge_sample(sample, labels)


def convert_to_extended_sgml(original, classification, labels):
    classification = [c for c in classification if c['entity_group'] != 'O']
    labels = [l for l in labels if l['label'] != 'O']

    c_idx = 0
    l_idx = 0

    sgml = ''
    for idx, char in enumerate(original):
        if l_idx < len(labels) and labels[l_idx]['start'] == idx:
            sgml += f'_START_{labels[l_idx]["label"]} '

        if c_idx < len(classification) and classification[c_idx]['start'] == idx:
            sgml += f'<{classification[c_idx]["entity_group"]}>'
        elif c_idx < len(classification) and classification[c_idx]['end'] == idx:
            sgml += f'</{classification[c_idx]["entity_group"]}>'
            c_idx += 1

        sgml += char

        if l_idx < len(labels) and labels[l_idx]['end'] == idx:
            sgml += f' _END_{labels[l_idx]["label"]}'
            l_idx += 1

    if len(classification) > 0 and len(original) == classification[-1]['end']:
        sgml += f'</{classification[c_idx]["entity_group"]}>'

    return sgml


def main(data_location, output_location, model_location):
    tokenizer = BertTokenizerFast.from_pretrained(model_location)

    ner = pipeline('ner', model=model_location, ignore_labels=[], aggregation_strategy='simple', device=0)

    with open(output_location, 'w') as o:
        for sample, labels in tokenize_conll(data_location, tokenizer):
            tagged = ner(sample)
            post_processed = post_process(tagged)
            e_sgml = convert_to_extended_sgml(sample, post_processed, labels)
            o.write(e_sgml + '\n')


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('--model', dest='model_location', required=True)
    parser.add_argument('--input', dest='input_location', required=True)
    parser.add_argument('--out', dest='output_location', required=False)

    args = parser.parse_args()

    main(args.input_location, args.output_location or args.input_location + '.out', args.model_location)
