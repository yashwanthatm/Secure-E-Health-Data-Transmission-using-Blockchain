import pytesseract
from PIL import Image
import os

# Try to import optional dependencies
try:
    import spacy
    nlp = spacy.load("en_core_web_sm")
    SPACY_AVAILABLE = True
except (ImportError, OSError):
    print("Warning: spaCy not available. NLP features disabled.")
    nlp = None
    SPACY_AVAILABLE = False

try:
    # Only load transformers when needed, not on import
    TRANSFORMERS_AVAILABLE = True
except (ImportError, OSError):
    print("Warning: Transformers not available. Medical NER disabled.")
    TRANSFORMERS_AVAILABLE = False
# PDF processing libraries
try:
    import PyPDF2
    PYPDF2_AVAILABLE = True
except ImportError:
    PYPDF2_AVAILABLE = False

try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except ImportError:
    PDFPLUMBER_AVAILABLE = False
def extract_text_from_pdf(file_path):
    """Extract text from PDF using available libraries"""
    text = ""

    # Try pdfplumber first (better for complex PDFs)
    if PDFPLUMBER_AVAILABLE:
        try:
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            if text.strip():
                return text.strip()
        except Exception as e:
            print(f"pdfplumber error: {e}")

    # Fallback to PyPDF2
    if PYPDF2_AVAILABLE and not text.strip():
        try:
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                for page_num in range(len(pdf_reader.pages)):
                    page = pdf_reader.pages[page_num]
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            if text.strip():
                return text.strip()
        except Exception as e:
            print(f"PyPDF2 error: {e}")

    # If both fail, return a message
    return "PDF text extraction failed. The PDF may be image-based or encrypted."

def analyze_document(file_path, filename):
    """Analyze document content"""
    analysis = {
        'extracted_text': '',
        'entities': [],
        'document_type': 'unknown',
        'confidence': 0.0,
        'medical_entities': []
    }

    # Check file extension
    _, ext = os.path.splitext(filename.lower())

    if ext in ['.png', '.jpg', '.jpeg', '.tiff', '.bmp']:
        # Image file - use OCR
        analysis['extracted_text'] = extract_text_from_image(file_path)
        analysis['document_type'] = 'image'
    elif ext == '.pdf':
        # PDF file - extract text
        analysis['extracted_text'] = extract_text_from_pdf(file_path)
        analysis['document_type'] = 'pdf'
    elif ext == '.txt':
        # Plain text
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                analysis['extracted_text'] = f.read()
            analysis['document_type'] = 'text'
        except:
            analysis['document_type'] = 'binary'
    elif ext in ['.docx', '.doc']:
        # Word documents - for now, mark as unsupported
        analysis['document_type'] = 'word_document'
        analysis['extracted_text'] = "Word document analysis not implemented yet. Please convert to PDF or text format."

    # If we have text, analyze it
    if analysis['extracted_text'] and SPACY_AVAILABLE and nlp:
        # Basic NLP analysis
        doc = nlp(analysis['extracted_text'])
        entities = []
        for ent in doc.ents:
            entities.append({
                'text': ent.text,
                'label': ent.label_,
                'start': ent.start_char,
                'end': ent.end_char
            })
        analysis['entities'] = entities

        # Medical entity recognition (if available)
        if TRANSFORMERS_AVAILABLE:
            try:
                from transformers import pipeline
                medical_ner = pipeline("ner", model="dbmdz/bert-large-cased-finetuned-conll03-english", aggregation_strategy="simple")
                medical_results = medical_ner(analysis['extracted_text'])
                analysis['medical_entities'] = medical_results
            except Exception as e:
                print(f"Medical NER error: {e}")
                pass

        # Simple document classification based on keywords
        text_lower = analysis['extracted_text'].lower()
        if any(word in text_lower for word in ['prescription', 'medication', 'rx', 'mg', 'tablet']):
            analysis['document_type'] = 'prescription'
            analysis['confidence'] = 0.8
        elif any(word in text_lower for word in ['lab', 'test', 'result', 'blood', 'urine', 'cbc']):
            analysis['document_type'] = 'lab_result'
            analysis['confidence'] = 0.8
        elif any(word in text_lower for word in ['diagnosis', 'condition', 'patient', 'medical', 'history']):
            analysis['document_type'] = 'medical_record'
            analysis['confidence'] = 0.7
        elif any(word in text_lower for word in ['report', 'summary', 'assessment']):
            analysis['document_type'] = 'medical_report'
            analysis['confidence'] = 0.6
        elif analysis['document_type'] == 'pdf' and analysis['extracted_text'] and len(analysis['extracted_text']) > 100:
            # If we successfully extracted text from PDF, boost confidence
            analysis['confidence'] = max(analysis['confidence'], 0.5)

    return analysis

def get_document_summary(analysis):
    """Generate a summary of the document analysis"""
    summary = f"Document Type: {analysis['document_type']} (Confidence: {analysis['confidence']:.2f})\n"
    summary += f"Text Length: {len(analysis['extracted_text'])} characters\n"

    if analysis['entities']:
        summary += f"Found {len(analysis['entities'])} entities\n"
        # Show top entities
        for ent in analysis['entities'][:5]:
            summary += f"- {ent['text']} ({ent['label']})\n"

    if analysis['medical_entities']:
        summary += f"Medical entities: {len(analysis['medical_entities'])}\n"

    return summary