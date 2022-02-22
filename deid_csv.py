import argparse
import csv

import datasets
import torch
from tqdm import tqdm
from transformers import pipeline
from transformers.pipelines.pt_utils import KeyDataset

SPECIAL_TOKENS = {'[SEP]', '[CLS]', '[PAD]', '[UNK]', '[MASK]'}


def post_process(classifications):
    merged = []

    for i in range(0, len(classifications)):
        if classifications[i]['word'][:2] != '##' or len(merged) == 0:
            merged.append(classifications[i])
            continue

        previous = merged[-1]
        previous_words = previous['word'].split(' ')
        if len(previous_words) > 1:
            merged[-1]['word'] = ' '.join(previous_words[:-1])
            classifications[i]['word'] = previous_words[-1] + classifications[i]['word'][2:]
            merged.append(classifications[i])
        else:
            merged[-1]['word'] += classifications[i]['word'][2:]
            if merged[-1]['entity_group'] == 'O':
                merged[-1]['entity_group'] = classifications[i]['entity_group']

    return merged


def convert_to_sgml(classification):
    sgml = []
    for c in classification:
        if c['entity_group'] == 'O':
            sgml.append(c['word'])
        else:
            sgml.append(f'<{c["entity_group"]}>{c["word"]}</{c["entity_group"]}>')

    return ' '.join(sgml)


def main(in_file, out_file, deid_field, model_name):
    csv_data = datasets.load_dataset('csv', data_files=in_file)['train']
    keys = [key for key in csv_data.features.keys()]

    if args.deid_field not in keys:
        raise ValueError(f'The field to de-identify {args.deid_field} is not a field in {args.input}')

    csv_writer = csv.DictWriter(open(out_file, 'w'), keys)
    csv_writer.writeheader()

    ner = pipeline('ner', model=model_name, ignore_labels=[], aggregation_strategy='simple')

    dataset = KeyDataset(csv_data, deid_field)
    for classification, original in tqdm(zip(ner(dataset), csv_data)):
        post_processed = post_process(classification)
        sgml = convert_to_sgml(post_processed)
        csv_writer.writerow({**original, deid_field: sgml})


if __name__ == '__main__':
    torch.cuda.set_device(0)

    parser = argparse.ArgumentParser()
    parser.add_argument('--model', dest='model_location', type=str, required=True)
    parser.add_argument('--input', dest='file_location', type=str, required=True)
    parser.add_argument('--output', dest='output_location', type=str, required=False)
    parser.add_argument('--deid-field', dest='deid_field', type=str, required=True)

    args = parser.parse_args()

    output_location = args.output_location or f'{args.file_location}.deid'

    with torch.no_grad():
        main(args.file_location, args.output_location, args.deid_field, args.model_location)
