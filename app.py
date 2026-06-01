from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
import os
from functools import wraps

app = Flask(__name__)
app.secret_key = os.urandom(24) # Used for session management

# Database configuration
# Note: Ensure the password matches your MySQL root password
DB_CONFIG = {
    'user': 'root',
    'password': '', # <-- REPLACE THIS WITH YOUR MYSQL PASSWORD
    'host': '127.0.0.1',
    'database': 'travelher_db'
}

def get_db_connection():
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        # Ensure family_contacts table exists dynamically
        try:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS `family_contacts` (
                  `id` int NOT NULL AUTO_INCREMENT,
                  `user_id` int NOT NULL,
                  `name` varchar(100) NOT NULL,
                  `phone` varchar(20) NOT NULL,
                  PRIMARY KEY (`id`),
                  FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
                ) ENGINE=InnoDB
            """)
            conn.commit()

            # Ensure sos_alerts table has the required advanced simulation columns
            cursor.execute("SHOW TABLES LIKE 'sos_alerts'")
            if cursor.fetchone():
                cursor.execute("SHOW COLUMNS FROM `sos_alerts` LIKE 'escalation_status'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE `sos_alerts` ADD COLUMN `escalation_status` VARCHAR(255) DEFAULT 'Pending'")
                
                cursor.execute("SHOW COLUMNS FROM `sos_alerts` LIKE 'contact_responses'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE `sos_alerts` ADD COLUMN `contact_responses` TEXT")
                    
                cursor.execute("SHOW COLUMNS FROM `sos_alerts` LIKE 'resolution_status'")
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE `sos_alerts` ADD COLUMN `resolution_status` VARCHAR(50) DEFAULT 'Active'")
                conn.commit()

            cursor.close()
        except mysql.connector.Error as table_err:
            print(f"Error ensuring table structures: {table_err}")
        return conn
    except mysql.connector.Error as err:
        print(f"Error connecting to database: {err}")
        return None


# --- Routes for HTML Pages ---

@app.route('/')
@app.route('/index.html')
def home():
    return render_template('index.html')

@app.route('/sign-in')
@app.route('/sign-in.html')
def sign_in():
    if 'user_id' in session:
        return redirect(url_for('home'))
    return render_template('sign-in.html')

@app.route('/sign-up')
@app.route('/sign-up.html')
def sign_up():
    if 'user_id' in session:
        return redirect(url_for('home'))
    return render_template('sign-up.html')

@app.route('/sos')
@app.route('/sos.html')
def sos_page():
    if 'user_id' not in session:
        return redirect(url_for('sign_in'))
    return render_template('sos.html')

@app.route('/safe-stays')
@app.route('/safe-stays.html')
def safe_stays_page():
    if 'user_id' not in session:
        return redirect(url_for('sign_in'))
    return render_template('safe-stays.html')


# --- API Endpoints ---

@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()
    name = data.get('name')
    email = data.get('email')
    password = data.get('password')

    if not name or not email or not password:
        return jsonify({'success': False, 'message': 'All fields are required.'}), 400

    hashed_password = generate_password_hash(password)

    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500

    try:
        cursor = conn.cursor()
        # Check if email exists
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            return jsonify({'success': False, 'message': 'Email already exists.'}), 400

        # Insert new user
        cursor.execute("INSERT INTO users (name, email, password) VALUES (%s, %s, %s)", 
                       (name, email, hashed_password))
        conn.commit()
        return jsonify({'success': True, 'message': 'Registration successful. Please log in.'})
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return jsonify({'success': False, 'message': 'Email and password are required.'}), 400

    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, name, password, role FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['user_name'] = user['name']
            session['user_role'] = user['role']
            return jsonify({'success': True, 'message': 'Login successful.', 'user': {'name': user['name']}})
        else:
            return jsonify({'success': False, 'message': 'Invalid email or password.'}), 401
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/logout', methods=['GET', 'POST'])
def logout():
    session.clear()
    return jsonify({'success': True, 'message': 'Logged out successfully.'})

@app.route('/api/user', methods=['GET'])
def get_current_user():
    if 'user_id' in session:
        return jsonify({
            'authenticated': True, 
            'user': {
                'id': session['user_id'],
                'name': session['user_name'],
                'role': session['user_role']
            }
        })
    return jsonify({'authenticated': False})

@app.route('/api/sos', methods=['POST'])
def trigger_sos():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized. Please log in.'}), 401

    data = request.get_json()
    latitude = data.get('latitude')
    longitude = data.get('longitude')
    escalation_status = data.get('escalation_status', 'Triggered')
    contact_responses = data.get('contact_responses', '[]')
    resolution_status = data.get('resolution_status', 'Active')

    if latitude is None or longitude is None:
        return jsonify({'success': False, 'message': 'Location data is required.'}), 400

    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500

    try:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO sos_alerts (user_id, latitude, longitude, escalation_status, contact_responses, resolution_status) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (session['user_id'], latitude, longitude, escalation_status, contact_responses, resolution_status)
        )
        conn.commit()
        alert_id = cursor.lastrowid
        return jsonify({
            'success': True, 
            'message': 'SOS alert recorded successfully.', 
            'alert_id': alert_id,
            'user_name': session.get('user_name', 'User')
        })
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/track/<int:alert_id>')
def track_page(alert_id):
    return render_template('sos-tracker.html', alert_id=alert_id)

@app.route('/api/sos/update', methods=['POST'])
def update_sos_location():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized. Please log in.'}), 401

    data = request.get_json()
    alert_id = data.get('alert_id')
    latitude = data.get('latitude')
    longitude = data.get('longitude')
    escalation_status = data.get('escalation_status')
    contact_responses = data.get('contact_responses')
    resolution_status = data.get('resolution_status')

    if alert_id is None:
        return jsonify({'success': False, 'message': 'Alert ID is required.'}), 400

    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500

    try:
        cursor = conn.cursor()
        # Build dynamic query to update only provided fields
        update_fields = []
        params = []
        
        if latitude is not None:
            update_fields.append("latitude = %s")
            params.append(latitude)
        if longitude is not None:
            update_fields.append("longitude = %s")
            params.append(longitude)
        if escalation_status is not None:
            update_fields.append("escalation_status = %s")
            params.append(escalation_status)
        if contact_responses is not None:
            update_fields.append("contact_responses = %s")
            params.append(contact_responses)
        if resolution_status is not None:
            update_fields.append("resolution_status = %s")
            params.append(resolution_status)
            # Synchronize the main status field as well
            if resolution_status.lower() == 'resolved':
                update_fields.append("status = 'resolved'")
            else:
                update_fields.append("status = 'active'")

        if not update_fields:
            return jsonify({'success': True, 'message': 'No fields to update.'})

        query = f"UPDATE sos_alerts SET {', '.join(update_fields)} WHERE id = %s AND user_id = %s"
        params.extend([alert_id, session['user_id']])

        cursor.execute(query, tuple(params))
        conn.commit()
        return jsonify({'success': True, 'message': 'SOS session updated successfully.'})
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/sos/status/<int:alert_id>', methods=['GET'])
def get_sos_status(alert_id):
    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT s.id, s.latitude, s.longitude, s.timestamp, s.status, s.escalation_status, "
            "s.contact_responses, s.resolution_status, u.name as user_name "
            "FROM sos_alerts s JOIN users u ON s.user_id = u.id WHERE s.id = %s",
            (alert_id,)
        )
        alert = cursor.fetchone()
        if not alert:
            return jsonify({'success': False, 'message': 'Alert not found.'}), 404
        return jsonify({'success': True, 'data': alert})
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/family-contact', methods=['GET'])
def get_family_contacts():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized. Please log in.'}), 401
    
    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500
    
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, name, phone FROM family_contacts WHERE user_id = %s ORDER BY id ASC", (session['user_id'],))
        contacts = cursor.fetchall()
        return jsonify({'success': True, 'contacts': contacts})
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/family-contact', methods=['POST'])
def save_family_contact():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized. Please log in.'}), 401
    
    data = request.get_json()
    contact_id = data.get('id')
    name = data.get('name')
    phone = data.get('phone')
    
    if not name or not phone:
        return jsonify({'success': False, 'message': 'Name and phone are required.'}), 400
    
    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500
    
    try:
        cursor = conn.cursor()
        if contact_id:
            # Edit existing contact
            cursor.execute("UPDATE family_contacts SET name = %s, phone = %s WHERE id = %s AND user_id = %s", 
                           (name, phone, contact_id, session['user_id']))
            conn.commit()
            return jsonify({'success': True, 'message': 'Family contact updated successfully.'})
        else:
            # Add new contact (max 4 check)
            cursor.execute("SELECT COUNT(*) FROM family_contacts WHERE user_id = %s", (session['user_id'],))
            count = cursor.fetchone()[0]
            if count >= 4:
                return jsonify({'success': False, 'message': 'You can save a maximum of 4 trusted contacts.'}), 400
            
            cursor.execute("INSERT INTO family_contacts (user_id, name, phone) VALUES (%s, %s, %s)", 
                           (session['user_id'], name, phone))
            conn.commit()
            return jsonify({'success': True, 'message': 'Family contact added successfully.'})
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/family-contact/delete', methods=['POST'])
def delete_family_contact():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized. Please log in.'}), 401
    
    data = request.get_json()
    contact_id = data.get('id')
    
    if not contact_id:
        return jsonify({'success': False, 'message': 'Contact ID is required.'}), 400
    
    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500
    
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM family_contacts WHERE id = %s AND user_id = %s", 
                       (contact_id, session['user_id']))
        conn.commit()
        return jsonify({'success': True, 'message': 'Family contact deleted successfully.'})
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()

# --- Static dataset of 10 locations in Udupi & Mangalore (5 Safe Stays, 5 Regular Locations) ---
ACCOMMODATIONS = [
    # Safe Stays
    {
        'id': 1,
        'name': 'TravelHer Girls PG',
        'address': 'Near Udupi Krishna Temple, Car Street, Udupi',
        'rating': 4.9,
        'type': 'pg',
        'latitude': 13.3408,
        'longitude': 74.7478,
        'isSafeStay': True
    },
    {
        'id': 2,
        'name': "Women's Comfort Inn",
        'address': 'MG Road, Lalbagh, Mangalore',
        'rating': 4.8,
        'type': 'hotel',
        'latitude': 12.8732,
        'longitude': 74.8415,
        'isSafeStay': True
    },
    {
        'id': 3,
        'name': 'Safe Haven Girls PG',
        'address': 'Manipal Main Road, Near MIT, Udupi',
        'rating': 4.7,
        'type': 'pg',
        'latitude': 13.3534,
        'longitude': 74.7862,
        'isSafeStay': True
    },
    {
        'id': 4,
        'name': 'Secure Stay Girls PG',
        'address': 'Hampankatta, Near Railway Station, Mangalore',
        'rating': 4.7,
        'type': 'pg',
        'latitude': 12.8698,
        'longitude': 74.8430,
        'isSafeStay': True
    },
    {
        'id': 5,
        'name': 'Guardian Guest House',
        'address': 'Malpe Beach Road, Udupi',
        'rating': 4.8,
        'type': 'hotel',
        'latitude': 13.3468,
        'longitude': 74.7032,
        'isSafeStay': True
    },
    # Regular Locations
    {
        'id': 6,
        'name': 'City View Hotel',
        'address': 'K S Rao Road, Hampankatta, Mangalore',
        'rating': 4.1,
        'type': 'hotel',
        'latitude': 12.8715,
        'longitude': 74.8423,
        'isSafeStay': False
    },
    {
        'id': 7,
        'name': 'Metro Residency',
        'address': 'Lalbagh, Opp. Corporation Office, Mangalore',
        'rating': 3.9,
        'type': 'hotel',
        'latitude': 12.8809,
        'longitude': 74.8416,
        'isSafeStay': False
    },
    {
        'id': 8,
        'name': 'Green Park Inn',
        'address': 'Kadiyali, Udupi',
        'rating': 4.0,
        'type': 'hotel',
        'latitude': 13.3482,
        'longitude': 74.7592,
        'isSafeStay': False
    },
    {
        'id': 9,
        'name': 'Urban Stay Girls PG',
        'address': 'Bejai, Mangalore',
        'rating': 4.2,
        'type': 'pg',
        'latitude': 12.8887,
        'longitude': 74.8458,
        'isSafeStay': False
    },
    {
        'id': 10,
        'name': 'Central Hotel',
        'address': 'Service Bus Stand Road, Udupi',
        'rating': 3.8,
        'type': 'hotel',
        'latitude': 13.3411,
        'longitude': 74.7420,
        'isSafeStay': False
    }
]

@app.route('/api/accommodations', methods=['GET'])
def get_accommodations():
    return jsonify({'success': True, 'data': ACCOMMODATIONS})


# --- Admin Dashboard & API Routes ---

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session or session.get('user_role') != 'admin':
            return jsonify({'success': False, 'message': 'Forbidden: Administrator access required.'}), 403
        return f(*args, **kwargs)
    return decorated_function

@app.route('/admin')
@app.route('/admin.html')
def admin_page():
    if 'user_id' not in session:
        return redirect(url_for('sign_in'))
    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))
    return render_template('admin.html')

# User Management APIs
@app.route('/api/admin/users', methods=['GET'])
@admin_required
def admin_get_users():
    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, name, email, role FROM users ORDER BY id ASC")
        users = cursor.fetchall()
        return jsonify({'success': True, 'users': users})
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/admin/users/update-role', methods=['POST'])
@admin_required
def admin_update_user_role():
    data = request.get_json()
    user_id = data.get('user_id')
    new_role = data.get('role')

    if not user_id or not new_role:
        return jsonify({'success': False, 'message': 'User ID and Role are required.'}), 400

    if new_role not in ['user', 'admin']:
        return jsonify({'success': False, 'message': 'Invalid role specified.'}), 400

    if int(user_id) == session.get('user_id'):
        return jsonify({'success': False, 'message': 'You cannot change your own role.'}), 400

    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET role = %s WHERE id = %s", (new_role, user_id))
        conn.commit()
        return jsonify({'success': True, 'message': f'User role updated to {new_role} successfully.'})
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/admin/users/delete', methods=['POST'])
@admin_required
def admin_delete_user():
    data = request.get_json()
    user_id = data.get('user_id')

    if not user_id:
        return jsonify({'success': False, 'message': 'User ID is required.'}), 400

    if int(user_id) == session.get('user_id'):
        return jsonify({'success': False, 'message': 'You cannot delete your own account.'}), 400

    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        conn.commit()
        return jsonify({'success': True, 'message': 'User account deleted successfully.'})
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()

# Accommodation Management APIs
@app.route('/api/admin/accommodations', methods=['POST'])
@admin_required
def admin_add_accommodation():
    global ACCOMMODATIONS
    data = request.get_json()
    name = data.get('name')
    address = data.get('address')
    rating = data.get('rating')
    type_ = data.get('type', 'hotel')
    latitude = data.get('latitude')
    longitude = data.get('longitude')

    if not name or not address or latitude is None or longitude is None:
        return jsonify({'success': False, 'message': 'Name, address, latitude, and longitude are required.'}), 400

    try:
        new_id = max([a['id'] for a in ACCOMMODATIONS]) + 1 if ACCOMMODATIONS else 1
        new_rating = float(rating) if rating is not None else 4.0
        new_item = {
            'id': new_id,
            'name': name,
            'address': address,
            'rating': new_rating,
            'type': type_,
            'latitude': float(latitude),
            'longitude': float(longitude),
            'isSafeStay': new_rating >= 4.5
        }
        ACCOMMODATIONS.append(new_item)
        return jsonify({'success': True, 'message': 'Accommodation added successfully (in-memory).', 'accommodation_id': new_id})
    except Exception as err:
        return jsonify({'success': False, 'message': f'Error adding accommodation: {err}'}), 500

@app.route('/api/admin/accommodations/update', methods=['POST'])
@admin_required
def admin_update_accommodation():
    global ACCOMMODATIONS
    data = request.get_json()
    accommodation_id = data.get('id')
    name = data.get('name')
    address = data.get('address')
    rating = data.get('rating')
    type_ = data.get('type')
    latitude = data.get('latitude')
    longitude = data.get('longitude')

    if not accommodation_id or not name or not address or latitude is None or longitude is None:
        return jsonify({'success': False, 'message': 'ID, name, address, latitude, and longitude are required.'}), 400

    try:
        target = None
        for a in ACCOMMODATIONS:
            if a['id'] == int(accommodation_id):
                target = a
                break
        if not target:
            return jsonify({'success': False, 'message': 'Accommodation not found.'}), 404
        
        new_rating = float(rating) if rating is not None else target['rating']
        target['name'] = name
        target['address'] = address
        target['rating'] = new_rating
        if type_:
            target['type'] = type_
        target['latitude'] = float(latitude)
        target['longitude'] = float(longitude)
        target['isSafeStay'] = new_rating >= 4.5
        
        return jsonify({'success': True, 'message': 'Accommodation updated successfully (in-memory).'})
    except Exception as err:
        return jsonify({'success': False, 'message': f'Error updating accommodation: {err}'}), 500

@app.route('/api/admin/accommodations/delete', methods=['POST'])
@admin_required
def admin_delete_accommodation():
    global ACCOMMODATIONS
    data = request.get_json()
    accommodation_id = data.get('id')

    if not accommodation_id:
        return jsonify({'success': False, 'message': 'Accommodation ID is required.'}), 400

    try:
        initial_len = len(ACCOMMODATIONS)
        ACCOMMODATIONS = [a for a in ACCOMMODATIONS if a['id'] != int(accommodation_id)]
        if len(ACCOMMODATIONS) == initial_len:
            return jsonify({'success': False, 'message': 'Accommodation not found.'}), 404
        return jsonify({'success': True, 'message': 'Accommodation deleted successfully (in-memory).'})
    except Exception as err:
        return jsonify({'success': False, 'message': f'Error deleting accommodation: {err}'}), 500

# SOS Alerts Monitoring APIs
@app.route('/api/admin/sos-alerts', methods=['GET'])
@admin_required
def admin_get_sos_alerts():
    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT s.id, s.user_id, u.name as user_name, u.email as user_email, "
            "s.latitude, s.longitude, s.timestamp, s.status, s.escalation_status, "
            "s.contact_responses, s.resolution_status "
            "FROM sos_alerts s "
            "JOIN users u ON s.user_id = u.id "
            "ORDER BY CASE WHEN s.status = 'active' THEN 1 ELSE 2 END ASC, s.timestamp DESC"
        )
        alerts = cursor.fetchall()
        return jsonify({'success': True, 'alerts': alerts})
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/admin/sos-alerts/resolve', methods=['POST'])
@admin_required
def admin_resolve_sos_alert():
    data = request.get_json()
    alert_id = data.get('alert_id')

    if not alert_id:
        return jsonify({'success': False, 'message': 'Alert ID is required.'}), 400

    conn = get_db_connection()
    if not conn:
        return jsonify({'success': False, 'message': 'Database connection failed.'}), 500
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE sos_alerts SET status = 'resolved', resolution_status = 'Resolved' WHERE id = %s", (alert_id,))
        conn.commit()
        return jsonify({'success': True, 'message': 'SOS alert marked as resolved.'})
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'message': f'Database error: {err}'}), 500
    finally:
        cursor.close()
        conn.close()


if __name__ == '__main__':
    app.run(debug=True, port=80443)