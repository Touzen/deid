# deid

This repository contatains a deidentification system based on BERT NER models. The system has support for plain text files, conll files and csv files.

You can either run the code directly on your computer or create a docker image containing the code and its dependencies.

## Installation

Run the `install.sh` script.

## Instructions for deidentifying

These instructions assume that you are in an environment with the necessary dependencies installed. If this does not describe your setup, please follow the instructions in the end of this README.

There are three different scripts depending on what type of data you are working with. After running the script to detect PII, there is another script to replace the sensitive data. But first, we will describe how to run the taggers.

### Plain text files

    python deid.py --model MODEL_LOCATION --input INPUT_LOCATION --out OUTPUT_LOCATION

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
