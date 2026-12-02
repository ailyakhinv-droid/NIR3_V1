import urllib.request
import urllib.parse
import http.cookiejar
import json
import time
import os
import sys

# Ensure UTF-8 output
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

def fetch_all_sverdlovsk_houses():
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    opener.addheaders = [
        ('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'),
        ('Accept', 'application/json, text/plain, */*'),
        ('Referer', 'https://xn--80az8a.xn--d1aqf.xn--p1ai/'),
    ]

    base_url = "https://xn--80az8a.xn--d1aqf.xn--p1ai/%D1%81%D0%B5%D1%80%D0%B2%D0%B8%D1%81%D1%8B/api/kn/object"
    
    offset = 0
    limit = 50
    total = None
    all_houses = []
    
    print("Начинаем выгрузку объектов по Свердловской области из ЕИСЖС (наш.дом.рф)...")
    
    while total is None or offset < total:
        params = {
            'offset': offset,
            'limit': limit,
            'sortField': 'objReady100PercDt',
            'sortType': 'desc',
            'place': '66',
            'objSearch': 'Академический'
        }
        url = f"{base_url}?{urllib.parse.urlencode(params)}"
        try:
            req = urllib.request.Request(url)
            with opener.open(req, timeout=15) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                if total is None:
                    total = data.get('data', {}).get('total', 0)
                    print(f"Всего объектов в базе ЕИСЖС по региону 66: {total}")
                
                items = data.get('data', {}).get('list', [])
                if not items:
                    break
                all_houses.extend(items)
                offset += len(items)
                print(f"Загружено: {offset}/{total} ({(offset/total*100):.1f}%)", end='\r')
                
                # Small pause to be polite to the server
                time.sleep(0.3)
        except Exception as e:
            print(f"\nОшибка при загрузке offset={offset}: {e}")
            break
            
    print(f"\nУспешно выгружено {len(all_houses)} записей.")
    return all_houses

def filter_akadem_houses(houses):
    akadem_streets = [
        'сахарова', 'де геннина', 'парина', 'рябинина', 'краснолесья',
        'мехренцева', 'шаманова', 'тимофеева-ресовского', 'речкалова',
        'суходольская', 'хрустальногорская', 'вавилова', 'ландуа',
        'академический'
    ]
    
    akadem_developers = [
        'рсг-академическое', 'академическ', 'кортрос', 'атом-суходольская'
    ]
    
    filtered = []
    for h in houses:
        addr = (h.get('objAddr') or h.get('shortAddr') or '').lower()
        comm_nm = (h.get('objCommercNm') or '').lower()
        dev_nm = (h.get('developer', {}).get('shortName') or '').lower()
        dev_full = (h.get('developer', {}).get('fullName') or '').lower()
        
        is_street_match = any(street in addr for street in akadem_streets)
        is_dev_match = any(dev in dev_nm or dev in dev_full for dev in akadem_developers)
        is_comm_match = 'академическ' in comm_nm or 'нова парк' in comm_nm or 'олимпика' in comm_nm or 'близкий' in comm_nm
        
        # Bounding box for Akademichesky: lat 56.76 - 56.83, lon 60.48 - 60.57
        lat = h.get('latitude')
        lon = h.get('longitude')
        is_geo_match = False
        if lat and lon and (56.76 <= lat <= 56.84) and (60.48 <= lon <= 60.58):
            is_geo_match = True
            
        if is_street_match or is_dev_match or is_comm_match or is_geo_match:
            filtered.append(h)
            
    return filtered

if __name__ == '__main__':
    houses = fetch_all_sverdlovsk_houses()
    akadem = filter_akadem_houses(houses)
    print(f"\nОтобрано домов в Академическом районе: {len(akadem)}")
    
    # Save raw JSON of Akadem houses
    os.makedirs('data', exist_ok=True)
    out_file = os.path.join('data', 'akadem_houses_eiszhs.json')
    with open(out_file, 'w', encoding='utf-8') as f:
        json.dump(akadem, f, ensure_ascii=False, indent=2)
    print(f"Результаты сохранены в: {out_file}")
    
    print("\nПервые 10 объектов:")
    for idx, item in enumerate(akadem[:10], 1):
        print(f"{idx}. [{item.get('objId')}] {item.get('objCommercNm')} | {item.get('objAddr')}")
        print(f"   Девелопер: {item.get('developer', {}).get('shortName')} | Ввод: {item.get('objReady100PercDt')} | PD: {item.get('pdId')}")
        print(f"   https://наш.дом.рф/сервисы/каталог-новостроек/объект/{item.get('objId')}")
