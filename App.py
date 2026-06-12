from flask import Flask, render_template, request, redirect, url_for, session
import os
from werkzeug.utils import secure_filename
import time
import csv
import base64
from urllib.parse import urlparse

# --- Database Abstraction for PostgreSQL / SQLite ---
DATABASE_URL = os.environ.get('DATABASE_URL')
import sqlite3 as real_sqlite3
if DATABASE_URL:
    import psycopg2

class DBConnection:
    def __init__(self):
        self.is_pg = bool(DATABASE_URL)
        if self.is_pg:
            url = DATABASE_URL
            if url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql://", 1)
            self.conn = psycopg2.connect(url)
        else:
            self.conn = real_sqlite3.connect('database.db')

    def cursor(self):
        return DBCursor(self.conn.cursor(), self.is_pg)

    def commit(self):
        self.conn.commit()

    def close(self):
        self.conn.close()

class DBCursor:
    def __init__(self, cursor, is_pg):
        self.cursor = cursor
        self.is_pg = is_pg

    def execute(self, query, params=None):
        if self.is_pg:
            # Convert SQLite placeholders (?) to PostgreSQL (%s)
            query = query.replace('?', '%s')
            
            # Map SQLite specific string aggregation to PostgreSQL string_agg
            if 'GROUP_CONCAT(' in query.upper():
                query = query.replace('GROUP_CONCAT(m.name)', "string_agg(m.name, ',')")
            
            # Map auto-increment logic during table creation
            if 'CREATE TABLE' in query.upper():
                query = query.replace('INTEGER PRIMARY KEY AUTOINCREMENT', 'SERIAL PRIMARY KEY')
                query = query.replace('INTEGER PRIMARY KEY', 'SERIAL PRIMARY KEY')

            # Map insertion with AUTOINCREMENT primary key to PostgreSQL syntax
            if 'INSERT INTO users VALUES (NULL,' in query:
                query = query.replace('INSERT INTO users VALUES (NULL,', 'INSERT INTO users VALUES (DEFAULT,')

            if params is not None:
                if not isinstance(params, (tuple, list)):
                    params = (params,)
                self.cursor.execute(query, params)
            else:
                self.cursor.execute(query)
        else:
            if params is not None:
                self.cursor.execute(query, params)
            else:
                self.cursor.execute(query)

    def fetchone(self):
        return self.cursor.fetchone()

    def fetchall(self):
        return self.cursor.fetchall()

class Sqlite3Mock:
    @staticmethod
    def connect(db_name):
        return DBConnection()

# Redefining sqlite3 to transparently route connections through our DBConnection class
sqlite3 = Sqlite3Mock()

app = Flask(__name__)
app.secret_key = "secret123"
app.config['UPLOAD_FOLDER'] = 'static/uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Helper function to convert uploaded images into base64 URLs
def get_base64_image(file):
    if not file:
        return ""
    file_data = file.read()
    if not file_data:
        return ""
    mime = file.mimetype or "image/png"
    encoded = base64.b64encode(file_data).decode('utf-8')
    return f"data:{mime};base64,{encoded}"

# Custom Jinja2 filter to format the image source for both local path and base64 string
@app.template_filter('image_src')
def image_src(filename):
    if not filename:
        return url_for('static', filename='uploads/default.png')
    if filename.startswith('data:image'):
        return filename
    return url_for('static', filename='uploads/' + filename)

def init_db():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password TEXT, role TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS medicines (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, description TEXT, price REAL, quantity INTEGER, category TEXT, image TEXT)')
    c.execute('''CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT, 
        order_group_id INTEGER,
        patient_username TEXT, 
        medicine_id INTEGER, 
        quantity INTEGER, 
        full_name TEXT, 
        phone TEXT, 
        email TEXT, 
        address TEXT, 
        payment_method TEXT, 
        screenshot TEXT, 
        status TEXT DEFAULT 'Pending')''')
    conn.commit()
    conn.close()

init_db()

# --- Auth Routes ---
@app.route('/')
def home(): return render_template('select_role.html')

@app.route('/patient', methods=['GET', 'POST'])
def patient_entry():
    if request.method == 'POST':
        username, password, mode = request.form['username'], request.form['password'], request.form.get('mode')
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        if mode == "login":
            c.execute("SELECT * FROM users WHERE username=? AND password=? AND role='patient'", (username, password))
            if c.fetchone(): return redirect(url_for('medicines', username=username))
        else:
            c.execute("INSERT INTO users VALUES (NULL, ?, ?, ?)", (username, password, 'patient'))
            conn.commit()
            return redirect(url_for('medicines', username=username))
    return render_template('patient_entry.html')

@app.route('/pharmacy', methods=['GET', 'POST'])
def pharmacy_entry():
    if request.method == 'POST':
        if request.form['username'] == "pharmacy1" and request.form['password'] == "1234":
            return redirect(url_for('pharmacy_dashboard', username="pharmacy1"))
    return render_template('pharmacy_entry.html')

# --- Patient Logic ---
@app.route('/medicines/<username>')
def medicines(username):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT * FROM medicines")
    meds = c.fetchall()
    return render_template('medicines.html', medicines=meds, username=username)

@app.route('/add_to_cart/<int:id>/<username>', methods=['POST'])
def add_to_cart(id, username):
    if 'cart' not in session: session['cart'] = []
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT name, price FROM medicines WHERE id=?", (id,))
    m = c.fetchone()
    session['cart'].append({'id': id, 'name': m[0], 'price': m[1], 'quantity': int(request.form['qty'])})
    session.modified = True
    return redirect(url_for('cart', username=username))

@app.route('/cart/<username>')
def cart(username):
    items = session.get('cart', [])
    total = sum(i['price'] * i['quantity'] for i in items)
    return render_template('cart.html', items=items, total=total, username=username)

@app.route('/checkout/<username>', methods=['GET', 'POST'])
def checkout(username):
    items = session.get('cart', [])
    if request.method == 'POST':
        group_id = int(time.time())
        file = request.files.get('screenshot')
        s_name = ""
        if file and file.filename:
            s_name = get_base64_image(file)
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        for i in items:
            c.execute("INSERT INTO orders (order_group_id, patient_username, medicine_id, quantity, full_name, phone, email, address, payment_method, screenshot, status) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (group_id, username, i['id'], i['quantity'], request.form['name'], request.form['phone'], request.form['email'], request.form['address'], "JazzCash", s_name, 'Pending'))
        conn.commit()
        session.pop('cart', None)
        return redirect(url_for('my_orders', username=username))
    return render_template('checkout.html', total=sum(i['price']*i['quantity'] for i in items)+250, username=username)

@app.route('/my_orders/<username>')
def my_orders(username):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT order_group_id, GROUP_CONCAT(m.name), SUM(o.quantity), o.status FROM orders o JOIN medicines m ON o.medicine_id = m.id WHERE o.patient_username=? GROUP BY order_group_id", (username,))
    return render_template('my_orders.html', orders=c.fetchall(), username=username)

# --- Pharmacy Logic ---
@app.route('/pharmacy/add/<username>', methods=['GET', 'POST'])
def pharmacy_dashboard(username):
    if request.method == 'POST':
        file = request.files.get('image')
        img_name = "default.png"
        if file and file.filename:
            img_name = get_base64_image(file)
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("INSERT INTO medicines (name, description, price, quantity, category, image) VALUES (?,?,?,?,?,?)",
                  (request.form['name'], request.form['description'], float(request.form['price']), int(request.form['quantity']), request.form['category'], img_name))
        conn.commit()
    return render_template('pharmacy_dashboard.html', username=username)

@app.route('/pharmacy/inventory/<username>')
def pharmacy_inventory(username):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT * FROM medicines")
    return render_template('pharmacy_inventory.html', medicines=c.fetchall(), username=username)

@app.route('/pharmacy/orders/<username>')
def pharmacy_orders(username):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT o.order_group_id, o.full_name, m.name, o.quantity, o.status, o.screenshot, o.phone, o.address FROM orders o JOIN medicines m ON o.medicine_id = m.id ORDER BY o.id DESC")
    return render_template('pharmacy_orders.html', orders=c.fetchall(), username=username)

@app.route('/import_medicines/<username>', methods=['POST'])
def import_medicines(username):
    file = request.files.get('csv_file')
    if file:
        stream = file.stream.read().decode("UTF8").splitlines()
        reader = csv.reader(stream)
        next(reader)
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        for r in reader:
            c.execute("INSERT INTO medicines (name, description, price, quantity, category, image) VALUES (?,?,?,?,?,?)", (r[0], r[1], float(r[2]), int(r[3]), r[4], r[5]))
        conn.commit()
    return redirect(url_for('pharmacy_inventory', username=username))

@app.route('/confirm_order/<int:id>/<username>')
def confirm_order(id, username):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("UPDATE orders SET status='Confirmed' WHERE order_group_id=?", (id,))
    conn.commit()
    return redirect(url_for('pharmacy_orders', username=username))

if __name__ == '__main__': app.run(debug=True)