# deid

This repository contains a deidentification system based on BERT NER models. The system has support for plain text files, conll files and csv files.

For plain text files, the model is complemented by rules (regular expressions) for Swedish personal identity numbers, dates, phone numbers and e-mail addresses, so that these are found even when the model misses them.

You can either run the code directly on your computer or create a docker image containing the code and its dependencies.

## Installation

Run the `install.sh` script.

## Quick start

These examples use the model [SweBERT-NER](https://huggingface.co/dalianis/SweBERT-NER). It can be used from a local directory or directly from the Hugging Face Hub. To keep a local copy in the directory `model/`, run:

    hf download dalianis/SweBERT-NER --local-dir model

### Tag a text file

    python deid.py --model model/ --input data/HB-deid-klin.txt --output data/HB-deid-klin-tagged.txt

Tags `data/HB-deid-klin.txt` with the model in `model/` and the rules, and writes the result to `data/HB-deid-klin-tagged.txt`. In the output, every entity is wrapped in a tag named after its label, e.g. `<First_Name>Anna</First_Name>`. The tokenizer is read from the same directory, since SweBERT-NER includes its tokenizer files.

### Tag a single text

    python deid.py --model model/ --text "Anna Svensson, 800101-1234, på Floragatan 14, 114 28 Stockholm, tel 08-23 45 67 ringde den 5 juli."

Tags the text given on the command line and prints the result in the terminal. No input or output file is needed, so this is a quick way to try the model. Names and places are found by the model. The personal identity number `800101-1234`, the phone number `08-23 45 67` and the date `5 juli` are also found by the rules.

If the text contains `!`, put it in single quotes (`'...'`). Otherwise zsh and bash treat `!` as a history command.

### Use the model directly from the Hugging Face Hub

    python deid.py --model dalianis/SweBERT-NER --text "Anna Svensson, 800101-1234, på Floragatan 14, 114 28 Stockholm, tel 08-23 45 67 ringde den 5 juli."

The same as above, but the model is given as a Hub ID instead of a directory. The first run downloads the model (about 500 MB) to the Hugging Face cache, `~/.cache/huggingface/hub`, and later runs use the cached copy. The label names are read from the model's `config.json`, which has the same labels in the same order as `unique_tags.json`. `--input` and `--output` work the same way with a Hub ID.

After the first download, you can make sure that no request is sent to the Hub, for example when working with patient data:

    HF_HUB_OFFLINE=1 python deid.py --model dalianis/SweBERT-NER --text "..."

### Replace the sensitive data

    python replace.py --input data/HB-deid-klin-tagged.txt --output data/HB-deid-klin-pseudo.txt --strategy pseudo

Reads the tagged file from the first example and replaces every entity with a pseudonym of the same class, e.g. another first name of the same gender, a date moved back in time or a made-up e-mail address (see [Pseudonyms](#pseudonyms)). Labels without a pseudonym class, such as `Organisation`, `Website` and `Nationality`, are left unchanged. Use `--strategy mask` to replace all entities with X's, or `--strategy tag` to replace them with their label.

## Instructions for deidentifying

These instructions assume that you are in an environment with the necessary dependencies installed. If this does not describe your setup, please follow the instructions in the end of this README.

There are three different scripts depending on what type of data you are working with. After running the script to detect PII, there is another script to replace the sensitive data. But first, we will describe how to run the taggers.

### Plain text files

    python deid.py --model MODEL_LOCATION --input INPUT_LOCATION [--output OUTPUT_LOCATION] [--tokenizer TOKENIZER_LOCATION]
    python deid.py --model MODEL_LOCATION --text TEXT [--tokenizer TOKENIZER_LOCATION]

| Option | Default | Description |
|---|---|---|
| `--model` | (required) Path to a fine-tuned NER model directory, or a Hugging Face model ID such as [`dalianis/SweBERT-NER`](https://huggingface.co/dalianis/SweBERT-NER). | Directory or Hub ID of the fine-tuned NER model. |
| `--input` | (required unless `--text` is given) | Text file to deidentify (UTF-8). |
| `--text TEXT` | | Tag `TEXT` with the model and the rules and print the result. No input or output file is used. |
| `--output` | `INPUT_LOCATION.out` | Where to write the tagged text. |
| `--tokenizer` | the model (`--model`) | Tokenizer of the base model, the same one used in training. Text is not lowercased. Only needed if the model has no tokenizer files of its own. |
| `--sentencize` | off | Split each line into sentences with spaCy and tag every sentence separately, writing one sentence per line. Without this flag, the whole file is tagged as one text, so a sentence can continue across a line break. |
| `--batch_size` | `16` | Number of text chunks sent to the model at a time. |
| `--lines` | counted | Number of lines in the input. Only used for the progress bar. |
| `--date_tag` | `auto` | Label used by the date rule (see below). |
| `--pnr_tag` | `auto` | Label used by the personal identity number rule. |
| `--phone_tag` | `auto` | Label used by the phone number rule. |
| `--email_tag` | `auto` | Label used by the e-mail rule. |
| `--test_rules TEXT` | | Show what the rules find in `TEXT` and exit. No model is loaded. |

The script runs on a CUDA GPU if available, otherwise on Apple MPS or the CPU.

## Model

The recommended model is [SweBERT-NER](https://huggingface.co/dalianis/SweBERT-NER),
a Swedish NER model fine-tuned from [KB-BERT](https://huggingface.co/KB/bert-base-swedish-cased).
It is downloaded automatically from the Hugging Face Hub the first time you run:

    python your_script.py --model dalianis/SweBERT-NER

#### Model files

The label names are read from `unique_tags.json` in the model directory, a JSON list of the labels in the same order as in training. If that file is missing, the labels in the model's `config.json` are used. The script stops with an error if neither gives real label names (only `LABEL_0`, `LABEL_1`, ...) or if the number of labels does not match the model.

Words are tagged with the label of their first subtoken. Long sentences are split into chunks of at most 60 words so that they fit in 128 subtokens. BIO, BIOES and labels without prefixes are supported.

#### Rules

After the model has tagged the text, four rules run on the original text. Each match is tagged as one entity, replacing what the model predicted for those words. If two rules match the same text, the first one in this list wins:

1. **E-mail addresses**, e.g. `anna.svensson@firma.se`, `anna+nyhet@gmail.com`, and rewritten addresses such as `anna(at)firma.se`, `anna [at] firma.se` and `anna(snabel-a)firma.se`.
2. **Personal identity numbers**, with 10 or 12 digits, with `-`, `+`, en dash, space or no separator, e.g. `800101-1234`, `800101+1234`, `19800101-1234` and `800101 - 1234`. Coordination numbers (day 61–91), reserve numbers with a letter (`19800101-T123`) and masked numbers (`800101-XXXX`, `19800101-****`) are also found. Numbers without `-` or `+`, such as `8001011234` or `198001011234`, must have a valid check digit. A number like `0701234569` right after a word such as "tel", "mobil" or "ring" is treated as a phone number.
3. **Dates**:
   - numeric dates such as `2020-07-30` and `20200730`
   - written dates with the day first, e.g. `20 juli 2029`, `5 juli`, `5:e juli`, `20 jul. 2029`, `18 Sept`, `20–22 juli 2029`, `5 maj -45`, `18-sep-29`
   - written dates with the month first, e.g. `sept 18`, `Sept. 18, 2029`, `sept 18–19`, `sept -18`, `sep-18`, `juli 2029`, `September 18th`

   Swedish and English month names and abbreviations are recognized. To avoid false matches, `5 Jan Svensson` is not a date, and neither is a month followed by an amount, such as `i juli 2 veckor` or `Maj 45 år`.
4. **Swedish phone numbers**, e.g. `08-668 30 04`, `08 - 668 30 04`, `08/668 30 04`, `(08) 668 30 04`, `010-123 45 67`, `0171-123 45`, `070-123 45 67`, `0701234567`, `+46 8 668 30 04`, `+46 (0)8-668 30 04` and `0046 8 668 30 04`. Times such as `0830-1000` are not matched.

The `--*_tag` options choose the label for each rule:

- `auto` (default) picks a matching label from the model, e.g. `Date_Part` for dates. If the model has no matching label, a fallback name is used: `Epost`, `Personnummer`, `Datum` or `Telefonnummer`.
- `none` turns the rule off.
- Any other value is used as the label name, e.g. `--pnr_tag Personal_Number`.

The script prints which label each rule used and how many matches it found, e.g. `Datumregler: 3 träffar taggade som Date_Part`.

To check what the rules find without loading a model:

    python deid.py --test_rules "Hon kom sept 18, ring 08-668 30 04 eller mejla anna@x.se."

This prints:

    E-post: anna@x.se
    Datum: sept 18
    Telefonnummer: 08-668 30 04

#### Output

The output is the input text with every entity wrapped in a tag named after its label, e.g. `<Datum>sept 18</Datum>`. The characters `&`, `<` and `>` in the text are written as `&amp;`, `&lt;` and `&gt;`. The output file is UTF-8.

#### Known limitations

- Old phone numbers with only four digits after the area code (`0435-1234`) are not matched, because they look like times such as `0730-1600`. To match them, set `PHONE_MIN_SUB = 4` in `deid.py`.
- Short numbers such as 112 and 1177, and foreign phone numbers, are not matched.

### CSV files

    python deid_csv.py --model MODEL_LOCATION --input FILE_LOCATION [--output OUTPUT_LOCATION] --deid-field DEID_FIELD

The `DEID_FIELD` is the column you want to deidentify.

### CoNLL files

    python deid_conll.py --model MODEL_LOCATION --input INPUT_LOCATION --out OUTPUT_LOCATION

This will produce an intermediate file that you can inspect. This format is called ESGML and is a sort of pseudo-SGML format specific to this project. You can convert this back to CoNLL after replacing the sensitive data.

### All formats: replace sensitive data

    python replace.py --input IN_FILE [--output OUT_FILE] [--strategy {mask,tag,pseudo}] [--deid-only DEID_ONLY]

It is important to select a deidentification strategy. `mask` replaces the sensitive entitity with a series of X's, `tag` replaces the entity with its associated class and `pseudo` replaces the entity with a pseudonym of the same class.

By default, the output will be two files: one with the tags produced from the previous step and one without the tags. You can disable this by specifying `--deid-only`.

#### Pseudonyms

The pseudonyms are created in `pseudonymize.py`. The class is decided by the label name. The check is case-insensitive and only requires the label to contain the text in the second column:

| Class | Label contains | Replacement |
|---|---|---|
| Personal identity number | `personal_number`, `personnummer`, `pnr` or `ssn` | The word `Personnummer`. |
| E-mail address | `mail`, `epost`, `e-post` or `e_post` | A made-up address in the same form (see below). |
| Date | `date` or `datum` | The date is moved back in time (see below) and written in the same format. |
| Century | `century` | Unchanged. |
| Phone number | `phone` or `telefon` | Country code and area code are kept. The other digits are replaced with random digits, keeping spaces and dashes. |
| Age | `age` | Each number is changed by 1–3 years up or down. |
| First name | `first_name`, `firstname` or `förnamn` | A first name of the same gender (see below). |
| Other names | `last_name` or `name` | A name from the word lists in `pseudo_lexicons/`. |
| Location | `loc` | A location from `pseudo_lexicons/`. |
| Health care unit | `unit` | A health care unit from `pseudo_lexicons/`. |
| Other labels | | Unchanged. Use `mask` or `tag` if these must be removed. |

All dates in a run are moved back by the same number of whole weeks, between 1 and 20 weeks, so weekdays and the distances between dates are kept. The number of weeks is decided by the seed of `Pseudonymizer` (default 5, which gives 56 days). Seed 0 gives a new random shift on every run.

The date keeps its format. With the default seed:

| Before | After |
|---|---|
| `20 juli` | `25 maj` |
| `5 aug.` | `10 jun.` |
| `sept 18` | `jul 24` |
| `1:a mars` | `5:e januari` |
| `20–22 juli 2029` | `25–27 maj 2029` |
| `2020 07 30` | `2020 06 04` |
| `2011/10/18` | `2011/08/23` |
| `20111018` | `20110823` |
| `den 5 juli kl. 14` | `den 10 maj kl. 14` |

Supported formats include written dates with the day or the month first and Swedish or English month names. Numeric dates such as `20111018`, `111018`, `2011-10-18`, `2011/10/18`, `2020 07 30`, `18/10/2011`, `18.10.2011`, `18/10-11`, `2011-10`, `10/2011` and `18/10` are also supported. If an entity contains several dates, all of them are changed.

Ambiguous dates are read as follows:

- Six digits are read as YYMMDD, and `11-10-18` as YY-MM-DD. `18.10.11` and `18/10-11` are read as day, month, year.
- `sept 18` is read as 18 September. `sep-18` and `sept -18` are read as September 2018.
- Two-digit years up to the current year are read as 20xx, the rest as 19xx.

A year on its own, such as `2029`, is left unchanged. Dates in an unknown format get their digits replaced with random digits.

First names are replaced with a first name of the same gender, e.g. `Anna` → `Karin`, `Erik` → `Johan`, `Annas` → `Karins` and `Anna-Maria` → `Sofia-Elin`. A name is never replaced with itself. The gender of the original name is decided in this order:

1. The first name list in `pseudo_lexicons/` that contains the name. Lists whose file names contain e.g. `female`, `kvinnor` or `flicknamn` count as female names, and `male`, `män` or `pojknamn` as male names. Other lists count as unisex, as do names that are in both a female and a male list.
2. The built-in lists `FEMALE_NAMES`, `MALE_NAMES` and `UNISEX_NAMES` in `pseudonymize.py`.
3. The ending of the name. Names ending in e.g. `-a`, `-ina`, `-ie` or `-grid` count as female, except the male names in `MALE_A_NAMES`, such as `Ola` and `Luca`.

If the gender cannot be decided, the name is replaced with a unisex name. If an entity has several first names, the first one with a known gender decides the gender for all of them. If `pseudo_lexicons/` has no lists for female and male names, the new names are taken from the built-in lists, and a message about this is printed.

E-mail addresses are replaced with made-up addresses of the same form:

| Before | After (example) |
|---|---|
| `anna.svensson@firma.se` | `karin.lindberg@exempelbolaget.se` |
| `a.svensson@region.skane.se` | `m.eriksson@exempelbolaget.se` |
| `anna_svensson85@gmail.com` | `per_berg23@hotmail.com` |
| `info@firma.se` | `info@exempelbolaget.se` |
| `anna(at)firma.se` | `jonas(at)exempelbolaget.se` |

The replacement follows these rules:

- Names are replaced with names from the first and last name lists in `pseudo_lexicons/`, or from built-in lists if there are none. First names keep their gender, as described below. Initials are replaced with letters, and digits with digits. A name is never replaced with itself.
- Role addresses such as `info@` and `kontakt@` keep the part before `@`. The list is `ROLE_ADDRESSES` in `pseudonymize.py`.
- Addresses at common mail services, such as `gmail.com` and `hotmail.se`, get another such service. Other domains are replaced with one of `FAKE_ORG_DOMAINS`, and the same domain always gets the same replacement.
- Rewritten addresses such as `anna(at)firma.se` keep their `(at)`.
- The same address gets the same replacement within a run.

As for names, the replacements differ between runs. To get the same replacements in every run, set the environment variable `PYTHONHASHSEED`, e.g. `PYTHONHASHSEED=0 python replace.py ...`.

### For CoNLL: post-processing

    python post_process_esgml.py --input INPUT_LOCATION [--output OUTPUT_LOCATION]

## Docker

You can transfer the software to a disconnected environment by building a docker container.

### Build the container

    sudo docker build -t deid -f Dockerfile .

This will build a docker container called `deid`. Save it to a file:

    sudo docker save deid | gzip > deid-image.tgz

Once the file has been transferred to your disconnected system, you can load it:

    sudo docker load -i deid-image.tgz

Finally, you can start the container and run the non-docker instructions.

    sudo docker run --gpus all -v /path/to/data:/data -v /path/to/ner-model:/model -it deid bash

`deid.py` reads the tokenizer from the model directory. If the model has no tokenizer files of its own, mount the base model as well and point to it with `--tokenizer`:

    sudo docker run --gpus all -v /path/to/data:/data -v /path/to/ner-model:/model -v /path/to/base-model:/tokenizer -it deid bash
    python deid.py --model /model --tokenizer /tokenizer --input /data/in.txt --output /data/out.txt
