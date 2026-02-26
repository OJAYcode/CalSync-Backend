#!/usr/bin/env python3
"""Delete all users except oluwoleoluwole82@gmail.com"""
import sys
if hasattr(sys.stdout, 'reconfigure'):
    try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except: pass

from database import db

users_col = db.get_collection('users')
keep_email = "oluwoleoluwole82@gmail.com"

# Show what will be deleted
all_users = list(users_col.find({}, {'email': 1, 'role': 1}))
print(f"Total users: {len(all_users)}")
for u in all_users:
    keep = u['email'] == keep_email or u.get('role') == 'super_admin'
    action = "KEEP" if keep else "DELETE"
    print(f"  {action}: {u['email']} ({u.get('role', 'N/A')})")

# Delete all except Favour and super_admins
result = users_col.delete_many({
    "email": {"$ne": keep_email},
    "role": {"$ne": "super_admin"}
})
print(f"\nDeleted {result.deleted_count} users. Kept: {keep_email}")

# Verify
remaining = list(users_col.find({}, {'email': 1, 'first_name': 1, 'last_name': 1, 'role': 1}))
print(f"Remaining users: {len(remaining)}")
for u in remaining:
    print(f"  {u.get('first_name')} {u.get('last_name')} - {u['email']} - {u.get('role')}")

db.close()
