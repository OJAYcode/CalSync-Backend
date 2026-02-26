import sys
if hasattr(sys.stdout, 'reconfigure'):
    try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except: pass
from database import db
users = list(db.get_collection('users').find({}, {'email':1, 'role':1, 'first_name':1, 'last_name':1}))
with open('check_users_result.txt', 'w') as f:
    f.write(f"Remaining: {len(users)}\n")
    for u in users:
        f.write(f"  {u.get('first_name','?')} {u.get('last_name','?')} - {u['email']} ({u.get('role','?')})\n")
db.close()
print("DONE")
