# models.py is the single point of contact between the application and the MongoDB database.
# All database collections (equivalent to tables in traditional databases) are defined here,
# and all create, read, update, and delete operations are written as Python functions.
# This design pattern, called the repository pattern, means that no other 
# file in the system touches the database directly.

import os
import logging
from datetime import datetime
from bson.objectid import ObjectId #ObjectId MongoDB's unique ID format
from pymongo import MongoClient #MongoClient communicates with MongoDB

try:    #try/except block: Attempts to connect to MongoDB
    client = MongoClient(     # 'MongoClient()' Opens a connection using the URI from .env
        os.environ.get('MONGO_URI', 'mongodb://localhost:27017/'),
        serverSelectionTimeoutMS=5000, # waits a maximum of 5 sec to connect
    )
    client.admin.command('ping')  # This is used to test if MongoDB is actually running (like "hello?")
    db = client['usikimye'] # selects the database called usikimye
    #If it fails: Logs a critical error and stops the app immediately
except Exception as e:
    import sys
    logging.basicConfig()
    logging.critical('Cannot connect to MongoDB: %s', e)
    sys.exit('ERROR: Could not connect to MongoDB — ' + str(e))

#References all collections: shortcuts to all the collections
# Instead of writing db['users'] every time, you just write users

users              = db['users'] 
cases              = db['cases']
case_notes         = db['case_notes']
case_referrals     = db['case_referrals']
messages           = db['messages']
forum_posts        = db['forum_posts']
awareness_posts    = db['awareness_posts']
emergency_hotlines = db['emergency_hotlines']
audit_logs         = db['audit_logs']


   #ACCOUNTABILITY
# Audit_logs collection
# Records every significant action taken in the system for accountability in the db.
def log_action(actor, action, target_type, target_id='', detail=''):
    audit_logs.insert_one({
        'actor':       actor,
        'action':      action,
        'target_type': target_type,
        'target_id':   str(target_id),
        'detail':      detail,
        'timestamp':   datetime.utcnow(),
    })
              # actor — Who did the action? (username)
              #action — What did they do? (e.g., "assigned_case", "approved_post")
              #target_type — What type of thing? (e.g., "case", "user")
              #target_id — Which specific thing? (e.g., case ID)
              #detail — Extra info? (e.g., "Reassigned from John to Sarah")



# User Functions
      
      #reading users:
def get_user_by_staff_id(staff_id):
    return users.find_one({'staff_id': staff_id})
          # find_one() — Find one document matching the criteria
               #{'staff_id': staff_id} — Filter: "Find where staff_id equals [whatever was passed]"

def get_user_by_username(username):
    return users.find_one({'username': username})

def get_user_by_email(email):
    return users.find_one({'email': email})

def get_all_users():
    return list(users.find({}, {'password': 0}))
          # lists everything under users except passwords in a list formart
          #{} — no filter, so it fetches all documents
          #{'password': 0} — projection that excludes the password field from results


def get_users_by_role(role):
    return list(users.find({'role': role}, {'password': 0})) # lists role of a specific role but excludes passwords

def create_user(user_data):
    users.insert_one(user_data)  # insert_one() — Add a new document
                                 #user_data — Dictionary containing all user info (username, password hash, role, etc.)
                     #EXAMPLE: 

def update_user(username, fields):
    users.update_one({'username': username}, {'$set': fields})
     # update_one() — Update one document
     # {'username': username} — Find the user with this username
     #  {'$set': fields} — MongoDB operator that says "update these fields"
              # without the $set, it will remove everything else and only show the updated fields
           #EXAMPLE: update_user('john', {'role': 'admin', 'email': 'new_john@example.com'})
                               # Updates John's role and email, leaves everything else unchanged

          # DELETING A USER: CASCADING DELETION when you delete a user, you need to clean up their data everywhere:                     
def delete_user(username):
    users.delete_one({'username': username}) # delete the passed username
    messages.delete_many({'channel': 'staff', '$or': [{'from': username}, {'to': username}]}) 
                               # deletes all messages that were sent from the username or to the username
                               # '$or' — Logical OR 
    cases.update_many({'assigned_officer': username},    {'$set': {'assigned_officer':  None, 'status': 'pending_review', 'updated_at': datetime.utcnow()}})
                               # Unassign their cases (set assigned_officer to None, mark as pending_review)
    cases.update_many({'assigned_counsellor': username}, {'$set': {'assigned_counsellor': None, 'counsellor_accepted': False, 'updated_at': datetime.utcnow()}})
                               # Unassign their cases (set assigned_counsellor to None, mark as pending_review)
    awareness_posts.delete_many({'created_by': username})
                               # Delete their awareness posts
    forum_posts.delete_many({'nickname': {'$regex': '^Counselor ' + username + '$'}})
                               # Delete their forum posts (identified by their nickname)
                               # '$regex' — Pattern matching (find posts with "Counselor [username]")

               
def clear_officer_cases(username):
    """Unassign a case officer from all their cases. Used when their role changes."""
    cases.update_many(
        {'assigned_officer': username},
        {'$set': {'assigned_officer': None, 'status': 'pending_review', 'updated_at': datetime.utcnow()}},
    )


def clear_counsellor_cases(username):
    """Unassign a counsellor from all their cases. Used when their role changes."""
    cases.update_many(
        {'assigned_counsellor': username},
        {'$set': {'assigned_counsellor': None, 'counsellor_accepted': False, 'updated_at': datetime.utcnow()}},
    )


# Cases

def create_case(case_data):
    cases.insert_one(case_data)

def get_case(case_id):
    return cases.find_one({'case_id': case_id})

def get_all_cases():
    return list(cases.find().sort('created_at', -1)) # sort('created_at', -1)) -  cases sorted by newest first (-1 = descending order)

def get_unassigned_cases():
    return list(cases.find({'status': 'pending_review'}).sort('created_at', -1))
            # returns a list of unassigned cases marked pending review from newest to oldest

def get_cases_assigned_to(username):     # returns cases assigned to the username as an assigned officer or counsellor
    return list(cases.find({
        '$or': [
            {'assigned_officer':    username},
            {'assigned_counsellor': username},
        ]
    }).sort('created_at', -1))  

def get_cases_for_partner(partner_username):
    return list(cases.find({'referred_partner': partner_username}).sort('created_at', -1))

def update_case(case_id, fields):
    fields['updated_at'] = datetime.utcnow()  # Automatically adds an updated_at timestamp to any update
    cases.update_one({'case_id': case_id}, {'$set': fields})

def delete_case(case_id):
    case = cases.find_one({'case_id': case_id}) # Store the entire selected case document in the variable case
    files_to_remove = []  # Creates an empty list that will store all the filenames that need to be deleted from disk. 
                             # they will all be deleted at once
    if case:
        if case.get('evidence_filename'): # Get the 'evidence_filename' field from the case
            files_to_remove.append(case['evidence_filename']) # if field exists and it is no empty, it is added to the files to remove list
        for f in case.get('officer_files', []):  # Get the 'officer_files' field from the case If it doesn't exist, use an empty list [] as default                
                                                # If officer files exist, loop through each one.
            if f.get('filename'):    # Check if it has a 'filename' field and it's not empty.                                        
                files_to_remove.append(f['filename']) # If true, add that filename to files_to_remove
        for f in case.get('counselor_note_files', []):
            if f.get('filename'):
                files_to_remove.append(f['filename'])
        for f in case.get('partner_referral_files', []):
            if f.get('filename'):
                files_to_remove.append(f['filename'])

    cases.delete_one({'case_id': case_id})
    case_notes.delete_many({'case_id': case_id})
    messages.delete_many({'case_id': case_id, 'channel': 'case'})
    case_referrals.delete_many({'case_id': case_id})

                        #delete files from disk
    upload_folder = os.environ.get('UPLOAD_FOLDER', 'uploads')
    for fname in files_to_remove:
        fpath = os.path.join(upload_folder, fname)
        try:
            if os.path.isfile(fpath):
                os.remove(fpath)
        except Exception as e:
            logging.warning('Could not delete file %s: %s', fpath, e)


# Case referrals

def create_referral(referral_data):
    case_referrals.insert_one(referral_data)


# Case notes and files

def add_note(note_data):
    case_notes.insert_one(note_data)

def get_notes_for_case(case_id):
    return list(case_notes.find({'case_id': case_id}).sort('created_at', 1))

def push_case_file(case_id, field, file_data):
    cases.update_one({'case_id': case_id}, {'$push': {field: file_data}})


# Messages

def save_message(message_data):
    messages.insert_one(message_data)

def get_case_messages(case_id):
    return list(messages.find({'case_id': case_id, 'channel': 'case'}).sort('created_at', 1))

def get_inbox_thread(user_a, user_b):
    return list(messages.find({
        'channel': 'staff',
        'type':    {'$ne': 'relay'},
        '$or': [
            {'from': user_a, 'to': user_b},
            {'from': user_b, 'to': user_a},
        ]
    }).sort('created_at', 1))

def get_inbox_threads(username):
    return list(messages.find({
        'channel': 'staff',
        'type':    {'$ne': 'relay'},
        '$or': [{'from': username}, {'to': username}],
    }).sort('created_at', -1))

def mark_messages_read(to_username, from_username):
    messages.update_many(
        {'channel': 'staff', 'type': {'$ne': 'relay'}, 'to': to_username, 'from': from_username, 'read': False},
        {'$set': {'read': True}}
    )

def count_unread(username):
    return messages.count_documents({
        'channel': 'staff',
        'type':    {'$ne': 'relay'},
        'to':      username,
        'read':    False,
    })

def count_unread_relays(admin_username):
    return messages.count_documents({
        'channel': 'staff',
        'type':    'relay',
        'to':      admin_username,
        'status':  'pending',
        'read':    False,
    })


# Forum posts

def create_forum_post(post_data):
    forum_posts.insert_one(post_data)

def get_approved_posts():
    return list(forum_posts.find({'approved': True, 'deleted': {'$ne': True}}).sort('created_at', -1))

def get_pending_posts():
    return list(forum_posts.find({'approved': False, 'deleted': {'$ne': True}}).sort('created_at', 1))

def approve_post(post_id):
    try:
        oid = ObjectId(post_id)
    except Exception:
        return
    forum_posts.update_one({'_id': oid}, {'$set': {'approved': True}})

def delete_post(post_id):
    try:
        oid = ObjectId(post_id)
    except Exception:
        return
    forum_posts.update_one({'_id': oid}, {'$set': {'deleted': True, 'approved': False}})

def add_comment(post_id, comment_data):
    comment_data.setdefault('_id', ObjectId())
    forum_posts.update_one({'_id': ObjectId(post_id)}, {'$push': {'comments': comment_data}})

def delete_comment(post_id, comment_id):
    forum_posts.update_one(
        {'_id': ObjectId(post_id)},
        {'$pull': {'comments': {'_id': ObjectId(comment_id)}}},
    )


# Awareness posts

def create_awareness(post_data):
    awareness_posts.insert_one(post_data)

def get_all_awareness():
    return list(awareness_posts.find().sort('created_at', -1))

def get_published_awareness():
    return list(awareness_posts.find({'published': True}).sort('created_at', -1))

def update_awareness(item_id, fields):
    awareness_posts.update_one({'_id': ObjectId(item_id)}, {'$set': fields})

def delete_awareness(item_id):
    awareness_posts.delete_one({'_id': ObjectId(item_id)})


# Emergency hotlines

def create_hotline(hotline_data):
    emergency_hotlines.insert_one(hotline_data)

def get_all_hotlines():
    return list(emergency_hotlines.find().sort('created_at', -1))

def get_active_hotlines():
    return list(emergency_hotlines.find({'active': True}))

def update_hotline(item_id, fields):
    emergency_hotlines.update_one({'_id': ObjectId(item_id)}, {'$set': fields})

def delete_hotline(item_id):
    emergency_hotlines.delete_one({'_id': ObjectId(item_id)})


# Database indexes

def ensure_indexes():
    cases.create_index('case_id',            unique=True)
    cases.create_index('status')
    cases.create_index('assigned_officer')
    cases.create_index('assigned_counsellor')
    cases.create_index('referred_partner')
    cases.create_index('created_at')
    users.create_index('username',  unique=True)
    users.create_index('staff_id',  unique=True)
    users.create_index('email',     unique=True)
    users.create_index('role')
    messages.create_index('channel')
    messages.create_index([('from', 1), ('to', 1)])
    messages.create_index([('to', 1), ('read', 1)])
    case_notes.create_index('case_id')
    audit_logs.create_index('timestamp')
    audit_logs.create_index('actor')
