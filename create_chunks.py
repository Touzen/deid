import argparse
import csv
import hashlib
import os

from spacy.lang.sv import Swedish
from transformers import AutoTokenizer


def chunk_text(text, tokenizer, sentencizer, max_length):
    if len(tokenizer.tokenize(text)) < max_length:
        return [text]

    sentences = list(sentencizer(text.strip()).sents)

    chunks = []

    chunk = []
    chunk_length = 0
    for sentence in sentences:
        s_text = str(sentence).strip()
        length = len(tokenizer.tokenize(s_text))

        if length > max_length:
            with open('error.log', 'a' if os.path.exists('error.log') else 'w') as f:
                f.write(s_text + '\n')
            return ['[UNK]']
            #raise ValueError(f'Unreasonably long sentence: {s_text}')

        if chunk_length + length > max_length:
            chunks.append(' '.join(chunk))
            chunk = []
            chunk_length = 0

        chunk.append(s_text)
        chunk_length += length

    if len(chunk) > 0:
        chunks.append(' '.join(chunk))

    return chunks


def main(file_location, output_location, chunk_field, model_name, max_length, hash_chunk):
    if hash_chunk:
        raise NotImplementedError('So far we can only truncate.')

    sentencizer = Swedish()
    sentencizer.add_pipe('sentencizer')

    tokenizer = AutoTokenizer.from_pretrained(model_name)

    csv_reader = csv.DictReader(open(file_location, 'r'))

    new_header = csv_reader.fieldnames + ['hash', 'idx']
    csv_writer = csv.DictWriter(open(output_location, 'w'), new_header)
    csv_writer.writeheader()

    for row in csv_reader:
        text = row[chunk_field]
        hash = hashlib.sha256(text.encode('utf-8')).hexdigest()

        chunks = chunk_text(text, tokenizer, sentencizer, max_length)
        for idx, chunk in enumerate(chunks):
            new_row = {'hash': hash, 'idx': idx, **row, chunk_field: chunk}
            csv_writer.writerow(new_row)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', dest='model_location', type=str, required=True)
    parser.add_argument('--input', dest='file_location', type=str, required=True)
    parser.add_argument('--output', dest='output_location', type=str, required=False)
    parser.add_argument('--chunk-field', dest='chunk_field', type=str, required=True)
    parser.add_argument('--max-length', dest='max_length', type=int, required=False, default=510)
    parser.add_argument('--hash-chunk', dest='hash_chunk', type=bool, required=False)

    args = parser.parse_args()

    output_location = args.output_location or f'{args.file_location}.chunked'

    main(args.file_location, output_location, args.chunk_field, args.model_location, args.max_length, args.hash_chunk)
