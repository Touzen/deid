import argparse

import torch
from spacy.lang.sv import Swedish
from tqdm import tqdm
from transformers import pipeline

from common import convert_to_sgml, post_process

SPECIAL_TOKENS = {'[SEP]', '[CLS]', '[PAD]', '[UNK]', '[MASK]'}


def generate_sentences(file_location, length=None):
    sentencizer = Swedish()
    sentencizer.add_pipe('sentencizer')

    length = length or sum(1 for _ in open(file_location, 'r', encoding='utf-8'))

    for line in tqdm(open(file_location, 'r', encoding='utf-8'), total=length):
        sentences = list(sentencizer(line.strip()).sents)
        for sentence in sentences:
            yield str(sentence).strip()


def generate_lines(file_location, length=None):
    length = length or sum(1 for _ in open(file_location, 'r', encoding='utf-8'))

    for line in tqdm(open(file_location, 'r', encoding='utf-8'), total=length):
        yield line.strip()


def main(model_location, file_location, out_location, total_lines, sentencize):
    ner = pipeline('ner', model=model_location, ignore_labels=[], aggregation_strategy='simple')

    if sentencize:
        data = generate_sentences(file_location, total_lines)
    else:
        data = generate_lines(file_location, total_lines)

    with open(out_location, 'w') as f:
        for line in data:
            classification = ner(line)
            post_processed = post_process(classification)
            sgml = convert_to_sgml(post_processed, line)
            f.write(sgml + '\n')


if __name__ == '__main__':
    if torch.cuda.is_available():
        print('Using cuda device #0...')
        torch.cuda.set_device(0)

    parser = argparse.ArgumentParser()
    parser.add_argument('--model', dest='model_location', type=str, required=True)
    parser.add_argument('--input', dest='file_location', type=str, required=True)
    parser.add_argument('--output', dest='output_location', type=str, required=False)
    parser.add_argument('--lines', dest='total_lines', type=str, required=False)
    parser.add_argument('--sentencize', dest='sentencize', type=bool, required=False, default=False)

    args = parser.parse_args()
    
    output_location = args.output_location or args.file_location + '.out'

    with torch.no_grad():
        main(args.model_location, args.file_location, output_location, args.total_lines, args.sentencize)
