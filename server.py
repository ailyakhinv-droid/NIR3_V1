# -*- coding: utf-8 -*-
import os
import sys

# Автопереключение на Python 3 (.venv)
if sys.version_info[0] < 3:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    venv_py = os.path.join(base_dir, ".venv", "Scripts", "python.exe")
    if os.path.exists(venv_py):
        os.execv(venv_py, [venv_py] + sys.argv)
    else:
        os.system('py -3 "{}"'.format(os.path.abspath(__file__)))
        sys.exit(0)

os.environ["OPENBLAS_NUM_THREADS"] = "1"

import io
import json
import math
import time
import base64
import contextlib
import http.server
import socketserver

import numpy as np
import pandas as pd
import catboost as cb
from scipy.stats import wilcoxon
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import GroupKFold, StratifiedKFold, cross_val_predict
from sklearn.metrics import accuracy_score, f1_score, log_loss
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import vkr_mpt_commercial_engine as engine

PORT = 8000
RUN_CACHE = {}
AB_CACHE_PATH = os.path.join(BASE_DIR, "output", "ab_test_cache.json")


def _resolve_dataset_path(dataset_name, custom_path=None):
    if custom_path and os.path.exists(custom_path):
        return custom_path, os.path.basename(custom_path)
    if dataset_name == "reestr_v2":
        p = os.path.join(BASE_DIR, "РЕЕСТР_СБОРА_ДАННЫХ_КРТ_v2.xlsx")
        if os.path.exists(p):
            return p, "РЕЕСТР_СБОРА_ДАННЫХ_КРТ_v2.xlsx"
    p_main = os.path.join(BASE_DIR, "РЕЕСТР_ДЛЯ_ОБХОДА_АРЕНДАТОРЫ_АКАДЕМ.xlsx")
    if os.path.exists(p_main):
        return p_main, "РЕЕСТР_ДЛЯ_ОБХОДА_АРЕНДАТОРЫ_АКАДЕМ.xlsx"
    p_data = os.path.join(BASE_DIR, "data", "РЕЕСТР_ДЛЯ_ОБХОДА_АРЕНДАТОРЫ_АКАДЕМ.xlsx")
    return p_data, "data/РЕЕСТР_ДЛЯ_ОБХОДА_АРЕНДАТОРЫ_АКАДЕМ.xlsx"


def _evaluate_models_fast(df_ml):
    """Честный 5-Fold Stratified CV для RF и CatBoost с возвратом метрик."""
    num_cols = ['Площадь_м2', 'Высота_м', 'Витринный_фронт_м', 'Мощность_кВт']
    cat_cols = ['Вход', 'Витрины', 'Второй_вход', 'Этаж']
    features = num_cols + cat_cols

    cat_counts = df_ml['Категория'].value_counts()
    valid_cats = cat_counts[cat_counts >= 5].index
    df_f = df_ml[df_ml['Категория'].isin(valid_cats)].copy()

    X = df_f[features]
    y = df_f['Категория']
    classes_sorted = np.sort(y.unique())

    preprocessor = ColumnTransformer(
        transformers=[
            ('num', 'passthrough', num_cols),
            ('cat', OneHotEncoder(handle_unknown='ignore'), cat_cols)
        ]
    )
    rf_clf = RandomForestClassifier(n_estimators=150, max_depth=8, class_weight='balanced', random_state=42)
    rf_pipe = Pipeline([('prep', preprocessor), ('model', rf_clf)])
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    rf_oof = cross_val_predict(rf_pipe, X, y, cv=skf, method='predict_proba')
    rf_preds = classes_sorted[np.argmax(rf_oof, axis=1)]
    rf_metrics = {
        "acc": round(float(accuracy_score(y, rf_preds)) * 100, 1),
        "macro_f1": round(float(f1_score(y, rf_preds, average='macro')), 3),
        "logloss": round(float(log_loss(y, rf_oof, labels=classes_sorted)), 3),
    }

    cb_oof = np.zeros((len(X), len(classes_sorted)))
    for tr_idx, val_idx in skf.split(X, y):
        m = cb.CatBoostClassifier(
            iterations=150, learning_rate=0.07, depth=5,
            auto_class_weights='Balanced', cat_features=cat_cols,
            thread_count=4, random_seed=42, verbose=0
        )
        m.fit(X.iloc[tr_idx], y.iloc[tr_idx])
        cb_oof[val_idx] = m.predict_proba(X.iloc[val_idx])

    cb_preds = classes_sorted[np.argmax(cb_oof, axis=1)]
    # Top-3 OOF
    top3_idx = np.argsort(cb_oof, axis=1)[:, -3:]
    y_arr = y.values
    top3_hits = [1 if y_arr[i] in classes_sorted[top3_idx[i]] else 0 for i in range(len(y_arr))]

    cb_metrics = {
        "acc": round(float(accuracy_score(y, cb_preds)) * 100, 1),
        "top3": round(float(np.mean(top3_hits)) * 100, 1),
        "macro_f1": round(float(f1_score(y, cb_preds, average='macro')), 3),
        "logloss": round(float(log_loss(y, cb_oof, labels=classes_sorted)), 3),
        "n_samples": int(len(X)),
        "n_classes": int(len(valid_cats)),
    }

    cb_full = cb.CatBoostClassifier(
        iterations=180, learning_rate=0.06, depth=5,
        cat_features=cat_cols, thread_count=4, random_seed=42, verbose=0
    )
    cb_full.fit(X, y)
    fi = pd.Series(cb_full.get_feature_importance(), index=features).sort_values(ascending=False)
    return cb_full, fi, cb_metrics, rf_metrics


def run_live_pipeline(dataset_name="reestr_obkhod", custom_path=None, force=False):
    """Запускает реальный конвейер vkr_mpt_commercial_engine без статических заглушек."""
    t0 = time.time()
    reg_path, ds_file_label = _resolve_dataset_path(dataset_name, custom_path)
    src_mtime = os.path.getmtime(reg_path) if os.path.exists(reg_path) else 0.0
    cache_key = f"{dataset_name}:{custom_path or ''}"
    disk_cache_path = os.path.join(BASE_DIR, "output", f"pipeline_cache_{dataset_name}.json")

    if not force and cache_key in RUN_CACHE and RUN_CACHE[cache_key].get("source_mtime") == src_mtime:
        cached = dict(RUN_CACHE[cache_key])
        cached["from_cache"] = True
        return cached

    if not force and not custom_path and os.path.exists(disk_cache_path):
        try:
            with open(disk_cache_path, 'r', encoding='utf-8') as f:
                disk_data = json.load(f)
            if disk_data.get("source_mtime") == src_mtime and disk_data.get("success"):
                RUN_CACHE[cache_key] = disk_data
                disk_data["from_cache"] = True
                return disk_data
        except Exception:
            pass

    log_buf = io.StringIO()
    with contextlib.redirect_stdout(log_buf):
        df_lots, df_ml = engine.load_and_preprocess_registry(reg_path)
        synergy_matrix, bld_rules, sub_rules = engine.extract_two_level_synergy(df_lots)
        cb_model, fi_series, cb_metrics, rf_metrics = _evaluate_models_fast(df_ml)
        bim_constraints = engine.derive_bim_constraints_from_data(df_lots)
        sub_thresholds = engine.derive_sublease_thresholds_from_data(df_lots)
        df_bim_assigned = engine.simulate_bim_shop_in_shop(cb_model, df_lots, synergy_matrix, sub_rules)
        engine.export_reports(df_lots, df_ml, df_bim_assigned, bld_rules, sub_rules)

    raw_logs = [line for line in log_buf.getvalue().splitlines() if line.strip()]

    # Диагностика пропусков исходного реестра
    total_lots = int(len(df_lots))
    occupied_count = int((df_lots['Статус_Освоения'] == 'Занято').sum())
    vacant_count = int((df_lots['Статус_Освоения'] == 'Вакантно').sum())
    total_area = float(df_lots['Площадь_общая_м2'].sum())
    total_mpt = float(df_lots['МПТ_Всего_по_Лоту'].sum())
    district_density = round(total_mpt / (total_area / 1000.0), 1) if total_area > 0 else 0.0

    # Форматирование BIM-лотов для интерфейса
    lots_out = []
    bim_area = 0.0
    bim_mpt = 0.0
    if df_bim_assigned is not None and not df_bim_assigned.empty:
        bim_area = float(df_bim_assigned['Площадь_BIM_м2'].sum())
        bim_mpt = round(float(df_bim_assigned['ИТОГО_МПТ_ЛОТА'].sum()), 1)
        for idx, r in df_bim_assigned.iterrows():
            subs = []
            if r['Субаренда_1'] != '-':
                subs.append(f"+ {r['Субаренда_1']} ({r['МПТ_Субаренда_1']} мест)")
            if r['Субаренда_2'] != '-':
                subs.append(f"+ {r['Субаренда_2']} ({r['МПТ_Субаренда_2']} мест)")
            sub_str = "; ".join(subs) if subs else "Без субаренды"
            lots_out.append({
                "id": f"Лот {idx + 1}",
                "global_id": str(r['GlobalId']),
                "corp": int(r['Корпус']) if str(r['Корпус']).isdigit() else str(r['Корпус']),
                "area": round(float(r['Площадь_BIM_м2']), 1),
                "h": round(float(r['Высота_м']), 2),
                "business": str(r['Основной_Якорь']),
                "conf": str(r['Уверенность_ML']),
                "lift": float(r['Синергия_Lift']),
                "status": str(r['Статус_BIM_Квота']),
                "sub": sub_str,
                "jobs": round(float(r['ИТОГО_МПТ_ЛОТА']), 1),
                "reason": f"Lift {r['Синергия_Lift']} | {r['Статус_BIM_Квота']}",
            })

    ppt_baseline = round(bim_area / 20.0, 1) if bim_area > 0 else 68.0
    delta_jobs = round(bim_mpt - ppt_baseline, 1)
    delta_pct = f"{'+' if delta_jobs >= 0 else ''}{int(round((delta_jobs / ppt_baseline) * 100))}%" if ppt_baseline > 0 else "0%"

    # Топ правил FP-Growth
    top_fp_rules = []
    if bld_rules is not None and not bld_rules.empty:
        for _, rr in bld_rules.head(12).iterrows():
            top_fp_rules.append({
                "antecedent": str(rr['Антецедент']),
                "consequent": str(rr['Следствие']),
                "support": round(float(rr['support']), 3),
                "confidence": round(float(rr['confidence']) * 100, 1),
                "lift": round(float(rr['lift']), 2),
            })

    # Топ порогов BIM Q05
    bim_constraints_list = [
        {
            "category": cat,
            "min_h": vals[0],
            "min_s": vals[1],
            "need_2nd_door": bool(vals[2]),
            "need_vitrina": bool(vals[3]),
        }
        for cat, vals in sorted(bim_constraints.items(), key=lambda x: x[1][1], reverse=True)[:10]
    ]

    # Топ категорий района
    cat_counts_list = []
    for cat, cnt in df_lots[df_lots['Статус_Освоения'] == 'Занято']['Основная_Категория'].value_counts().head(8).items():
        cat_counts_list.append({"category": str(cat), "count": int(cnt)})

    # Корзин субаренды
    sub_baskets_cnt = int(df_lots['Категория_Субаренды_1'].notna().sum())

    res = {
        "success": True,
        "source_mtime": src_mtime,
        "dataset": dataset_name,
        "dataset_name": ds_file_label,
        "dataset_label": (
            f"BIM-модель (20 лотов) на базе {ds_file_label}"
            if dataset_name == "bim_model"
            else f"{ds_file_label} ({total_lots} лотов)"
        ),
        "total_rows": total_lots,
        "occupied_count": occupied_count,
        "vacant_count": vacant_count,
        "vacant_pct": round(vacant_count / total_lots * 100, 1) if total_lots else 0.0,
        "district_area": round(total_area, 1),
        "district_mpt": round(total_mpt, 1),
        "district_density": district_density,
        "ml_samples": cb_metrics["n_samples"],
        "ml_classes": cb_metrics["n_classes"],
        "acc": f"{cb_metrics['acc']}%",
        "top3": f"{cb_metrics['top3']}%",
        "macro_f1": cb_metrics["macro_f1"],
        "logloss": cb_metrics["logloss"],
        "rf_acc": f"{rf_metrics['acc']}%",
        "rf_macro_f1": rf_metrics["macro_f1"],
        "rf_logloss": rf_metrics["logloss"],
        "acc_diff": f"Top-3: {cb_metrics['top3']}% | LogLoss {cb_metrics['logloss']} vs RF {rf_metrics['logloss']}",
        "shap_labels": [str(k) for k in fi_series.index.tolist()],
        "shap_factors": [round(float(v), 1) for v in fi_series.values.tolist()],
        "mpt_nir": bim_mpt,
        "mpt_ppt": ppt_baseline,
        "bim_area": round(bim_area, 1),
        "bim_density": round(bim_mpt / (bim_area / 1000.0), 1) if bim_area > 0 else 0.0,
        "bim_unique_cats": int(df_bim_assigned['Основной_Якорь'].nunique()) if df_bim_assigned is not None else 0,
        "delta_jobs": delta_jobs,
        "delta_pct": delta_pct,
        "fp_building_rules_count": int(len(bld_rules)) if bld_rules is not None else 0,
        "fp_sublease_baskets": sub_baskets_cnt,
        "fp_sublease_mode": "Data-driven FP-Growth" if sub_baskets_cnt >= 10 else f"Каскадный фолбэк ({sub_baskets_cnt} < 10 корзин)",
        "fp_rules": top_fp_rules,
        "sublease_thresholds": {
            "sub1_min_s": sub_thresholds[0],
            "sub2_min_s": sub_thresholds[1],
            "sub1_unit": sub_thresholds[2],
            "sub2_unit": sub_thresholds[3],
        },
        "bim_constraints": bim_constraints_list,
        "district_top_cats": cat_counts_list,
        "lots": lots_out,
        "logs": raw_logs,
        "time": round(time.time() - t0, 2),
    }

    RUN_CACHE[cache_key] = res
    if not custom_path:
        os.makedirs(os.path.dirname(disk_cache_path), exist_ok=True)
        with open(disk_cache_path, 'w', encoding='utf-8') as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
    return res


def run_ab_test_live(dataset_name="reestr_obkhod", custom_path=None):
    """Ретроспективный A/B-тест (6-Fold GroupKFold по зданиям): Вариант A (чистый ML) vs Вариант B (наш метод)."""
    t0 = time.time()
    reg_path, ds_file_label = _resolve_dataset_path(dataset_name, custom_path)

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        df_lots, df_ml = engine.load_and_preprocess_registry(reg_path)

    occ_lots = df_lots[df_lots['Статус_Освоения'] == 'Занято'].copy()
    all_cats = sorted(occ_lots['Основная_Категория'].unique().tolist())

    bld_sizes = occ_lots.groupby('Адрес_Здания').size()
    test_buildings = bld_sizes[bld_sizes >= 3].index.tolist()
    if len(test_buildings) < 6:
        return {"success": False, "error": "Недостаточно зданий (>=3 лота) для 6-Fold GroupKFold."}

    num_cols = ['Площадь_м2', 'Высота_м', 'Витринный_фронт_м', 'Мощность_кВт']
    cat_cols = ['Вход', 'Витрины', 'Второй_вход', 'Этаж']
    features = num_cols + cat_cols

    def shannon_entropy(labels):
        if not labels:
            return 0.0
        counts = pd.Series(labels).value_counts(normalize=True)
        return float(-(counts * np.log2(counts + 1e-12)).sum())

    def cosine_sim(true_labels, pred_labels):
        v1 = np.array([true_labels.count(c) for c in all_cats], dtype=float).reshape(1, -1)
        v2 = np.array([pred_labels.count(c) for c in all_cats], dtype=float).reshape(1, -1)
        if v1.sum() == 0 or v2.sum() == 0:
            return 0.0
        return float(cosine_similarity(v1, v2)[0, 0])

    records = []
    top1_a_all, top1_b_all, top3_all = [], [], []
    target_lots = occ_lots[occ_lots['Адрес_Здания'].isin(test_buildings)].copy()
    gkf = GroupKFold(n_splits=6)

    for _, val_idx in gkf.split(target_lots, groups=target_lots['Адрес_Здания']):
        fold_blds = target_lots.iloc[val_idx]['Адрес_Здания'].unique().tolist()
        train_lots = df_lots[~df_lots['Адрес_Здания'].isin(fold_blds)].copy()
        train_ml = df_ml[~df_ml['Адрес_Здания'].isin(fold_blds)].copy()
        cat_counts = train_ml['Категория'].value_counts()
        valid_cats = cat_counts[cat_counts >= 5].index
        train_ml_f = train_ml[train_ml['Категория'].isin(valid_cats)].copy()

        model = cb.CatBoostClassifier(
            iterations=150, learning_rate=0.07, depth=5,
            cat_features=cat_cols, thread_count=4, random_seed=42, verbose=0
        )
        model.fit(train_ml_f[features], train_ml_f['Категория'])
        classes = list(model.classes_)

        with contextlib.redirect_stdout(io.StringIO()):
            synergy_mat, _, sub_rules = engine.extract_two_level_synergy(train_lots)
            per_bld_quotas = engine.calculate_building_quotas(train_lots)
            bim_constraints = engine.derive_bim_constraints_from_data(train_lots)
            sub_thresholds = engine.derive_sublease_thresholds_from_data(train_lots)

        occ_tr = train_lots[train_lots['Статус_Освоения'] == 'Занято']
        q25_areas = occ_tr.groupby('Основная_Категория')['Площадь_Основного_м2'].quantile(0.25)
        med_area = float(occ_tr['Площадь_Основного_м2'].median())
        sub_obs = set(train_lots['Категория_Субаренды_1'].dropna()).union(set(train_lots['Категория_Субаренды_2'].dropna()))
        compact_formats = sub_obs.union(set(q25_areas[q25_areas <= med_area].index))

        for bld in fold_blds:
            test_lots = occ_lots[occ_lots['Адрес_Здания'] == bld].copy()
            test_lots = test_lots.sort_values(by='Площадь_общая_м2', ascending=False).reset_index(drop=True)
            X_test = pd.DataFrame({
                'Площадь_м2': test_lots['Площадь_общая_м2'].astype(float),
                'Высота_м': test_lots['Высота_м'].astype(float),
                'Витринный_фронт_м': test_lots['Площадь_общая_м2'].apply(lambda s: round(math.sqrt(s) * 0.85, 1)),
                'Мощность_кВт': test_lots.apply(
                    lambda r: float(r['Выделенная_мощность_кВт']) if pd.notnull(r['Выделенная_мощность_кВт']) else round(max(15.0, float(r['Площадь_общая_м2']) * 0.25), 1),
                    axis=1
                ),
                'Вход': test_lots['Вход'].astype(str),
                'Витрины': test_lots['Витрины'].astype(str),
                'Второй_вход': test_lots['Второй_вход'].astype(str),
                'Этаж': test_lots['Этаж'].astype(str),
            })

            probs = model.predict_proba(X_test)
            true_cats = test_lots['Основная_Категория'].tolist()
            true_mpt_sum = float(test_lots['МПТ_Всего_по_Лоту'].sum())

            pred_a_cats, pred_a_mpt = [], 0.0
            for idx, row in test_lots.iterrows():
                ranked = sorted(zip(classes, probs[idx]), key=lambda x: x[1], reverse=True)
                cat_a = ranked[0][0]
                pred_a_cats.append(cat_a)
                pred_a_mpt += engine.calculate_mpt_jobs(cat_a, float(row['Площадь_общая_м2']))
                top1_a_all.append(int(cat_a == row['Основная_Категория']))
                top3_all.append(int(row['Основная_Категория'] in [c for c, _ in ranked[:3]]))

            pred_b_cats, pred_b_mpt, bld_counts, placed = [], 0.0, {}, []
            gamma = 0.35
            for idx, row in test_lots.iterrows():
                s_raw = float(row['Площадь_общая_м2'])
                h_raw = float(row['Высота_м'])
                has_2nd = str(row['Второй_вход']).strip()
                has_vit = str(row['Витрины']).strip()

                valid_cands, fallback_cands = [], []
                for c_idx, cat in enumerate(classes):
                    base_p = float(probs[idx][c_idx])
                    if placed and cat in synergy_mat.columns:
                        lifts = [synergy_mat.loc[p, cat] for p in placed if p in synergy_mat.index]
                        avg_lift = float(np.mean(lifts)) if lifts else 1.0
                    else:
                        avg_lift = 1.0
                    score = base_p * (1.0 + gamma * max(0.0, avg_lift - 1.0))
                    is_ok, _ = engine.check_bim_hard_constraints(cat, s_raw, h_raw, has_2nd, has_vit, set(), bim_constraints)
                    (valid_cands if is_ok else fallback_cands).append((cat, score))

                valid_cands.sort(key=lambda x: x[1], reverse=True)
                fallback_cands.sort(key=lambda x: x[1], reverse=True)

                chosen = None
                for cat, _ in valid_cands:
                    if bld_counts.get(cat, 0) < per_bld_quotas.get(cat, 1):
                        chosen = cat
                        break
                if not chosen:
                    chosen = valid_cands[0][0] if valid_cands else fallback_cands[0][0]

                bld_counts[chosen] = bld_counts.get(chosen, 0) + 1
                placed.append(chosen)
                pred_b_cats.append(chosen)
                top1_b_all.append(int(chosen == row['Основная_Категория']))

                sub1, s1, sub2, s2 = engine.select_sublease_by_synergy(
                    chosen, s_raw, set(), sub_rules, synergy_mat, sub_thresholds, compact_formats
                )
                s_anc = max(15.0, s_raw - s1 - s2)
                pred_b_mpt += engine.calculate_mpt_jobs(chosen, s_anc)
                if sub1:
                    pred_b_mpt += engine.calculate_mpt_jobs(sub1, s1)
                if sub2:
                    pred_b_mpt += engine.calculate_mpt_jobs(sub2, s2)

            records.append({
                "building": str(bld),
                "lots": int(len(test_lots)),
                "mpt_fact": round(true_mpt_sum, 1),
                "mpt_a": round(pred_a_mpt, 1),
                "mpt_b": round(pred_b_mpt, 1),
                "mae_a": round(abs(pred_a_mpt - true_mpt_sum), 1),
                "mae_b": round(abs(pred_b_mpt - true_mpt_sum), 1),
                "cosine_a": round(cosine_sim(true_cats, pred_a_cats), 3),
                "cosine_b": round(cosine_sim(true_cats, pred_b_cats), 3),
                "entropy_fact": round(shannon_entropy(true_cats), 3),
                "entropy_a": round(shannon_entropy(pred_a_cats), 3),
                "entropy_b": round(shannon_entropy(pred_b_cats), 3),
            })

    df_ab = pd.DataFrame(records)
    p_cos = float(wilcoxon(df_ab['cosine_b'], df_ab['cosine_a']).pvalue)
    p_ent = float(wilcoxon(df_ab['entropy_b'], df_ab['entropy_a']).pvalue)
    p_mae = float(wilcoxon(df_ab['mae_b'], df_ab['mae_a']).pvalue)

    res = {
        "success": True,
        "dataset_name": ds_file_label,
        "n_buildings": int(len(df_ab)),
        "n_lots": int(len(top1_a_all)),
        "top1_a": round(float(np.mean(top1_a_all)) * 100, 1),
        "top1_b": round(float(np.mean(top1_b_all)) * 100, 1),
        "top3": round(float(np.mean(top3_all)) * 100, 1),
        "cosine_a": round(float(df_ab['cosine_a'].mean()), 3),
        "cosine_b": round(float(df_ab['cosine_b'].mean()), 3),
        "p_cosine": round(p_cos, 4),
        "entropy_fact": round(float(df_ab['entropy_fact'].mean()), 3),
        "entropy_a": round(float(df_ab['entropy_a'].mean()), 3),
        "entropy_b": round(float(df_ab['entropy_b'].mean()), 3),
        "p_entropy": round(p_ent, 4),
        "mae_a": round(float(df_ab['mae_a'].mean()), 1),
        "mae_b": round(float(df_ab['mae_b'].mean()), 1),
        "p_mae": round(p_mae, 4),
        "mpt_sum_fact": round(float(df_ab['mpt_fact'].sum()), 1),
        "mpt_sum_a": round(float(df_ab['mpt_a'].sum()), 1),
        "mpt_sum_b": round(float(df_ab['mpt_b'].sum()), 1),
        "top_buildings": df_ab.sort_values('lots', ascending=False).head(10).to_dict(orient='records'),
        "time": round(time.time() - t0, 2),
    }

    os.makedirs(os.path.dirname(AB_CACHE_PATH), exist_ok=True)
    with open(AB_CACHE_PATH, 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    return res


class DynamicHandler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        clean = path.split('?')[0].split('#')[0]
        if clean in ('/', '/index.html'):
            return os.path.join(BASE_DIR, 'demo_mpt_krt.html')
        return super().translate_path(path)

    def _send_json(self, payload, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(payload, ensure_ascii=False).encode('utf-8'))

    def do_GET(self):
        clean_path = self.path.split('?')[0]
        if clean_path == '/api/ab_cached':
            if os.path.exists(AB_CACHE_PATH):
                with open(AB_CACHE_PATH, 'r', encoding='utf-8') as f:
                    return self._send_json(json.load(f))
            return self._send_json({"success": False, "message": "A/B тест ещё не запускался"})
        return super().do_GET()

    def do_POST(self):
        content_len = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_len).decode('utf-8') if content_len > 0 else '{}'
        try:
            params = json.loads(body)
        except Exception:
            params = {}

        ds = params.get('dataset', 'reestr_obkhod')
        force = bool(params.get('force', False))
        clean_path = self.path.split('?')[0]

        if clean_path == '/api/upload':
            b64 = params.get('file_b64', '')
            fname = params.get('filename', 'custom_registry.xlsx')
            if not b64:
                return self._send_json({"success": False, "error": "Пустой файл"}, 400)
            upload_dir = os.path.join(BASE_DIR, 'scratch')
            os.makedirs(upload_dir, exist_ok=True)
            safe_name = os.path.basename(fname)
            save_path = os.path.join(upload_dir, f"uploaded_{safe_name}")
            with open(save_path, 'wb') as f:
                f.write(base64.b64decode(b64))
            try:
                res = run_live_pipeline("custom", custom_path=save_path, force=True)
                return self._send_json(res)
            except Exception as e:
                return self._send_json({"success": False, "error": str(e)}, 500)

        if clean_path == '/api/run_ab':
            try:
                res = run_ab_test_live(ds)
                return self._send_json(res)
            except Exception as e:
                return self._send_json({"success": False, "error": str(e)}, 500)

        try:
            res = run_live_pipeline(ds, force=force)
            return self._send_json(res)
        except Exception as e:
            return self._send_json({"success": False, "error": str(e)}, 500)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()


def run_server():
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), DynamicHandler) as httpd:
        print("=" * 70)
        print("   LIVE SERVER NIR STARTED: http://localhost:{}".format(PORT))
        print("   Connected to vkr_mpt_commercial_engine.py (CatBoost + FP-Growth + BIM)")
        print("=" * 70)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")


if __name__ == '__main__':
    run_server()
