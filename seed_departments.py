"""Seed departments into MongoDB Atlas"""
from pymongo import MongoClient
from datetime import datetime
from dotenv import load_dotenv
import os

load_dotenv('config.env')
uri = os.getenv('MONGODB_URI')
db_name = os.getenv('MONGODB_NAME', 'calsync_db')

client = MongoClient(uri, serverSelectionTimeoutMS=10000, connectTimeoutMS=10000)
db = client[db_name]
col = db['departments']

departments = ['HR', 'IT', 'Marketing', 'Sales', 'Finance', 'Operations', 'Legal', 'R&D']

# Clear existing and insert fresh
col.delete_many({})
for name in departments:
    col.insert_one({'name': name, 'created_at': datetime.utcnow()})

result = list(col.find({}, {'_id': 1, 'name': 1}))
for d in result:
    print(f"  {d['_id']} -> {d['name']}")
print(f"\nTotal: {len(result)} departments seeded into MongoDB Atlas")
