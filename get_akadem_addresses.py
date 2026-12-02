import urllib.request
import urllib.parse
import json
import os
import sys
import pandas as pd

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

def fetch_akadem_addresses():
    # Bounding box for Akademichesky district (south, west, north, east)
    # Covering: Krasnolesye, Preobrazhensky, Blizkiy, Nova Park, Ochered 1, etc.
    query = """
    [out:json][timeout:30];
    (
      way["building"]["addr:housenumber"](56.765, 60.485, 56.815, 60.565);
      relation["building"]["addr:housenumber"](56.765, 60.485, 56.815, 60.565);
    );
    out center tags;
    """

    servers = [
        'https://overpass.openstreetmap.ru/api/interpreter',
        'https://overpass.kumi.systems/api/interpreter',
        'https://lz4.overpass-api.de/api/interpreter',
        'https://maps.mail.ru/osm/tools/overpass/api/interpreter'
    ]

    data = None
    for url in servers:
        try:
            print(f"Отправка запроса к {url}...")
            req = urllib.request.Request(
                url,
                data=urllib.parse.urlencode({'data': query}).encode('utf-8'),
                headers={'User-Agent': 'NIR-Research-Tool/1.0'}
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                print("Успешно получены данные!")
                break
        except Exception as e:
            print(f"Ошибка сервера {url}: {e}")
            continue

    if not data:
        print("Не удалось получить данные с серверов Overpass.")
        return None

    elements = data.get('elements', [])
    print(f"Всего объектов со зданиями получено: {len(elements)}")

    records = []
    for el in elements:
        tags = el.get('tags', {})
        street = tags.get('addr:street')
        house = tags.get('addr:housenumber')
        bld_type = tags.get('building', 'yes')
        levels = tags.get('building:levels')
        start_date = tags.get('start_date')
        
        # Coordinates (center or direct)
        center = el.get('center', {})
        lat = center.get('lat') or el.get('lat')
        lon = center.get('lon') or el.get('lon')

        if street and house:
            records.append({
                'Улица': street.strip(),
                'Номер_дома': house.strip(),
                'Полный_адрес': f"{street.strip()}, {house.strip()}",
                'Тип_здания': bld_type,
                'Этажность': levels,
                'Год_постройки': start_date,
                'Широта': lat,
                'Долгота': lon
            })

    df = pd.DataFrame(records)
    # Deduplicate by full address
    df = df.drop_duplicates(subset=['Полный_адрес'])
    
    # Filter out private sector / garages if needed, focus on streets of Akademichesky
    akadem_streets = [
        'сахарова', 'де геннина', 'парина', 'рябинина', 'краснолесья',
        'мехренцева', 'шаманова', 'тимофеева-ресовского', 'речкалова',
        'суходольская', 'хрустальногорская', 'вавилова', 'ландау',
        'чкалова', 'амундсена', 'евгения савкова', 'тенистая', 'колокольная'
    ]
    
    pattern = '|'.join(akadem_streets)
    df_akadem = df[df['Улица'].str.lower().str.contains(pattern, na=False)].copy()
    
    # Sort logically by street and house number
    df_akadem = df_akadem.sort_values(by=['Улица', 'Номер_дома'])
    
    os.makedirs('data', exist_ok=True)
    out_csv = os.path.join('data', 'akadem_all_houses.csv')
    df_akadem.to_csv(out_csv, index=False, encoding='utf-8-sig')
    
    out_txt = os.path.join('data', 'akadem_addresses_list.txt')
    with open(out_txt, 'w', encoding='utf-8') as f:
        for addr in df_akadem['Полный_адрес']:
            f.write(f"{addr}\n")

    print(f"\nНайдено уникальных адресов домов в Академическом: {len(df_akadem)}")
    print(f"Таблица сохранена в: {out_csv}")
    print(f"Текстовый список адресов сохранен в: {out_txt}")
    
    print("\nРаспределение по ключевым улицам:")
    print(df_akadem['Улица'].value_counts())
    
    return df_akadem

if __name__ == '__main__':
    fetch_akadem_addresses()
