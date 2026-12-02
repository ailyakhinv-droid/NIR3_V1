import sys
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
import pandas as pd
from mlxtend.frequent_patterns import apriori, association_rules
import os


def main():
    file_path = 'data/vkr_market_data_250.xlsx'
    if not os.path.exists(file_path):
        print("❌ Ошибка: Сначала запустите 1_generate_market_data.py")
        return

    df = pd.read_excel(file_path)

    # Для ассоциативных правил (Apriori) убираем идентификаторы и непрерывные метрические float-поля,
    # оставляя дискретные корзины признаков
    continuous_and_id = ['ID_Помещения', 'Название_ЖК', 'Площадь_м2', 'Высота_м', 'Витринный_фронт_м', 'Мощность_кВт']
    df_train = df.drop(columns=[c for c in continuous_and_id if c in df.columns])

    # One-Hot Encoding дискретных корзин
    df_encoded = pd.get_dummies(df_train).astype(bool)

    # Обучение
    print("🔍 [ШАГ 2] Обучение ML-модели Apriori...")
    frequent_itemsets = apriori(df_encoded, min_support=0.03, use_colnames=True, max_len=4)
    rules = association_rules(frequent_itemsets, metric="confidence", min_threshold=0.4)

    def is_business_consequent(consequent):
        return len(consequent) == 1 and list(consequent)[0].startswith('Бизнес_')

    rules_filtered = rules[rules['consequents'].apply(is_business_consequent)].copy()

    # Очистка
    rules_filtered['Условия (Помещение)'] = rules_filtered['antecedents'].apply(lambda x: ' + '.join(list(x)))
    rules_filtered['Прогноз (Бизнес)'] = rules_filtered['consequents'].apply(
        lambda x: list(x)[0].replace('Бизнес_', ''))

    rules_clean = rules_filtered[['Условия (Помещение)', 'Прогноз (Бизнес)', 'support', 'confidence', 'lift']]
    rules_clean = rules_clean.sort_values(by=['confidence', 'lift'], ascending=[False, False])

    os.makedirs('output', exist_ok=True)
    out_rules_path = 'output/apriori_business_rules.xlsx'
    rules_clean.to_excel(out_rules_path, index=False)
    print(f"✅ [ШАГ 2] База ML-правил обучена и сохранена: {out_rules_path} ({len(rules_clean)} правил)")


if __name__ == "__main__":
    main()
