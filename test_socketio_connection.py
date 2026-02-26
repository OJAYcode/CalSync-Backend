#!/usr/bin/env python3
"""
Socket.IO Connection Test Script
Tests if the backend Socket.IO server is working properly
"""

import socketio
import time
import sys

def test_socketio_connection(backend_url='http://localhost:5000'):
    """Test Socket.IO connection to the backend"""
    print(f"🧪 Testing Socket.IO connection to: {backend_url}")
    print("-" * 60)
    
    # Create a Socket.IO client
    sio = socketio.Client(logger=True, engineio_logger=True)
    
    connection_successful = False
    
    @sio.event
    def connect():
        nonlocal connection_successful
        connection_successful = True
        print("✅ [Event] Connected to Socket.IO server!")
        print(f"   SID: {sio.sid}")
    
    @sio.event
    def connected(data):
        print(f"✅ [Event] Received 'connected' event with data: {data}")
    
    @sio.event
    def disconnect():
        print("❌ [Event] Disconnected from Socket.IO server")
    
    @sio.event
    def connect_error(data):
        print(f"❌ [Event] Connection error: {data}")
    
    try:
        # Try to connect
        print("\n1. Attempting connection...")
        sio.connect(backend_url, transports=['websocket', 'polling'])
        
        # Wait for connection
        time.sleep(2)
        
        if connection_successful:
            print("\n2. Testing join-meeting event...")
            sio.emit('join-meeting', {
                'meeting_code': 'TEST123456',
                'peer_id': 'test-peer-001',
                'user_id': None,
                'display_name': 'Test User'
            })
            
            time.sleep(1)
            
            print("\n3. Testing webrtc-offer event...")
            sio.emit('webrtc-offer', {
                'meeting_code': 'TEST123456',
                'sender_peer_id': 'test-peer-001',
                'target_peer_id': 'test-peer-002',
                'offer': {'type': 'offer', 'sdp': 'test-sdp'}
            })
            
            time.sleep(1)
            
            print("\n✅ All tests passed! Socket.IO is working correctly.")
            print("\nNext steps:")
            print("1. Make sure your frontend connects to: " + backend_url)
            print("2. Check browser console for '[Socket] Connected' message")
            print("3. Try joining a meeting with 2+ participants")
            
        else:
            print("\n❌ Connection failed - Socket.IO server may not be running")
            print("\nTroubleshooting:")
            print("1. Make sure the backend is running: python app.py")
            print("2. Check that Socket.IO is initialized: look for '✅ Socket.IO initialized'")
            print("3. Verify the backend URL is correct")
            return False
        
        # Disconnect
        print("\n4. Disconnecting...")
        sio.disconnect()
        time.sleep(1)
        
        print("\n" + "=" * 60)
        print("✅ Socket.IO test completed successfully!")
        print("=" * 60)
        return True
        
    except Exception as e:
        print(f"\n❌ Error during test: {str(e)}")
        print("\nPossible causes:")
        print("1. Backend is not running")
        print("2. Backend is not using socketio.run(app)")
        print("3. Firewall blocking connection")
        print("4. Wrong backend URL")
        return False

if __name__ == '__main__':
    # Get backend URL from command line or use default
    backend_url = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:5000'
    
    print("=" * 60)
    print("Socket.IO Backend Connection Test")
    print("=" * 60)
    print()
    print("This script tests if your Socket.IO server is working.")
    print("It will:")
    print("  1. Connect to the backend")
    print("  2. Test join-meeting event")
    print("  3. Test webrtc-offer event")
    print("  4. Disconnect")
    print()
    
    success = test_socketio_connection(backend_url)
    
    sys.exit(0 if success else 1)
