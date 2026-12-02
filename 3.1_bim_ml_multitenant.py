"""
3.1 БОЕВОЙ АЛГОРИТМ КОММЕРЧЕСКОГО СИМБИОЗА (SHOP-IN-SHOP + BIM + МПТ)
======================================================================
Моделирование функционального наполнения 3D-лотов BIM-модели
на основе обученного градиентного бустинга CatBoost с расчетом субаренды и МПТ.
"""

import sys
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

import os
import vkr_mpt_commercial_engine as engine


def main():
    print("=" * 80)
    print(" [ШАГ 3.1] АЛГОРИТМ КОММЕРЧЕСКОГО СИМБИОЗА И МПТ (BIM SHOP-IN-SHOP)")
    print("=" * 80)

    reg_path = engine.find_registry_file()
    df_lots, df_ml = engine.load_and_preprocess_registry(reg_path)

    cb_model, fi_series = engine.run_ml_benchmark(df_ml)
    df_bim_assigned = engine.simulate_bim_shop_in_shop(cb_model, df_lots)

    if df_bim_assigned is not None:
        engine.export_reports(df_lots, df_ml, df_bim_assigned)
        print("\n✅ Распределение лотов BIM и расчет МПТ сохранены в папку 'output/'.")


if __name__ == '__main__':
    main()
