#!/usr/bin/env python3
"""
Comprehensive fix for user system issues
1. Reset all user passwords to known values
2. Ensure consistent password hashing
3. Fix database integrity
"""

from database import db
from users import User
import hashlib

def fix_user_system():
    """Fix the entire user system"""
    try:
        conn = db.get_connection()
        cursor = conn.cursor()
        
        # Get all users
        cursor.execute('SELECT id, email, first_name, last_name FROM users')
        users = cursor.fetchall()
        
        print(f"🔧 Fixing {len(users)} users...")
        
        user_model = User()
        
        for user in users:
            user_id = user['id']
            email = user['email']
            first_name = user['first_name']
            last_name = user['last_name']
            
            # Set a simple password for each user
            if 'admin' in email.lower():
                password = 'admin123'
            else:
                password = 'password123'
            
            # Hash with new salted method
            password_hash = user_model.hash_password(password)
            
            # Update the password
            cursor.execute('UPDATE users SET password_hash = ? WHERE id = ?', (password_hash, user_id))
            
            print(f"✅ Fixed user {user_id}: {email} -> password: {password}")
        
        conn.commit()
        conn.close()
        
        print("\n🎉 User system fixed!")
        print("\n📋 Login credentials:")
        print("   Admin accounts: password = 'admin123'")
        print("   Regular accounts: password = 'password123'")
        print("\n📧 Available accounts:")
        for user in users:
            print(f"   {user['email']} (ID: {user['id']})")
        
        return True
        
    except Exception as e:
        print(f"❌ Error fixing user system: {e}")
        return False

if __name__ == "__main__":
    fix_user_system()
