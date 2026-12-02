import sys
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
import pandas as pd
from mlxtend.frequent_patterns import fpgrowth, association_rules
import os
import time


def main():
    print("=" * 70)
    print(" ОБУЧЕНИЕ ML-МОДЕЛИ: АЛГОРИТМ FP-GROWTH")
    print("=" * 70)

    file_path = 'data/vkr_market_data_250.xlsx'
    if not os.path.exists(file_path):
        print("Ошибка: Сначала запустите генератор рынка.")
        return

    df = pd.read_excel(file_path)
    continuous_and_id = ['ID_Помещения', 'Название_ЖК', 'Площадь_м2', 'Высота_м', 'Витринный_фронт_м', 'Мощность_кВт']
    df_train = df.drop(columns=[c for c in continuous_and_id if c in df.columns])
    df_encoded = pd.get_dummies(df_train).astype(bool)

    # === НАЧАЛО ЗАМЕРА ВРЕМЕНИ ===
    start_time = time.time()

    # Используем fpgrowth
    print("Построение FP-Tree и извлечение правил...")
    frequent_itemsets = fpgrowth(df_encoded, min_support=0.03, use_colnames=True, max_len=4)
    rules = association_rules(frequent_itemsets, metric="confidence", min_threshold=0.4)

    # === КОНЕЦ ЗАМЕРА ВРЕМЕНИ ===
    execution_time = time.time() - start_time

    def is_business_consequent(consequent):
        return len(consequent) == 1 and list(consequent)[0].startswith('Бизнес_')

    rules_filtered = rules[rules['consequents'].apply(is_business_consequent)].copy()

    rules_filtered['Условия (Помещение)'] = rules_filtered['antecedents'].apply(lambda x: ' + '.join(list(x)))
    rules_filtered['Прогноз (Бизнес)'] = rules_filtered['consequents'].apply(
        lambda x: list(x)[0].replace('Бизнес_', ''))

    rules_clean = rules_filtered[['Условия (Помещение)', 'Прогноз (Бизнес)', 'support', 'confidence', 'lift']]
    rules_clean = rules_clean.sort_values(by=['confidence', 'lift'], ascending=[False, False])

    os.makedirs('output', exist_ok=True)
    out_rules_path = 'output/fpgrowth_business_rules.xlsx'
    rules_clean.to_excel(out_rules_path, index=False)

    print(f"✅ Алгоритм FP-Growth успешно отработал за {execution_time:.4f} секунд.")
    print(f"✅ Найдено правил: {len(rules_clean)}")
    print(f"✅ База правил сохранена: {out_rules_path}")


if __name__ == "__main__":
    main()
