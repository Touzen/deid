import re

encoding = 'utf-8'


def format_tag(tag):
    if tag == "O":
        return ""
    else:
        return re.sub(r"^.-", r"", tag)


def format_word(X_sentence, y_sentence, previous_tag, i):
    word = X_sentence[i]
    tag = format_tag(y_sentence[i])

    if i + 1 < len(X_sentence):
        next_tag = format_tag(y_sentence[i + 1])
    else:
        next_tag = ""

    if word != "$" and word != '':
        if tag != "":
            if tag != previous_tag:
                word = '<' + tag.title() + '>' + word
            if tag != next_tag:
                word += '</' + tag.title() + '>'
    return word, tag


def get_sgml_sentence(X_sentence, y_sentence):
    previous_tag = ""
    sgml_sentence = ""
    for j in range(len(X_sentence)):
        if X_sentence[j]:
            word, previous_tag = format_word(X_sentence, y_sentence, previous_tag, j)
            if word != '$':
                if word in [',', '.', '!', '?', ':', ')']:
                    sgml_sentence = sgml_sentence[:-1]
                if word.startswith('##'):
                    sgml_sentence = sgml_sentence[:-1]
                    word = word[2:]
                sgml_sentence += word + " "
            else:
                if not re.match(r'\n$', sgml_sentence):
                    sgml_sentence = sgml_sentence.strip()
                    sgml_sentence += '\n'

    return sgml_sentence


def get_sgml(Xs, ys, include_tags=True):
    sgml = []
    for X, y in zip(Xs, ys):
        if include_tags:
            s = get_sgml_sentence(X, y)
        else:
            zeros = ['O' for _ in y]
            s = get_sgml_sentence(X, zeros)
        sgml.append(s)

    return sgml
