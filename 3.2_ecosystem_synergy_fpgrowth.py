import sys
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

import os
import math
import pandas as pd
import numpy as np
from mlxtend.frequent_patterns import fpgrowth, association_rules
from mlxtend.preprocessing import TransactionEncoder
import catboost as cb


def extract_ecosystem_synergy_rules(df_market, min_support=0.3, min_lift=1.0):
    """
    Извлекает экосистемные правила со-размещения (Tenant Mix Basket)
    на уровне жилых комплексов / кварталов с помощью FP-Growth.
    """
    # Формируем транзакционную корзину каждого ЖК
    baskets = df_market.groupby('Название_ЖК')['Бизнес'].apply(lambda x: list(set(x))).tolist()
    
    te = TransactionEncoder()
    te_ary = te.fit(baskets).transform(baskets)
    df_baskets = pd.DataFrame(te_ary, columns=te.columns_)

    freq_itemsets = fpgrowth(df_baskets, min_support=min_support, use_colnames=True, max_len=3)
    rules = association_rules(freq_itemsets, metric="lift", min_threshold=min_lift)
    
    # Фильтруем правила с 1 следствием (consequent)
    rules_single = rules[rules['consequents'].apply(lambda x: len(x) == 1)].copy()
    rules_single['Антецедент'] = rules_single['antecedents'].apply(lambda x: ' + '.join(sorted(list(x))))
    rules_single['Следствие'] = rules_single['consequents'].apply(lambda x: list(x)[0])
    
    clean_rules = rules_single[['Антецедент', 'Следствие', 'support', 'confidence', 'lift']].sort_values(
        by=['lift', 'confidence'], ascending=[False, False]
    )
    return clean_rules, df_baskets.columns.tolist()


def build_pairwise_synergy_matrix(rules_df, all_businesses):
    """
    Строит квадратную матрицу парной синергии (Lift) между форматами ритейла.
    """
    matrix = pd.DataFrame(1.0, index=all_businesses, columns=all_businesses)
    for _, row in rules_df.iterrows():
        antecedents = row['Антецедент'].split(' + ')
        if len(antecedents) == 1:
            ant = antecedents[0]
            cons = row['Следствие']
            if ant in all_businesses and cons in all_businesses:
                matrix.loc[ant, cons] = max(matrix.loc[ant, cons], float(row['lift']))
    return matrix


def map_bim_level(level):
    try:
        lvl = float(level)
        if lvl < 1: return 'Цоколь'
        elif lvl == 1: return 'Первый'
        elif lvl == 2: return 'Второй'
        return 'Другой'
    except:
        return 'Первый'


def main():
    print("=" * 80)
    print(" МОДУЛЬ 3.2: ЭКОСИСТЕМНЫЙ СИМБИОЗ (FP-GROWTH) + CATBOOST НА ЛОТАХ BIM")
    print("=" * 80)

    market_path = 'data/vkr_market_data_250.xlsx'
    bim_path = 'data/vkr_stage3_2_topology_filtered.xlsx'

    if not os.path.exists(market_path) or not os.path.exists(bim_path):
        print("Ошибка: Не найдены исходные файлы данных.")
        return

    df_market = pd.read_excel(market_path)
    df_bim = pd.read_excel(bim_path)

    # 1. ИЗВЛЕЧЕНИЕ ПРАВИЛ СОСЕДСТВА ЧЕРЕЗ FP-GROWTH
    print("\n[1/4] Построение FP-Tree и извлечение экосистемных правил со-размещения...")
    rules_df, all_businesses = extract_ecosystem_synergy_rules(df_market, min_support=0.3, min_lift=1.0)
    print(f" -> Выявлено {len(rules_df)} синергетических правил совместного размещения.")

    synergy_matrix = build_pairwise_synergy_matrix(rules_df, all_businesses)

    # 2. ОБУЧЕНИЕ МОДЕЛИ CATBOOST ДЛЯ СКОРИНГА ПРИГОДНОСТИ ЛОТОВ
    print("\n[2/4] Обучение классификатора CatBoost на физико-топологических параметрах...")
    num_cols = ['Площадь_м2', 'Высота_м', 'Витринный_фронт_м', 'Мощность_кВт']
    cat_cols = ['Класс_ЖК', 'Этаж', 'Вход', 'Витрины', 'Второй_вход']
    all_features = num_cols + cat_cols

    X_train = df_market[all_features]
    y_train = df_market['Бизнес']

    cb_model = cb.CatBoostClassifier(
        iterations=200,
        learning_rate=0.08,
        depth=5,
        cat_features=cat_cols,
        random_seed=42,
        verbose=0
    )
    cb_model.fit(X_train, y_train)
    classes = list(cb_model.classes_)

    # Расчет динамических квот (Q75)
    jk_groups = df_market.groupby(['Название_ЖК', 'Бизнес']).size().unstack(fill_value=0)
    quotas = jk_groups.quantile(0.75).apply(math.ceil).to_dict()

    # 3. ПОДГОТОВКА ПРИЗНАКОВ ИЗ BIM
    print(f"\n[3/4] Считывание 20 коммерческих лотов из BIM ({bim_path})...")
    X_bim = pd.DataFrame({
        'Площадь_м2': df_bim['Площадь (м2)'].astype(float),
        'Высота_м': df_bim['Высота (м)'].astype(float),
        'Витринный_фронт_м': df_bim['Витринный_фронт_м'].astype(float),
        'Мощность_кВт': df_bim['Мощность_кВт'].astype(float),
        'Класс_ЖК': 'Комфорт',
        'Этаж': df_bim['Уровень'].apply(map_bim_level),
        'Вход': df_bim['Уличная дверь (3D)'].apply(lambda x: 'Улица' if str(x).strip().lower() == 'да' else 'Двор'),
        'Витрины': df_bim['Витрины/Окна (3D)'].apply(lambda x: 'Да' if str(x).strip().lower() == 'да' else 'Нет'),
        'Второй_вход': df_bim['Второй_вход'].astype(str)
    })

    # Базовые вероятности CatBoost
    catboost_probs = cb_model.predict_proba(X_bim)

    # 4. ДВУХУРОВНЕВОЕ ЗОНИРОВАНИЕ: ПРИОРИТЕТ ЯКОРЕЙ + СИНЕРГИЯ FP-GROWTH
    print("\n[4/4] Гибридное зонирование с пересчетом синергии арендаторов...")
    sort_idx = X_bim.sort_values(by='Площадь_м2', ascending=False).index

    placed_tenants = []
    current_counts = {}
    assignments = [None] * len(df_bim)
    gamma_synergy = 0.35  # Коэффициент влияния синергетического бонуса FP-Growth

    for i in sort_idx:
        p_vec = catboost_probs[i]
        
        # Рассчитываем синергетический мультипликатор для каждого кандидата
        # на основе уже размещенных якорных операторов в комплексе
        rescored_candidates = []
        for c_idx, candidate in enumerate(classes):
            base_p = p_vec[c_idx]
            
            # Бонус синергии: средний Lift с уже посаженными в ЖК арендаторами
            if placed_tenants:
                lifts = [synergy_matrix.loc[prev, candidate] for prev in placed_tenants if prev in synergy_matrix.index and candidate in synergy_matrix.columns]
                avg_lift = np.mean(lifts) if lifts else 1.0
            else:
                avg_lift = 1.0
                
            synergy_bonus = 1.0 + gamma_synergy * max(0.0, avg_lift - 1.0)
            hybrid_score = base_p * synergy_bonus
            rescored_candidates.append((candidate, hybrid_score, base_p, avg_lift))

        rescored_candidates.sort(key=lambda x: x[1], reverse=True)

        chosen = None
        chosen_prob = 0.0
        chosen_base = 0.0
        chosen_lift = 1.0

        for candidate, h_score, base_p, lft in rescored_candidates:
            if base_p < 0.03:
                continue
            limit = quotas.get(candidate, 99)
            if current_counts.get(candidate, 0) < limit:
                chosen = candidate
                chosen_prob = h_score
                chosen_base = base_p
                chosen_lift = lft
                current_counts[chosen] = current_counts.get(chosen, 0) + 1
                placed_tenants.append(chosen)
                break

        if not chosen:
            chosen = f"{rescored_candidates[0][0]} (Сверх квоты)"
            chosen_base = rescored_candidates[0][2]
            chosen_lift = rescored_candidates[0][3]

        row_bim = df_bim.loc[i]
        assignments[i] = {
            'Корпус': row_bim.get('Корпус', '-'),
            'GlobalId': row_bim.get('GlobalId', '-'),
            'Площадь_м2': row_bim['Площадь (м2)'],
            'Высота_м': row_bim['Высота (м)'],
            'Витринный_фронт_м': X_bim.loc[i, 'Витринный_фронт_м'],
            'Мощность_кВт': X_bim.loc[i, 'Мощность_кВт'],
            'Этаж': X_bim.loc[i, 'Этаж'],
            'Вход': X_bim.loc[i, 'Вход'],
            'Витрины': X_bim.loc[i, 'Витрины'],
            'Второй_вход': X_bim.loc[i, 'Второй_вход'],
            'Назначенный_бизнес': chosen,
            'CatBoost_Вероятность': f"{chosen_base:.1%}",
            'FP_Growth_Синергия_Lift': f"{chosen_lift:.2f}",
            'Статус': 'В квоте' if '(Сверх квоты)' not in chosen else 'Сверх квоты'
        }

    df_out = pd.DataFrame(assignments)
    out_assigned_path = 'output/vkr_stage4_hybrid_catboost_synergy.xlsx'
    out_rules_path = 'output/vkr_tenant_synergy_rules.xlsx'
    out_matrix_path = 'output/vkr_tenant_synergy_matrix.xlsx'

    os.makedirs('output', exist_ok=True)
    df_out.to_excel(out_assigned_path, index=False)
    rules_df.to_excel(out_rules_path, index=False)
    synergy_matrix.to_excel(out_matrix_path)

    print("\n" + "=" * 80)
    print("ИТОГОВЫЙ БАЛАНС ФУНКЦИЙ С УЧЕТОМ ЭКОСИСТЕМНОЙ СИНЕРГИИ:")
    print("-" * 50)
    for biz, cnt in sorted(current_counts.items(), key=lambda x: x[1], reverse=True):
        print(f" * {biz:<22}: {cnt} шт. (квота рынка Q75: {quotas.get(biz, '-')})")
    print("-" * 50)
    print(f"✅ Итоговый гибридный план сохранен: {out_assigned_path}")
    print(f"✅ База экосистемных правил (FP-Growth): {out_rules_path}")
    print(f"✅ Матрица взаимной синергии (Lift Matrix): {out_matrix_path}")
    print("=" * 80)


if __name__ == '__main__':
    main()
