#!/usr/bin/env python3
"""
Quick test script to verify Groq API key is working
"""

import os
from config import settings

def test_groq_api():
    print("=== Groq API Test ===")
    print(f"API Key from settings: {settings.openai_api_key[:10]}...{settings.openai_api_key[-4:] if settings.openai_api_key else 'None'}")
    
    if not settings.openai_api_key:
        print("❌ No API key found!")
        return False
    
    try:
        from openai import OpenAI
        client = OpenAI(
            base_url="https://api.groq.com/openai/v1",
            api_key=settings.openai_api_key
        )
        
        print("Testing with simple query...")
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",  # Use smaller model for testing
            messages=[
                {"role": "user", "content": "Say 'API test successful' in JSON format"}
            ],
            temperature=0.1,
            max_tokens=50,
            response_format={"type": "json_object"},
        )
        
        result = response.choices[0].message.content
        print(f"✅ API Response: {result}")
        return True
        
    except Exception as e:
        print(f"❌ API Error: {e}")
        return False

if __name__ == "__main__":
    test_groq_api()