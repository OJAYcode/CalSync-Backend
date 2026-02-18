#!/usr/bin/env python3
"""
User Model for MongoDB Calendar App
Handles user signup, login, and authentication
"""

import bcrypt
import hashlib
from database import db
from datetime import datetime
from bson import ObjectId

class User:
    def __init__(self):
        self.collection = db.get_collection('users')    
    @staticmethod
    def hash_password(password):
        """Hash password using bcrypt with salt"""
        salt = bcrypt.gensalt()
        return bcrypt.hashpw(password.encode('utf-8'), salt)
    
    @staticmethod
    def verify_password(password, hashed_password):
        """Verify password against hash - supports both bcrypt and legacy SHA-256 formats"""
        try:
            if isinstance(hashed_password, str):
                hashed_password_bytes = hashed_password.encode('utf-8')
            else:
                hashed_password_bytes = hashed_password
            
            # Check if it's a bcrypt hash (starts with $2b$, $2a$, or $2y$)
            if hashed_password_bytes.startswith(b'$2'):
                return bcrypt.checkpw(password.encode('utf-8'), hashed_password_bytes)
            
            # Legacy format: salt$hash where hash = SHA256(password + salt)
            hashed_str = hashed_password_bytes.decode('utf-8') if isinstance(hashed_password_bytes, bytes) else str(hashed_password)
            if '$' in hashed_str:
                salt, stored_hash = hashed_str.split('$', 1)
                computed_hash = hashlib.sha256((password + salt).encode()).hexdigest()
                return computed_hash == stored_hash
            
            return False
        except Exception as e:
            print(f"Password verification error: {e}")
            return False
    
    def create_user(self, email, password, first_name, last_name, role='employee', department=None):
        """Create a new user"""
        try:
            # Check if user already exists
            existing_user = self.collection.find_one({"email": email.lower().strip()})
            if existing_user:
                return {"success": False, "error": "User with this email already exists"}
            
            # Validate role
            if role not in ['employee', 'admin', 'super_admin']:
                role = 'employee'
            
            # Hash password
            password_hash = self.hash_password(password)
            
            # Create user document
            user_data = {
                "email": email.lower().strip(),
                "password_hash": password_hash,
                "first_name": first_name.strip(),
                "last_name": last_name.strip(),
                "role": role,
                "department": department,
                "is_active": True,
                "push_subscription": None,
                "created_at": datetime.utcnow(),
                "updated_at": datetime.utcnow()
            }
            
            # Insert user
            result = self.collection.insert_one(user_data)
            
            return {
                "success": True,
                "message": "User created successfully",
                "user_id": str(result.inserted_id)
            }
            
        except Exception as e:
            print(f"Error creating user: {e}")
            return {"success": False, "error": str(e)}
    
    def login_user(self, email, password):
        """Login user and return user data"""
        try:
            user = self.collection.find_one({"email": email.lower().strip()})
            
            if not user:
                return {"success": False, "error": "Invalid email or password"}
            
            if not user.get('is_active', True):
                return {"success": False, "error": "Account is inactive"}
            
            # Verify password
            if not self.verify_password(password, user['password_hash']):
                return {"success": False, "error": "Invalid email or password"}
            
            # Auto-upgrade legacy SHA-256 hash to bcrypt
            raw_hash = user['password_hash']
            if isinstance(raw_hash, bytes):
                raw_hash = raw_hash.decode('utf-8', errors='replace')
            if not raw_hash.startswith('$2'):
                try:
                    new_hash = self.hash_password(password)
                    self.collection.update_one(
                        {"_id": user['_id']},
                        {"$set": {"password_hash": new_hash}}
                    )
                    print(f"Upgraded password hash to bcrypt for {email}")
                except Exception as upgrade_err:
                    print(f"Hash upgrade failed (non-critical): {upgrade_err}")
            
            # Track last login
            self.collection.update_one(
                {"_id": user['_id']},
                {"$set": {"last_login": datetime.utcnow()}}
            )
            
            return {
                "success": True,
                "user": {
                    "id": str(user['_id']),
                    "email": user['email'],
                    "first_name": user['first_name'],
                    "last_name": user['last_name'],
                    "role": user['role'],
                    "department": user.get('department'),
                    "is_admin": user['role'] in ['admin', 'super_admin'],
                    "is_super_admin": user['role'] == 'super_admin',
                    "is_active": user.get('is_active', True),
                    "full_name": f"{user['first_name']} {user['last_name']}"
                }
            }
            
        except Exception as e:
            print(f"Error logging in user: {e}")
            return {"success": False, "error": str(e)}
    
    def get_user_by_id(self, user_id):
        """Get user by ID"""
        try:
            print(f"🔍 get_user_by_id called with user_id: {user_id} (type: {type(user_id)})")
            
            # Convert string ID to ObjectId if needed
            if isinstance(user_id, str):
                try:
                    from bson import ObjectId
                    user_id = ObjectId(user_id)
                except Exception:
                    # If conversion fails, try searching as string
                    pass
            
            user = self.collection.find_one({"_id": user_id})
            print(f"🔍 Raw user from DB: {user}")
            
            if user:
                return {
                    "id": str(user['_id']),
                    "email": user['email'],
                    "first_name": user['first_name'],
                    "last_name": user['last_name'],
                    "role": user['role'],
                    "department": user.get('department'),
                    "is_admin": user['role'] in ['admin', 'super_admin'],
                    "is_super_admin": user['role'] == 'super_admin',
                    "is_active": user.get('is_active', True),
                    "created_at": user.get('created_at'),
                    "last_login": user.get('last_login'),
                    "full_name": f"{user['first_name']} {user['last_name']}"
                }
            return None
            
        except Exception as e:
            print(f"Error getting user: {str(e)}")
            return None
    
    def get_all_users(self):
        """Get all users (admin only)"""
        try:
            users = self.collection.find({}, {"password_hash": 0})  # Exclude password hash
            
            return [{
                "id": str(user['_id']),
                "email": user['email'],
                "first_name": user['first_name'],
                "last_name": user['last_name'],
                "role": user['role'],
                "department": user.get('department'),
                "is_active": user.get('is_active', True),
                "created_at": user.get('created_at'),
                "full_name": f"{user['first_name']} {user['last_name']}"
            } for user in users]
            
        except Exception as e:
            print(f"Error getting users: {str(e)}")
            return []

    def update_user(self, user_id, update_data):
        """Update user profile fields"""
        try:
            # Convert string ID to ObjectId if needed
            if isinstance(user_id, str):
                try:
                    from bson import ObjectId
                    user_id = ObjectId(user_id)
                except Exception:
                    pass
            
            # Filter allowed fields
            allowed_fields = ['first_name', 'last_name', 'department', 'email']
            filtered_data = {}
            
            for k, v in update_data.items():
                if k in allowed_fields:
                    filtered_data[k] = v.strip() if isinstance(v, str) else v
            
            if not filtered_data:
                return {"success": False, "error": "No valid fields to update"}
            
            # Add updated timestamp
            filtered_data['updated_at'] = datetime.utcnow()
            
            # Update user
            result = self.collection.update_one(
                {"_id": user_id},
                {"$set": filtered_data}
            )
            
            if result.modified_count > 0 or result.matched_count > 0:
                return {"success": True}
            else:
                return {"success": False, "error": "User not found"}
                
        except Exception as e:
            print(f"Error updating user: {e}")
            return {"success": False, "error": str(e)}

    def change_password(self, user_id, old_password, new_password):
        """Change user password after verifying old password"""
        try:
            # Convert string ID to ObjectId if needed
            if isinstance(user_id, str):
                try:
                    from bson import ObjectId
                    user_id = ObjectId(user_id)
                except Exception:
                    pass
            
            user = self.collection.find_one({"_id": user_id})
            
            if not user:
                return {"success": False, "error": "User not found"}
            
            # Verify old password
            if not self.verify_password(old_password, user['password_hash']):
                return {"success": False, "error": "Old password is incorrect"}
            
            # Hash new password
            new_hash = self.hash_password(new_password)
            
            # Update password
            result = self.collection.update_one(
                {"_id": user_id},
                {"$set": {"password_hash": new_hash, "updated_at": datetime.utcnow()}}
            )
            
            if result.modified_count > 0:
                return {"success": True}
            else:
                return {"success": False, "error": "Failed to update password"}
                
        except Exception as e:
            print(f"Error changing password: {e}")
            return {"success": False, "error": str(e)}

    def promote_user(self, user_id):
        """Promote user to admin"""
        try:
            # Convert string ID to ObjectId if needed
            if isinstance(user_id, str):
                try:
                    from bson import ObjectId
                    user_id = ObjectId(user_id)
                except Exception:
                    pass
            
            user = self.collection.find_one({"_id": user_id})
            
            if not user:
                return {"success": False, "error": "User not found"}
            
            if user['role'] in ['admin', 'super_admin']:
                return {"success": False, "error": "User is already an admin or super admin"}
            
            # Promote to admin
            result = self.collection.update_one(
                {"_id": user_id},
                {"$set": {"role": "admin", "updated_at": datetime.utcnow()}}
            )
            
            if result.modified_count > 0:
                return {"success": True, "message": "User promoted to admin successfully"}
            else:
                return {"success": False, "error": "Failed to promote user"}
                
        except Exception as e:
            return {"success": False, "error": str(e)}

    def demote_user(self, user_id):
        """Demote admin to employee"""
        try:
            # Convert string ID to ObjectId if needed
            if isinstance(user_id, str):
                try:
                    from bson import ObjectId
                    user_id = ObjectId(user_id)
                except Exception:
                    pass
            
            user = self.collection.find_one({"_id": user_id})
            
            if not user:
                return {"success": False, "error": "User not found"}
            
            if user['role'] not in ['admin', 'super_admin']:
                return {"success": False, "error": "User is not an admin"}
            
            # Demote to employee
            result = self.collection.update_one(
                {"_id": user_id},
                {"$set": {"role": "employee", "updated_at": datetime.utcnow()}}
            )
            
            if result.modified_count > 0:
                return {"success": True, "message": "User demoted to employee successfully"}
            else:
                return {"success": False, "error": "Failed to demote user"}
                
        except Exception as e:
            return {"success": False, "error": str(e)}

    def deactivate_user(self, user_id):
        """Deactivate user account"""
        try:
            # Convert string ID to ObjectId if needed
            if isinstance(user_id, str):
                try:
                    from bson import ObjectId
                    user_id = ObjectId(user_id)
                except Exception:
                    pass
            
            user = self.collection.find_one({"_id": user_id})
            
            if not user:
                return {"success": False, "error": "User not found"}
            
            if not user.get('is_active', True):
                return {"success": False, "error": "User is already deactivated"}
            
            # Deactivate user
            result = self.collection.update_one(
                {"_id": user_id},
                {"$set": {"is_active": False, "updated_at": datetime.utcnow()}}
            )
            
            if result.modified_count > 0:
                return {"success": True, "message": "User deactivated successfully"}
            else:
                return {"success": False, "error": "Failed to deactivate user"}
                
        except Exception as e:
            return {"success": False, "error": str(e)}

    def reactivate_user(self, user_id):
        """Reactivate user account"""
        try:
            # Convert string ID to ObjectId if needed
            if isinstance(user_id, str):
                try:
                    from bson import ObjectId
                    user_id = ObjectId(user_id)
                except Exception:
                    pass
            
            user = self.collection.find_one({"_id": user_id})
            
            if not user:
                return {"success": False, "error": "User not found"}
            
            if user.get('is_active', True):
                return {"success": False, "error": "User is already active"}
            
            # Reactivate user
            result = self.collection.update_one(
                {"_id": user_id},
                {"$set": {"is_active": True, "updated_at": datetime.utcnow()}}
            )
            
            if result.modified_count > 0:
                return {"success": True, "message": "User reactivated successfully"}
            else:
                return {"success": False, "error": "Failed to reactivate user"}
                
        except Exception as e:
            return {"success": False, "error": str(e)}

# Global user model instance
user_model = User()
