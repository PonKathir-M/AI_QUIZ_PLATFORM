#!/usr/bin/env python3
"""
Simple script to update your Gemini API key
"""

def update_api_key():
    print("🔑 API Key Updater")
    print("=" * 40)
    
    new_key = input("Paste your new Gemini API key here: ").strip()
    
    if not new_key:
        print("❌ No key entered!")
        return
    
    if len(new_key) < 30:
        print("⚠️  That doesn't look like a valid API key (too short)")
        return
    
    # Update .env file
    try:
        with open('.env', 'w') as f:
            f.write(f"GEMINI_API_KEY={new_key}\n")
        
        print("✅ API key updated successfully!")
        print("💡 Now run: python test_simple.py")
        
    except Exception as e:
        print(f"❌ Error updating .env file: {e}")

if __name__ == "__main__":
    update_api_key()