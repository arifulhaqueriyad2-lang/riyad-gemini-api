from flask import Flask, request, jsonify
import requests
import json
import re
import uuid
import time
from datetime import datetime

app = Flask(__name__)

def extract_snlm0e_token(html):
    """Extract token from HTML"""
    patterns = [
        r'"SNlM0e":"([^"]+)"',
        r"'SNlM0e':'([^']+)'",
        r'SNlM0e["\']?\s*[:=]\s*["\']([^"\']+)["\']',
        r'"FdrFJe":"([^"]+)"',
        r"'FdrFJe':'([^']+)'",
        r'at["\']?\s*[:=]\s*["\']([^"\']{50,})["\']',
        r'"token":"([^"]+)"',
        r'data-token["\']?\s*=\s*["\']([^"\']+)["\']',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, html, re.IGNORECASE)
        if match:
            token = match.group(1)
            if len(token) > 20:
                return token
    return None

def get_gemini_cookies():
    """Get fresh cookies and token from Gemini"""
    session = requests.Session()
    
    # First request to get cookies
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.9',
        'Accept-Encoding': 'gzip, deflate, br',
        'sec-ch-ua': '"Not_A Brand";v="8", "Chromium";v="120"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"Windows"',
        'sec-fetch-site': 'none',
        'sec-fetch-mode': 'navigate',
        'sec-fetch-dest': 'document',
        'upgrade-insecure-requests': '1',
    }
    
    try:
        # Get main page
        response = session.get('https://gemini.google.com/', headers=headers, timeout=30)
        html = response.text
        
        # Extract token
        token = extract_snlm0e_token(html)
        if not token:
            # Try alternative extraction
            match = re.search(r'"at":"([^"]+)"', html)
            if match:
                token = match.group(1)
        
        if not token:
            return None
        
        # Get cookies
        cookies = {}
        for cookie in session.cookies:
            cookies[cookie.name] = cookie.value
        
        return {
            'session': session,
            'cookies': cookies,
            'token': token,
            'html': html
        }
        
    except Exception as e:
        return None

def chat_with_gemini(prompt):
    """Send message to Gemini"""
    try:
        # Get session data
        session_data = get_gemini_cookies()
        if not session_data:
            return {
                'success': False,
                'error': 'Failed to establish session with Gemini. Try again later.'
            }
        
        session = session_data['session']
        cookies = session_data['cookies']
        token = session_data['token']
        
        # Build request
        url = "https://gemini.google.com/_/BardChatUi/data/assistant.lamda.BardFrontendService/StreamGenerate"
        
        # Build payload
        request_id = str(uuid.uuid4())
        payload = {
            "f.req": json.dumps([
                None,
                json.dumps([
                    [prompt, 0, None, None, None, None, 0],
                    ["en-US"],
                    ["", "", "", None, None, None, None, None, None, ""],
                    token,
                    request_id,
                    None,
                    [0],
                    1,
                    None,
                    None,
                    1,
                    0,
                    None,
                    None,
                    None,
                    None,
                    None,
                    [[0]],
                    0,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    1,
                    None,
                    None,
                    [4],
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    [2],
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    0,
                    None,
                    None,
                    None,
                    None,
                    None,
                    request_id,
                    None,
                    []
                ])
            ]),
            "at": token
        }
        
        # Build headers
        cookie_str = '; '.join([f"{k}={v}" for k, v in cookies.items()])
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': '*/*',
            'Accept-Encoding': 'gzip, deflate, br',
            'Accept-Language': 'en-US,en;q=0.9',
            'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
            'Origin': 'https://gemini.google.com',
            'Referer': 'https://gemini.google.com/',
            'Sec-Fetch-Site': 'same-origin',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Dest': 'empty',
            'Cookie': cookie_str,
            'X-Same-Domain': '1'
        }
        
        # Send request
        response = session.post(url, data=payload, headers=headers, timeout=60)
        
        if response.status_code == 200:
            # Parse response
            text = response.text
            result = parse_response(text)
            
            if result:
                return {
                    'success': True,
                    'response': result,
                    'timestamp': datetime.utcnow().isoformat() + 'Z'
                }
            else:
                return {
                    'success': False,
                    'error': 'No response content received'
                }
        else:
            return {
                'success': False,
                'error': f'HTTP {response.status_code}: {response.text[:200]}'
            }
            
    except requests.exceptions.Timeout:
        return {
            'success': False,
            'error': 'Request timed out. Please try again.'
        }
    except Exception as e:
        return {
            'success': False,
            'error': str(e)
        }

def parse_response(text):
    """Parse Gemini streaming response"""
    try:
        # Try to find content in response
        lines = text.strip().split('\n')
        
        for line in lines:
            if not line or line.startswith(')]}'):
                continue
            
            try:
                data = json.loads(line)
                
                # Navigate through nested structure
                if isinstance(data, list) and len(data) > 0:
                    if len(data[0]) > 2 and data[0][0] == "wrb.fr":
                        inner = json.loads(data[0][2])
                        if isinstance(inner, list) and len(inner) > 4:
                            content = inner[4]
                            if isinstance(content, list) and len(content) > 0:
                                if isinstance(content[0], list) and len(content[0]) > 1:
                                    text_parts = content[0][1]
                                    if isinstance(text_parts, list) and len(text_parts) > 0:
                                        return text_parts[0]
            except:
                continue
        
        # Try regex extraction as fallback
        match = re.search(r'"text":"([^"]+)"', text)
        if match:
            return match.group(1)
            
        # Try to find any readable text
        clean_text = re.sub(r'[\[\]{},"\n\r]', ' ', text)
        words = clean_text.split()
        if len(words) > 3:
            return ' '.join(words[:50])
            
        return None
        
    except Exception as e:
        return None

@app.route('/')
def home():
    return jsonify({
        'success': True,
        'message': 'Gemini AI API is running!',
        'developer': '@Frexy1only',
        'endpoints': {
            '/api/ask': {
                'method': 'GET',
                'parameters': {
                    'prompt': 'Your question (required)'
                },
                'example': '/api/ask?prompt=Hello, how are you?'
            }
        }
    })

@app.route('/api/ask', methods=['GET'])
def ask():
    prompt = request.args.get('prompt')
    
    if not prompt:
        return jsonify({
            'success': False,
            'error': 'Missing prompt parameter',
            'usage': '/api/ask?prompt=your question'
        }), 400
    
    result = chat_with_gemini(prompt)
    result['prompt'] = prompt
    result['developer'] = '@Frexy1only'
    
    return jsonify(result)

@app.route('/api/ask', methods=['POST'])
def ask_post():
    data = request.get_json()
    if not data or 'prompt' not in data:
        return jsonify({
            'success': False,
            'error': 'Missing prompt in JSON body'
        }), 400
    
    result = chat_with_gemini(data['prompt'])
    result['prompt'] = data['prompt']
    result['developer'] = '@Frexy1only'
    
    return jsonify(result)

if __name__ == '__main__':
    print('=' * 50)
    print('🔮 Gemini AI Flask API')
    print('👤 Developer: @Frexy1only')
    print('=' * 50)
    print('\n📌 Endpoints:')
    print('  GET  /                - API Info')
    print('  GET  /api/ask?prompt= - Ask Gemini')
    print('  POST /api/ask         - Ask Gemini (JSON)')
    print('\n📝 Example:')
    print('  http://localhost:5000/api/ask?prompt=Hello')
    print('=' * 50)
    print('\n🚀 Starting server...\n')
    
    app.run(debug=True, host='0.0.0.0', port=5000)
