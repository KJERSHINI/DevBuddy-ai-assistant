import os
import json
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from google import genai
from dotenv import load_dotenv

# Environment variables load panna (.env setup)
load_dotenv()

# Firebase Setup
import firebase_admin
from firebase_admin import credentials, firestore

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "devbuddy_secret_key_2026")

# Gemini API Client Setup
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

# Firebase Config & Collections list from .env
# Supports single or multiple comma-separated collections (e.g., "collection 1, collection 2, collection 3, collection 4")
KNOWLEDGE_COLLECTIONS_STR = os.environ.get("KNOWLEDGE_COLLECTION_NAME", "collection 1, collection 2, collection 3, collection 4")
FIREBASE_KEY_PATH = os.environ.get("FIREBASE_KEY_PATH", "firebase_key.json")

# Firebase DB Client Initialize
db = None
if os.path.exists(FIREBASE_KEY_PATH):
    try:
        cred = credentials.Certificate(FIREBASE_KEY_PATH)
        firebase_admin.initialize_app(cred)
        db = firestore.client()
    except Exception as e:
        print(f"Firebase init error: {e}")
elif os.environ.get("FIREBASE_CONFIG_JSON"):
    try:
        key_dict = json.loads(os.environ.get("FIREBASE_CONFIG_JSON"))
        cred = credentials.Certificate(key_dict)
        firebase_admin.initialize_app(cred)
        db = firestore.client()
    except Exception as e:
        print(f"Firebase env init error: {e}")

def get_system_prompt():
    """Local file-la irundhu base prompt read panradhu"""
    prompt_file = "system_prompt.txt"
    if os.path.exists(prompt_file):
        try:
            with open(prompt_file, "r", encoding="utf-8") as f:
                return f.read().strip()
        except Exception:
            pass
    return "You are DevBuddy, an expert AI Developer Assistant."

def get_firebase_knowledge():
    """
    Firestore-la irukura ALL configured collections (comma-separated)-la irundhu 
    documents & fields-a dynamic-ah fetch panradhu.
    """
    knowledge_text = ""
    if db and KNOWLEDGE_COLLECTIONS_STR:
        # Comma separated collection names-a split panni list-ah maathudhu
        collections_list = [c.strip() for c in KNOWLEDGE_COLLECTIONS_STR.split(",") if c.strip()]
        
        try:
            for coll_name in collections_list:
                docs = db.collection(coll_name).stream()
                for doc in docs:
                    data = doc.to_dict()
                    knowledge_text += f"\n--- Knowledge from [{coll_name} -> {doc.id}] ---\n"
                    for key, val in data.items():
                        knowledge_text += f"{key}: {val}\n"
        except Exception as e:
            print(f"Firestore Knowledge fetch error: {e}")
            
    return knowledge_text

@app.route('/')
def index():
    if 'username' not in session:
        return redirect(url_for('login'))
    return render_template('index.html', username=session['username'])

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        data = request.get_json(silent=True) or request.form
        username = data.get('username', '').strip()
        if username:
            session['username'] = username
            if db:
                try:
                    db.collection('devbuddy_users').document(username).set({
                        'username': username,
                        'last_login': firestore.SERVER_TIMESTAMP
                    }, merge=True)
                except Exception as e:
                    print(f"Firestore save error: {e}")
            return jsonify({'status': 'success', 'redirect': '/'})
        return jsonify({'status': 'error', 'message': 'Username is required'}), 400
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/chat', methods=['POST'])
def chat():
    data = request.json or {}
    user_message = data.get("message", "").strip()
    language = data.get("language", "English")
    username = session.get('username', 'Guest')

    if not user_message:
        return jsonify({'response': 'Empty code query or message received.'})

    try:
        if not client:
            return jsonify({'response': 'API Key non-configured. Check GEMINI_API_KEY.'})

        # 1. Base system prompt (txt file or default fallback string)
        base_prompt = get_system_prompt()

        # 2. Dynamic Firebase Knowledge fetch from all collections
        firebase_knowledge = get_firebase_knowledge()

        # 3. Local Base Prompt + All Firebase Dynamic Collections Combined
        combined_system_instruction = f"""
{base_prompt}

Dynamic Knowledge Base from Firebase Database:
{firebase_knowledge if firebase_knowledge else "No additional dynamic knowledge configured."}

Instruction: Combine your core developer intelligence with the above dynamic knowledge base to answer user queries accurately.
"""

        full_user_input = f"[Respond in {language}]\nUser Query:\n{user_message}"

        response = client.models.generate_content(
            model="gemini-flash-latest",
            contents=full_user_input,
            config={'system_instruction': combined_system_instruction}
        )
        ai_response = response.text

        # Save Chat to Firebase
        if db:
            try:
                chat_ref = db.collection('devbuddy_chats').document(username)
                chat_ref.set({
                    'last_updated': firestore.SERVER_TIMESTAMP,
                    'messages': firestore.ArrayUnion([
                        {'user': user_message, 'ai': ai_response}
                    ])
                }, merge=True)
            except Exception as e:
                print(f"Firestore chat error: {e}")

        return jsonify({'response': ai_response})

    except Exception as e:
        return jsonify({'response': f'Error processing request: {str(e)}'})

if __name__ == '__main__':
    app.run(debug=True, port=5000)