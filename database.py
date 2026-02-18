#!/usr/bin/env python3
"""
MongoDB Database Setup for Calendar App
Scalable, flexible, cloud-ready
"""

import sys

# Fix Windows terminal encoding for emoji/unicode characters
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    try:
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import ConnectionFailure, DuplicateKeyError
import os
from datetime import datetime
from dotenv import load_dotenv

# Load environment variables
load_dotenv('config.env')

class Database:
    def __init__(self):
        self.client = None
        self.db = None
        self.connect()
        self.init_database()
    
    def connect(self):
        """Connect to MongoDB"""
        try:
            # Get MongoDB URI from environment or use default local instance
            mongo_uri = os.getenv('MONGODB_URI', 'mongodb://localhost:27017/')
            db_name = os.getenv('MONGODB_NAME', 'calsync_db')
            
            self.client = MongoClient(
                mongo_uri,
                serverSelectionTimeoutMS=30000,
                connectTimeoutMS=30000,
                socketTimeoutMS=30000
            )
            
            # Test connection
            self.client.admin.command('ping')
            
            self.db = self.client[db_name]
            print(f"✅ MongoDB connected successfully to database: {db_name}")
            
        except ConnectionFailure as e:
            print(f"❌ MongoDB connection failed: {e}")
            print("⚠️ Make sure MongoDB is running on your system")
            raise
        except Exception as e:
            print(f"❌ Database error: {e}")
            raise
    
    def get_collection(self, collection_name):
        """Get a MongoDB collection"""
        if self.db is None:
            self.connect()
        return self.db[collection_name]
    
    def init_database(self):
        """Initialize database with collections and indexes"""
        try:
            def _safe_index(collection, keys, **kwargs):
                """Create index silently, skip on timeout/error"""
                try:
                    collection.create_index(keys, **kwargs)
                except Exception:
                    pass  # Index creation is best-effort on Atlas free tier

            # Create indexes for users collection
            users = self.db['users']
            _safe_index(users, [('email', ASCENDING)], unique=True)
            _safe_index(users, [('role', ASCENDING)])
            _safe_index(users, [('is_active', ASCENDING)])
            
            # Create indexes for events collection
            events = self.db['events']
            _safe_index(events, [('start_datetime', ASCENDING)])
            _safe_index(events, [('end_datetime', ASCENDING)])
            _safe_index(events, [('created_by', ASCENDING)])
            
            # Create indexes for notifications collection
            notifications = self.db['notifications']
            _safe_index(notifications, [('user_id', ASCENDING)])
            _safe_index(notifications, [('event_id', ASCENDING)])
            _safe_index(notifications, [('scheduled_for', ASCENDING)])
            _safe_index(notifications, [('is_sent', ASCENDING)])
            _safe_index(notifications, [('is_read', ASCENDING)])
            
            # Create indexes for departments collection
            departments = self.db['departments']
            _safe_index(departments, [('name', ASCENDING)], unique=True)
            
            # Create indexes for department_feeds collection
            department_feeds = self.db['department_feeds']
            _safe_index(department_feeds, [('department', ASCENDING)])
            _safe_index(department_feeds, [('created_at', DESCENDING)])
            
            # Create indexes for user_device_tokens collection
            device_tokens = self.db['user_device_tokens']
            _safe_index(device_tokens, [('user_id', ASCENDING)])
            _safe_index(device_tokens, [('token', ASCENDING)])
            _safe_index(device_tokens, [('user_id', ASCENDING), ('token', ASCENDING)], unique=True)
            
            # Create indexes for audit_logs collection
            audit_logs = self.db['audit_logs']
            _safe_index(audit_logs, [('user_id', ASCENDING)])
            _safe_index(audit_logs, [('action_type', ASCENDING)])
            _safe_index(audit_logs, [('created_at', DESCENDING)])
            
            # Create indexes for system_settings collection
            system_settings = self.db['system_settings']
            _safe_index(system_settings, [('setting_key', ASCENDING)], unique=True)
            _safe_index(system_settings, [('category', ASCENDING)])
            
            # Create indexes for meetings collection
            meetings = self.db['meetings']
            _safe_index(meetings, [('meeting_code', ASCENDING)], unique=True)
            _safe_index(meetings, [('host_user_id', ASCENDING)])
            _safe_index(meetings, [('status', ASCENDING)])
            
            # Create indexes for meeting_participants collection
            meeting_participants = self.db['meeting_participants']
            _safe_index(meeting_participants, [('meeting_id', ASCENDING)])
            _safe_index(meeting_participants, [('user_id', ASCENDING)])
            
            # Create indexes for meeting_chat collection
            meeting_chat = self.db['meeting_chat']
            _safe_index(meeting_chat, [('meeting_id', ASCENDING)])
            
            # Create indexes for meeting_recordings collection
            meeting_recordings = self.db['meeting_recordings']
            _safe_index(meeting_recordings, [('meeting_id', ASCENDING)])
            
            # Insert default departments if collection is empty
            if departments.count_documents({}) == 0:
                default_departments = [
                    {'name': 'HR', 'created_at': datetime.utcnow()},
                    {'name': 'IT', 'created_at': datetime.utcnow()},
                    {'name': 'Marketing', 'created_at': datetime.utcnow()},
                    {'name': 'Sales', 'created_at': datetime.utcnow()},
                    {'name': 'Finance', 'created_at': datetime.utcnow()},
                    {'name': 'Operations', 'created_at': datetime.utcnow()},
                    {'name': 'Legal', 'created_at': datetime.utcnow()},
                    {'name': 'R&D', 'created_at': datetime.utcnow()}
                ]
                departments.insert_many(default_departments)
                print("✅ Inserted default departments")
            
            print("✅ MongoDB database initialized successfully!")
            
        except Exception as e:
            print(f"❌ Error initializing database: {e}")
    
    def reset_database(self):
        """Reset database (drop all collections and recreate)"""
        try:
            # Drop all collections
            for collection_name in self.db.list_collection_names():
                self.db.drop_collection(collection_name)
                print(f"🗑️ Dropped collection: {collection_name}")
            
            # Reinitialize
            self.init_database()
            print("🔄 Database reset complete!")
            
        except Exception as e:
            print(f"❌ Error resetting database: {e}")
    
    def close(self):
        """Close database connection"""
        if self.client:
            self.client.close()
            print("👋 MongoDB connection closed")

# Global database instance
db = Database()

if __name__ == "__main__":
    # Test the database
    print("🧪 Testing MongoDB database...")
    test_db = Database()
    print("✅ Database test successful!")
    test_db.close()
