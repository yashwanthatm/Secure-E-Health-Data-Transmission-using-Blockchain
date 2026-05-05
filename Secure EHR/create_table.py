import mysql.connector
import os

# Database connection
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",  # Add your password if needed
        database="securedata_2024"
    )

def create_analysis_table():
    try:
        db = get_db_connection()
        cursor = db.cursor()

        # Check if table exists
        cursor.execute("SHOW TABLES LIKE 'securedata_2024_analysis'")
        result = cursor.fetchone()

        if result:
            print("✅ Table 'securedata_2024_analysis' already exists!")
        else:
            print("📝 Creating table 'securedata_2024_analysis'...")

            create_table_sql = """
            CREATE TABLE IF NOT EXISTS `securedata_2024_analysis` (
              `id` int NOT NULL AUTO_INCREMENT,
              `file_uid` varchar(255) NOT NULL,
              `analysis_data` longtext,
              `summary` text,
              `created_at` timestamp DEFAULT CURRENT_TIMESTAMP,
              PRIMARY KEY (`id`),
              KEY `file_uid_idx` (`file_uid`)
            ) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=latin1;
            """

            cursor.execute(create_table_sql)
            db.commit()
            print("✅ Table 'securedata_2024_analysis' created successfully!")

        cursor.close()
        db.close()

    except mysql.connector.Error as err:
        print(f"❌ Database Error: {err}")
        print("💡 Make sure:")
        print("   - MySQL is running")
        print("   - Database 'securedata_2024' exists")
        print("   - You have the correct MySQL credentials")

if __name__ == "__main__":
    create_analysis_table()