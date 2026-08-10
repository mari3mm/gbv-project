# setup_admin.py
# Run this once before starting the app to create the first admin account.
# Usage: python setup_admin.py

import os
import re
import sys
import getpass
from datetime import datetime
from pymongo import MongoClient
from werkzeug.security import generate_password_hash

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

MONGO_URI = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/')


def ask(prompt, default=''):
    while True:
        value = input(prompt).strip()
        if value:
            return value
        if default:
            return default
        print('  This field cannot be empty.')


def ask_password():
    print('  Password must be at least 8 characters with a letter and a number.')
    while True:
        pw = getpass.getpass('  Password: ')
        if len(pw) < 8:
            print('  Too short — minimum 8 characters.')
        elif not re.search(r'[A-Za-z]', pw):
            print('  Must contain at least one letter.')
        elif not re.search(r'[0-9]', pw):
            print('  Must contain at least one number.')
        elif getpass.getpass('  Confirm password: ') != pw:
            print('  Passwords do not match.')
        else:
            return pw


def get_details(existing=None):
    e = existing or {}
    if existing:
        print('  Press Enter to keep the current value shown in brackets.\n')
    full_name = ask('  Full Name [' + e.get('full_name', '') + ']: ', default=e.get('full_name', ''))
    email     = ask('  Email ['     + e.get('email', '')     + ']: ', default=e.get('email', ''))
    staff_id  = ask('  Staff ID ['  + e.get('staff_id', '')  + ']: ', default=e.get('staff_id', '')).upper()
    username  = ask('  Username ['  + e.get('username', '')  + ']: ', default=e.get('username', '')).lower()
    password  = ask_password()
    return {
        'full_name':  full_name,
        'email':      email,
        'staff_id':   staff_id,
        'username':   username,
        'password':   generate_password_hash(password),
        'role':       'admin',
        'active':     True,
        'created_at': datetime.utcnow(),
    }


print('\n=== USIKIMYE — Admin Account Setup ===\n')

try:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=4000)
    client.server_info()
    db = client['usikimye']
    print('  Connected to MongoDB.\n')
except Exception as e:
    print('  ERROR: Could not connect to MongoDB.\n  ' + str(e))
    print('  Make sure MongoDB is running and MONGO_URI in your .env is correct.')
    sys.exit(1)

existing_admins = list(db.users.find({'role': 'admin'}))

if not existing_admins:
    print('  No admin found. Creating the first admin account.\n')
    admin = get_details()
    db.users.insert_one(admin)
    print('\n  Done! Log in at /login with Staff ID: ' + admin['staff_id'])
    print('  Start the app with: python run.py\n')

else:
    print('  Found ' + str(len(existing_admins)) + ' existing admin(s):')
    for a in existing_admins:
        print('    - ' + a.get('username', '') + ' (' + a.get('full_name', '') + ') [Staff ID: ' + a.get('staff_id', '?') + ']')

    print('\n  1) Update existing admin')
    print('  2) Create a new admin')
    print('  3) Cancel\n')

    while True:
        choice = input('  Enter 1, 2, or 3: ').strip()
        if choice in ('1', '2', '3'):
            break
        print('  Please enter 1, 2, or 3.')

    if choice == '3':
        print('\n  Cancelled. No changes made.\n')
        sys.exit(0)

    elif choice == '1':
        target = existing_admins[0]
        print('\n  Updating: ' + target.get('username', '') + '\n')
        updated = get_details(existing=target)
        db.users.update_one({'_id': target['_id']}, {'$set': updated})
        print('\n  Updated. Log in with Staff ID: ' + updated['staff_id'] + '\n')

    elif choice == '2':
        print()
        new_admin = get_details()
        clash = db.users.find_one({
            '$or': [{'username': new_admin['username']}, {'staff_id': new_admin['staff_id']}]
        })
        if clash:
            print('\n  ERROR: Username or Staff ID is already taken. Run the script again.\n')
            sys.exit(1)
        db.users.insert_one(new_admin)
        print('\n  New admin created. Log in with Staff ID: ' + new_admin['staff_id'] + '\n')
