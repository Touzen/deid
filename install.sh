python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -U pip setuptools wheel
pip install -U spacy
python -m spacy download en_core_web_sm
deactivate
