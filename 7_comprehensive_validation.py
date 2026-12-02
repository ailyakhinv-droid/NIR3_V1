import sys
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score
from mlxtend.frequent_patterns import apriori, association_rules
import os
import time
import matplotlib.pyplot as plt
import warnings

# Отключаем предупреждения sklearn для красивого вывода
warnings.filterwarnings('ignore')


def get_fallback_business(area_tag, jk_class_tag, df_train):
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
    print("=" * 80)
    print(" КОМПЛЕКСНАЯ ВАЛИДАЦИЯ: МОНТЕ-КАРЛО (100 ЦИКЛОВ) + АНАЛИЗ МЕТРИК")
    print("=" * 80)

    file_path = 'data/vkr_market_data_250.xlsx'
    if not os.path.exists(file_path):
        print("❌ Ошибка: Файл рынка не найден.")
        return

    df = pd.read_excel(file_path)

    iterations = 100  # 100 циклов рандомизации для статистической выборки
    hit_rates = []

    last_y_true = []
    last_y_pred = []
    last_results_table = []

    continuous_and_id = ['ID_Помещения', 'Название_ЖК', 'Площадь_м2', 'Высота_м', 'Витринный_фронт_м', 'Мощность_кВт']

    start_time = time.time()
    print(f"Запуск {iterations} циклов Монте-Карло...")

    for i in range(iterations):
        df_train, df_test = train_test_split(df, test_size=0.2, random_state=i)

        df_train_ml = df_train.drop(columns=[c for c in continuous_and_id if c in df_train.columns])
        df_encoded = pd.get_dummies(df_train_ml).astype(bool)

        frequent_itemsets = apriori(df_encoded, min_support=0.03, use_colnames=True, max_len=4)
        rules = association_rules(frequent_itemsets, metric="confidence", min_threshold=0.4)

        rules_filtered = rules[
            rules['consequents'].apply(lambda x: len(x) == 1 and list(x)[0].startswith('Бизнес_'))].copy()

        formatted_rules = []
        for _, row in rules_filtered.iterrows():
            formatted_rules.append({
                'Условия': set(row['antecedents']),
                'Бизнес': list(row['consequents'])[0].replace('Бизнес_', ''),
                'Lift': row['lift']
            })
        formatted_rules = sorted(formatted_rules, key=lambda x: x['Lift'], reverse=True)

        hits = 0
        y_true_iter = []
        y_pred_iter = []
        iter_table = []

        for _, row in df_test.iterrows():
            actual = row['Бизнес']
            tags = set([f"Класс_ЖК_{row['Класс_ЖК']}", f"Этаж_{row['Этаж']}",
                        f"Площадь_{row['Площадь']}", f"Высота_{row['Высота']}",
                        f"Вход_{row['Вход']}", f"Витрины_{row['Витрины']}"])
            if 'Второй_вход' in row:
                tags.add(f"Второй_вход_{row['Второй_вход']}")
            if 'Мощность' in row:
                tags.add(f"Мощность_{row['Мощность']}")
            if 'Витринный_фронт' in row:
                tags.add(f"Витринный_фронт_{row['Витринный_фронт']}")

            matches = [r for r in formatted_rules if r['Условия'].issubset(tags)]
            pred = matches[0]['Бизнес'] if matches else get_fallback_business(f"Площадь_{row['Площадь']}",
                                                                              f"Класс_ЖК_{row['Класс_ЖК']}", df_train)

            if actual == pred:
                hits += 1

            y_true_iter.append(actual)
            y_pred_iter.append(pred)

            if i == iterations - 1:
                iter_table.append({'ID': row['ID_Помещения'], 'Реальность': actual, 'Прогноз': pred,
                                   'Совпадение': '✅ ДА' if actual == pred else '❌ НЕТ'})

        hit_rates.append(hits / len(df_test))

        if i == iterations - 1:
            last_y_true = y_true_iter
            last_y_pred = y_pred_iter
            last_results_table = iter_table

        if (i + 1) % 25 == 0:
            print(f"✅ Пройдено {i + 1}/{iterations} итераций...")

    mean_hr = np.mean(hit_rates)
    std_dev = np.std(hit_rates)
    outliers = sum(1 for hr in hit_rates if abs(hr - mean_hr) > 2 * std_dev)
    total_time = time.time() - start_time

    print("\n" + "=" * 80)
    print(" РЕЗУЛЬТАТЫ СТРЕСС-ТЕСТИРОВАНИЯ МОНТЕ-КАРЛО")
    print("=" * 80)
    print(f"Средний Hit Rate (Матожидание точности): {mean_hr:.1%}")
    print(f"Стандартное отклонение (Волатильность): {std_dev:.1%}")
    print(f"Выбросы за пределами 2-х сигм (2σ): {outliers} шт.")
    print(f"Время выполнения эксперимента: {total_time:.2f} сек.")
    print("=" * 80)

    # Сохранение результатов
    os.makedirs('output', exist_ok=True)
    pd.DataFrame(last_results_table).to_excel('output/comprehensive_validation_last_iter.xlsx', index=False)
    print("Таблица последней итерации сохранена: output/comprehensive_validation_last_iter.xlsx")


if __name__ == "__main__":
    main()
