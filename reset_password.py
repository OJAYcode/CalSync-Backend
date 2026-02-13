#!/usr/bin/env python3
"""
Reset password for an existing user
"""

from database import db
from users import User

def reset_user_password(email, new_password):
    """Reset password for a user"""
    try:
        conn = db.get_connection()
        cursor = conn.cursor()
        
        # Check if user exists
        cursor.execute('SELECT id, email FROM users WHERE email = ?', (email,))
        user = cursor.fetchone()
        
        if not user:
            print(f"❌ User with email {email} not found")
            return False
        
        # Hash the new password
        user_model = User()
        password_hash = user_model.hash_password(new_password)
        
        # Update the password
        cursor.execute('UPDATE users SET password_hash = ? WHERE email = ?', (password_hash, email))
        conn.commit()
        conn.close()
        
        print(f"✅ Password reset successfully for {email}")
        print(f"   New password: {new_password}")
        return True
        
    except Exception as e:
        print(f"❌ Error resetting password: {e}")
        return False

if __name__ == "__main__":
    # Reset password for test@example.com
    reset_user_password("test@example.com", "password123")
