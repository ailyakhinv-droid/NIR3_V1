import urllib.parse
import os
import pandas as pd

# Load the real lots dataset we extracted to get the list of unique addresses/buildings
df_lots = pd.read_csv('data/akadem_real_commercial_lots.csv')

# Let's inspect unique buildings
print("Количество уникальных объектов в декларациях:", df_lots['ID_Объекта'].nunique())

# List of key pilot houses with active retail in Akademichesky
pilot_houses = [
    "улица Академика Парина, 38",
    "улица Академика Парина, 40",
    "проспект Академика Сахарова, 57",
    "проспект Академика Сахарова, 51",
    "проспект Академика Сахарова, 47",
    "улица Вильгельма де Геннина, 43",
    "улица Вильгельма де Геннина, 19",
    "улица Рябинина, 19",
    "улица Рябинина, 31",
    "улица Суходольская, 47",
    "улица Суходольская, 49",
    "улица Чкалова, 238",
    "улица Чкалова, 240",
    "улица Тимофеева-Ресовского, 2",
    "улица Тимофеева-Ресовского, 4"
]

urls = []
for h in pilot_houses:
    # 2GIS query format for all companies inside a specific building
    query = f"Организации, {h}"
    encoded = urllib.parse.quote(query)
    url = f"https://2gis.ru/ekaterinburg/search/{encoded}"
    urls.append(url)

out_txt = "data/2gis_input_urls_pilot.txt"
with open(out_txt, "w", encoding="utf-8") as f:
    for u in urls:
        f.write(f"{u}\n")

print(f"Сформирован файл ссылок для Parser2GIS: {out_txt}")
print(f"Всего тестовых адресов: {len(urls)}")
for h, u in zip(pilot_houses[:3], urls[:3]):
    print(f"\n{h}:")
    print(f"  {u}")
