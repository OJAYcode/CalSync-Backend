#!/usr/bin/env python3
"""
Quick Backend Deployment Verification Script
Checks if Socket.IO is properly configured on Render
"""

import requests
import sys

def verify_backend(backend_url='https://calsync-backend-nmxe.onrender.com'):
    """Verify backend Socket.IO configuration"""
    print("=" * 70)
    print("🔍 Backend Socket.IO Deployment Verification")
    print("=" * 70)
    print(f"\nChecking: {backend_url}")
    print("-" * 70)
    
    try:
        # Test health endpoint
        print("\n1. Testing /health endpoint...")
        response = requests.get(f"{backend_url}/health", timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            print("   ✅ Backend is responding")
            print(f"   Status: {data.get('status')}")
            print(f"   Database: {data.get('database')}")
            
            # Check Socket.IO configuration
            socketio_status = data.get('socketio')
            socketio_mode = data.get('socketio_async_mode')
            
            print(f"\n2. Socket.IO Configuration:")
            print(f"   Status: {socketio_status}")
            print(f"   Async Mode: {socketio_mode}")
            
            # Determine if properly configured
            if socketio_status == 'available' and socketio_mode == 'eventlet':
                print("\n   ✅ Socket.IO is PROPERLY CONFIGURED!")
                print("   ✅ Using eventlet worker")
                print("\n" + "=" * 70)
                print("✅ DEPLOYMENT SUCCESSFUL - Socket.IO is ready!")
                print("=" * 70)
                print("\n📍 Next Steps:")
                print("   1. Refresh your frontend")
                print("   2. Try joining a meeting")
                print("   3. Check browser console for '[Socket] Connected'")
                print("   4. Participants should now see each other!")
                return True
                
            elif socketio_status == 'available' and socketio_mode in ['threading', 'gevent']:
                print("\n   ⚠️  Socket.IO is available but using WRONG async mode!")
                print(f"   Current: {socketio_mode}")
                print("   Expected: eventlet")
                print("\n🔧 FIX NEEDED:")
                print("   1. Make sure requirements.txt has: eventlet==0.33.3")
                print("   2. Procfile should use: --worker-class eventlet")
                print("   3. Redeploy to Render")
                return False
                
            elif socketio_status == 'not available':
                print("\n   ❌ Socket.IO is NOT AVAILABLE!")
                print("\n🔧 FIX NEEDED:")
                print("   1. Check that socketio_server.py is importing correctly")
                print("   2. Make sure flask-socketio is in requirements.txt")
                print("   3. Verify app.py initializes socketio")
                print("   4. Redeploy to Render")
                return False
                
            else:
                print("\n   ❓ Unknown Socket.IO configuration")
                print(f"   Data: {data}")
                return False
                
        else:
            print(f"   ❌ Backend returned status code: {response.status_code}")
            print(f"   Response: {response.text[:200]}")
            return False
            
    except requests.exceptions.Timeout:
        print("   ❌ Request timed out!")
        print("\n🔧 Possible issues:")
        print("   1. Backend is not running")
        print("   2. Backend is starting up (wait 30-60 seconds)")
        print("   3. Network/firewall issue")
        return False
        
    except requests.exceptions.ConnectionError:
        print("   ❌ Could not connect to backend!")
        print("\n🔧 Possible issues:")
        print("   1. Backend URL is incorrect")
        print("   2. Backend is not deployed")
        print("   3. Network/firewall issue")
        return False
        
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")
        return False

if __name__ == '__main__':
    # Get backend URL from command line or use default
    backend_url = sys.argv[1] if len(sys.argv) > 1 else 'https://calsync-backend-nmxe.onrender.com'
    
    success = verify_backend(backend_url)
    
    if not success:
        print("\n" + "=" * 70)
        print("❌ DEPLOYMENT VERIFICATION FAILED")
        print("=" * 70)
        print("\n📖 See DEPLOYMENT_FIX.md for detailed instructions")
        sys.exit(1)
    
    sys.exit(0)
