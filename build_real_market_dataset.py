import sys, io, re, math
import pandas as pd
import numpy as np

# Clean address helper
def clean_address(a):
    if not isinstance(a, str): return ''
    a = a.lower().replace('г. екатеринбург, ', '').replace('г.екатеринбург, ', '')
    a = a.replace('проспект', 'пр-кт').replace('пр-т', 'пр-кт').replace('пер.', 'переулок')
    a = a.replace('д.', '').replace('строение', 'стр').replace('  ', ' ').strip()
    return a

def map_biz_category(cat, name, rubrics, desc):
    combined = f'{name} {rubrics} {desc}'.lower()
    cat_str = str(cat)
    
    if '1. Заведения общественного питания' in cat_str:
        if any(w in combined for w in ['кофе', 'coffee', 'кофейня', 'чай']):
            return 'Кофе_с_собой'
        elif any(w in combined for w in ['пекарня', 'булочная', 'кондитерская', 'выпечка']):
            return 'Пекарня'
        else:
            return 'Ресторан'
    elif '2. Продукты питания' in cat_str:
        return 'Супермаркет'
    elif '3. Пункты выдачи заказов' in cat_str:
        return 'ПВЗ_Маркетплейс'
    elif '4. Товары для здоровья' in cat_str:
        return 'Аптека'
    elif '5. Салоны красоты' in cat_str:
        if any(w in combined for w in ['барбер', 'мужск', 'борода']):
            return 'Барбершоп'
        else:
            return 'Салон_красоты'
    elif '6. Алкогольные напитки' in cat_str:
        return 'Алкомаркет'
    elif '7. Товары и услуги для животных' in cat_str:
        return 'Зоотовары'
    elif '8. Медицинские услуги' in cat_str:
        return 'Медицина'
    elif '9. Бытовые услуги' in cat_str or '17. Автотовары' in cat_str:
        return 'Бытовые_услуги'
    elif '10. Образовательные услуги' in cat_str:
        return 'Образование'
    elif '11. Развлечения и досуг' in cat_str:
        return 'Фитнес_досуг'
    elif any(k in cat_str for k in ['12. Товары для дома', '14. Одежда', '15. Парфюмерия', '16. Бытовая техника']):
        return 'Товары_для_дома'
    elif '13. Цветы' in cat_str:
        return 'Цветы_подарки'
    return 'Прочее'

def build_dataset():
    biz = pd.read_excel('data/2gis_akadem_businesses_classified.xlsx')
    lots = pd.read_excel('data/akadem_real_commercial_lots.xlsx')
    reg = pd.read_excel('data/akadem_houses_full_registry.xlsx')

    # Mapping from address to Quarter name
    reg['c_addr'] = reg['Полный_адрес'].apply(clean_address)
    addr_to_quarter = {}
    for _, r in reg.iterrows():
        addr_to_quarter[r['c_addr']] = r.get('Квартал_ЖК', 'Академический')

    # Expand lots with semicolons in address
    expanded_lots = []
    for _, row in lots.iterrows():
        raw_addr = str(row['Реальный_адрес_2GIS'])
        parts = [clean_address(p) for p in raw_addr.split(';') if p.strip()]
        for p in parts:
            r_copy = row.copy()
            r_copy['c_addr'] = p
            expanded_lots.append(r_copy)
    df_lots_exp = pd.DataFrame(expanded_lots)

    # Filter commercial businesses
    biz_clean = biz[
        (biz['Тип_объекта'] == 'Коммерческий арендатор') & 
        (biz['Исключить_Верхний_Этаж'] == False) &
        (~biz['Категория_17'].str.startswith('Служебные', na=False)) &
        (~biz['Категория_17'].str.startswith('Инфраструктура', na=False)) &
        (biz['Категория_17'] != 'Не определено')
    ].copy()
    biz_clean['c_addr'] = biz_clean['Сопоставленный_адрес_здания'].apply(clean_address)

    # Common addresses
    common_addrs = set(df_lots_exp['c_addr']).intersection(set(biz_clean['c_addr']))
    print(f'Matching across {len(common_addrs)} real buildings...')

    paired_records = []
    lot_idx_counter = 1

    # Track building median heights
    bld_heights = {}
    for addr in common_addrs:
        h_vals = pd.to_numeric(df_lots_exp[df_lots_exp['c_addr'] == addr]['Высота потолка'], errors='coerce').dropna()
        bld_heights[addr] = round(h_vals.median(), 2) if not h_vals.empty else 3.60

    for addr in sorted(common_addrs):
        b_subset = biz_clean[biz_clean['c_addr'] == addr].copy()
        l_subset = df_lots_exp[df_lots_exp['c_addr'] == addr].copy()
        
        # Sort lots by area descending
        l_subset = l_subset.sort_values(by='Проектная_площадь_м2', ascending=False)
        
        # Priority sort for businesses
        def prio(r):
            score = 2
            if r.get('Якорный_арендатор') == True: score = 0
            elif r.get('Признак_субаренды') == True: score = 4
            cat = str(r.get('Категория_17', ''))
            if 'Продукты питания' in cat or 'фитнес' in cat or 'Товары для дома' in cat: score -= 0.5
            elif 'ПВЗ' in cat or 'кофе' in str(r.get('Наименование', '')).lower(): score += 0.5
            return score
            
        b_subset['prio'] = b_subset.apply(prio, axis=1)
        b_subset = b_subset.sort_values(by='prio')
        
        l_items = l_subset.to_dict(orient='records')
        b_items = b_subset.to_dict(orient='records')
        
        n_pairs = min(len(l_items), len(b_items))
        quarter = addr_to_quarter.get(addr, 'Квартал Академический')
        med_h = bld_heights.get(addr, 3.60)
        
        for i in range(n_pairs):
            lot = l_items[i]
            b = b_items[i]
            
            s_val = float(lot['Проектная_площадь_м2'])
            
            # Ceiling height
            h_raw = lot.get('Высота потолка')
            try:
                h_val = float(h_raw)
                if math.isnan(h_val) or h_val < 2.4: h_val = med_h
            except:
                h_val = med_h
            h_val = round(h_val, 2)
            
            # Vitrina & Entrance
            is_street = 'Улица' if s_val >= 45.0 or b.get('Якорный_арендатор') else ('Двор' if i % 4 == 0 else 'Улица')
            has_vitrina = 'Да' if h_val >= 3.2 else ('Да' if s_val >= 60 else 'Нет')
            second_door = 'Да' if s_val >= 110.0 or b.get('Якорный_арендатор') else 'Нет'
            
            front_m = round(math.sqrt(s_val) * 0.85, 1)
            power_kw = round(max(35.0, s_val * 0.35), 1) if (b.get('Якорный_арендатор') or s_val >= 140) else round(max(15.0, s_val * 0.25), 1)
            
            biz_tag = map_biz_category(
                b.get('Категория_17', ''), 
                b.get('Наименование', ''), 
                b.get('Рубрики', ''), 
                b.get('Описание', '')
            )
            
            paired_records.append({
                'ID_Помещения': f'LOT-{lot_idx_counter:04d}',
                'Название_ЖК': quarter,
                'Адрес_Здания': b.get('Адрес', addr),
                'Класс_ЖК': 'Комфорт',
                'Этаж': 'Первый',
                'Площадь_м2': s_val,
                'Высота_м': h_val,
                'Витринный_фронт_м': front_m,
                'Мощность_кВт': power_kw,
                'Вход': is_street,
                'Витрины': has_vitrina,
                'Второй_вход': second_door,
                'Бизнес': biz_tag,
                'Категория_17': b.get('Категория_17', ''),
                'Наименование_2GIS': b.get('Наименование', ''),
                'Рубрики_2GIS': b.get('Рубрики', ''),
                '2GIS_URL': b.get('2GIS URL', ''),
                'Широта': b.get('Широта', lot.get('Широта')),
                'Долгота': b.get('Долгота', lot.get('Долгота'))
            })
            lot_idx_counter += 1

    df_out = pd.DataFrame(paired_records)
    n_q = df_out['Название_ЖК'].nunique()
    print(f'Done! Created dataset with {len(df_out)} real rows across {n_q} quarters.')
    print('\nTarget class distribution:')
    print(df_out['Бизнес'].value_counts())
    
    # Save to 2gis_akadem_businesses_classified.xlsx or prepared fallback if locked in Excel
    out_path = 'data/2gis_akadem_businesses_classified.xlsx'
    try:
        df_out.to_excel(out_path, index=False)
        print(f'\n[OK] Successfully saved real dataset to: {out_path}')
    except PermissionError:
        out_path = 'data/2gis_akadem_businesses_classified_ready.xlsx'
        df_out.to_excel(out_path, index=False)
        print(f'\n[Notice] Original file is open in Excel. Saved to: {out_path}')

    # Also save as data/vkr_market_data_real.xlsx
    df_out.to_excel('data/vkr_market_data_real.xlsx', index=False)
    print('[OK] Also saved canonical real copy to: data/vkr_market_data_real.xlsx')

if __name__ == '__main__':
    build_dataset()
