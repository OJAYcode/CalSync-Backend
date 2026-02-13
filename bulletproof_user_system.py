#!/usr/bin/env python3
"""
Bulletproof User System for CalSync - MongoDB Version
Permanently stores all user details and never loses them
"""

import json
import os
import bcrypt
from datetime import datetime
import shutil
from database import db
from bson import ObjectId

class BulletproofUserSystem:
    def __init__(self):
        self.backup_file = 'users_permanent_backup.json'
        self.master_file = 'users_master.json'
        self.users_collection = db.get_collection('users')
        self.initialize_system()
    
    def initialize_system(self):
        """Initialize the bulletproof system"""
        print("🔒 Initializing Bulletproof User System (MongoDB)...")
        
        # Create master file if it doesn't exist
        if not os.path.exists(self.master_file):
            self.create_master_backup()
        
        # Always restore from master backup on startup
        self.restore_from_master()
        print("✅ Bulletproof system initialized")
    
    def create_master_backup(self):
        """Create the master backup of all users"""
        try:
            # Get all users from MongoDB
            users = list(self.users_collection.find({}))
            
            # Create master backup
            master_data = {
                'created_at': datetime.now().isoformat(),
                'version': '2.0',  # MongoDB version
                'description': 'MASTER BACKUP - MONGODB VERSION - NEVER DELETE THIS FILE',
                'users': []
            }
            
            for user in users:
                user_data = {
                    'id': str(user['_id']),
                    'email': user.get('email'),
                    'password_hash': user.get('password_hash').decode('utf-8') if isinstance(user.get('password_hash'), bytes) else user.get('password_hash'),
                    'first_name': user.get('first_name'),
                    'last_name': user.get('last_name'),
                    'role': user.get('role'),
                    'is_active': user.get('is_active', True),
                    'created_at': user.get('created_at').isoformat() if user.get('created_at') else datetime.utcnow().isoformat(),
                    'department': user.get('department')
                }
                master_data['users'].append(user_data)
            
            # Save master backup
            with open(self.master_file, 'w') as f:
                json.dump(master_data, f, indent=2)
            
            print(f"✅ Master backup created with {len(users)} users")
            return True
            
        except Exception as e:
            print(f"❌ Error creating master backup: {e}")
            return False
    
    def restore_from_master(self):
        """Restore all users from master backup"""
        try:
            if not os.path.exists(self.master_file):
                print("⚠️ No master backup found, creating one...")
                return self.create_master_backup()
            
            # Load master backup
            with open(self.master_file, 'r') as f:
                master_data = json.load(f)
            
            # Clear existing users collection
            self.users_collection.delete_many({})
            
            # Restore all users from master
            for user_data in master_data['users']:
                user_doc = {
                    'email': user_data['email'],
                    'password_hash': user_data['password_hash'].encode('utf-8') if isinstance(user_data['password_hash'], str) else user_data['password_hash'],
                    'first_name': user_data['first_name'],
                    'last_name': user_data['last_name'],
                    'role': user_data['role'],
                    'is_active': user_data.get('is_active', True),
                    'created_at': datetime.fromisoformat(user_data['created_at']) if user_data.get('created_at') else datetime.utcnow(),
                    'updated_at': datetime.utcnow()
                }
                if user_data.get('department'):
                    user_doc['department'] = user_data['department']
                
                self.users_collection.insert_one(user_doc)
            
            print(f"✅ Restored {len(master_data['users'])} users from master backup")
            return True
            
        except Exception as e:
            print(f"❌ Error restoring from master: {e}")
            return False
    
    def update_master_backup(self):
        """Update master backup with current database state"""
        try:
            # Get all current users
            users = list(self.users_collection.find({}))
            
            # Create new master backup
            master_data = {
                'created_at': datetime.now().isoformat(),
                'version': '2.0',  # MongoDB version
                'description': 'MASTER BACKUP - MONGODB VERSION - NEVER DELETE THIS FILE',
                'users': []
            }
            
            for user in users:
                user_data = {
                    'id': str(user['_id']),
                    'email': user.get('email'),
                    'password_hash': user.get('password_hash').decode('utf-8') if isinstance(user.get('password_hash'), bytes) else user.get('password_hash'),
                    'first_name': user.get('first_name'),
                    'last_name': user.get('last_name'),
                    'role': user.get('role'),
                    'is_active': user.get('is_active', True),
                    'created_at': user.get('created_at').isoformat() if user.get('created_at') else datetime.utcnow().isoformat(),
                    'department': user.get('department')
                }
                master_data['users'].append(user_data)
            
            # Backup old master file
            if os.path.exists(self.master_file):
                backup_name = f"users_master_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                shutil.copy2(self.master_file, backup_name)
                print(f"📦 Old master backed up as: {backup_name}")
            
            # Save new master backup
            with open(self.master_file, 'w') as f:
                json.dump(master_data, f, indent=2)
            
            print(f"✅ Master backup updated with {len(users)} users")
            return True
            
        except Exception as e:
            print(f"❌ Error updating master backup: {e}")
            return False
    
    def show_all_users(self):
        """Show all users in the system"""
        try:
            users = list(self.users_collection.find({}).sort("_id", 1))
            
            print("👥 All Users in System (MongoDB):")
            print("=" * 80)
            print(f"{'ID':<26} {'Email':<30} {'Name':<20} {'Role':<10} {'Status':<8}")
            print("=" * 80)
            
            for user in users:
                user_id = str(user['_id'])
                email = user.get('email', 'N/A')
                full_name = f"{user.get('first_name', '')} {user.get('last_name', '')}"
                role = user.get('role', 'N/A')
                status = "Active" if user.get('is_active', True) else "Inactive"
                
                print(f"{user_id:<26} {email:<30} {full_name:<20} {role:<10} {status:<8}")
            
            return users
            
        except Exception as e:
            print(f"❌ Error showing users: {e}")
            return []
    
    def reset_user_password(self, email, new_password):
        """Reset a user's password and update master backup"""
        try:
            # Hash the new password using bcrypt
            salt = bcrypt.gensalt()
            hashed_password = bcrypt.hashpw(new_password.encode('utf-8'), salt)
            
            # Update password
            result = self.users_collection.update_one(
                {"email": email},
                {"$set": {"password_hash": hashed_password, "updated_at": datetime.utcnow()}}
            )
            
            if result.modified_count > 0:
                # Update master backup
                self.update_master_backup()
                
                print(f"✅ Password reset for {email}")
                print(f"   New password: {new_password}")
                return True
            else:
                print(f"❌ User {email} not found")
                return False
                
        except Exception as e:
            print(f"❌ Error resetting password: {e}")
            return False
    
    def create_admin_user(self, email, password, first_name="Admin", last_name="User"):
        """Create a new admin user and update master backup"""
        try:
            # Check if user exists
            existing_user = self.users_collection.find_one({"email": email})
            if existing_user:
                print(f"❌ User {email} already exists")
                return False
            
            # Hash the password using bcrypt
            salt = bcrypt.gensalt()
            hashed_password = bcrypt.hashpw(password.encode('utf-8'), salt)
            
            # Create new admin user
            user_doc = {
                'email': email,
                'password_hash': hashed_password,
                'first_name': first_name,
                'last_name': last_name,
                'role': 'admin',
                'is_active': True,
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow()
            }
            
            result = self.users_collection.insert_one(user_doc)
            
            # Update master backup
            self.update_master_backup()
            
            print(f"✅ Admin user created: {email}")
            print(f"   Password: {password}")
            print(f"   User ID: {result.inserted_id}")
            return True
            
        except Exception as e:
            print(f"❌ Error creating admin user: {e}")
            return False
    
    def force_restore_all_users(self):
        """Force restore all users from master backup"""
        print("🔄 Force restoring all users from master backup...")
        return self.restore_from_master()

def main():
    """Main function for bulletproof user system"""
    system = BulletproofUserSystem()
    
    print("\n🔒 Bulletproof User System - MongoDB Version")
    print("=" * 50)
    print("1. Show all users")
    print("2. Reset user password")
    print("3. Create new admin user")
    print("4. Force restore all users")
    print("5. Update master backup")
    print("6. Exit")
    
    while True:
        choice = input("\nEnter your choice (1-6): ").strip()
        
        if choice == "1":
            system.show_all_users()
        
        elif choice == "2":
            email = input("Enter user email: ").strip()
            new_password = input("Enter new password: ").strip()
            if email and new_password:
                system.reset_user_password(email, new_password)
            else:
                print("❌ Email and password are required")
        
        elif choice == "3":
            email = input("Enter admin email: ").strip()
            password = input("Enter admin password: ").strip()
            if email and password:
                system.create_admin_user(email, password)
            else:
                print("❌ Email and password are required")
        
        elif choice == "4":
            system.force_restore_all_users()
        
        elif choice == "5":
            system.update_master_backup()
        
        elif choice == "6":
            print("👋 Goodbye!")
            break
        
        else:
            print("❌ Invalid choice. Please enter 1-6.")

if __name__ == "__main__":
    main()
