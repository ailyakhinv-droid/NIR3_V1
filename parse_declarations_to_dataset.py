import os
import re
import sys
import pandas as pd

# Обеспечиваем корректный вывод UTF-8
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

def extract_non_residential_from_text(pdf_path):
    """
    Разбор текста проектной декларации:
    Извлечение сведений о нежилых помещениях 1-го этажа (Раздел 19).
    """
    try:
        from pypdf import PdfReader
    except ImportError:
        print("Библиотека pypdf не установлена. Установите: pip install pypdf")
        return []

    print(f"Обработка файла: {os.path.basename(pdf_path)}...")
    reader = PdfReader(pdf_path)
    num_pages = len(reader.pages)
    
    extracted_lots = []
    in_section_19 = False
    
    for page_idx in range(num_pages):
        text = reader.pages[page_idx].extract_text() or ""
        
        # Поиск начала Раздела 19 (нежилые помещения)
        if "19. О количестве" in text or "19.3" in text or "нежилых помещений" in text.lower():
            in_section_19 = True
            
        # Завершение раздела 19 при переходе к разделу 20
        if in_section_19 and ("20. О составе" in text or "Раздел 20" in text):
            in_section_19 = False
            break
            
        if in_section_19:
            # Регулярное выражение для поиска строк лотов (Номер, Назначение, Этаж, Площадь)
            # Пример строки декларации: "Помещение 1-Н | Нежилое (магазин) | 1 | 125.40"
            lines = text.split("\n")
            for line in lines:
                # Ищем указание этажа '1' или 'Первый' и площадь
                match_area = re.search(r'(\d+[\.,]\d{1,2})\s*м2', line, re.IGNORECASE)
                if match_area and ("нежилое" in line.lower() or "магазин" in line.lower() or "офис" in line.lower() or "коммерч" in line.lower()):
                    area_val = float(match_area.group(1).replace(',', '.'))
                    extracted_lots.append({
                        'Файл_декларации': os.path.basename(pdf_path),
                        'Этаж': 1,
                        'Проектная_площадь_м2': area_val,
                        'Исходная_строка': line.strip()
                    })
                    
    return extracted_lots

def run_batch_parser(declarations_folder="data/declarations"):
    if not os.path.exists(declarations_folder):
        os.makedirs(declarations_folder, exist_ok=True)
        print(f"Создана папка: {declarations_folder}")
        print("Поместите в нее скачанные PDF проектных деклараций и запустите скрипт снова.")
        return
        
    pdf_files = [f for f in os.listdir(declarations_folder) if f.lower().endswith('.pdf')]
    if not pdf_files:
        print(f"В папке {declarations_folder} пока нет PDF-файлов деклараций.")
        return
        
    all_records = []
    for pdf_file in pdf_files:
        full_path = os.path.join(declarations_folder, pdf_file)
        lots = extract_non_residential_from_text(full_path)
        all_records.extend(lots)
        
    if all_records:
        df = pd.DataFrame(all_records)
        out_csv = "data/akadem_extracted_lots.csv"
        df.to_csv(out_csv, index=False, encoding='utf-8-sig')
        print(f"\nУспешно обработано лотов: {len(df)}")
        print(f"Датасет сохранен в: {out_csv}")
        print(df.head())
    else:
        print("Лоты нежилых помещений не найдены. Проверьте формат PDF.")

if __name__ == '__main__':
    run_batch_parser()
