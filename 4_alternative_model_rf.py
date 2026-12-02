import pandas as pd
import numpy as np
import os
import sys
import math
from sklearn.ensemble import RandomForestClassifier
from sklearn.tree import DecisionTreeClassifier, export_text
from sklearn.preprocessing import OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score

# Настройка UTF-8 для надежного вывода в любой консоли
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass


def calculate_quotas_by_jk(df_train):
    """
    Вычисляет динамические квоты (лимиты) на число однотипных арендаторов
    в рамках одного ЖК (по 75-му перцентилю рыночной выборки).
    """
    if 'Название_ЖК' not in df_train.columns:
        return {}
    jk_ecosystems = df_train.groupby(['Название_ЖК', 'Бизнес']).size().unstack(fill_value=0)
    quotas_raw = jk_ecosystems.quantile(0.75)
    return quotas_raw.apply(math.ceil).to_dict()


def map_bim_level(level):
    """Преобразует отметку уровня BIM в категорию этажа."""
    try:
        lvl = float(level)
        if lvl < 1:
            return 'Цоколь'
        elif lvl == 1:
            return 'Первый'
        elif lvl == 2:
            return 'Второй'
        else:
            return 'Другой'
    except Exception:
        return 'Первый'


def main():
    print("=" * 80)
    print(" МОДЕЛЬ МАШИННОГО ОБУЧЕНИЯ: СЛУЧАЙНЫЙ ЛЕС (RANDOM FOREST) ДЛЯ КРТ И BIM")
    print("=" * 80)

    train_path = 'data/vkr_market_data_250.xlsx'
    bim_path = 'data/vkr_stage3_2_topology_filtered.xlsx'

    if not os.path.exists(bim_path):
        bim_path = 'vkr_stage3_2_topology_filtered.xlsx'

    if not os.path.exists(train_path) or not os.path.exists(bim_path):
        print(f"[!] Ошибка: Не найдены файлы данных ({train_path} или {bim_path}).")
        return

    # 1. ЗАГРУЗКА ЭМПИРИЧЕСКИХ ДАННЫХ КРТ
    print(f"\n[1/5] Загрузка данных КРТ: {train_path}...")
    df_train = pd.read_excel(train_path)

    # Непрерывные физико-метрические и инженерные признаки + пространственно-топологические факторы
    numeric_features = ['Площадь_м2', 'Высота_м', 'Витринный_фронт_м', 'Мощность_кВт']
    categorical_features = ['Класс_ЖК', 'Этаж', 'Вход', 'Витрины', 'Второй_вход']
    all_features = numeric_features + categorical_features

    X = df_train[all_features]
    y = df_train['Бизнес']

    # 2. ОЦЕНКА ТОЧНОСТИ МОДЕЛИ (Кросс-валидация / Train-Test Split)
    X_tr, X_val, y_tr, y_val = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)

    preprocessor = ColumnTransformer(
        transformers=[
            ('num', 'passthrough', numeric_features),
            ('cat', OneHotEncoder(handle_unknown='ignore'), categorical_features)
        ]
    )

    clf = RandomForestClassifier(n_estimators=100, random_state=42, max_depth=10)
    eval_pipeline = Pipeline([('prep', preprocessor), ('clf', clf)])
    eval_pipeline.fit(X_tr, y_tr)
    y_pred = eval_pipeline.predict(X_val)
    acc = accuracy_score(y_val, y_pred)
    print(f" -> Точность (Accuracy) на отложенной выборке: {acc:.1%}")

    # 3. ОБУЧЕНИЕ МОДЕЛИ НА ВСЕЙ ВЫБОРКЕ КРТ
    print("\n[2/5] Обучение финальной модели Random Forest на всей выборке...")
    full_pipeline = Pipeline([('prep', preprocessor), ('clf', clf)])
    full_pipeline.fit(X, y)
    model = full_pipeline.named_steps['clf']
    classes = model.classes_

    # 4. ИЗВЛЕЧЕНИЕ ПРАВИЛ И ВАЖНОСТИ ПРИЗНАКОВ
    print("\n[3/5] АНАЛИЗ ЗАКОНОМЕРНОСТЕЙ РЫНКА КРТ:")
    ohe = full_pipeline.named_steps['prep'].named_transformers_['cat']
    cat_encoded_names = ohe.get_feature_names_out(categorical_features).tolist()
    feature_names = numeric_features + cat_encoded_names
    importances = model.feature_importances_

    fi_df = pd.DataFrame({'Признак': feature_names, 'Важность': importances})
    fi_df = fi_df.sort_values(by='Важность', ascending=False)

    print(" -> Рейтинг влияния пространственных и инженерных признаков на размещение арендаторов:")
    for idx, row in fi_df.head(8).iterrows():
        bar = "█" * int(row['Важность'] * 30)
        print(f"    {row['Признак']:<25} | {row['Важность']:>6.1%} | {bar}")

    # Построение компактного дерева для вывода явных правил
    print("\n -> Ключевые эмпирические правила (из дерева решений):")
    X_trans = full_pipeline.named_steps['prep'].transform(X)
    surrogate_tree = DecisionTreeClassifier(max_depth=3, random_state=42)
    surrogate_tree.fit(X_trans, y)
    tree_rules = export_text(surrogate_tree, feature_names=feature_names)
    rules_preview = "\n".join(tree_rules.splitlines()[:12])
    print(rules_preview)
    print("    ...")

    # 5. СЧИТЫВАНИЕ И ПОДГОТОВКА ПРИЗНАКОВ ИЗ BIM-МОДЕЛИ
    print(f"\n[4/5] Считывание признаков из BIM-модели: {bim_path}...")
    df_bim = pd.read_excel(bim_path)

    default_class = 'Комфорт'
    try:
        user_input = input(f"Выберите класс ЖК (1-Комфорт, 2-Бизнес, 3-Премиум) [по умолчанию {default_class}]: ").strip()
        class_map = {'1': 'Комфорт', '2': 'Бизнес', '3': 'Премиум'}
        jk_class = class_map.get(user_input, default_class)
    except (EOFError, OSError):
        jk_class = default_class
    print(f" -> Применен класс проектируемого объекта: {jk_class}")

    # Формируем X_bim напрямую в физических метрах, киловаттах и топологических признаках:
    front_col = df_bim['Витринный_фронт_м'].astype(float) if 'Витринный_фронт_м' in df_bim.columns else df_bim['Витрины/Окна (3D)'].apply(lambda x: 6.0 if str(x).strip().lower() == 'да' else 0.0)
    power_col = df_bim['Мощность_кВт'].astype(float) if 'Мощность_кВт' in df_bim.columns else 20.0
    second_door_col = df_bim['Второй_вход'].astype(str) if 'Второй_вход' in df_bim.columns else 'Нет'

    X_bim = pd.DataFrame({
        'Площадь_м2': df_bim['Площадь (м2)'].astype(float),
        'Высота_м': df_bim['Высота (м)'].astype(float),
        'Витринный_фронт_м': front_col,
        'Мощность_кВт': power_col,
        'Класс_ЖК': jk_class,
        'Этаж': df_bim['Уровень'].apply(map_bim_level),
        'Вход': df_bim['Уличная дверь (3D)'].apply(lambda x: 'Улица' if str(x).strip().lower() == 'да' else 'Двор'),
        'Витрины': df_bim['Витрины/Окна (3D)'].apply(lambda x: 'Да' if str(x).strip().lower() == 'да' else 'Нет'),
        'Второй_вход': second_door_col
    })

    sort_idx = X_bim.sort_values(by='Площадь_м2', ascending=False).index

    # 6. ВЕРОЯТНОСТНОЕ ПРЕДСКАЗАНИЕ И БАЛАНСИРОВКА КВОТ
    print("\n[5/5] Применение правил к помещениям BIM с контролем баланса функций...")
    probabilities = full_pipeline.predict_proba(X_bim)
    quotas = calculate_quotas_by_jk(df_train)
    current_counts = {}
    assignments = [None] * len(df_bim)

    for i in sort_idx:
        probs = probabilities[i]
        ranked_candidates = sorted(zip(classes, probs), key=lambda x: x[1], reverse=True)

        chosen = None
        chosen_prob = 0.0
        alt_candidate = ranked_candidates[1][0] if len(ranked_candidates) > 1 else "-"
        alt_prob = ranked_candidates[1][1] if len(ranked_candidates) > 1 else 0.0

        for candidate, prob in ranked_candidates:
            if prob < 0.05:
                continue
            limit = quotas.get(candidate, 99)
            if current_counts.get(candidate, 0) < limit:
                chosen = candidate
                chosen_prob = prob
                current_counts[chosen] = current_counts.get(chosen, 0) + 1
                break

        if not chosen:
            chosen = f"{ranked_candidates[0][0]} (Сверх квоты)"
            chosen_prob = ranked_candidates[0][1]

        row_bim = df_bim.loc[i]
        assignments[i] = {
            'Корпус': row_bim.get('Корпус', '-'),
            'GlobalId': row_bim.get('GlobalId', '-'),
            'Площадь (м2)': row_bim['Площадь (м2)'],
            'Высота (м)': row_bim['Высота (м)'],
            'Витринный_фронт_м': X_bim.loc[i, 'Витринный_фронт_м'],
            'Мощность_кВт': X_bim.loc[i, 'Мощность_кВт'],
            'Этаж': X_bim.loc[i, 'Этаж'],
            'Вход': X_bim.loc[i, 'Вход'],
            'Витрины': X_bim.loc[i, 'Витрины'],
            'Второй_вход': X_bim.loc[i, 'Второй_вход'],
            'Назначенный бизнес': chosen,
            'Уверенность ML': f"{chosen_prob:.1%}",
            'Альтернатива': f"{alt_candidate} ({alt_prob:.1%})"
        }

    df_out = pd.DataFrame(assignments)
    out_path = 'output/vkr_stage4_random_forest.xlsx'
    os.makedirs('output', exist_ok=True)
    df_out.to_excel(out_path, index=False)

    print("\n" + "=" * 80)
    print("ИТОГОВЫЙ БАЛАНС ФУНКЦИЙ В ПРОЕКТИРУЕМОМ ОБЪЕКТЕ:")
    print("-" * 50)
    for biz, cnt in sorted(current_counts.items(), key=lambda x: x[1], reverse=True):
        limit_str = quotas.get(biz, 'Безлимит')
        print(f" * {biz:<22}: {cnt} шт. (лимит по рынку: {limit_str})")
    print("-" * 50)
    print(f"Результаты успешно сохранены в: {out_path}")
    print("=" * 80)


if __name__ == '__main__':
    main()
