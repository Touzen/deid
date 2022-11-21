FROM nvidia/cuda:11.8.0-base-ubuntu20.04

WORKDIR /app

COPY *.py ./
COPY pseudo_lexicons ./pseudo_lexicons
COPY requirements.txt .

VOLUME /data
VOLUME /model

RUN apt-get update
RUN apt-get install -y python3 python3-pip python-is-python3

RUN pip3 install --upgrade pip

ENV DATA_FILENAME=data.txt

RUN pip3 install -r requirements.txt -f https://download.pytorch.org/whl/torch_stable.html
RUN pip3 install -U pip setuptools wheel
RUN pip3 install -U spacy

CMD python deid.py --model ./model --input /data/${DATA_FILENAME} --output /data/deid.txt
