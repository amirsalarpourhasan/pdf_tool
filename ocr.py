import sys
import os
import pytesseract
from pdf2image import convert_from_path

def convert_pdf_to_text(filename):
    # Construct full paths
    base_dir = os.path.dirname(os.path.abspath(__file__))
    input_path = os.path.join(base_dir, 'input', filename)
    
    if not os.path.exists(input_path):
        print(f"Error: File not found at {input_path}")
        return

    print(f"Processing {filename}...")
    print("Converting PDF pages to images (this may take a while)...")

    try:
        # Convert PDF to images
        # dpi=300 is standard for OCR
        images = convert_from_path(input_path, dpi=300)
        
        full_text = ""
        total_pages = len(images)
        print(f"Converted {total_pages} pages. Starting OCR...")

        for i, image in enumerate(images):
            print(f"Processing page {i + 1}/{total_pages}...")
            
            # Perform OCR using Persian ('fas') language
            # You can add '+eng' to support mixed Persian/English: lang='fas+eng'
            text = pytesseract.image_to_string(image, lang='fas')
            
            full_text += f"--- Page {i + 1} ---\n\n{text}\n\n"

        # Save output
        output_filename = f"{os.path.splitext(filename)[0]}_text.txt"
        output_path = os.path.join(base_dir, 'output', output_filename)

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(full_text)

        print(f"Success! Text saved to {output_filename} in output folder.")

    except Exception as e:
        print(f"Error during conversion: {e}")
        print("Tip: Make sure you have installed 'tesseract-ocr-fas' and 'poppler-utils'.")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 ocr.py <filename>")
        print("Example: python3 ocr.py scanned.pdf")
    else:
        convert_pdf_to_text(sys.argv[1])

