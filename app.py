import eventlet
eventlet.monkey_patch()
import os
import time
import threading
import gc
from flask import Flask, render_template, request, send_from_directory, jsonify
from flask_socketio import SocketIO, emit
from werkzeug.utils import secure_filename
from PyPDF2 import PdfReader, PdfWriter
from pdf2image import convert_from_path
import pytesseract

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret!'
socketio = SocketIO(app, async_mode='eventlet')

# Configuration
UPLOAD_FOLDER = 'uploads'
OUTPUT_FOLDER = 'output'
ALLOWED_EXTENSIONS = {'pdf'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['OUTPUT_FOLDER'] = OUTPUT_FOLDER

# Ensure directories exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

# Semaphore to limit concurrent heavy OCR tasks to 1
ocr_semaphore = threading.Semaphore(1)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        try:
            reader = PdfReader(filepath)
            num_pages = len(reader.pages)
            return jsonify({
                'filename': filename,
                'pages': num_pages,
                'message': 'File uploaded successfully'
            })
        except Exception as e:
            return jsonify({'error': f'Error reading PDF: {str(e)}'}), 500
    return jsonify({'error': 'Invalid file type'}), 400

@app.route('/preview/<filename>/<int:page_num>')
def get_page_preview(filename, page_num):
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    try:
        # 1-based index for pdf2image
        # Using a very low DPI (50) for thumbnails to save memory
        images = convert_from_path(filepath, first_page=page_num, last_page=page_num, dpi=50, size=200)
        if images:
            img_io = os.path.join(app.config['UPLOAD_FOLDER'], f"{filename}_page_{page_num}.jpg")
            images[0].save(img_io, 'JPEG')
            return send_from_directory(app.config['UPLOAD_FOLDER'], f"{filename}_page_{page_num}.jpg")
    except Exception as e:
        print(f"Preview Error: {e}")
        return jsonify({'error': 'Could not generate preview'}), 500
    return jsonify({'error': 'Page not found'}), 404

@app.route('/extract', methods=['POST'])
def extract_pages():
    data = request.json
    filename = data.get('filename')
    selected_pages = data.get('pages')
    
    if not filename or not selected_pages:
        return jsonify({'error': 'Missing filename or pages'}), 400

    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if not os.path.exists(filepath):
        return jsonify({'error': 'File not found'}), 404

    try:
        reader = PdfReader(filepath)
        writer = PdfWriter()
        selected_pages = sorted(list(set(selected_pages)))
        
        for p in selected_pages:
            if 1 <= p <= len(reader.pages):
                writer.add_page(reader.pages[p-1])
        
        timestamp = int(time.time())
        output_filename = f"{os.path.splitext(filename)[0]}_extracted_{timestamp}.pdf"
        output_path = os.path.join(app.config['OUTPUT_FOLDER'], output_filename)
        
        with open(output_path, 'wb') as f:
            writer.write(f)
            
        return jsonify({
            'success': True,
            'filename': output_filename,
            'message': 'Pages extracted successfully'
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def run_ocr_task_ws(filename, sid):
    """
    Optimized OCR task that emits progress via WebSockets.
    Processes pages in batches to save memory.
    """
    input_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    output_filename = f"{os.path.splitext(filename)[0]}_ocr_{int(time.time())}.txt"
    output_path = os.path.join(app.config['OUTPUT_FOLDER'], output_filename)

    # Acquire semaphore to prevent system overload (only 1 OCR task at a time)
    if not ocr_semaphore.acquire(blocking=False):
        socketio.emit('ocr_progress', {'progress': 0, 'message': 'System busy. Queued...'}, room=sid)
        ocr_semaphore.acquire() # Wait for turn
    
    try:
        socketio.emit('ocr_progress', {'progress': 5, 'message': 'Counting pages...'}, room=sid)
        
        # Get page count efficiently without converting everything first
        try:
            reader = PdfReader(input_path)
            total_pages = len(reader.pages)
        except:
            # Fallback if PyPDF2 fails
            info = convert_from_path(input_path, size=1) # Minimal conversion to get count
            total_pages = len(info)

        full_text = ""
        batch_size = 5  # Process 5 pages at a time to keep RAM usage low

        socketio.emit('ocr_progress', {'progress': 10, 'message': f'Starting OCR on {total_pages} pages...'}, room=sid)

        for i in range(0, total_pages, batch_size):
            # Process a batch
            first = i + 1
            last = min(i + batch_size, total_pages)
            
            socketio.emit('ocr_progress', {'progress': 10 + int((i/total_pages)*80), 'message': f'Processing pages {first}-{last}...'}, room=sid)
            socketio.sleep(0) # Yield to event loop to keep WS alive
            
            # Convert ONLY this batch of pages to images
            # thread_count=1 reduces CPU load spikes
            images = convert_from_path(input_path, first_page=first, last_page=last, dpi=300, thread_count=1)
            
            for j, image in enumerate(images):
                page_num = first + j
                text = pytesseract.image_to_string(image, lang='fas')
                full_text += f"--- Page {page_num} ---\n\n{text}\n\n"
                
                # Explicitly close image to free memory
                image.close()
                socketio.sleep(0) # Yield per page

            # Clean up batch
            del images
            gc.collect() # Force garbage collection

        # Save result
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(full_text)
            
        socketio.emit('ocr_complete', {'filename': output_filename}, room=sid)
        
    except Exception as e:
        socketio.emit('ocr_error', {'message': str(e)}, room=sid)
        print(f"OCR Error: {e}")
    finally:
        ocr_semaphore.release()

@socketio.on('start_ocr')
def handle_start_ocr(data):
    filename = data.get('filename')
    if filename:
        # Start OCR in a background thread managed by SocketIO/Eventlet
        socketio.start_background_task(run_ocr_task_ws, filename, request.sid)

@app.route('/files')
def list_files():
    files = []
    try:
        for f in os.listdir(app.config['OUTPUT_FOLDER']):
            path = os.path.join(app.config['OUTPUT_FOLDER'], f)
            if os.path.isfile(path):
                files.append({
                    'name': f,
                    'size': os.path.getsize(path),
                    'date': os.path.getmtime(path)
                })
        files.sort(key=lambda x: x['date'], reverse=True)
    except Exception as e:
        print(e)
    return jsonify(files)

@app.route('/download/<filename>')
def download_file(filename):
    return send_from_directory(app.config['OUTPUT_FOLDER'], filename, as_attachment=True)

@app.route('/delete/<filename>', methods=['DELETE'])
def delete_file(filename):
    try:
        path = os.path.join(app.config['OUTPUT_FOLDER'], filename)
        if os.path.exists(path):
            os.remove(path)
            return jsonify({'success': True})
        return jsonify({'error': 'File not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    socketio.run(app, debug=True, port=5000)
