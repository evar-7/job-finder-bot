import json
from config.database import get_database

db = get_database()
vacantes_collection = db['vacantes']

with open('data/sample_vacantes.json', 'r', encoding='utf-8') as f:
    vacantes = json.load(f)
    
result = vacantes_collection.insert_many(vacantes)
print(f"Se insertaron {len(result.inserted_ids)} vacantes")
