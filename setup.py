#!/usr/bin/env python3
"""
Setup script for the AI Quiz Platform.
This script will help you set up the environment and run the application.
"""

import os
import sys
import subprocess
import platform

def run_command(command, description):
    """Run a command and handle errors."""
    print(f"🔄 {description}...")
    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            print(f"✅ {description} completed successfully")
            return True
        else:
            print(f"❌ {description} failed:")
            print(result.stderr)
            return False
    except Exception as e:
        print(f"❌ Error during {description}: {e}")
        return False

def check_python_version():
    """Check if Python version is compatible."""
    version = sys.version_info
    print(f"🐍 Python version: {version.major}.{version.minor}.{version.micro}")
    
    if version.major < 3 or (version.major == 3 and version.minor < 8):
        print("❌ Python 3.8 or higher is required!")
        return False
    
    print("✅ Python version is compatible")
    return True

def install_dependencies():
    """Install required Python packages."""
    requirements_file = "requirements.txt"
    
    if not os.path.exists(requirements_file):
        print(f"❌ {requirements_file} not found!")
        return False
    
    # Upgrade pip first
    if not run_command(f"{sys.executable} -m pip install --upgrade pip", "Upgrading pip"):
        return False
    
    # Install requirements
    return run_command(f"{sys.executable} -m pip install -r {requirements_file}", "Installing dependencies")

def check_env_file():
    """Check if .env file exists and has the API key."""
    env_file = ".env"
    
    if not os.path.exists(env_file):
        print(f"❌ {env_file} file not found!")
        print("💡 Creating a template .env file...")
        
        with open(env_file, 'w') as f:
            f.write("GEMINI_API_KEY=your_api_key_here\n")
        
        print(f"✅ Created {env_file}")
        print("🔑 Please edit .env and add your actual Gemini API key!")
        print("   You can get a free API key from: https://makersuite.google.com/app/apikey")
        return False
    
    # Check if API key is set
    with open(env_file, 'r') as f:
        content = f.read()
        
    if "your_api_key_here" in content or "GEMINI_API_KEY=" not in content:
        print("⚠️  Please set your actual API key in the .env file!")
        return False
    
    print("✅ .env file found with API key")
    return True

def main():
    """Main setup function."""
    print("=" * 60)
    print("🚀 AI Quiz Platform Setup")
    print("=" * 60)
    
    # Check Python version
    if not check_python_version():
        return 1
    
    # Check/create .env file
    env_ready = check_env_file()
    
    # Install dependencies
    if not install_dependencies():
        print("\n❌ Failed to install dependencies!")
        return 1
    
    print("\n" + "=" * 60)
    
    if env_ready:
        print("🎉 Setup completed successfully!")
        print("\n📋 Next steps:")
        print("1. Test the API: python test_api.py")
        print("2. Run the app: python app.py")
        print("3. Open your browser to: http://localhost:5000")
    else:
        print("⚠️  Setup partially completed!")
        print("\n📋 Next steps:")
        print("1. Edit .env file and add your Gemini API key")
        print("2. Test the API: python test_api.py")
        print("3. Run the app: python app.py")
    
    print("=" * 60)
    return 0

if __name__ == "__main__":
    sys.exit(main())