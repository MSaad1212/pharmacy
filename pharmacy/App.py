from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3
import os
from werkzeug.utils import secure_filename
import time

app = Flask(__name__)
app.secret_key = "secret123"  # REQUIRED for session

app.config['UPLOAD_FOLDER'] = 'static/uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# -------------------- DB --------------------
def init_db():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            role TEXT
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS medicines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            description TEXT,
            price REAL,
            quantity INTEGER,
            category TEXT,
            image TEXT
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_username TEXT,
            medicine_id INTEGER,
            quantity INTEGER,
            status TEXT DEFAULT 'Pending'
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS orders (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              patient_username TEXT,
              medicine_id INTEGER,
              quantity INTEGER,
              payment_method TEXT,
              screenshot TEXT, 
              status TEXT DEFAULT 'Pending'
        )
    ''')
    

    c.execute("SELECT * FROM users WHERE username=? AND role='pharmacy'", ("pharmacy1",))
    if not c.fetchone():
        c.execute("INSERT INTO users VALUES (NULL, ?, ?, ?)", ("pharmacy1", "1234", "pharmacy"))

    conn.commit()
    conn.close()

init_db()

# -------------------- HOME --------------------
@app.route('/')
def home():
    return render_template('select_role.html')

# -------------------- PATIENT --------------------
@app.route('/patient', methods=['GET', 'POST'])
def patient_entry():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        mode = request.form.get('mode')

        conn = sqlite3.connect('database.db')
        c = conn.cursor()

        c.execute("SELECT * FROM users WHERE username=? AND role='patient'", (username,))
        user = c.fetchone()

        if mode == "login":
            if user and user[2] == password:
                return redirect(url_for('medicines', username=username))
            else:
                return "Invalid login!"

        elif mode == "register":
            if user:
                return "User exists!"
            else:
                c.execute("INSERT INTO users VALUES (NULL, ?, ?, ?)", (username, password, 'patient'))
                conn.commit()
                return redirect(url_for('medicines', username=username))

    return render_template('patient_entry.html')

# -------------------- PHARMACY --------------------
@app.route('/pharmacy', methods=['GET', 'POST'])
def pharmacy_entry():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = sqlite3.connect('database.db')
        c = conn.cursor()

        c.execute("SELECT * FROM users WHERE username=? AND role='pharmacy'", (username,))
        user = c.fetchone()

        if user and user[2] == password:
            return redirect(url_for('pharmacy_dashboard', username=username))
        else:
            return "Invalid login!"

    return render_template('pharmacy_entry.html')

# -------------------- MEDICINES --------------------
@app.route('/medicines/<username>')
def medicines(username):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("SELECT * FROM medicines")
    meds = c.fetchall()

    conn.close()
    return render_template('medicines.html', medicines=meds, username=username)

# -------------------- MEDICINE DETAIL --------------------
@app.route('/medicine/<int:id>/<username>')
def medicine_detail(id, username):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("SELECT * FROM medicines WHERE id=?", (id,))
    med = c.fetchone()

    conn.close()
    return render_template('medicine_detail.html', med=med, username=username)

# -------------------- ADD TO CART --------------------
@app.route('/add_to_cart/<int:id>/<username>', methods=['POST'])
def add_to_cart(id, username):
    qty = int(request.form['qty'])
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT * FROM medicines WHERE id=?", (id,))
    med = c.fetchone()
    conn.close()

    if 'cart' not in session:
        session['cart'] = []
    
    # We create a local copy, append, and re-assign
    cart_list = session['cart']
    cart_list.append({
        'id': id,
        'name': med[1],
        'price': med[3],
        'quantity': qty
    })
    session['cart'] = cart_list  # Re-assign to trigger session update

    return redirect(url_for('cart', username=username))

# -------------------- CART --------------------
@app.route('/cart/<username>')
def cart(username):
    items = session.get('cart', [])

    total = sum(item['price'] * item['quantity'] for item in items)

    return render_template('cart.html', items=items, total=total, username=username)

# -------------------- CHECKOUT --------------------
@app.route('/checkout/<username>', methods=['GET', 'POST'])
def checkout(username):
    items = session.get('cart', [])
    total = sum(item['price'] * item['quantity'] for item in items) + 250

    if request.method == 'POST':
        file = request.files['screenshot']

        if file:
            filename = secure_filename(file.filename)
            unique = str(int(time.time())) + "_" + filename
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique))
        else:
            unique = ""

        conn = sqlite3.connect('database.db')
        c = conn.cursor()

        for item in items:
            c.execute('''
                INSERT INTO orders (patient_username, medicine_id, quantity, payment_method, screenshot)
                VALUES (?, ?, ?, ?, ?)
            ''', (username, item['id'], item['quantity'], "JazzCash", unique))

        conn.commit()
        conn.close()

        session.pop('cart', None)

        return redirect(url_for('my_orders', username=username))

    return render_template('checkout.html', total=total)

# -------------------- PHARMACY DASHBOARD --------------------
@app.route('/pharmacy/<username>', methods=['GET', 'POST'])
def pharmacy_dashboard(username):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    if request.method == 'POST':
        name = request.form['name']
        description = request.form['description']
        price = float(request.form['price'])
        quantity = int(request.form['quantity'])
        category = request.form['category']

        file = request.files.get('image')

        if file and file.filename != "":
            filename = secure_filename(file.filename)
            unique_filename = str(int(time.time())) + "_" + filename
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))
        else:
            unique_filename = "default.png"

        c.execute('''
            INSERT INTO medicines (name, description, price, quantity, category, image)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (name, description, price, quantity, category, unique_filename))

        conn.commit()

    c.execute("SELECT * FROM medicines")
    medicines = c.fetchall()

    c.execute('''
        SELECT o.id, o.patient_username, m.name, o.quantity, o.status
        FROM orders o JOIN medicines m ON o.medicine_id = m.id
    ''')
    orders = c.fetchall()

    conn.close()
    return render_template('pharmacy_dashboard.html', username=username, medicines=medicines, orders=orders)
@app.route('/delete_medicine/<int:id>/<username>')
def delete_medicine(id, username):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("DELETE FROM medicines WHERE id=?", (id,))
    conn.commit()
    conn.close()

    return redirect(url_for('pharmacy_dashboard', username=username))
@app.route('/my_orders/<username>')
def my_orders(username):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute('''
        SELECT o.id, m.name, o.quantity, o.status
        FROM orders o JOIN medicines m ON o.medicine_id = m.id
        WHERE o.patient_username=?
    ''', (username,))

    orders = c.fetchall()
    conn.close()

    return render_template('my_orders.html', orders=orders)
@app.route('/confirm_order/<int:id>/<username>')
def confirm_order(id, username):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("UPDATE orders SET status='Confirmed' WHERE id=?", (id,))
    conn.commit()
    conn.close()

    return redirect(url_for('pharmacy_dashboard', username=username))


@app.route('/complete_order/<int:id>/<username>')
def complete_order(id, username):
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("UPDATE orders SET status='Delivered' WHERE id=?", (id,))
    conn.commit()
    conn.close()

    return redirect(url_for('pharmacy_dashboard', username=username))
# -------------------- RUN --------------------
if __name__ == '__main__':
    app.run(debug=True)

    