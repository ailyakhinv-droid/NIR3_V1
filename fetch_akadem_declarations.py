import urllib.request
import urllib.parse
import http.cookiejar
import json
import os
import sys

# Ensure UTF-8 output
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

def search_akadem_objects():
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    opener.addheaders = [
        ('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'),
        ('Accept', 'application/json, text/plain, */*'),
        ('Referer', 'https://xn--80az8a.xn--d1aqf.xn--p1ai/'),
    ]

    base_url = "https://xn--80az8a.xn--d1aqf.xn--p1ai/%D1%81%D0%B5%D1%80%D0%B2%D0%B8%D1%81%D1%8B/api/kn/object"
    
    # We query Sverdlovsk region (place=66) with query 'Академический'
    params = {
        'offset': 0,
        'limit': 50,
        'sortField': 'objReady100PercDt',
        'sortType': 'desc',
        'place': '66',
        'objSearch': 'Академический'
    }
    
    url = f"{base_url}?{urllib.parse.urlencode(params)}"
    print(f"Запрос к ЕИСЖС: {url}\n")
    
    req = urllib.request.Request(url)
    resp = opener.open(req, timeout=15)
    data = json.loads(resp.read().decode('utf-8'))
    
    total = data.get('data', {}).get('total', 0)
    items = data.get('data', {}).get('list', [])
    print(f"Всего объектов найдено по запросу: {total}")
    print(f"Получено в первой пачке: {len(items)}\n")
    
    return items

if __name__ == '__main__':
    items = search_akadem_objects()
    for idx, item in enumerate(items[:10], 1):
        obj_id = item.get('objId')
        dev_name = item.get('developer', {}).get('shortName', 'Не указан')
        comm_name = item.get('objCommercNm', 'Без названия')
        addr = item.get('objAddr', item.get('shortAddr', 'Адрес не указан'))
        pd_id = item.get('pdId')
        ready_dt = item.get('objReady100PercDt')
        
        # Link to the object on the portal
        web_link = f"https://наш.дом.рф/сервисы/каталог-новостроек/объект/{obj_id}"
        print(f"{idx}. [{obj_id}] {comm_name} | {addr}")
        print(f"   Девелопер: {dev_name} | Ввод: {ready_dt} | PD_ID: {pd_id}")
        print(f"   Ссылка на карточку и документы: {web_link}\n")
