import argparse
import csv
import os

import torch

from spacy.lang.sv import Swedish
from tqdm import tqdm
from transformers import BertTokenizerFast, BertForTokenClassification

from deid import classify_bert_ner
from sgml import get_sgml_sentence

SPECIAL_TOKENS = {'[SEP]', '[CLS]', '[PAD]', '[UNK]', '[MASK]'}


def read_batches(text, batch_size=64):
    nlp = Swedish()
    nlp.add_pipe('sentencizer')

    batch = []
    for line in text.split('\n'):
        sentences = list(nlp(line.strip()).sents)
        for sentence in sentences:
            if not sentence: continue

            batch.append(str(sentence).strip())
            if len(batch) > batch_size:
                yield batch
                batch = []
    if len(batch) > 0:
        yield batch


def main(csv_reader, csv_writer, deid_field, model, tokenizer):
    csv_writer.writeheader()

    for row in tqdm(csv_reader):
        text = row[deid_field]

        sgml = ''
        for batch in read_batches(text):
            batch_tokens, batch_labels = classify_bert_ner(model, tokenizer, batch)
            sgml += ' '.join([get_sgml_sentence(tokens, labels)
                              for tokens, labels in zip(batch_tokens, batch_labels)])

        row[deid_field] = sgml

        csv_writer.writerow(row)


if __name__ == '__main__':
    torch.cuda.set_device(0)

    parser = argparse.ArgumentParser()
    parser.add_argument('--model', dest='model_location', type=str, required=True)
    parser.add_argument('--tokenizer', dest='tokenizer_location', type=str, required=False)
    parser.add_argument('--input', dest='file_location', type=str, required=True)
    parser.add_argument('--output', dest='output_location', type=str, required=False)
    parser.add_argument('--deid-field', dest='deid_field', type=str, required=True)

    args = parser.parse_args()

    tokenizer_location = args.tokenizer_location or args.model_location
    lower_case = all(line.lower() == line for line in open(os.path.join(tokenizer_location, 'vocab.txt'))
                     if line.strip() not in SPECIAL_TOKENS)
    tokenizer = BertTokenizerFast.from_pretrained(tokenizer_location, strip_accents=False, do_lower_case=lower_case)

    model = BertForTokenClassification.from_pretrained(args.model_location)
    model.to('cuda:0')

    output_location = args.output_location or f'out-{args.file_location}'
    with open(args.file_location, 'r') as csv_in, open(output_location, 'w') as csv_out:
        csv_reader = csv.DictReader(csv_in)
        csv_writer = csv.DictWriter(csv_out, csv_reader.fieldnames)

        if args.deid_field not in csv_reader.fieldnames:
            raise ValueError(f'The field to de-identify {args.deid_field} is not a field in {args.input}')

        with torch.no_grad():
            main(csv_reader, csv_writer, args.deid_field, model, tokenizer)