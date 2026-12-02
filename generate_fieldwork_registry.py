import os, urllib.parse
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

def clean_addr(a):
    if not isinstance(a, str): return ''
    return a.strip()

def build_fieldwork_book():
    lots_path = 'data/akadem_real_commercial_lots.xlsx'
    biz_path = 'data/2gis_akadem_businesses_classified.xlsx'
    out_path = 'data/РЕЕСТР_ДЛЯ_ОБХОДА_АРЕНДАТОРЫ_АКАДЕМ.xlsx'

    df_lots = pd.read_excel(lots_path)
    df_biz = pd.read_excel(biz_path)

    # Standard 15 categories + status options
    categories = [
        'Супермаркет',
        'Алкомаркет',
        'Пекарня',
        'Ресторан',
        'Кофе_с_собой',
        'Аптека',
        'Салон_красоты',
        'ПВЗ_Маркетплейс',
        'Зоотовары',
        'Товары_для_дома',
        'Бытовые_услуги',
        'Образование',
        'Медицина',
        'Фитнес_досуг',
        'Цветы_подарки',
        'Свободно (Аренда/Продажа)',
        'Офис / Управление',
        'Ремонт / Отделка'
    ]

    statuses = [
        'Не проверено',
        'Подтверждено по панораме',
        'Найдено на Авито / Циан',
        'Свободно (висит баннер/пусто)',
        'Идет ремонт / отделка',
        'Не видно вывески / закрытый двор'
    ]

    entrances = ['Улица', 'Двор', 'Угол/Торец']
    yes_no = ['Да', 'Нет']

    # Group lots by address
    # Pair lots with 2GIS businesses per address
    rows = []
    lot_counter = 1

    # Map of businesses per address
    biz_by_addr = {}
    for addr, g in df_biz.groupby('Адрес_Здания'):
        # sort by area desc
        biz_by_addr[addr] = g.sort_values(by='Площадь_м2', ascending=False).to_dict('records')

    # Sort buildings alphabetically
    unique_addrs = sorted(df_lots['Реальный_адрес_2GIS'].unique())

    for addr in unique_addrs:
        sub_lots = df_lots[df_lots['Реальный_адрес_2GIS'] == addr].copy()
        # sort by floor, then area desc
        sub_lots = sub_lots.sort_values(by=['Этаж', 'Проектная_площадь_м2'], ascending=[True, False])
        
        building_biz = biz_by_addr.get(addr, [])
        biz_idx = 0

        for _, lot_row in sub_lots.iterrows():
            area = lot_row['Проектная_площадь_м2']
            h = lot_row['Высота потолка']
            if pd.isna(h) or str(h).strip() == '':
                h = 3.60
            else:
                try: h = float(h)
                except: h = 3.60
                
            lot_name = lot_row.get('Условный_номер_лота', f'Лот {lot_counter}')
            floor = lot_row.get('Этаж', 1)

            # Matched 2GIS hint if available
            if biz_idx < len(building_biz):
                b_info = building_biz[biz_idx]
                hint_name = str(b_info.get('Наименование_2GIS', ''))
                hint_cat = str(b_info.get('Бизнес', ''))
                hint_rubrics = str(b_info.get('Рубрики_2GIS', ''))
                hint_entry = f"{hint_name} [{hint_cat}]" if hint_name else hint_cat
                hint_in = str(b_info.get('Вход', 'Улица'))
                hint_vitr = str(b_info.get('Витрины', 'Да'))
                hint_door2 = str(b_info.get('Второй_вход', 'Нет'))
                biz_idx += 1
            else:
                hint_name = 'Свободно / Аренда'
                hint_cat = 'Свободно (Аренда/Продажа)'
                hint_rubrics = '-'
                hint_entry = 'Не сопоставлено в 2GIS (вероятно свободно)'
                hint_in = 'Улица'
                hint_vitr = 'Да' if area >= 50 else 'Нет'
                hint_door2 = 'Да' if area >= 150 else 'Нет'

            encoded_addr = urllib.parse.quote(f"Екатеринбург, {addr}")
            yandex_url = f"https://yandex.ru/maps/?text={encoded_addr}&l=stv"
            twogis_url = f"https://2gis.ru/ekaterinburg/search/{encoded_addr}"
            avito_url = f"https://www.avito.ru/ekaterinburg/kommercheskaya_nedvizhimost?q={encoded_addr}"
            cian_url = f"https://ekaterinburg.cian.ru/cat.php?deal_type=rent&engine_version=2&offer_type=offices&text={encoded_addr}"

            rows.append({
                'ID_Лота': f'LOT-{lot_counter:04d}',
                'Адрес_Здания': addr,
                'Условный_номер_лота': lot_name,
                'Этаж': floor,
                'Проектная_площадь_м2': round(float(area), 2),
                'Высота_потолка_м': round(float(h), 2),
                'Яндекс_Панорама_URL': yandex_url,
                'Карточка_2GIS_URL': twogis_url,
                'Авито_URL': avito_url,
                'Циан_URL': cian_url,
                'Подсказка_из_2GIS': hint_entry,
                'Рубрики_2GIS': hint_rubrics,
                # Fields for user input
                'ФАКТИЧЕСКИЙ_АРЕНДАТОР_ВЫВЕСКА': hint_name,
                'ФАКТИЧЕСКАЯ_КАТЕГОРИЯ': hint_cat if hint_cat in categories else 'Товары_для_дома',
                'ВХОД': hint_in if hint_in in entrances else 'Улица',
                'ВИТРИНЫ': hint_vitr if hint_vitr in yes_no else 'Да',
                'ВТОРОЙ_ВХОД_РАЗГРУЗКА': hint_door2 if hint_door2 in yes_no else 'Нет',
                'СТАТУС_ПРОВЕРКИ': 'Подтверждено по панораме' if hint_name != 'Свободно / Аренда' else 'Не проверено',
                'ПРИМЕЧАНИЯ_И_ОСОБЕННОСТИ': ''
            })
            lot_counter += 1

    wb = openpyxl.Workbook()
    ws_main = wb.active
    ws_main.title = 'Обход_Лотов_Академический'

    # Reference sheet for dropdowns
    ws_ref = wb.create_sheet('Справочники')
    ws_ref['A1'] = 'Категории_Бизнеса'
    for i, cat in enumerate(categories, 2):
        ws_ref[f'A{i}'] = cat

    ws_ref['B1'] = 'Статусы_Проверки'
    for i, st in enumerate(statuses, 2):
        ws_ref[f'B{i}'] = st

    ws_ref['C1'] = 'Тип_Входа'
    for i, ent in enumerate(entrances, 2):
        ws_ref[f'C{i}'] = ent

    ws_ref['D1'] = 'Да_Нет'
    for i, yn in enumerate(yes_no, 2):
        ws_ref[f'D{i}'] = yn

    # Add Data Validations
    dv_cat = DataValidation(type='list', formula1=f"='Справочники'!$A$2:$A${len(categories)+1}", allow_blank=True)
    dv_status = DataValidation(type='list', formula1=f"='Справочники'!$B$2:$B${len(statuses)+1}", allow_blank=True)
    dv_entrance = DataValidation(type='list', formula1=f"='Справочники'!$C$2:$C${len(entrances)+1}", allow_blank=True)
    dv_yesno1 = DataValidation(type='list', formula1=f"='Справочники'!$D$2:$D${len(yes_no)+1}", allow_blank=True)
    dv_yesno2 = DataValidation(type='list', formula1=f"='Справочники'!$D$2:$D${len(yes_no)+1}", allow_blank=True)

    ws_main.add_data_validation(dv_cat)
    ws_main.add_data_validation(dv_status)
    ws_main.add_data_validation(dv_entrance)
    ws_main.add_data_validation(dv_yesno1)
    ws_main.add_data_validation(dv_yesno2)

    # Styles
    font_header_base = Font(name='Segoe UI', size=11, bold=True, color='FFFFFF')
    fill_header_base = PatternFill(start_color='1F4E78', end_color='1F4E78', fill_type='solid')

    font_header_user = Font(name='Segoe UI', size=11, bold=True, color='003300')
    fill_header_user = PatternFill(start_color='C6EFCE', end_color='C6EFCE', fill_type='solid')

    font_header_link = Font(name='Segoe UI', size=11, bold=True, color='FFFFFF')
    fill_header_link = PatternFill(start_color='2F5597', end_color='2F5597', fill_type='solid')

    font_data = Font(name='Segoe UI', size=10)
    font_link = Font(name='Segoe UI', size=10, color='0563C1', underline='single')
    font_user_data = Font(name='Segoe UI', size=10, bold=True, color='002060')

    thin_border = Border(
        left=Side(style='thin', color='D9D9D9'),
        right=Side(style='thin', color='D9D9D9'),
        top=Side(style='thin', color='D9D9D9'),
        bottom=Side(style='thin', color='D9D9D9')
    )

    zebra_fill = PatternFill(start_color='F9FBFD', end_color='F9FBFD', fill_type='solid')
    user_col_fill = PatternFill(start_color='F2F9F2', end_color='F2F9F2', fill_type='solid')

    headers = [
        'ID_Лота',
        'Адрес_Здания',
        'Условный_номер_лота',
        'Этаж',
        'Проектная_площадь_м2',
        'Высота_потолка_м',
        'Яндекс_Панорама (Клик)',
        'Карточка_2GIS (Клик)',
        'Авито_Поиск (Клик)',
        'Циан_Поиск (Клик)',
        'Подсказка_из_2GIS',
        'Рубрики_2GIS',
        'ФАКТИЧЕСКИЙ_АРЕНДАТОР_ВЫВЕСКА',
        'ФАКТИЧЕСКАЯ_КАТЕГОРИЯ',
        'ВХОД',
        'ВИТРИНЫ',
        'ВТОРОЙ_ВХОД_РАЗГРУЗКА',
        'СТАТУС_ПРОВЕРКИ',
        'ПРИМЕЧАНИЯ_И_ОСОБЕННОСТИ'
    ]

    ws_main.row_dimensions[1].height = 32

    for col_idx, h in enumerate(headers, 1):
        cell = ws_main.cell(row=1, column=col_idx, value=h)
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = thin_border
        if col_idx in [7, 8, 9, 10]:
            cell.font = font_header_link
            cell.fill = fill_header_link
        elif col_idx >= 13:
            cell.font = font_header_user
            cell.fill = fill_header_user
        else:
            cell.font = font_header_base
            cell.fill = fill_header_base

    # Populate rows
    for r_idx, r_data in enumerate(rows, 2):
        ws_main.row_dimensions[r_idx].height = 22
        is_zebra = (r_idx % 2 == 0)

        # Base lot info
        ws_main.cell(row=r_idx, column=1, value=r_data['ID_Лота']).alignment = Alignment(horizontal='center', vertical='center')
        ws_main.cell(row=r_idx, column=2, value=r_data['Адрес_Здания']).alignment = Alignment(horizontal='left', vertical='center')
        ws_main.cell(row=r_idx, column=3, value=r_data['Условный_номер_лота']).alignment = Alignment(horizontal='left', vertical='center')
        ws_main.cell(row=r_idx, column=4, value=r_data['Этаж']).alignment = Alignment(horizontal='center', vertical='center')
        
        c_area = ws_main.cell(row=r_idx, column=5, value=r_data['Проектная_площадь_м2'])
        c_area.alignment = Alignment(horizontal='right', vertical='center')
        c_area.number_format = '#,##0.0'

        c_h = ws_main.cell(row=r_idx, column=6, value=r_data['Высота_потолка_м'])
        c_h.alignment = Alignment(horizontal='right', vertical='center')
        c_h.number_format = '0.00'

        # Hyperlinks
        c_yand = ws_main.cell(row=r_idx, column=7)
        c_yand.value = '=HYPERLINK("' + r_data['Яндекс_Панорама_URL'] + '", "Смотреть Панораму")'
        c_yand.font = font_link
        c_yand.alignment = Alignment(horizontal='center', vertical='center')

        c_2gis = ws_main.cell(row=r_idx, column=8)
        c_2gis.value = '=HYPERLINK("' + r_data['Карточка_2GIS_URL'] + '", "Открыть в 2GIS")'
        c_2gis.font = font_link
        c_2gis.alignment = Alignment(horizontal='center', vertical='center')

        c_avito = ws_main.cell(row=r_idx, column=9)
        c_avito.value = '=HYPERLINK("' + r_data['Авито_URL'] + '", "Аренда на Авито")'
        c_avito.font = font_link
        c_avito.alignment = Alignment(horizontal='center', vertical='center')

        c_cian = ws_main.cell(row=r_idx, column=10)
        c_cian.value = '=HYPERLINK("' + r_data['Циан_URL'] + '", "Аренда на Циан")'
        c_cian.font = font_link
        c_cian.alignment = Alignment(horizontal='center', vertical='center')

        # 2GIS hints
        ws_main.cell(row=r_idx, column=11, value=r_data['Подсказка_из_2GIS']).alignment = Alignment(horizontal='left', vertical='center')
        ws_main.cell(row=r_idx, column=12, value=r_data['Рубрики_2GIS']).alignment = Alignment(horizontal='left', vertical='center')

        # User Input Columns
        c_user_name = ws_main.cell(row=r_idx, column=13, value=r_data['ФАКТИЧЕСКИЙ_АРЕНДАТОР_ВЫВЕСКА'])
        c_user_cat = ws_main.cell(row=r_idx, column=14, value=r_data['ФАКТИЧЕСКАЯ_КАТЕГОРИЯ'])
        c_user_in = ws_main.cell(row=r_idx, column=15, value=r_data['ВХОД'])
        c_user_vitr = ws_main.cell(row=r_idx, column=16, value=r_data['ВИТРИНЫ'])
        c_user_door2 = ws_main.cell(row=r_idx, column=17, value=r_data['ВТОРОЙ_ВХОД_РАЗГРУЗКА'])
        c_user_st = ws_main.cell(row=r_idx, column=18, value=r_data['СТАТУС_ПРОВЕРКИ'])
        c_user_notes = ws_main.cell(row=r_idx, column=19, value=r_data['ПРИМЕЧАНИЯ_И_ОСОБЕННОСТИ'])

        for c in [c_user_name, c_user_cat, c_user_in, c_user_vitr, c_user_door2, c_user_st, c_user_notes]:
            c.font = font_user_data
            c.fill = user_col_fill

        c_user_in.alignment = Alignment(horizontal='center', vertical='center')
        c_user_vitr.alignment = Alignment(horizontal='center', vertical='center')
        c_user_door2.alignment = Alignment(horizontal='center', vertical='center')
        c_user_st.alignment = Alignment(horizontal='center', vertical='center')

        # Borders and zebra for all
        for c_idx in range(1, len(headers) + 1):
            cell = ws_main.cell(row=r_idx, column=c_idx)
            cell.border = thin_border
            if c_idx < 13 and is_zebra and cell.fill.fill_type is None:
                cell.fill = zebra_fill
            if cell.font is None:
                cell.font = font_data

    # Add range to data validations
    max_row = len(rows) + 1
    dv_cat.add(f'N2:N{max_row}')
    dv_entrance.add(f'O2:O{max_row}')
    dv_yesno1.add(f'P2:P{max_row}')
    dv_yesno2.add(f'Q2:Q{max_row}')
    dv_status.add(f'R2:R{max_row}')

    # Auto-fit column widths
    col_widths = {
        'A': 12, 'B': 30, 'C': 26, 'D': 8, 'E': 16, 'F': 14,
        'G': 22, 'H': 18, 'I': 18, 'J': 18,
        'K': 32, 'L': 32,
        'M': 32, 'N': 25, 'O': 12, 'P': 10, 'Q': 14, 'R': 26, 'S': 35
    }
    for col_letter, w in col_widths.items():
        ws_main.column_dimensions[col_letter].width = w

    # Freeze panes at column C and row 1
    ws_main.freeze_panes = 'C2'

    # Sheet 3: Summary by house
    ws_sum = wb.create_sheet('Сводка_по_домам')
    sum_headers = ['№', 'Адрес_Здания', 'Всего_лотов_в_доме', 'Суммарная_площадь_м2', 'Средняя_площадь_м2', 'Яндекс_Панорама (Здание)', '2GIS_Дом']
    ws_sum.row_dimensions[1].height = 28
    for c_idx, h in enumerate(sum_headers, 1):
        cell = ws_sum.cell(row=1, column=c_idx, value=h)
        cell.font = font_header_base
        cell.fill = fill_header_base
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = thin_border

    b_idx = 1
    for addr in unique_addrs:
        sub = df_lots[df_lots['Реальный_адрес_2GIS'] == addr]
        n_lots = len(sub)
        s_sum = sub['Проектная_площадь_м2'].sum()
        s_mean = sub['Проектная_площадь_м2'].mean()
        
        encoded_addr = urllib.parse.quote(f"Екатеринбург, {addr}")
        y_url = f"https://yandex.ru/maps/?text={encoded_addr}&l=stv"
        two_url = f"https://2gis.ru/ekaterinburg/search/{encoded_addr}"

        r_sum_idx = b_idx + 1
        ws_sum.row_dimensions[r_sum_idx].height = 20
        ws_sum.cell(row=r_sum_idx, column=1, value=b_idx).alignment = Alignment(horizontal='center')
        ws_sum.cell(row=r_sum_idx, column=2, value=addr)
        ws_sum.cell(row=r_sum_idx, column=3, value=n_lots).alignment = Alignment(horizontal='center')
        
        c1 = ws_sum.cell(row=r_sum_idx, column=4, value=round(float(s_sum), 1))
        c1.alignment = Alignment(horizontal='right')
        c1.number_format = '#,##0.0'

        c2 = ws_sum.cell(row=r_sum_idx, column=5, value=round(float(s_mean), 1))
        c2.alignment = Alignment(horizontal='right')
        c2.number_format = '#,##0.0'

        cy = ws_sum.cell(row=r_sum_idx, column=6)
        cy.value = '=HYPERLINK("' + y_url + '", "Панорама дома")'
        cy.font = font_link
        cy.alignment = Alignment(horizontal='center')

        ct = ws_sum.cell(row=r_sum_idx, column=7)
        ct.value = '=HYPERLINK("' + two_url + '", "Организации дома")'
        ct.font = font_link
        ct.alignment = Alignment(horizontal='center')

        for ci in range(1, len(sum_headers) + 1):
            ws_sum.cell(row=r_sum_idx, column=ci).border = thin_border

        b_idx += 1

    sum_widths = {'A': 6, 'B': 32, 'C': 16, 'D': 20, 'E': 18, 'F': 22, 'G': 20}
    for col_letter, w in sum_widths.items():
        ws_sum.column_dimensions[col_letter].width = w

    # Save
    wb.save(out_path)
    print(f'[OK] Successfully created fieldwork workbook: {out_path}')
    print(f'Total lots generated: {len(rows)} across {len(unique_addrs)} buildings')

if __name__ == '__main__':
    build_fieldwork_book()
