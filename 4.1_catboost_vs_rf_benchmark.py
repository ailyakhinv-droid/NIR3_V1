"""
4.1 БЕНЧМАРК АЛГОРИТМОВ: CATBOOST VS RANDOM FOREST (ЭМПИРИКА АКАДЕМИЧЕСКОГО)
=============================================================================
Сравнение точности и качества калибровки ансамблевых моделей
на реальных лотах КРТ с учетом декомпозиции субаренды (Shop-in-Shop).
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
    print(" БЕНЧМАРК АЛГОРИТМОВ ДЛЯ НИР/ВКР: RANDOM FOREST VS CATBOOST")
    print("=" * 80)

    reg_path = engine.find_registry_file()
    df_lots, df_ml = engine.load_and_preprocess_registry(reg_path)

    cb_model, fi_series = engine.run_ml_benchmark(df_ml)
    print("\n✅ Бенчмарк на эмпирических данных Академического успешно завершен.")


if __name__ == '__main__':
    main()
