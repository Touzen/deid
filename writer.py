import os
import re

encoding = 'utf-8'


def format_tag(tag):
    if tag == "O":
        return ""
    else:
        return re.sub(r"^.-", r"", tag)

def format_word(X_sentence, y_sentence, previous_tag, i):
    word = X_sentence[i]
    #word = X_sentence[i][word]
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


'''
def get_sgml_sentence(X_sentence, y_sentence):
    previous_tag = ''
    sgml_sentence = ''
    print("HEJ "+X_sentence)
    for j in range(len(X_sentence)):
        word = X_sentence[j]['word']
        tag = format_tag(y_sentence[j])

        if j + 1 < len(X_sentence):
            next_tag = format_tag(y_sentence[j + 1])
        else:
            next_tag = ''

        if word != '$':
            if tag != '':
                if tag != previous_tag:
                    word = '<' + format_tag(tag) + '>' + word
                if tag != next_tag:
                    word += '</' + format_tag(tag) + '>'
            
            if word in [',', '.', '!', '?', ':', ')']:
                sgml_sentence = sgml_sentence[:-1]
            
            if word in ['(']:
                sgml_sentence += word
            else:
                sgml_sentence += word + ' '
            previous_tag = tag
        else:
            sgml_sentence += '\n'
    return sgml_sentence
'''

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


def write_sgml(X, y, output_file: str = 'output/temp.txt', include_tags=True):
    mode = 'w' if not os.path.exists(output_file) else 'a'

    with open(output_file, mode, encoding=encoding) as f_X:
        for i in range(len(X)):
            # TODO: Code repeat from write_terminal
            if include_tags:
                s = get_sgml_sentence(X[i], y[i])
            else:
                zeros = ['O' for _ in y[i]]
                s = get_sgml_sentence(X[i], zeros)
            f_X.write(s + '\n')


def get_sgml(X, y, include_tags=True):
    terminal_output = ""
    for i in range(len(X)):
        if include_tags:
            terminal_output += get_sgml_sentence(X[i], y[i])
        else:
            zeros = ['O' for _ in y[i]]
            terminal_output += get_sgml_sentence(X[i], zeros)

    terminal_output = re.sub('<br/>{2,}', '<br/><br/>', terminal_output)
    terminal_output = re.sub('(<br/>)+$', '', terminal_output)
    return terminal_output



def write_conll(X, y, output_file):
    print('Printing to', output_file)
    with open(output_file, 'w', encoding=encoding) as f:
        for i in range(len(X)):
            for j in range(len(X[i])):
                word = X[i][j]['word']
                if word != '$':
                    tag = y[i][j]
                    f.write(word + ' ' + tag + '\n')

            f.write('\n')
