import os
import sys
import logging
from datetime import timedelta, datetime, timezone
from bson import ObjectId
from flask import Flask, render_template, send_from_directory, abort, session
from flask.json.provider import DefaultJSONProvider
from flask_mail import Mail
from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.environ.get('SECRET_KEY', '')
if not SECRET_KEY or len(SECRET_KEY) < 32:
    sys.exit(
        'ERROR: SECRET_KEY is missing or too short.'
    )
         #Gets the SECRET_KEY from the .env file that is used to encrypt sessions/cookies.
         #Performs a validation check. If it's missing OR shorter than 32 characters, the app stops immediately with an error message
         #A weak secret key = security vulnerability. This enforces a minimum security standard.

class MongoJSONProvider(DefaultJSONProvider): #The class helps convert Python objects to JSON (for sending data to browsers)
    def default(self, obj):
        if isinstance(obj, ObjectId):
            return str(obj)    #ObjectId is converted to a string
        if isinstance(obj, datetime):
            return obj.isoformat()  #datatime is converted to ISO format (standard text format for dates)
        return super().default(obj) #For everything else, use Flask's default behavior


app = Flask(__name__)  #The main application object
app.json_provider_class = MongoJSONProvider
app.json = MongoJSONProvider(app)

   #This are the configuration variables that are used through out the app
   #Or you could say configuring app settings that are stored in app.config which is a dictionary-like object
app.config['SECRET_KEY']                 = SECRET_KEY  #encrypts user sessions
app.config['MONGO_URI']                  = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/') #mongodb database location
app.config['DB_NAME']                    = 'usikimye' #name of the database
app.config['UPLOAD_FOLDER']              = os.path.join(os.path.dirname(__file__), 'uploads') #create 'uploads' folder where uploads will be stored
app.config['MAX_CONTENT_LENGTH']         = 10 * 1024 * 1024    #maximum file sie
app.config['ALLOWED_EXTENSIONS']         = {'pdf', 'doc', 'docx', 'txt', 'jpg', 'jpeg', 'png'}   #file types that are allowed to be uploaded
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=8) #a user session will take 8hrs

   #Email configurations: allows the app to now send emails eg for password resets, notifications, etc.
app.config['MAIL_SERVER']         = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT']           = int(os.environ.get('MAIL_PORT', 587))
app.config['MAIL_USE_TLS']        = os.environ.get('MAIL_USE_TLS', 'True') == 'True'
app.config['MAIL_USERNAME']       = os.environ.get('MAIL_USERNAME', '')
app.config['MAIL_PASSWORD']       = os.environ.get('MAIL_PASSWORD', '')
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_DEFAULT_SENDER', 'USIKIMYE Support')

os.environ.setdefault('UPLOAD_FOLDER', app.config['UPLOAD_FOLDER'])

mail = Mail(app) #Sets up the email system and connects it to the app
app.mail = mail  #Attaches the mail object to the app so other files can use it

   #Creates the uploads/ and logs/ folder if they don't exist)
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs('logs', exist_ok=True) # 'exist_ok=True' means If it already exists, don't crash, just continue.

   #registers blueprint for separete route file.
   #register_blueprint() — Includes these routes in the app
from routes.auth   import auth_bp
from routes.cases  import case_bp
from routes.forum  import forum_bp
from routes.admin  import admin_bp
from routes.public import public_bp
from routes.api    import api_bp

app.register_blueprint(auth_bp)
app.register_blueprint(case_bp)
app.register_blueprint(forum_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(public_bp)
app.register_blueprint(api_bp)


     #an index is a pointer to data in a table. 
     #An index in a database is very similar to an index in the back of a book.
     # makes queries faster and speeds app data retrieval
from models import ensure_indexes
try:
    ensure_indexes() # function that creates database indexes 
except Exception as e:
    logging.warning('Could not create database indexes: %s', e)
        #try/except — is used in a case something goes wrong, it logs a warning but doesn't crash

    #Creates a template filter called localtime, that is set to Nairobi time and that can be used in HTML files
@app.template_filter('localtime')
def localtime_filter(dt, fmt='%b %d, %Y %H:%M'):  # example: Jan 15, 2024 14:30
    if not dt:
        return ''    #If the datetime is empty → return empty string
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)  #If the datetime has no timezone → assume it's UTC
    nairobi = dt.astimezone(timezone(timedelta(hours=3))) #converts to nairobi time
    return nairobi.strftime(fmt) #formats the time nicely 


@app.route('/files/<filename>') #Creates file routes. Creates a URL for example; /files/document.pdf.
def uploaded_file(filename): 
    from werkzeug.utils import secure_filename # 'secure_filename' is a function that is used to remove dangerous characters from the filename
    safe = secure_filename(filename)
    if not safe or safe != filename:
        abort(403) #If the filename changed after sanitizing → it was malicious → block it (403)
    if 'user' not in session and 'case_id' not in session:
        abort(403) #If you're not logged in → block it (403)
    return send_from_directory(app.config['UPLOAD_FOLDER'], safe) #Send the file from the uploads folder if all checks pass
       #THIS IS A SECURITY MEASURE: PREVENTS HACKERS FROM: Accessing files they shouldn't
                                                        # Downloading files without being logged in

     #Below are the error handlers.
         #error 403 (forbidden,you don't have permission)                                                
@app.errorhandler(403) #when a 403 error happens...
def forbidden(e): #...call this function and pass the error object as e 
                    #the error object '(e)' contains the error details
    return render_template('403.html'), 403  # 403.html will be shown

@app.errorhandler(404) #error 404-page doesn't exist
def not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(413) #error 413-file too large
def file_too_large(e):
    return render_template('403.html', message='File too large. Maximum size is 10 MB.'), 413

@app.errorhandler(500) #error 500-internal server error
def server_error(e):
    logging.exception('Unhandled server error')
    return render_template('500.html'), 500

  # Code to start the server 
if __name__ == '__main__': 
    app.run(debug=True, port=5000)
           
 #app.run() — Starts the web server
 #debug=True - Enables debug mode (hot reload, better error messages)
#port=5000 - Listens on http://localhost:5000

#When you run python run.py: Flask starts serving on port 5000