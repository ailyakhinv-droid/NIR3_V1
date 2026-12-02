"""
VKR COMMERCIAL & MPT ENGINE (ЦИФРОВОЙ УРБАНИЗМ / КРТ)
======================================================
Модуль сквозного анализа коммерческой инфраструктуры первых этажей в проектах КРТ:
1. ETL & Unpivot субаренды: считывание эмпирического реестра обхода (311+ лотов),
   выделение субарендаторов (СУБАРЕНДА_1, СУБАРЕНДА_2) в микро-форматы с сохранением
   чистоты распределения площадей и диагностикой пропусков.
2. Двухуровневый FP-Growth (синергия здания + гибридная синергия субаренды Shop-in-Shop).
3. Честный бенчмарк CatBoost & Random Forest на реальных данных с 5-Fold Stratified CV
   (Accuracy, Macro F1, Log Loss).
4. BIM Shop-in-Shop симбиоз: жесткий нормативно-топологический фильтр (высота, вход,
   ОКВЭД_Кандидаты) + квотирование (Q75) + скоринг CatBoost + синергия FP-Growth + МПТ.
"""

import sys
import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

import math
import numpy as np
import pandas as pd
import openpyxl

from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_score, cross_val_predict
from sklearn.metrics import accuracy_score, f1_score, log_loss
from sklearn.preprocessing import OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from mlxtend.frequent_patterns import fpgrowth, association_rules
from mlxtend.preprocessing import TransactionEncoder
import catboost as cb

# -------------------------------------------------------------------------------------
# 1. СПРАВОЧНИКИ И НОРМАТИВЫ МПТ (СП 42.13330, СП 118.13330, РНГП, СТАНДАРТЫ РИТЕЙЛА)
# -------------------------------------------------------------------------------------
# Формат: Категория -> (Норматив_м2_на_раб_место, Мин_персонал_в_смену, Коэф_сменности_штата)
MPT_NORMATIVES = {
    'Супермаркет': (25.0, 3, 1.8),
    'Продукты_у_дома': (20.0, 2, 1.6),
    'Ресторан': (14.0, 3, 1.7),
    'Кафе': (15.0, 2, 1.6),
    'Пекарня': (15.0, 2, 1.5),
    'Кофейни_и_пекарни': (15.0, 2, 1.5),
    'Кофе_с_собой': (10.0, 1, 1.5),
    'Табак_и_вейп': (12.0, 1, 1.5),
    'Лаундж_бары_и_кальянные': (25.0, 2, 1.6),
    'ПВЗ_Маркетплейс': (35.0, 1, 1.5),
    'Аптека': (22.0, 2, 1.5),
    'Салон_красоты': (12.0, 2, 1.5),
    'Барбершоп': (12.0, 2, 1.5),
    'Медицина': (18.0, 2, 1.6),
    'Фитнес_досуг': (55.0, 2, 1.5),
    'Образование': (16.0, 2, 1.4),
    'Бытовые_услуги': (20.0, 1, 1.4),
    'Зоотовары': (25.0, 1, 1.5),
    'Цветы_подарки': (20.0, 1, 1.5),
    'Одежда_и_обувь': (30.0, 1, 1.5),
    'Товары_для_дома': (35.0, 1, 1.5),
    'Алкомаркет': (25.0, 2, 1.6),
    'Электроника': (30.0, 1, 1.5),
    'Автотовары': (30.0, 1, 1.5),
    'Косметика_и_химия': (25.0, 1, 1.5),
    'Офис / Управление': (9.0, 1, 1.2),
    'Свободно (Аренда/Продажа)': (0.0, 0, 0.0)
}

# Резервный справочник синергии для Shop-in-Shop (используется при нехватке данных FP-Growth)
SUBLEASE_SYNERGY_RULES = {
    'Супермаркет': ['Табак_и_вейп', 'Кофе_с_собой', 'Аптека', 'ПВЗ_Маркетплейс', 'Цветы_подарки'],
    'Алкомаркет': ['Табак_и_вейп', 'Кофе_с_собой', 'Бытовые_услуги'],
    'Ресторан': ['Кофе_с_собой', 'Табак_и_вейп'],
    'Салон_красоты': ['Косметика_и_химия', 'Кофе_с_собой', 'Барбершоп'],
    'Фитнес_досуг': ['Кофе_с_собой', 'Зоотовары', 'Косметика_и_химия'],
    'Товары_для_дома': ['Бытовые_услуги', 'ПВЗ_Маркетплейс', 'Зоотовары'],
    'ПВЗ_Маркетплейс': ['Бытовые_услуги', 'Кофе_с_собой', 'Табак_и_вейп'],
    'Одежда_и_обувь': ['Бытовые_услуги', 'Кофе_с_собой', 'Салон_красоты'],
}

# Матрица нормативно-проектной совместимости ОКВЭД в BIM (внешний классификатор, не порог рынка)
CATEGORY_OKVED_MAP = {
    'Супермаркет': {'47.11', '47.22'},
    'Продукты_у_дома': {'47.11', '47.22'},
    'Пекарня': {'47.24', '56.1', '56.3'},
    'Алкомаркет': {'47.25', '47.11'},
    'Табак_и_вейп': {'47.25', '47.99'},
    'Товары_для_дома': {'47.52', '47.78'},
    'Автотовары': {'47.52', '47.78'},
    'Электроника': {'47.52', '47.78'},
    'Одежда_и_обувь': {'47.71'},
    'Аптека': {'47.73'},
    'Косметика_и_химия': {'47.75'},
    'Зоотовары': {'47.76', '47.78'},
    'Цветы_подарки': {'47.76', '47.78'},
    'ПВЗ_Маркетплейс': {'47.99'},
    'Ресторан': {'56.1', '56.3'},
    'Кафе': {'56.1', '56.3'},
    'Кофе_с_собой': {'56.1', '56.3'},
    'Кофейни_и_пекарни': {'56.1', '56.3', '47.24'},
    'Лаундж_бары_и_кальянные': {'56.3', '56.1'},
    'Офис / Управление': {'68.2'},
    'Образование': {'85.11'},
    'Медицина': {'86.23', '86.9'},
    'Бытовые_услуги': {'96.01', '96.02'},
    'Салон_красоты': {'96.02'},
    'Барбершоп': {'96.02'},
    'Фитнес_досуг': {'96.04'},
}

def derive_bim_constraints_from_data(df_lots_processed):
    """
    Вычисляет физико-топологические пороги для каждой категории из эмпирических данных:
    - min_h: 5-й перцентиль высоты потолка (Q05)
    - min_s: 5-й перцентиль площади (Q05)
    - need_2nd_door: требуется ли 2-й вход (>= 75% прецедентов категории имеют 2-й вход)
    - need_vitrina: требуются ли витрины (>= 90% прецедентов категории имеют витрины)
    """
    occupied = df_lots_processed[df_lots_processed['Статус_Освоения'] == 'Занято']
    constraints = {}
    for cat, grp in occupied.groupby('Основная_Категория'):
        if len(grp) < 3:
            continue
        min_h = round(float(grp['Высота_м'].quantile(0.05)), 2)
        min_s = round(float(grp['Площадь_Основного_м2'].quantile(0.05)), 1)
        share_2nd = (grp['Второй_вход'] == 'Да').mean()
        share_vit = (grp['Витрины'] == 'Да').mean()
        constraints[cat] = (min_h, min_s, share_2nd >= 0.75, share_vit >= 0.90)
    return constraints


def derive_sublease_thresholds_from_data(df_lots_processed):
    """
    Вычисляет пороги общей площади лота для выделения Субаренды 1 и Субаренды 2
    непосредственно из фактических кейсов субаренды в реестре.
    """
    sub1_lots = df_lots_processed[df_lots_processed['Категория_Субаренды_1'].notna()]
    sub2_lots = df_lots_processed[df_lots_processed['Категория_Субаренды_2'].notna()]

    if not sub1_lots.empty:
        sub1_min_s = round(float(sub1_lots['Площадь_общая_м2'].quantile(0.10)), 1)
    else:
        # Если в реестре еще нет субаренды, берется 75-й перцентиль площади всех занятых лотов
        occ = df_lots_processed[df_lots_processed['Статус_Освоения'] == 'Занято']
        sub1_min_s = round(float(occ['Площадь_общая_м2'].quantile(0.75)), 1)

    if not sub2_lots.empty:
        sub2_q = round(float(sub2_lots['Площадь_общая_м2'].quantile(0.25)), 1)
        sub2_min_s = max(sub1_min_s, sub2_q)
    else:
        occ = df_lots_processed[df_lots_processed['Статус_Освоения'] == 'Занято']
        sub2_min_s = max(sub1_min_s, round(float(occ['Площадь_общая_м2'].quantile(0.90)), 1))

    # Средние площади островков субаренды из реестра (или текущая медиана)
    s_sub1_unit = round(float(sub1_lots['Площадь_Субаренды_1_м2'].median()), 1) if not sub1_lots.empty else 12.0
    s_sub2_unit = round(float(sub2_lots['Площадь_Субаренды_2_м2'].median()), 1) if not sub2_lots.empty else 10.0

    print(f" -> Пороги субаренды из данных: Субаренда 1 >= {sub1_min_s} м² (лот {s_sub1_unit} м²), Субаренда 2 >= {sub2_min_s} м² (лот {s_sub2_unit} м²).")
    return sub1_min_s, sub2_min_s, s_sub1_unit, s_sub2_unit


def map_level(level):
    """Преобразует числовую отметку или строку этажа в стандартную категорию."""
    if isinstance(level, str) and level.strip() in {'Цоколь', 'Первый', 'Второй', 'Другой'}:
        return level.strip()
    try:
        lvl = float(level)
        if lvl < 1:
            return 'Цоколь'
        elif lvl == 1:
            return 'Первый'
        elif lvl == 2:
            return 'Второй'
        return 'Другой'
    except (ValueError, TypeError):
        return 'Первый'


def calculate_mpt_jobs(category, area_m2):
    """
    Рассчитывает штатное количество рабочих мест (МПТ)
    по нормативу площади, минимальному персоналу и сменности.
    """
    if not category or category in ['None', 'Свободно (Аренда/Продажа)', 'ПУСТО', 'Вакантно']:
        return 0.0

    norm_data = MPT_NORMATIVES.get(category, (25.0, 1, 1.5))
    norm_m2, min_shift_staff, shift_mult = norm_data

    if norm_m2 <= 0:
        return 0.0

    shift_staff = max(float(min_shift_staff), area_m2 / norm_m2)
    total_jobs = shift_staff * shift_mult
    return round(total_jobs, 1)


def find_registry_file():
    """Находит актуальный файл реестра обхода."""
    paths = [
        'РЕЕСТР_ДЛЯ_ОБХОДА_АРЕНДАТОРЫ_АКАДЕМ.xlsx',
        'data/РЕЕСТР_ДЛЯ_ОБХОДА_АРЕНДАТОРЫ_АКАДЕМ.xlsx'
    ]
    for p in paths:
        if os.path.exists(p):
            return p
    raise FileNotFoundError("Не найден файл 'РЕЕСТР_ДЛЯ_ОБХОДА_АРЕНДАТОРЫ_АКАДЕМ.xlsx'")


def load_and_preprocess_registry(registry_path):
    """
    Считывает реестр, производит импутацию пропусков
    и формирует датасет с учетом субаренды (Unpivot) и расчетом МПТ.
    """
    print(f"📖 Загрузка реестра: {registry_path}")
    wb = openpyxl.load_workbook(registry_path, data_only=True)
    ws = wb['Обход_Лотов_Академический']

    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    raw_rows = []
    for r in range(2, ws.max_row + 1):
        lot_id = ws.cell(r, 1).value
        if lot_id:
            row_dict = {headers[c - 1]: ws.cell(r, c).value for c in range(1, len(headers) + 1)}
            raw_rows.append(row_dict)
    wb.close()

    df_raw = pd.DataFrame(raw_rows)
    print(f" -> Считано {len(df_raw)} исходных лотов.")

    # Диагностика полноты реальных инженерных и высотных данных
    missing_h = df_raw['Высота_потолка_м'].isna().sum() if 'Высота_потолка_м' in df_raw else len(df_raw)
    missing_pwr = df_raw['Выделенная_мощность_кВт'].isna().sum() if 'Выделенная_мощность_кВт' in df_raw else len(df_raw)
    if missing_pwr == len(df_raw):
        print(" ⚠️ [Диагностика] Столбец 'Выделенная_мощность_кВт' пуст (0 заполненных) — применяется расчетная оценка.")
    if missing_h > 0:
        print(f" ℹ️ [Диагностика] Пропуски по высоте потолка: {missing_h}/{len(df_raw)} (импутация медианой по зданию).")

    # 1. Приведение числовых полей
    df_raw['Проектная_площадь_м2'] = pd.to_numeric(df_raw['Проектная_площадь_м2'], errors='coerce').fillna(50.0)
    df_raw['Высота_потолка_м'] = pd.to_numeric(df_raw['Высота_потолка_м'], errors='coerce')

    height_medians = df_raw.groupby('Адрес_Здания')['Высота_потолка_м'].median()
    global_median_h = df_raw['Высота_потолка_м'].median()
    if pd.isna(global_median_h):
        global_median_h = 3.75

    def impute_h(row):
        h = row['Высота_потолка_м']
        if pd.notnull(h) and h >= 2.4:
            return round(float(h), 2)
        addr = row['Адрес_Здания']
        addr_med = height_medians.get(addr, global_median_h)
        return round(float(addr_med if pd.notnull(addr_med) else global_median_h), 2)

    df_raw['Высота_м'] = df_raw.apply(impute_h, axis=1)

    # 2. Обработка субаренды и расчет МПТ по каждому лоту
    processed_lots = []
    ml_training_records = []

    def clean_val(v):
        return None if v in ['', 'None', 'nan', 'ПУСТО'] else v

    for _, row in df_raw.iterrows():
        lot_id = str(row['ID_Лота'])
        addr = str(row['Адрес_Здания'])
        s_total = float(row['Проектная_площадь_м2'])
        h_val = float(row['Высота_м'])
        floor_cat = map_level(row.get('Этаж', 1))

        cat_main = clean_val(str(row.get('ФАКТИЧЕСКАЯ_КАТЕГОРИЯ', '')).strip())
        tenant_main = str(row.get('ФАКТИЧЕСКИЙ_АРЕНДАТОР_ВЫВЕСКА', '')).strip()

        cat_sub1 = clean_val(str(row.get('СУБАРЕНДА_1_КАТЕГОРИЯ', '')).strip())
        tenant_sub1 = str(row.get('СУБАРЕНДАТОР_1_ВЫВЕСКА', '')).strip()

        cat_sub2 = clean_val(str(row.get('СУБАРЕНДА_2_КАТЕГОРИЯ', '')).strip())
        tenant_sub2 = str(row.get('СУБАРЕНДАТОР_2_ВЫВЕСКА', '')).strip()

        vhod = str(row.get('ВХОД', 'Улица')).strip()
        vitrina = str(row.get('ВИТРИНЫ', 'Да')).strip()
        second_vhod = str(row.get('ВТОРОЙ_ВХОД_РАЗГРУЗКА', 'Нет')).strip()

        pwr_raw = row.get('Выделенная_мощность_кВт')
        try:
            pwr_val = float(pwr_raw) if pd.notnull(pwr_raw) and float(pwr_raw) > 0 else None
        except (ValueError, TypeError):
            pwr_val = None

        pwr_main = pwr_val if pwr_val is not None else round(max(15.0, s_total * 0.25), 1)

        s_sub1 = 12.0 if cat_sub1 else 0.0
        s_sub2 = 10.0 if cat_sub2 else 0.0
        s_main_eff = max(15.0, s_total - s_sub1 - s_sub2) if cat_main and cat_main != 'Свободно (Аренда/Продажа)' else s_total

        jobs_main = calculate_mpt_jobs(cat_main, s_main_eff)
        jobs_sub1 = calculate_mpt_jobs(cat_sub1, s_sub1) if cat_sub1 else 0.0
        jobs_sub2 = calculate_mpt_jobs(cat_sub2, s_sub2) if cat_sub2 else 0.0
        jobs_total = round(jobs_main + jobs_sub1 + jobs_sub2, 1)

        lot_record = {
            'ID_Лота': lot_id,
            'Адрес_Здания': addr,
            'Этаж': floor_cat,
            'Площадь_общая_м2': s_total,
            'Высота_м': h_val,
            'Выделенная_мощность_кВт': pwr_val,
            'Вход': vhod,
            'Витрины': vitrina,
            'Второй_вход': second_vhod,
            'Основной_Арендатор': tenant_main,
            'Основная_Категория': cat_main if cat_main else 'Свободно (Аренда/Продажа)',
            'Площадь_Основного_м2': s_main_eff,
            'МПТ_Основной': jobs_main,
            'Субарендатор_1': tenant_sub1,
            'Категория_Субаренды_1': cat_sub1,
            'Площадь_Субаренды_1_м2': s_sub1,
            'МПТ_Субаренда_1': jobs_sub1,
            'Субарендатор_2': tenant_sub2,
            'Категория_Субаренды_2': cat_sub2,
            'Площадь_Субаренды_2_м2': s_sub2,
            'МПТ_Субаренда_2': jobs_sub2,
            'МПТ_Всего_по_Лоту': jobs_total,
            'Статус_Освоения': 'Занято' if cat_main and cat_main != 'Свободно (Аренда/Продажа)' else 'Вакантно'
        }
        processed_lots.append(lot_record)

        if cat_main and cat_main not in ['Свободно (Аренда/Продажа)', 'None']:
            ml_training_records.append({
                'ID_Объекта': lot_id,
                'Адрес_Здания': addr,
                'Тип_Арендатора': 'Основной',
                'Категория': cat_main,
                'Площадь_м2': s_main_eff,
                'Высота_м': h_val,
                'Витринный_фронт_м': round(math.sqrt(s_main_eff) * 0.85, 1),
                'Мощность_кВт': pwr_main,
                'Вход': vhod,
                'Витрины': vitrina,
                'Второй_вход': second_vhod,
                'Этаж': floor_cat
            })

        if cat_sub1:
            ml_training_records.append({
                'ID_Объекта': f"{lot_id}_SUB1",
                'Адрес_Здания': addr,
                'Тип_Арендатора': 'Субаренда_1',
                'Категория': cat_sub1,
                'Площадь_м2': s_sub1,
                'Высота_м': h_val,
                'Витринный_фронт_м': 3.0,
                'Мощность_кВт': 10.0,
                'Вход': 'Улица',
                'Витрины': 'Да',
                'Второй_вход': 'Нет',
                'Этаж': floor_cat
            })

        if cat_sub2:
            ml_training_records.append({
                'ID_Объекта': f"{lot_id}_SUB2",
                'Адрес_Здания': addr,
                'Тип_Арендатора': 'Субаренда_2',
                'Категория': cat_sub2,
                'Площадь_м2': s_sub2,
                'Высота_м': h_val,
                'Витринный_фронт_м': 2.5,
                'Мощность_кВт': 8.0,
                'Вход': 'Улица',
                'Витрины': 'Да',
                'Второй_вход': 'Нет',
                'Этаж': floor_cat
            })

    df_lots_processed = pd.DataFrame(processed_lots)
    df_ml_dataset = pd.DataFrame(ml_training_records)

    print(f" -> Итого обработано {len(df_lots_processed)} лотов.")
    print(f" -> Сформировано {len(df_ml_dataset)} обучающих прецедентов (с распаковкой субаренды).")

    return df_lots_processed, df_ml_dataset


def extract_two_level_synergy(df_lots_processed, min_building_support=0.08, min_lift=1.0):
    """
    Двухуровневое извлечение ассоциативных правил FP-Growth:
    Уровень 1: межлотная синергия в рамках одного здания (Адрес_Здания).
    Уровень 2: внутрилотная синергия субаренды Shop-in-Shop (при достаточном числе кейсов).
    """
    print("\n" + "=" * 80)
    print(" ДВУХУРОВНЕВЫЙ FP-GROWTH: СИНЕРГИЯ ЗДАНИЯ + СУБАРЕНДА SHOP-IN-SHOP")
    print("=" * 80)

    occupied = df_lots_processed[df_lots_processed['Статус_Освоения'] == 'Занято'].copy()

    # --- Уровень 1: Корзины по зданиям ---
    bld_baskets = occupied.groupby('Адрес_Здания')['Основная_Категория'].apply(lambda x: list(set(x))).tolist()
    bld_baskets = [b for b in bld_baskets if len(b) >= 2]

    all_cats = sorted(occupied['Основная_Категория'].unique().tolist())
    synergy_matrix = pd.DataFrame(1.0, index=all_cats, columns=all_cats)
    building_rules_df = pd.DataFrame()

    if bld_baskets:
        te = TransactionEncoder()
        df_b = pd.DataFrame(te.fit(bld_baskets).transform(bld_baskets), columns=te.columns_)
        freq = fpgrowth(df_b, min_support=min_building_support, use_colnames=True, max_len=3)
        if not freq.empty:
            rules = association_rules(freq, metric="lift", min_threshold=min_lift)
            rules_single = rules[rules['consequents'].apply(lambda x: len(x) == 1)].copy()
            rules_single['Антецедент'] = rules_single['antecedents'].apply(lambda x: ' + '.join(sorted(list(x))))
            rules_single['Следствие'] = rules_single['consequents'].apply(lambda x: list(x)[0])
            building_rules_df = rules_single[['Антецедент', 'Следствие', 'support', 'confidence', 'lift']].sort_values(
                by=['lift', 'confidence'], ascending=[False, False]
            )
            for _, r in building_rules_df.iterrows():
                ants = r['Антецедент'].split(' + ')
                if len(ants) == 1 and ants[0] in all_cats and r['Следствие'] in all_cats:
                    synergy_matrix.loc[ants[0], r['Следствие']] = max(
                        synergy_matrix.loc[ants[0], r['Следствие']], float(r['lift'])
                    )

    print(f" -> Уровень 1 (Здания): проанализировано {len(bld_baskets)} корзин, найдено {len(building_rules_df)} правил FP-Growth.")

    # --- Уровень 2: Корзины внутрилотной субаренды ---
    sub_baskets = []
    for _, r in occupied.iterrows():
        items = [r['Основная_Категория']]
        if pd.notnull(r['Категория_Субаренды_1']):
            items.append(r['Категория_Субаренды_1'])
        if pd.notnull(r['Категория_Субаренды_2']):
            items.append(r['Категория_Субаренды_2'])
        if len(set(items)) >= 2:
            sub_baskets.append(list(set(items)))

    sublease_rules_df = pd.DataFrame()
    if len(sub_baskets) >= 10:
        te_s = TransactionEncoder()
        df_s = pd.DataFrame(te_s.fit(sub_baskets).transform(sub_baskets), columns=te_s.columns_)
        freq_s = fpgrowth(df_s, min_support=0.1, use_colnames=True, max_len=3)
        if not freq_s.empty:
            r_s = association_rules(freq_s, metric="confidence", min_threshold=0.25)
            r_s = r_s[r_s['consequents'].apply(lambda x: len(x) == 1)].copy()
            r_s['Антецедент'] = r_s['antecedents'].apply(lambda x: ' + '.join(sorted(list(x))))
            r_s['Следствие'] = r_s['consequents'].apply(lambda x: list(x)[0])
            sublease_rules_df = r_s[['Антецедент', 'Следствие', 'support', 'confidence', 'lift']].sort_values(
                by=['confidence', 'lift'], ascending=[False, False]
            )
        print(f" -> Уровень 2 (Субаренда Shop-in-Shop): {len(sub_baskets)} корзин, извлечено {len(sublease_rules_df)} правил FP-Growth.")
    else:
        print(f" -> Уровень 2 (Субаренда Shop-in-Shop): найдено только {len(sub_baskets)} корзин (< 10) — включен каскадный фолбэк на правила здания + экспертную матрицу.")

    return synergy_matrix, building_rules_df, sublease_rules_df


def calculate_building_quotas(df_lots_processed):
    """Вычисляет квоты (75-й перцентиль) числа арендаторов одной категории на 1 здание."""
    occupied = df_lots_processed[df_lots_processed['Статус_Освоения'] == 'Занято']
    bld_counts = occupied.groupby(['Адрес_Здания', 'Основная_Категория']).size().unstack(fill_value=0)
    per_bld_q75 = bld_counts.quantile(0.75).apply(lambda v: max(1, math.ceil(v))).to_dict()
    return per_bld_q75


def run_ml_benchmark(df_ml):
    """
    Обучает и бенчмаркает CatBoost и Random Forest
    на реальном датасете Академического с 5-Fold Stratified CV.
    """
    print("\n" + "=" * 80)
    print(" БЕНЧМАРК АЛГОРИТМОВ: CATBOOST VS RANDOM FOREST НА ЭМПИРИЧЕСКИХ ДАННЫХ")
    print("=" * 80)

    num_cols = ['Площадь_м2', 'Высота_м', 'Витринный_фронт_м', 'Мощность_кВт']
    cat_cols = ['Вход', 'Витрины', 'Второй_вход', 'Этаж']
    features = num_cols + cat_cols

    cat_counts = df_ml['Категория'].value_counts()
    valid_cats = cat_counts[cat_counts >= 5].index
    df_filtered = df_ml[df_ml['Категория'].isin(valid_cats)].copy()

    X = df_filtered[features]
    y = df_filtered['Категория']

    print(f"Обучающая выборка (классы с >= 5 прецедентами): {len(X)} записей, {len(valid_cats)} классов.")

    preprocessor = ColumnTransformer(
        transformers=[
            ('num', 'passthrough', num_cols),
            ('cat', OneHotEncoder(handle_unknown='ignore'), cat_cols)
        ]
    )
    rf_clf = RandomForestClassifier(n_estimators=150, max_depth=8, class_weight='balanced', random_state=42)
    rf_pipeline = Pipeline([('prep', preprocessor), ('model', rf_clf)])

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    rf_oof_probs = cross_val_predict(rf_pipeline, X, y, cv=skf, method='predict_proba')
    rf_classes = np.sort(y.unique())
    rf_preds = rf_classes[np.argmax(rf_oof_probs, axis=1)]
    rf_acc = accuracy_score(y, rf_preds)
    rf_f1 = f1_score(y, rf_preds, average='macro')
    rf_ll = log_loss(y, rf_oof_probs, labels=rf_classes)

    cb_oof_probs = np.zeros((len(X), len(rf_classes)))
    for tr_idx, val_idx in skf.split(X, y):
        m = cb.CatBoostClassifier(
            iterations=180, learning_rate=0.06, depth=5,
            auto_class_weights='Balanced', cat_features=cat_cols, random_seed=42, verbose=0
        )
        m.fit(X.iloc[tr_idx], y.iloc[tr_idx])
        cb_oof_probs[val_idx] = m.predict_proba(X.iloc[val_idx])

    cb_preds = rf_classes[np.argmax(cb_oof_probs, axis=1)]
    cb_acc = accuracy_score(y, cb_preds)
    cb_f1 = f1_score(y, cb_preds, average='macro')
    cb_ll = log_loss(y, cb_oof_probs, labels=rf_classes)

    print("\n[РЕЗУЛЬТАТЫ ЧЕСТНОЙ 5-FOLD STRATIFIED CV]")
    print(f" * Random Forest:  Accuracy = {rf_acc:.1%} | Macro F1 = {rf_f1:.3f} | LogLoss = {rf_ll:.3f}")
    print(f" * CatBoost:       Accuracy = {cb_acc:.1%} | Macro F1 = {cb_f1:.3f} | LogLoss = {cb_ll:.3f}")

    # Финальная модель на всех валидных классах (без жесткого перекоса весов для мягких вероятностей в BIM)
    cb_clf = cb.CatBoostClassifier(
        iterations=200, learning_rate=0.06, depth=5,
        cat_features=cat_cols, random_seed=42, verbose=0
    )
    cb_clf.fit(X, y)

    feat_importances = cb_clf.get_feature_importance()
    fi_series = pd.Series(feat_importances, index=features).sort_values(ascending=False)
    print("\n[ТОП ФАКТОРОВ ВЫБОРА ФУНКЦИИ (CATBOOST FEATURE IMPORTANCE)]")
    for f_name, imp in fi_series.items():
        print(f" - {f_name:<20}: {imp:.1f}%")

    return cb_clf, fi_series


def check_bim_hard_constraints(category, s_val, h_val, has_second_door, has_vitrina, okved_set, bim_constraints):
    """
    Проверяет физико-нормативные (выведенные из данных) и ОКВЭД-ограничения BIM-лота.
    Возвращает (is_valid, reason).
    """
    if okved_set:
        allowed_okveds = CATEGORY_OKVED_MAP.get(category)
        if allowed_okveds and not allowed_okveds.intersection(okved_set):
            return False, "Несовместимо по ОКВЭД_Кандидаты"

    reqs = bim_constraints.get(category)
    if reqs:
        min_h, min_s, need_2nd_door, need_vitrina = reqs
        if h_val < min_h:
            return False, f"Высота {h_val}м < {min_h}м (Q05)"
        if s_val < min_s:
            return False, f"Площадь {s_val}м² < {min_s}м² (Q05)"
        if need_2nd_door and has_second_door != 'Да':
            return False, "Нет второго входа для разгрузки"
        if need_vitrina and has_vitrina == 'Нет':
            return False, "Отсутствуют витрины"

    return True, "OK"


def select_sublease_by_synergy(anchor_cat, s_raw, okved_set, sublease_rules_df, synergy_matrix, sub_thresholds, compact_formats):
    """Подбирает субарендаторов (Shop-in-Shop) с приоритетом FP-Growth, порогами из субаренды и проверкой ОКВЭД."""
    sub1_min_s, sub2_min_s, s_sub1_unit, s_sub2_unit = sub_thresholds
    candidates = []

    # 1. Пробуем правила уровня 2 (внутрилотная субаренда FP-Growth)
    if not sublease_rules_df.empty:
        matched = sublease_rules_df[sublease_rules_df['Антецедент'] == anchor_cat]
        candidates.extend(matched['Следствие'].tolist())

    # 2. Каскад на правила уровня 1 (синергия в здании из FP-Growth)
    if anchor_cat in synergy_matrix.index:
        row_lifts = synergy_matrix.loc[anchor_cat].sort_values(ascending=False)
        for cat, lft in row_lifts.items():
            if cat != anchor_cat and lft > 1.05 and cat not in candidates:
                candidates.append(cat)

    # 3. Резерв из экспертной матрицы
    for cat in SUBLEASE_SYNERGY_RULES.get(anchor_cat, []):
        if cat not in candidates:
            candidates.append(cat)

    valid_subs = []
    for c in candidates:
        if c == anchor_cat or c not in compact_formats:
            continue
        if okved_set and CATEGORY_OKVED_MAP.get(c) and not CATEGORY_OKVED_MAP[c].intersection(okved_set):
            continue
        valid_subs.append(c)

    sub1_cat, sub1_s, sub2_cat, sub2_s = None, 0.0, None, 0.0
    if s_raw >= sub1_min_s and len(valid_subs) >= 1:
        sub1_cat = valid_subs[0]
        sub1_s = s_sub1_unit
    if s_raw >= sub2_min_s and len(valid_subs) >= 2:
        sub2_cat = valid_subs[1]
        sub2_s = s_sub2_unit

    return sub1_cat, sub1_s, sub2_cat, sub2_s


def simulate_bim_shop_in_shop(cb_model, df_lots_processed, synergy_matrix=None, sublease_rules_df=None):
    """
    Применяет обученную модель к лотам цифровой BIM-топологии с:
    - жестким фильтром BIM (высота, площадь, 2-й вход, ОКВЭД_Кандидаты),
    - балансировкой квот (Q75) по корпусу и комплексу,
    - перевзвешиванием по синергии FP-Growth и расчетом Shop-in-Shop + МПТ.
    """
    print("\n" + "=" * 80)
    print(" МОДЕЛИРОВАНИЕ ДЛЯ BIM-ЛОТОВ: BIM-ФИЛЬТР + КВОТЫ + FP-GROWTH + МПТ")
    print("=" * 80)

    bim_path = 'data/vkr_stage3_2_topology_filtered.xlsx'
    if not os.path.exists(bim_path):
        bim_path = 'vkr_stage3_2_topology_filtered.xlsx'
    if not os.path.exists(bim_path):
        print(f"Предупреждение: Файл {bim_path} не найден. Пропуск BIM-моделирования.")
        return None

    df_bim = pd.read_excel(bim_path)
    print(f"Загружено {len(df_bim)} коммерческих пространств из цифровой BIM-модели.")

    if synergy_matrix is None or sublease_rules_df is None:
        synergy_matrix, _, sublease_rules_df = extract_two_level_synergy(df_lots_processed)

    per_bld_quotas = calculate_building_quotas(df_lots_processed)
    n_buildings_bim = max(1, df_bim['Корпус'].nunique()) if 'Корпус' in df_bim.columns else 1
    occupancy_rate = max(0.3, (df_lots_processed['Статус_Освоения'] == 'Занято').mean())
    complex_quotas = {cat: max(1, math.ceil(q * n_buildings_bim * occupancy_rate * 0.5)) for cat, q in per_bld_quotas.items()}

    bim_constraints = derive_bim_constraints_from_data(df_lots_processed)
    sub_thresholds = derive_sublease_thresholds_from_data(df_lots_processed)

    # Компактные форматы для островков субаренды определяются из данных (фактические субарендаторы + малые форматы по Q25 площади)
    occ = df_lots_processed[df_lots_processed['Статус_Освоения'] == 'Занято']
    q25_areas = occ.groupby('Основная_Категория')['Площадь_Основного_м2'].quantile(0.25)
    median_lot_area = float(occ['Площадь_Основного_м2'].median())
    sub_cats_observed = set(df_lots_processed['Категория_Субаренды_1'].dropna()).union(
        set(df_lots_processed['Категория_Субаренды_2'].dropna())
    )
    compact_formats = sub_cats_observed.union(set(q25_areas[q25_areas <= median_lot_area].index))

    X_bim = pd.DataFrame({
        'Площадь_м2': df_bim['Площадь (м2)'].astype(float),
        'Высота_м': df_bim['Высота (м)'].astype(float),
        'Витринный_фронт_м': df_bim['Витринный_фронт_м'].astype(float),
        'Мощность_кВт': df_bim['Мощность_кВт'].astype(float),
        'Вход': df_bim['Уличная дверь (3D)'].apply(lambda x: 'Улица' if str(x).strip().lower() == 'да' else 'Двор'),
        'Витрины': df_bim['Витрины/Окна (3D)'].apply(lambda x: 'Да' if str(x).strip().lower() == 'да' else 'Нет'),
        'Второй_вход': df_bim['Второй_вход'].astype(str),
        'Этаж': df_bim['Уровень'].apply(map_level)
    })

    classes = list(cb_model.classes_)
    probs = cb_model.predict_proba(X_bim)

    # Сортируем от крупных лотов к мелким: сначала размещаем якоря
    sort_idx = df_bim.sort_values(by='Площадь (м2)', ascending=False).index
    complex_counts = {}
    bld_tenants = {}
    bim_results = [None] * len(df_bim)
    gamma_synergy = 0.35

    for i in sort_idx:
        row = df_bim.loc[i]
        corp = row.get('Корпус', 1)
        s_raw = float(row['Площадь (м2)'])
        h_raw = float(row['Высота (м)'])
        has_2nd = str(row.get('Второй_вход', 'Нет')).strip()
        has_vit = X_bim.loc[i, 'Витрины']
        okved_raw = row.get('ОКВЭД_Кандидаты', '')
        okved_set = {c.strip() for c in str(okved_raw).split('|') if c.strip()} if pd.notnull(okved_raw) else set()

        prev_in_bld = bld_tenants.get(corp, [])
        p_row = probs[i]

        valid_candidates = []
        fallback_candidates = []

        for c_idx, cat in enumerate(classes):
            base_p = float(p_row[c_idx])
            if prev_in_bld and cat in synergy_matrix.columns:
                lifts = [synergy_matrix.loc[p, cat] for p in prev_in_bld if p in synergy_matrix.index]
                avg_lift = float(np.mean(lifts)) if lifts else 1.0
            else:
                avg_lift = 1.0

            score = base_p * (1.0 + gamma_synergy * max(0.0, avg_lift - 1.0))
            is_ok, reason = check_bim_hard_constraints(cat, s_raw, h_raw, has_2nd, has_vit, okved_set, bim_constraints)
            item = (cat, score, base_p, avg_lift, reason)
            if is_ok:
                valid_candidates.append(item)
            else:
                fallback_candidates.append(item)

        valid_candidates.sort(key=lambda x: x[1], reverse=True)
        fallback_candidates.sort(key=lambda x: x[1], reverse=True)

        chosen, chosen_prob, chosen_lift, status_note = None, 0.0, 1.0, 'В квоте (BIM OK)'
        for cat, score, base_p, lft, _ in valid_candidates:
            # Не дублируем одну и ту же категорию в одном корпусе, если есть альтернатива
            if cat in prev_in_bld:
                continue
            if complex_counts.get(cat, 0) < complex_quotas.get(cat, 2):
                chosen, chosen_prob, chosen_lift = cat, base_p, lft
                break

        if not chosen and valid_candidates:
            chosen, _, chosen_prob, chosen_lift, _ = valid_candidates[0]
            status_note = 'Сверх квоты (BIM OK)'
        elif not chosen and fallback_candidates:
            chosen, _, chosen_prob, chosen_lift, reason = fallback_candidates[0]
            status_note = f'Резерв ({reason})'

        complex_counts[chosen] = complex_counts.get(chosen, 0) + 1
        bld_tenants.setdefault(corp, []).append(chosen)

        sub1_cat, sub1_s, sub2_cat, sub2_s = select_sublease_by_synergy(
            chosen, s_raw, okved_set, sublease_rules_df, synergy_matrix, sub_thresholds, compact_formats
        )
        s_anchor_eff = s_raw - sub1_s - sub2_s

        mpt_anchor = calculate_mpt_jobs(chosen, s_anchor_eff)
        mpt_sub1 = calculate_mpt_jobs(sub1_cat, sub1_s) if sub1_cat else 0.0
        mpt_sub2 = calculate_mpt_jobs(sub2_cat, sub2_s) if sub2_cat else 0.0
        mpt_lot_total = round(mpt_anchor + mpt_sub1 + mpt_sub2, 1)

        scenario_desc = f"Якорь: {chosen} ({chosen_prob:.0%})"
        if sub1_cat:
            scenario_desc += f" + Субаренда: {sub1_cat} ({int(sub1_s)} м²)"
        if sub2_cat:
            scenario_desc += f" + Островок: {sub2_cat} ({int(sub2_s)} м²)"

        bim_results[i] = {
            'Корпус': corp,
            'GlobalId': row.get('GlobalId', f'BIM-{i+1}'),
            'Уровень': row['Уровень'],
            'Площадь_BIM_м2': s_raw,
            'Высота_м': h_raw,
            'Сценарий_Аренды': scenario_desc,
            'Основной_Якорь': chosen,
            'Уверенность_ML': f"{chosen_prob:.1%}",
            'Синергия_Lift': round(chosen_lift, 2),
            'Статус_BIM_Квота': status_note,
            'Площадь_Якоря_м2': s_anchor_eff,
            'МПТ_Якорь': mpt_anchor,
            'Субаренда_1': sub1_cat if sub1_cat else '-',
            'МПТ_Субаренда_1': mpt_sub1,
            'Субаренда_2': sub2_cat if sub2_cat else '-',
            'МПТ_Субаренда_2': mpt_sub2,
            'ИТОГО_МПТ_ЛОТА': mpt_lot_total
        }

    df_bim_assigned = pd.DataFrame(bim_results)
    total_bim_mpt = df_bim_assigned['ИТОГО_МПТ_ЛОТА'].sum()
    total_bim_area = df_bim['Площадь (м2)'].sum()

    print(f"\n[ИТОГ BIM-РАСПРЕДЕЛЕНИЯ]")
    print(f" * Уникальных категорий в ЖК:            {df_bim_assigned['Основной_Якорь'].nunique()} видов")
    print(f" * Суммарная площадь коммерческих лотов: {total_bim_area:.1f} м²")
    print(f" * Суммарный прогноз создаваемых МПТ:     {total_bim_mpt:.1f} рабочих мест")
    print(f" * Плотность рабочих мест:                {total_bim_mpt / (total_bim_area / 1000):.1f} рабочих мест на 1000 м²")

    return df_bim_assigned


def export_reports(df_lots_processed, df_ml_dataset, df_bim_assigned, building_rules_df=None, sublease_rules_df=None):
    """Экспорт аналитических отчетов для магистерской диссертации."""
    os.makedirs('output', exist_ok=True)

    report_path = 'output/vkr_mpt_district_analytics.xlsx'
    with pd.ExcelWriter(report_path, engine='openpyxl') as writer:
        df_lots_processed.to_excel(writer, sheet_name='Лоты_и_МПТ', index=False)
        df_ml_dataset.to_excel(writer, sheet_name='Датасет_ML_Unpivoted', index=False)

        cat_summary = df_lots_processed.groupby('Основная_Категория').agg(
            Количество_Лотов=('ID_Лота', 'count'),
            Суммарная_Площадь_м2=('Площадь_Основного_м2', 'sum'),
            Суммарные_МПТ=('МПТ_Основной', 'sum')
        ).reset_index().sort_values('Суммарные_МПТ', ascending=False)
        cat_summary.to_excel(writer, sheet_name='МПТ_по_Категориям', index=False)

        bld_summary = df_lots_processed.groupby('Адрес_Здания').agg(
            Лотов_Всего=('ID_Лота', 'count'),
            Занятых_Лотов=('Статус_Освоения', lambda x: (x == 'Занято').sum()),
            Вакантных_Лотов=('Статус_Освоения', lambda x: (x == 'Вакантно').sum()),
            Суммарная_Площадь_м2=('Площадь_общая_м2', 'sum'),
            Суммарно_МПТ=('МПТ_Всего_по_Лоту', 'sum')
        ).reset_index().sort_values('Суммарно_МПТ', ascending=False)
        bld_summary.to_excel(writer, sheet_name='МПТ_по_Зданиям', index=False)

    print(f"\n💾 [OK] Аналитический отчет по МПТ сохранен в: {report_path}")

    if df_bim_assigned is not None:
        bim_out_path = 'output/vkr_bim_symbiosis_assigned.xlsx'
        df_bim_assigned.to_excel(bim_out_path, index=False)
        print(f"💾 [OK] Результаты BIM Shop-in-Shop сохранены в: {bim_out_path}")

    if building_rules_df is not None or sublease_rules_df is not None:
        rules_path = 'output/vkr_two_level_fpgrowth_rules.xlsx'
        with pd.ExcelWriter(rules_path, engine='openpyxl') as writer:
            (building_rules_df if building_rules_df is not None else pd.DataFrame()).to_excel(
                writer, sheet_name='Синергия_Зданий_FP', index=False
            )
            (sublease_rules_df if sublease_rules_df is not None else pd.DataFrame()).to_excel(
                writer, sheet_name='Субаренда_FP', index=False
            )
        print(f"💾 [OK] Двухуровневые правила FP-Growth сохранены в: {rules_path}")


def main():
    print("=" * 80)
    print(" ЗАПУСК СИСТЕМЫ VKR COMMERCIAL & MPT ENGINE (ЦИФРОВОЙ УРБАНИЗМ)")
    print("=" * 80)

    reg_path = find_registry_file()
    df_lots, df_ml = load_and_preprocess_registry(reg_path)

    total_area = df_lots['Площадь_общая_м2'].sum()
    total_mpt = df_lots['МПТ_Всего_по_Лоту'].sum()
    occupied_count = (df_lots['Статус_Освоения'] == 'Занято').sum()
    vacant_count = (df_lots['Статус_Освоения'] == 'Вакантно').sum()

    print("\n[ФАКТИЧЕСКИЙ БАЛАНС РАЙОНА АКАДЕМИЧЕСКИЙ]")
    print(f" * Лотов исследовано:             {len(df_lots)} ед.")
    print(f" * Из них освоено бизнесом:       {occupied_count} ({occupied_count/len(df_lots):.1%})")
    print(f" * Вакантно / Резерв площадей:    {vacant_count} ({vacant_count/len(df_lots):.1%})")
    print(f" * Суммарная площадь помещений:   {total_area:,.1f} м²")
    print(f" * Фактически создано МПТ:        {total_mpt:,.1f} рабочих мест")
    print(f" * Средняя плотность занятости:   {total_mpt / (total_area / 1000):.1f} раб. мест / 1000 м²")

    synergy_matrix, bld_rules, sub_rules = extract_two_level_synergy(df_lots)
    cb_model, fi_series = run_ml_benchmark(df_ml)
    df_bim_assigned = simulate_bim_shop_in_shop(cb_model, df_lots, synergy_matrix, sub_rules)
    export_reports(df_lots, df_ml, df_bim_assigned, bld_rules, sub_rules)

    print("\n" + "=" * 80)
    print(" ВСЕ РАСЧЕТЫ И АДАПТАЦИИ УСПЕШНО ВЫПОЛНЕНЫ!")
    print("=" * 80)


if __name__ == '__main__':
    main()
