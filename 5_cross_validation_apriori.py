import sys
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
import pandas as pd
from sklearn.model_selection import train_test_split
from mlxtend.frequent_patterns import apriori, association_rules
import os


def get_fallback_business(area_tag, jk_class_tag, df_train):
    """ Фолбэк, который ищет моду ТОЛЬКО в обучающей выборке (защита от утечки данных) """
    size = area_tag.replace('Площадь_', '')
    jk_class = jk_class_tag.replace('Класс_ЖК_', '')

    subset = df_train[(df_train['Площадь'] == size) & (df_train['Класс_ЖК'] == jk_class)]
    if not subset.empty:
        return subset['Бизнес'].mode()[0]

    subset_size = df_train[df_train['Площадь'] == size]
    if not subset_size.empty:
        return subset_size['Бизнес'].mode()[0]
    return "БКФН (Не классифицировано)"


def main():
    print("=" * 70)
    print(" КРОСС-ВАЛИДАЦИЯ (TRAIN/TEST SPLIT) АЛГОРИТМА APRIORI")
    print("=" * 70)

    file_path = 'data/vkr_market_data_250.xlsx'
    if not os.path.exists(file_path):
        print("❌ Ошибка: Файл рынка не найден. Запустите сначала Шаг 1.")
        return

    df = pd.read_excel(file_path)

    # 1. СПЛИТ ДАННЫХ (80% Обучение / 20% Тест)
    df_train, df_test = train_test_split(df, test_size=0.2, random_state=42)

    print(f"Всего объектов в базе: {len(df)}")
    print(f"Обучающая выборка (Train - 80%): {len(df_train)} лотов")
    print(f"Тестовая выборка (Test - 20%): {len(df_test)} лотов (скрыты от алгоритма)\n")

    # 2. ОБУЧЕНИЕ МОДЕЛИ (Только на 80% данных)
    print("🔍 Обучение ML-модели на Train-выборке...")
    continuous_and_id = ['ID_Помещения', 'Название_ЖК', 'Площадь_м2', 'Высота_м', 'Витринный_фронт_м', 'Мощность_кВт']
    df_train_ml = df_train.drop(columns=[c for c in continuous_and_id if c in df_train.columns])
    df_encoded = pd.get_dummies(df_train_ml).astype(bool)

    frequent_itemsets = apriori(df_encoded, min_support=0.03, use_colnames=True, max_len=4)
    rules = association_rules(frequent_itemsets, metric="confidence", min_threshold=0.4)

    def is_business_consequent(consequent):
        return len(consequent) == 1 and list(consequent)[0].startswith('Бизнес_')

    rules_filtered = rules[rules['consequents'].apply(is_business_consequent)].copy()

    formatted_rules = []
    for _, row in rules_filtered.iterrows():
        conditions = set(row['antecedents'])
        business = list(row['consequents'])[0].replace('Бизнес_', '')
        formatted_rules.append({
            'Условия': conditions,
            'Бизнес': business,
            'Lift': row['lift'],
            'Conf': row['confidence']
        })

    formatted_rules = sorted(formatted_rules, key=lambda x: x['Lift'], reverse=True)

    # 3. ТЕСТИРОВАНИЕ (На скрытых 20%)
    print("🎯 Применение правил к Test-выборке и расчет Hit Rate...")
    hits = 0
    results = []

    for idx, row in df_test.iterrows():
        actual_business = row['Бизнес']

        tags = set()
        tags.add(f"Класс_ЖК_{row['Класс_ЖК']}")
        tags.add(f"Этаж_{row['Этаж']}")
        tags.add(f"Площадь_{row['Площадь']}")
        tags.add(f"Высота_{row['Высота']}")
        tags.add(f"Вход_{row['Вход']}")
        tags.add(f"Витрины_{row['Витрины']}")
        if 'Второй_вход' in row:
            tags.add(f"Второй_вход_{row['Второй_вход']}")
        if 'Мощность' in row:
            tags.add(f"Мощность_{row['Мощность']}")
        if 'Витринный_фронт' in row:
            tags.add(f"Витринный_фронт_{row['Витринный_фронт']}")

        matches = [r for r in formatted_rules if r['Условия'].issubset(tags)]

        if matches:
            predicted_business = matches[0]['Бизнес']
            source = f"ML-Правило (Уверенность {matches[0]['Conf']:.0%})"
        else:
            predicted_business = get_fallback_business(f"Площадь_{row['Площадь']}", f"Класс_ЖК_{row['Класс_ЖК']}", df_train)
            source = "Фолбэк (Статистика)"

        is_hit = (actual_business == predicted_business)
        if is_hit:
            hits += 1

        results.append({
            'ID': row['ID_Помещения'],
            'Реальность': actual_business,
            'Прогноз ML': predicted_business,
            'Совпадение': '✅ ДА' if is_hit else '❌ НЕТ',
            'Основание': source
        })

    # 4. ВЫВОД РЕЗУЛЬТАТОВ
    hit_rate = hits / len(df_test)
    print("=" * 70)
    print("ИТОГИ КРОСС-ВАЛИДАЦИИ:")
    print(f"Успешно предсказано (Hits): {hits} из {len(df_test)}")
    print(f"📊 ТОЧНОСТЬ МОДЕЛИ (Hit Rate): {hit_rate:.1%}")
    print("=" * 70)

    df_res = pd.DataFrame(results)
    out_path = 'output/cross_validation_results.xlsx'
    os.makedirs('output', exist_ok=True)
    df_res.to_excel(out_path, index=False)
    print(f"Подробный отчет по каждому лоту сохранен в: {out_path}\n")


if __name__ == "__main__":
    main()
