#!/usr/bin/env python3
"""
Test script to verify the Gemini API key is working correctly.
Run this before starting the Flask application to ensure everything is configured properly.
"""

import os
import sys
import json
from dotenv import load_dotenv
import google.generativeai as genai

def test_api_key():
    """Test if the Gemini API key is working."""
    print("🧪 Testing Gemini API Configuration...")
    
    # Load environment variables
    load_dotenv()
    
    # Check if API key exists
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("❌ GEMINI_API_KEY not found in environment variables!")
        print("💡 Make sure you have created a .env file with your API key.")
        return False
    
    print(f"✅ Found API key: {api_key[:10]}...{api_key[-4:]}")
    
    try:
        # Configure the API
        genai.configure(api_key=api_key)
        print("✅ API configured successfully")
        
        # Test with a simple request
        model = genai.GenerativeModel('gemini-2.5-flash-preview-09-2025')
        test_prompt = """
        Generate 2 simple multiple-choice questions about basic mathematics.
        Return ONLY a JSON array with this structure:
        [
            {
                "question": "What is 2 + 2?",
                "options": ["3", "4", "5", "6"],
                "answer": "4"
            }
        ]
        """
        
        print("🔄 Testing quiz generation...")
        response = model.generate_content(test_prompt)
        
        if response and response.text:
            print("✅ Received response from API")
            print(f"📝 Response preview: {response.text[:100]}...")
            
            # Try to parse as JSON
            try:
                # Clean response (remove markdown if present)
                cleaned = response.text.strip()
                if "```json" in cleaned:
                    cleaned = cleaned.split("```json")[1].split("```")[0]
                elif "```" in cleaned:
                    cleaned = cleaned.replace("```", "")
                
                quiz_data = json.loads(cleaned.strip())
                
                if isinstance(quiz_data, list) and len(quiz_data) > 0:
                    print(f"✅ Successfully parsed {len(quiz_data)} questions")
                    print("🎯 Sample question:", quiz_data[0].get("question", "N/A"))
                    return True
                else:
                    print("⚠️  Response is not a proper quiz format")
                    return False
                    
            except json.JSONDecodeError as e:
                print(f"⚠️  Could not parse response as JSON: {e}")
                print(f"Raw response: {response.text}")
                return False
        else:
            print("❌ No response received from API")
            return False
            
    except Exception as e:
        print(f"❌ Error testing API: {e}")
        return False

def main():
    """Main function to run the test."""
    print("=" * 50)
    print("🚀 AI Quiz Platform - API Test")
    print("=" * 50)
    
    success = test_api_key()
    
    print("\n" + "=" * 50)
    if success:
        print("🎉 All tests passed! Your API key is working correctly.")
        print("💡 You can now run: python app.py")
    else:
        print("❌ Tests failed. Please check your API key configuration.")
        print("💡 Verify your .env file and API key are correct.")
    print("=" * 50)
    
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())