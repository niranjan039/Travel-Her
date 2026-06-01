import mysql.connector
from mysql.connector import errorcode

# Configuration for connecting to the MySQL server
# Note: You may need to change 'password' to your actual MySQL root password.
config = {
    'user': 'root',
    'password': '', # <-- Empty string for default XAMPP setup
    'host': '127.0.0.1',
}

DB_NAME = 'travelher_db'

TABLES = {}

TABLES['users'] = (
    "CREATE TABLE `users` ("
    "  `id` int NOT NULL AUTO_INCREMENT,"
    "  `name` varchar(100) NOT NULL,"
    "  `email` varchar(100) NOT NULL UNIQUE,"
    "  `password` varchar(255) NOT NULL,"
    "  `role` varchar(20) DEFAULT 'user',"
    "  PRIMARY KEY (`id`)"
    ") ENGINE=InnoDB"
)

TABLES['sos_alerts'] = (
    "CREATE TABLE `sos_alerts` ("
    "  `id` int NOT NULL AUTO_INCREMENT,"
    "  `user_id` int NOT NULL,"
    "  `latitude` DECIMAL(10, 8) NOT NULL,"
    "  `longitude` DECIMAL(11, 8) NOT NULL,"
    "  `timestamp` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,"
    "  `status` varchar(20) DEFAULT 'active',"
    "  `escalation_status` varchar(255) DEFAULT 'Pending',"
    "  `contact_responses` TEXT,"
    "  `resolution_status` varchar(50) DEFAULT 'Active',"
    "  PRIMARY KEY (`id`),"
    "  FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE"
    ") ENGINE=InnoDB"
)

TABLES['family_contacts'] = (
    "CREATE TABLE `family_contacts` ("
    "  `id` int NOT NULL AUTO_INCREMENT,"
    "  `user_id` int NOT NULL,"
    "  `name` varchar(100) NOT NULL,"
    "  `phone` varchar(20) NOT NULL,"
    "  PRIMARY KEY (`id`),"
    "  FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE"
    ") ENGINE=InnoDB"
)


def create_database(cursor):
    try:
        cursor.execute(f"CREATE DATABASE {DB_NAME} DEFAULT CHARACTER SET 'utf8'")
    except mysql.connector.Error as err:
        print(f"Failed creating database: {err}")
        exit(1)

def main():
    try:
        print(f"Connecting to MySQL server at {config['host']}...")
        cnx = mysql.connector.connect(**config)
        cursor = cnx.cursor()
    except mysql.connector.Error as err:
        if err.errno == errorcode.ER_ACCESS_DENIED_ERROR:
            print("Something is wrong with your user name or password")
        else:
            print(err)
        return

    try:
        cursor.execute(f"USE {DB_NAME}")
        print(f"Using existing database '{DB_NAME}'")
    except mysql.connector.Error as err:
        print(f"Database {DB_NAME} does not exist.")
        if err.errno == errorcode.ER_BAD_DB_ERROR:
            create_database(cursor)
            print(f"Database {DB_NAME} created successfully.")
            cnx.database = DB_NAME
        else:
            print(err)
            exit(1)

    for table_name in TABLES:
        table_description = TABLES[table_name]
        try:
            print(f"Creating table {table_name}: ", end='')
            cursor.execute(table_description)
            print("OK")
        except mysql.connector.Error as err:
            if err.errno == errorcode.ER_TABLE_EXISTS_ERROR:
                print("already exists.")
            else:
                print(err.msg)
    
    # Seed default admin user
    try:
        cursor.execute("SELECT COUNT(*) FROM users WHERE email = 'admin@travelher.com'")
        if cursor.fetchone()[0] == 0:
            print("Seeding default admin user...")
            from werkzeug.security import generate_password_hash
            hashed_pw = generate_password_hash("AdminPass123!")
            cursor.execute(
                "INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, %s)",
                ("System Administrator", "admin@travelher.com", hashed_pw, "admin")
            )
            cnx.commit()
            print("Default admin user seeded successfully (admin@travelher.com / AdminPass123!).")
    except mysql.connector.Error as err:
        print(f"Error seeding admin user: {err}")

    cursor.close()
    cnx.close()
    print("Database initialization complete.")

if __name__ == '__main__':
    main()
