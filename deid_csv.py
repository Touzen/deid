import argparse
import csv
import hashlib

import datasets
import torch
from spacy.lang.sv import Swedish
from transformers import pipeline, AutoTokenizer
from transformers.pipelines.pt_utils import KeyDataset
from tqdm import tqdm

from common import post_process, convert_to_sgml
from create_chunks import chunk_text

SPECIAL_TOKENS = {'[SEP]', '[CLS]', '[PAD]', '[UNK]', '[MASK]'}

sentencizer = Swedish()
sentencizer.add_pipe('sentencizer')

def make_chunks(batch, tokenizer, deid_field):
    chunks = []
    for row in batch[deid_field]:
        row_chunks = chunk_text(row, tokenizer, sentencizer, 128)
        for chunk in row_chunks:
            chunks.append({
                'chunk': chunk,
                'hash': hashlib.sha256(row.encode('utf-8')).hexdigest(),
            })

    return {'chunks': chunks}


def main(in_file, out_file, deid_field, model_name):
    csv_data = datasets.load_dataset('csv', data_files=in_file)['train']
    keys = [key for key in csv_data.features.keys()]

    if args.deid_field not in keys:
        raise ValueError(f'The field to de-identify {args.deid_field} is not a field in {args.input}')

    csv_writer = csv.DictWriter(open(out_file, 'w'), keys)
    csv_writer.writeheader()

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    chunked = csv_data.map(lambda b: make_chunks(b, tokenizer, deid_field), batched=True, remove_columns=csv_data.column_names)
    hash_to_idx = {hashlib.sha256(r[deid_field].encode('utf-8')).hexdigest(): idx for idx, r in enumerate(csv_data)}

    ner = pipeline('ner', model=model_name, ignore_labels=[], aggregation_strategy='simple', device=0)

    classifications = ner(KeyDataset(chunked['chunks'], 'chunk'))

    current_hash = chunked['chunks'][0]['hash']
    current_sgml = []
    for classification, original in tqdm(zip(classifications, chunked['chunks'])):
        if current_hash != original['hash']:
            idx = hash_to_idx[current_hash]
            csv_writer.writerow({**csv_data[idx], deid_field: ' '.join(current_sgml)})

            current_hash = original['hash']
            current_sgml = []

        post_processed = post_process(classification)
        current_sgml.append(convert_to_sgml(post_processed, original['chunk']))

    idx = hash_to_idx[current_hash]
    csv_writer.writerow({**csv_data[idx], deid_field: ' '.join(current_sgml)})

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', dest='model_location', type=str, required=True)
    parser.add_argument('--input', dest='file_location', type=str, required=True)
    parser.add_argument('--output', dest='output_location', type=str, required=False)
    parser.add_argument('--deid-field', dest='deid_field', type=str, required=True)

    args = parser.parse_args()

    output_location = args.output_location or f'{args.file_location}.deid'

    with torch.no_grad():
        main(args.file_location, output_location, args.deid_field, args.model_location)
