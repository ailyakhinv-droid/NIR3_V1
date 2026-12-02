import sys
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
import pandas as pd
import numpy as np
import math
import os


def calculate_quotas_by_jk(df_train):
    """ Вычисляет динамические лимиты по 75-му перцентилю. """
    if 'Название_ЖК' not in df_train.columns:
        return {}
    jk_ecosystems = df_train.groupby(['Название_ЖК', 'Бизнес']).size().unstack(fill_value=0)
    quotas_raw = jk_ecosystems.quantile(0.75)
    return quotas_raw.apply(math.ceil).to_dict()


def get_fallback_business(area_tag, jk_class_tag, df_train):
    """ ЧИСТЫЙ DATA-DRIVEN ФОЛБЭК: ищет самую частую функцию для данной площади и класса на рынке """
    size = area_tag.replace('Площадь_', '')
    jk_class = jk_class_tag.replace('Класс_ЖК_', '')

    # Фолбэк ищет самое популярное назначение не только по Площади, но и по Классу
    subset = df_train[(df_train['Площадь'] == size) & (df_train['Класс_ЖК'] == jk_class)]

    if not subset.empty:
        return subset['Бизнес'].mode()[0]

    # Если в этой связке (Площадь + Класс) пусто, ищем только по площади
    subset_size = df_train[df_train['Площадь'] == size]
    if not subset_size.empty:
        return subset_size['Бизнес'].mode()[0]

    return "БКФН (Не классифицировано)"


def load_ml_rules_from_excel(rules_path):
    df_rules = pd.read_excel(rules_path)
    rules = []
    for _, row in df_rules.iterrows():
        conditions = set([x.strip() for x in row['Условия (Помещение)'].split('+')])
        rules.append({
            'Условия': conditions,
            'Бизнес': str(row['Прогноз (Бизнес)']).strip(),
            'Conf': float(row['confidence']),
            'Lift': float(row['lift'])
        })
    return sorted(rules, key=lambda x: x['Lift'], reverse=True)


def get_all_matches(tags_set, rules):
    matches = []
    for rule in rules:
        if rule['Условия'].issubset(tags_set):
            matches.append(rule)
    return sorted(matches, key=lambda x: x['Lift'], reverse=True)


def categorize_height(h):
    try:
        h = float(h)
        if h < 3.5:
            return 'Высота_Стандарт'
        elif h <= 4.5:
            return 'Высота_Высокие'
        else:
            return 'Высота_Двусветные'
    except:
        return 'Высота_Не_задано'


def categorize_level(l):
    try:
        l = float(l)
        if l < 1:
            return 'Этаж_Цоколь'
        elif l == 1:
            return 'Этаж_Первый'
        elif l == 2:
            return 'Этаж_Второй'
        else:
            return 'Этаж_Другой'
    except:
        return 'Этаж_Первый'


def main():
    print("=" * 70)
    print(" [ШАГ 3] ПРЕДИКТИВНОЕ НАЗНАЧЕНИЕ ИЗ BIM (БЕЗ ХАРДКОДА)")
    print("=" * 70)

    bim_path = 'vkr_stage3_2_topology_filtered.xlsx'  # Если в папке data, поменяй путь
    train_path = 'data/vkr_market_data_250.xlsx'
    rules_path = 'output/apriori_business_rules.xlsx'

    if not os.path.exists(bim_path):
        bim_path = 'data/vkr_stage3_2_topology_filtered.xlsx'

    df_bim = pd.read_excel(bim_path)
    df_train = pd.read_excel(train_path)
    rules = load_ml_rules_from_excel(rules_path)
    quotas = calculate_quotas_by_jk(df_train)

    # Запрос класса ЖК у пользователя
    print("Выберите класс проектируемого ЖК:")
    print("1 - Комфорт\n2 - Бизнес\n3 - Премиум")
    choice = input("Введите номер (по умолчанию 1): ").strip()
    class_map = {'1': 'Класс_ЖК_Комфорт', '2': 'Класс_ЖК_Бизнес', '3': 'Класс_ЖК_Премиум'}
    jk_class_tag = class_map.get(choice, 'Класс_ЖК_Комфорт')

    # ДИНАМИЧЕСКАЯ ДИСКРЕТИЗАЦИЯ ПЛОЩАДЕЙ
    labels = ['Площадь_Micro', 'Площадь_S', 'Площадь_M', 'Площадь_L', 'Площадь_XL']
    # Разбиваем на 5 квантилей
    df_bim['Класс_Площади'] = pd.qcut(df_bim['Площадь (м2)'], q=5, labels=False, duplicates='drop')
    df_bim['Тег_Площади'] = df_bim['Класс_Площади'].apply(lambda x: labels[x] if pd.notnull(x) else 'Площадь_M')

    df_bim = df_bim.sort_values(by='Площадь (м2)', ascending=False)

    current_counts = {}
    results = []

    for idx, row in df_bim.iterrows():
        tags = set([row['Тег_Площади'], jk_class_tag])

        # Высота и Этаж
        tags.add(categorize_height(row['Высота (м)']))
        tags.add(categorize_level(row['Уровень']))

        # Топология
        if str(row.get('Уличная дверь (3D)', 'Нет')).strip().lower() == 'да':
            tags.add('Вход_Улица')
        else:
            tags.add('Вход_Двор')

        # Витрины
        if str(row.get('Витрины/Окна (3D)', 'Нет')).strip().lower() == 'да':
            tags.add('Витрины_Да')
        else:
            tags.add('Витрины_Нет')

        matches = get_all_matches(tags, rules)

        assigned_business = None
        conf = "-"
        lift = 0.0

        for match in matches:
            candidate = match['Бизнес']
            limit = quotas.get(candidate, 99)

            if current_counts.get(candidate, 0) < limit:
                assigned_business = candidate
                conf = f"{match['Conf']:.0%}"
                lift = match['Lift']
                current_counts[candidate] = current_counts.get(candidate, 0) + 1
                break

                # DATA-DRIVEN ФОЛБЭК: Если строгих ML-правил не нашлось или квоты кончились
        if not assigned_business:
            assigned_business = get_fallback_business(row['Тег_Площади'], jk_class_tag, df_train)
            conf = 'Статистическая мода (Резерв)'
            current_counts[assigned_business] = current_counts.get(assigned_business, 0) + 1

        results.append({
            'Корпус': row['Корпус'],
            'Площадь (м2)': row['Площадь (м2)'],
            'Синтезированные Теги': " + ".join(tags),
            'Прогнозный Бизнес': assigned_business,
            'Уверенность': conf,
            'Lift': lift
        })

    df_results = pd.DataFrame(results)
    out_path = 'output/vkr_stage4_final_assignment.xlsx'
    df_results.to_excel(out_path, index=False)

    print("\n🏢 ИТОГОВЫЙ БАЛАНС ФУНКЦИЙ:")
    print("-" * 40)
    for k, v in current_counts.items():
        print(f" {k:<20}: {v} шт. (Макс: {quotas.get(k, 'Безлимит')})")
    print("-" * 40)


if __name__ == "__main__":
    main()