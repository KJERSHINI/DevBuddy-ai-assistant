import firebase_admin
from firebase_admin import credentials, firestore

# firebase-key.json file-a read panni initialize pannum
cred = credentials.Certificate("firebase-key.json")
firebase_admin.initialize_app(cred)

# Firestore Database object-a create pannum
db = firestore.client()