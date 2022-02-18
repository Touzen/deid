import argparse
import os
from typing import List, Tuple

import torch
from tqdm import tqdm
from transformers import BertForTokenClassification, BertTokenizerFast
from spacy.lang.sv import Swedish

import sgml

SPECIAL_TOKENS = {'[SEP]', '[CLS]', '[PAD]', '[UNK]', '[MASK]'}


def classify_bert_ner(model: BertForTokenClassification,
                      tokenizer: BertTokenizerFast,
                      sentences: List[str]) -> Tuple[List[List[str]], List[List[str]]]:
    inputs = tokenizer(sentences, return_tensors='pt', padding=True, truncation=True, max_length=512)['input_ids']
    tokens = [[tokenizer.decode(token_id) for token_id in token_ids]
              for token_ids in inputs]

    inputs = inputs.to('cuda:0')
    outputs = model(inputs).logits
    predictions = torch.argmax(outputs, dim=2)
    labels = [[model.config.id2label[int(prediction)] for token, prediction in zip(token_list, prediction_list)
               if token not in SPECIAL_TOKENS]
              for token_list, prediction_list in zip(tokens, predictions)]

    filtered_tokens = [[token for token in token_list if token not in SPECIAL_TOKENS]
                       for token_list in tokens]

    return filtered_tokens, labels


def read_batches(file_location, batch_size=64):
    nlp = Swedish()
    nlp.add_pipe('sentencizer')

    length = sum(1 for _ in open(file_location, 'r', encoding='utf-8'))

    batch = []
    for line in tqdm(open(file_location, 'r', encoding='utf-8'), total=length):
        sentences = list(nlp(line.strip()).sents)
        for sentence in sentences:
            batch.append(str(sentence).strip())
            if len(batch) > batch_size:
                yield batch
                batch = []
    if len(batch) > 0:
        yield batch


def main(model, tokenizer, file_location, out_location):
    sgml_data = []
    for batch in read_batches(file_location):
        X_test, y_pred = classify_bert_ner(model, tokenizer, batch)

        sgml_data += sgml.get_sgml(X_test, y_pred, include_tags=True)

    with open(out_location, 'w') as f:
        f.write('\n'.join(sgml_data))


if __name__ == '__main__':
    torch.cuda.set_device(0)

    parser = argparse.ArgumentParser()
    parser.add_argument('--model', dest='model_location', type=str, required=True)
    parser.add_argument('--tokenizer', dest='tokenizer_location', type=str, required=False)
    parser.add_argument('--input', dest='file_location', type=str, required=True)
    parser.add_argument('--output', dest='output_location', type=str, required=False)

    args = parser.parse_args()

    tokenizer_location = args.tokenizer_location or args.model_location
    lower_case = all(line.lower() == line for line in open(os.path.join(tokenizer_location, 'vocab.txt'))
                     if line.strip() not in SPECIAL_TOKENS)
    tokenizer = BertTokenizerFast.from_pretrained(tokenizer_location, strip_accents=False, do_lower_case=lower_case)

    model = BertForTokenClassification.from_pretrained(args.model_location)
    model.to('cuda:0')

    with torch.no_grad():
        main(model, tokenizer, args.file_location, args.output_location or args.file_location + '.out')
