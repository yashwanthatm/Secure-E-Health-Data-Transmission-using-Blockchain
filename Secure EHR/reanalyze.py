import mysql.connector
import json
from ai_analysis import analyze_document, get_document_summary
import os

# Database connection
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",  # Add your password if needed
        database="securedata_2024"
    )

def reanalyze_file(file_uid):
    """Re-analyze a file and update the database"""
    try:
        db = get_db_connection()
        cursor = db.cursor()

        # Get file information
        cursor.execute("SELECT file, filename FROM securedata_2024_file WHERE uid = %s", (file_uid,))
        file_data = cursor.fetchone()

        if not file_data:
            print(f"❌ File {file_uid} not found")
            return False

        file_path, filename = file_data
        full_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), file_path)

        if not os.path.exists(full_path):
            print(f"❌ File not found on disk: {full_path}")
            return False

        print(f"🔄 Re-analyzing file: {filename}")

        # Perform new analysis
        analysis = analyze_document(full_path, filename)
        summary = get_document_summary(analysis)
        analysis_json = json.dumps(analysis)

        # Update or insert analysis
        cursor.execute("""
            INSERT INTO securedata_2024_analysis (file_uid, analysis_data, summary)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE
            analysis_data = VALUES(analysis_data),
            summary = VALUES(summary)
        """, (file_uid, analysis_json, summary))

        db.commit()
        print("✅ Analysis updated successfully!")
        print(f"📊 New summary: {summary[:100]}...")

        cursor.close()
        db.close()
        return True

    except Exception as e:
        print(f"❌ Error re-analyzing file: {e}")
        return False

if __name__ == "__main__":
    # Re-analyze the file from the user's example
    file_uid = "DOC520202"  # From the user's analysis URL
    reanalyze_file(file_uid)