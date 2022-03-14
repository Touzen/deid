from argparse import ArgumentParser


def process_line(line):
    tag = 'O'

    for word in line.strip().split():
        if word[:7] == '_START_':
            tag = word[7:]
        elif word[:5] == '_END_':
            tag = 'O'
        else:
            yield word, tag


def main(input_location, output_location):
    with open(input_location, 'r') as i, open(output_location, 'w') as o:
        for line in i:
            for word, tag in process_line(line):
                o.write(f'{word}\t{tag}\n')
            o.write('\n')


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('--input', dest='input_location', required=True)
    parser.add_argument('--output', dest='output_location', required=False)

    args = parser.parse_args()

    main(args.input_location, args.output_location or args.input_location + '.conll')
