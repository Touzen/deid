from dateutil.parser import parse
import datetime as dt
import re
import os
import random

base_dir = os.path.dirname(__file__) + '/'
verbosity = 0  # For debugging purposes

d = {
    'Y': r'(20|1[0-9])[0-9]{2}',  # OBS! 1000-talet och framåt
    'y': r'([0-9]{2})',
    'M': r'(0[0-9]|1[0-2])',
    'm': r'(0?[0-9]|1[0-2])',
    'D': r'([0-2][0-9]|3[0-1])',
    'd': r'([0-2]?[0-9]|3[0-1])',
}

date_expressions = {
    '%Y%m%d': d['Y'] + d['M'] + d['D'],
    '%y%m%d': d['y'] + d['M'] + d['D'],
    '%Y-%m-%d': d['Y'] + r' *- *' + d['M'] + r' *- *' + d['D'],
    '%y-%m-%d': d['y'] + r' *- *' + d['M'] + r' *- *' + d['D'],
    '%Y.%m.%d': d['Y'] + r'\.' + d['m'] + r'\.' + d['d'],
    '%y.%m.%d': d['y'] + r'\.' + d['m'] + r'\.' + d['d'],
    '%Y/%m %d': d['Y'] + r'/' + d['m'] + r' ' + d['d'],
    '%y/%m %d': d['y'] + r'/' + d['m'] + r' ' + d['d'],
    '%Y.%-m.%-D': d['Y'] + r'\.' + d['M'] + r'\.' + d['D'],
    '%y.%-m.%-D': d['y'] + r'\.' + d['M'] + r'\.' + d['D'],
    '%Y %-m %-D': d['Y'] + r' +' + d['M'] + r' +' + d['D'],
    '%y %-m %-D': d['y'] + r' +' + d['M'] + r' +' + d['D'],
    '%d%m%Y': d['d'] + d['m'] + d['Y'],
    '%d%m%y': d['d'] + d['m'] + d['y'],
    '%d-%m%--%Y': d['d'] + '-' + d['m'] + '-' + d['Y'],
    '%d-%m%--%y': d['d'] + '-' + d['m'] + '-' + d['y'],
    '%d.%m%.%Y': d['d'] + r'\.' + d['m'] + r'\.' + d['Y'],
    '%d.%m%.%y': d['d'] + r'\.' + d['m'] + r'\.' + d['y'],
    '%d/%m%--%Y': d['d'] + r'/' + d['m'] + r'-' + d['Y'],
    '%d/%m%--%y': d['d'] + r'/' + d['m'] + r'-' + d['y'],  # TODO: Verkar krångla
    '%d/%m%/%Y': d['d'] + r'/' + d['m'] + r'/' + d['Y'],
    '%d/%m%/%y': d['d'] + r'/' + d['m'] + r'/' + d['y'],
    '%d/%m% -%Y': d['d'] + r'/' + d['m'] + r' *-' + d['Y'],
    '%d/%m% -%y': d['d'] + r'/' + d['m'] + r' *-' + d['y'],
    '%Y?%-m?%-D': d['Y'] + r'.' + d['M'] + r'.' + d['D'],
    '%y?%-m?%-D': d['y'] + r'.' + d['M'] + r'.' + d['D'],

}


class Pseudonymizer:
    def __init__(self, seed: int = 5, consistent: bool = True):
        if seed != 0:
            random.seed(seed)
        else:
            random.seed()
        self.salt = str(random.randint(0, 50))
        self.day_diff = random.choice([-7 * i for i in range(20)])
        self.consistent = consistent
        self.word_lists = self.get_word_lists()

    @staticmethod
    def get_word_lists() -> dict:
        lexicons = {}
        #print('!!', os.walk(base_dir + './pseudo_lexicons'))
        for subdir, dirs, files in os.walk(base_dir + './pseudo_lexicons'):
            #print("filer")
            #print(files)
            dirs.sort()
            for file in sorted(files):
                # print('\t', file)
                if not re.match(r'^\.', file):
                    phi_label = re.sub(r'.*/pseudo_lexicons/([^/]+)(/.*)?', r'\1', subdir)
                    sub_phi_label = re.sub(r'([0-9][a-z]?_)?(.*)(\.txt)', r'\2', file)
                    if phi_label not in lexicons:
                        lexicons[phi_label] = {}
                    with open(os.path.join(subdir, file), 'r') as f:
                        lexicons[phi_label].update({sub_phi_label: set(line.strip().lower() for line in f.readlines())})
        return lexicons

    def pseudonymize_by_label(self, entity, label):
        #print(entity+" "+label)
        new_entity = entity
        if re.match(r'[^\wåäö]+', entity, flags=re.IGNORECASE):
            return entity

        elif 'date' in label.lower():
        	# fixat för att inte crasha/HD
            try:
               new_entity = self.change_date(entity)
            except:
               new_entity = entity
        elif 'century' in label.lower():
        	# på 40-talet blir på 40-talet
               new_entity = entity
        elif 'phone_number' in label.lower():
            new_entity = Pseudonymizer.change_phone_number(entity)
        elif 'age' in label.lower():
            new_entity = Pseudonymizer.change_age(entity)
        elif 'personal_number' in label.lower():
            new_entity = '191212-1212'
        else:
            fallback_wordlist = ''
            if 'first_name' in label.lower():
                fallback_wordlist = 'a_unisex_names'
                default = 'Hen'
            #elif 'first_name' in label.lower():
            #    fallback_wordlist = 'first_names'
            elif ('last_name' or 'per') in label.lower():
                fallback_wordlist = 'last_names'
                default = 'Hen'
            elif 'unit' in label.lower():
                default = 'en vårdenhet'
            else:
                default = entity

            if entity == new_entity:
 #               #print("entity == new_entity+ :"+entity)
                if ('name' or 'per') in label.lower():
                    #print(unisex_names)
                    #print("label: "+label)
                    new_entity = self.change_entity_by_lexicon(entity, label + 's', fallback_wordlist)
                elif 'loc' in label.lower():
                    new_entity = self.change_location(entity)
                    # Här ska inte Stockholm, Skåne och Göteborg etc bytas ut.
                    #if entity == new_entity:
                     #   new_entity = use_vectors(entity)
                     #   print("Vector location: "+new_entity)
                elif 'unit' in label.lower():
                    new_entity = self.change_health_care_unit(entity)
                if entity == new_entity:
                    return default


            new_entity = new_entity.title() if entity.istitle() else new_entity.upper() if entity.isupper() else new_entity
            #print(entity + '->' + new_entity)
            return new_entity
        return new_entity

    def change_location(self, entity):
        safe_values = self.word_lists['locations']['irreplacables']

        for token in entity.split():
            if token.lower() in safe_values:
                return token

        if re.match('.*(vägen|gatan)( [0-9]+)', entity):
            new_entity = self.change_entity_by_lexicon(entity, 'locations', 'stockholm_streets')
            return new_entity + ' ' + str(random.randint(1, 200))
        else:
            new_entity = self.change_entity_by_lexicon(entity, 'locations')
            return new_entity

    def find_appropriate_word_list(self, entity, phi_label):
        #print("find_appropriate_word_list entity phi_label: "+entity+" "+phi_label)
        # ändrade ordningen på first name ordslistorna så att unisex namnen kom först i listan =A
        #unisex_names blev a_unisex_names för att kunna byta ut unisexnamn mot unisexnamn.
        entity_sub_phi_label = ''
        genitive = False
        phi_label = phi_label.lower()
        for sub_phi_label in self.word_lists[phi_label]:
            word_list = self.word_lists[phi_label][sub_phi_label]
            if entity.lower() in word_list:
                entity_sub_phi_label = sub_phi_label
                return entity_sub_phi_label, genitive
            elif entity.lower().rstrip('s') in word_list:
                entity_sub_phi_label = sub_phi_label
                genitive = True
                return entity_sub_phi_label, genitive
        return entity_sub_phi_label, genitive

    def change_entity_by_vector(self, entity, model):
        if self.consistent:
            random.seed(self.salt)

        if len(entity.split()) > 1:
            entity = entity.split()[0]

        new_entity = model.most_similar(positive=[entity], topn=1)
        new_entity = random.choice(new_entity)[0]
        return new_entity

    def change_entity_by_lexicon(self, entity, phi_label, backup_word_list=''):
        #print("Change entity, phi_label : "+entity+" "+phi_label)
        entity_sub_phi_label, genitive = self.find_appropriate_word_list(entity, phi_label)

        if entity_sub_phi_label != '':
            #print(entity, entity_sub_phi_label)
            new_entity = self.generate_new_phi(phi_label, entity_sub_phi_label, entity, genitive=genitive)
            return new_entity
        else:
            for i in range(1, len(entity.split())):
                entity_part = ' '.join(entity[0:len(entity.split()) - i])
                entity_sub_phi_label, genitive = self.find_appropriate_word_list(entity_part, phi_label)
                if entity_sub_phi_label != '':
                    entity_part = self.generate_new_phi(phi_label, entity_sub_phi_label, entity_part, genitive=genitive)
                    return entity_part

            if backup_word_list:
                new_entity = self.generate_new_phi(phi_label, backup_word_list, entity, genitive=entity[-1] == 's')
                return new_entity
            else:
                return entity

    def generate_hashed_seed(self, temp: str) -> object:
        temp = re.sub(r'[\-h]|s$', '', temp)
        temp = re.sub('[ck]+', 'k', temp)
        temp = re.sub(r'[eé]', 'e', temp)
        temp = re.sub('v', 'f', temp)
        return abs(hash(temp.lower() + self.salt)) % (10 ** 8)

    def generate_new_phi(self, phi_label, entity_sub_phi_label, phi, genitive: bool = False):
        if self.consistent:
            random.seed(self.generate_hashed_seed(phi))

        phi_label = phi_label.lower()
        word_list = self.word_lists[phi_label][entity_sub_phi_label]
        new_phi = random.choice(tuple(word_list))
        new_phi += 's' if genitive and new_phi[-1] != 's' else ''

        if new_phi != phi:
            salt = 1
            max_iteration = 10
            while (phi.lower() == new_phi.lower()) and salt < max_iteration:
                new_phi = random.choice(tuple(word_list))
                new_phi = 's' if genitive and new_phi[-1] != 's' else ''
                salt += 1
        return new_phi

    @staticmethod
    def change_phone_number(entity):
        try:
            split_number = re.findall(r'((\+46|0)[1-9][0-9]?-?)?([0-9 ]+)', entity)[0]
        except:
            print(entity)
            raise BaseException(entity)
        if split_number:
            area_code = split_number[0]
            dir_number = split_number[-1]
            for number in set(dir_number):
                if number != ' ':
                    diff = str(random.randrange(9))
                    dir_number = re.sub(number, diff, dir_number)
            new_number = area_code + dir_number
            return new_number
        else:
            return entity

    @staticmethod
    def change_age(age):
        for year in re.findall(r'[0-9]+', age):
            diff = random.choice([-1,-2,-3,+1,+2,+3])
            age = re.sub(year, str(int(year) + diff), age)
        return age

    def change_date(self, entity):
        if re.match(r'(20|1[0-9])[0-9]{2}$', entity):
            return entity  # TODO: Take last full date and use that to figure out potential shift in year - or do shift for 2020-06-15
        elif re.match(r'([0-9]{1,2} )?[a-zåäö]+( [0-9]{2,4})?', entity):
            new_date = self.convert_from_written_date(entity)  # TODO: Renaming - reverse
            new_date = self.change_by_expression(new_date)
            new_date = self.convert_to_written_date(new_date)
            return new_date
        else:
            new_date = self.change_by_expression(entity)
            #print(new_date)
            if new_date == entity:
                for number in entity:
                    if number.isdigit() and int(number) > 1:
                        new_number = str(random.randint(1, int(number)))
                        new_date = re.sub(number, new_number, new_date)
            return new_date

    def change_by_expression(self, date):
        new_date = date
        #if "talet" in date:
        #    print("TALET "+str(date))
        #    return date
        if len(date) < 6:  # TODO: Other way to check if year is missing
            new_date += date + '-20'
        for expression in date_expressions:
            full_expression = r'^[^\wåäö]*' + date_expressions[expression] + r'[^\wåäö]*'

            if re.match(full_expression, new_date):
                year_first = re.match(r'^%y', expression, flags=re.IGNORECASE) is not None
                new_date = parse(date, yearfirst=year_first)
                new_date = new_date + dt.timedelta(days=self.day_diff)
                new_date = new_date.strftime(expression)

                if len(date) < 6:  # TODO: Other way to check if year is missing
                    new_date = new_date.replace('-20', '')
                return new_date
        return date

    def get_month_list(self):
        return ['jan', 'feb', 'mar', 'apr', 'maj', 'jun', 'jul', 'aug', 'sep', 'okt', 'nov', 'dec']

    def convert_from_written_date(self, date):
        for potential_month in re.findall(r'[a-zåäö]+', date, re.IGNORECASE):
            for i, month in enumerate(self.get_month_list()):
                if month in date:
                    converted_month = '0' + str(i + 1) if i < 10 else str(i + 1)
                    date = re.sub(potential_month, converted_month, date)
                    date = re.sub(r'[\W]+', '-', date)
        return date

    def convert_to_written_date(self, date):
        months = self.get_month_list()
        new_date = date.split('-')
        if len(new_date) > 1:
            month = new_date[1]  # TODO: Consider fixing, creates errors for january 2020 et cetera? Use strftime info?
            month_index = int(new_date[1].lstrip('0')) - 1
            #print("CONVERTED")
            #print("months: "+str(months))
            #print("month_index: "+str(month_index))
            if month_index <= len(months):
                converted_month = months[month_index]
                date = re.sub(r'([0-9]{1,2})-*' + month + r'-([0-9]{2,4})', r'\1 ' + converted_month + r' \2', date)
        return date

    def change_health_care_unit(self, entity):
        new_entity = self.change_entity_by_lexicon(entity, 'health_care_units')
        if new_entity == entity:
            new_entity = self.change_entity_by_lexicon(entity, 'locations')
        return new_entity


if __name__ == '__main__':
    ps = Pseudonymizer()
    print("ORIGIN: "+'20 dec')
    name = ps.pseudonymize_by_label('20 dec', 'date_part')
    print(name)
    print("ORIGIN: "+'20 dec 2019 - 22 dec 2019')
    name = ps.pseudonymize_by_label('20 dec 2019 - 22 dec 2019', 'full_date')
    print(name)
    print("ORIGIN: "+'3/3-4/3')
    name = ps.pseudonymize_by_label('3/3-4/3', 'date_part')
    print(name)
    #print("ORIGIN: "+'1940-talet')
    #name = ps.pseudonymize_by_label('1940-talet', 'century')
    #print(name)
    print("ORIGIN: "+'7 april 2020')
    name = ps.pseudonymize_by_label('7 april 2020', 'full_date')
    print(name)
    print("ORIGIN: "+'20130310-20140323')
    name = ps.pseudonymize_by_label('20130310-20140323', 'full_date')
    print(name)
    print("ORIGIN: "+'Stockholm')
    name = ps.pseudonymize_by_label('Stockholm', 'location')
    print(name)
    print("ORIGIN: "+'Anna')
    for number in range(10):
        name = ps.pseudonymize_by_label('Anna', 'first_name')
        print(name)
    print("ORIGIN: "+'Johansson')
    for number in range(10):
    	name = ps.pseudonymize_by_label('Johansson', 'last_name')
    	print(name)    
    
