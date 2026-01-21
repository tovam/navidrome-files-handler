import os
import time
from flask import Flask, request, jsonify, Response, render_template_string
from werkzeug.utils import secure_filename
import subprocess

app = Flask(__name__)

UPLOAD_FOLDER = None
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 200 * 1024 * 1024  # 200 MB max file size

# Basic Auth Config
USERNAME, PASSWORD = open('nfh.creds').read().strip().split('/')
print('Credentials:', USERNAME, PASSWORD)
failed_attempts = {}

# Allowed MIME types
ALLOWED_EXTENSIONS = {'.mp3', '.m4a', '.opus'}
ALLOWED_MIME_TYPES = {'audio/mpeg', 'audio/mp4', 'audio/opus', 'audio/x-m4a', 'audio/ogg'}

# HTML Template
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Upload Audio Files</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            background-color: #f4f4f9;
            margin: 0;
            padding: 0;
            display: flex;
            justify-content: center;
            align-items: center;
            height: 100vh;
        }
        .container {
            background: #fff;
            padding: 20px;
            border-radius: 12px;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.2);
            text-align: center;
            max-width: 400px;
            width: 100%;
        }
        h2 {
            color: #333;
        }
        input[type="file"] {
            display: block;
            margin: 20px auto;
            padding: 5px;
        }
        button {
            background-color: #4CAF50;
            color: #fff;
            padding: 12px 20px;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-size: 16px;
            transition: background-color 0.3s;
        }
        button:hover {
            background-color: #45a049;
        }
        .progress-container {
            display: none;
            margin-top: 20px;
        }
        .progress-bar {
            width: 100%;
            background-color: #ddd;
            border-radius: 5px;
            overflow: hidden;
            margin-top: 10px;
        }
        .progress-bar-inner {
            height: 20px;
            width: 0%;
            background-color: #4CAF50;
            transition: width 0.2s ease;
        }
        .message {
            margin-top: 20px;
            color: #333;
        }
        @media (max-width: 600px) {
            .container {
                padding: 15px;
            }
            h2 {
                font-size: 18px;
            }
            button {
                padding: 10px 16px;
                font-size: 14px;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <h2>Upload Audio Files</h2>
        <form id="uploadForm" enctype="multipart/form-data">
            <input type="file" name="files" id="files" multiple accept=".mp3,.m4a,.opus">
            <button type="submit">Upload</button>
        </form>
        <div class="progress-container" id="progressContainer">
            <div class="progress-bar">
                <div class="progress-bar-inner" id="progressBar"></div>
            </div>
        </div>
        <div class="message" id="message"></div>
    </div>
    <script>
        const form = document.getElementById('uploadForm');
        const progressBar = document.getElementById('progressBar');
        const progressContainer = document.getElementById('progressContainer');
        const messageDiv = document.getElementById('message');

        form.addEventListener('submit', (event) => {
            event.preventDefault();
            const files = document.getElementById('files').files;
            if (files.length === 0) {
                messageDiv.textContent = 'Please select at least one file.';
                return;
            }
            const formData = new FormData(form);
            progressContainer.style.display = 'block';
            progressBar.style.width = '0%';
            messageDiv.textContent = 'Uploading...';

            const xhr = new XMLHttpRequest();
            xhr.open('POST', '/', true);

            xhr.upload.addEventListener('progress', (e) => {
                if (e.lengthComputable) {
                    const percentComplete = (e.loaded / e.total) * 100;
                    progressBar.style.width = percentComplete + '%';
                }
            });

            xhr.onload = () => {
                if (xhr.status === 200) {
                    const response = JSON.parse(xhr.responseText);
                    messageDiv.textContent = response.message;
                    progressBar.style.width = '100%';
                } else {
                    messageDiv.textContent = 'An error occurred during the upload.';
                }
            };

            xhr.onerror = () => {
                messageDiv.textContent = 'An error occurred during the upload.';
            };

            xhr.send(formData);
        });
    </script>
</body>
</html>
"""

# Authentication Decorator
def check_auth(username, password, ip):
    if username == USERNAME and password == PASSWORD:
        failed_attempts.pop(ip, None)  # Reset failed attempts
        return True
    else:
        if ip not in failed_attempts:
            failed_attempts[ip] = 1
        else:
            failed_attempts[ip] += 1
        delay = 2 ** failed_attempts[ip]
        time.sleep(delay)
        return False

def authenticate():
    return Response(
        'Authentication required', 401,
        {'WWW-Authenticate': 'Basic realm="Login Required"'}
    )

# File Validation
def is_valid_audio(file_path):
    extension = os.path.splitext(file_path)[1].lower()
    if extension not in ALLOWED_EXTENSIONS:
        return False, f"Invalid file extension: {extension}. Allowed extensions are {ALLOWED_EXTENSIONS}"

    try:
        # Use the `file` command to check MIME type
        result = subprocess.run(['file', '--mime-type', '-b', file_path], capture_output=True, text=True)
        mime_type = result.stdout.strip()

        # Check for allowed MIME types including edge cases
        if mime_type in ALLOWED_MIME_TYPES:
            return True, "File is valid"
        else:
            return False, f"Invalid MIME type: {mime_type}. Allowed MIME types are {ALLOWED_MIME_TYPES}"
    except Exception as e:
        return False, f"Error while validating MIME type: {str(e)}"

    return True, "File is valid"

@app.route('/', methods=['GET', 'POST'])
def upload_file():
    auth = request.authorization
    client_ip = request.remote_addr
    if not auth or not check_auth(auth.username, auth.password, client_ip):
        return authenticate()

    if request.method == 'POST':
        if 'files' not in request.files:
            return jsonify({'message': 'No files provided'}), 400

        files = request.files.getlist('files')
        messages = []

        for file in files:
            filename = secure_filename(file.filename)
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)

            # Save file temporarily to validate it
            file.save(file_path)

            is_valid, message = is_valid_audio(file_path)
            if is_valid:
                messages.append(f"'{filename}' uploaded successfully")
            else:
                os.remove(file_path)  # Remove invalid file
                messages.append(f"'{filename}' failed validation: {message}")

        return jsonify({'message': '; '.join(messages)})

    return render_template_string(HTML_TEMPLATE)

if __name__ == '__main__':
    import sys
    if len(sys.argv) != 2:
        print("Usage: python script.py <upload_folder>")
        sys.exit(1)

    app.config['UPLOAD_FOLDER'] = sys.argv[1]
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    app.run(host='0.0.0.0', port=4535)





