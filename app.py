from flask import Flask, request, redirect, session, render_template_string
import sqlite3
from datetime import datetime
import requests
import os

app = Flask(__name__)
app.secret_key = os.urandom(24)

DB = "safety.db"

# ================= DATABASE =================

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    db = get_db()
    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            email TEXT UNIQUE,
            password TEXT,
            role TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS contacts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            name TEXT,
            phone TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            time TEXT,
            ip TEXT,
            city TEXT,
            country TEXT
        )
    """)
    db.commit()
    db.close()

init_db()

# ================= LOCATION =================

def get_location(ip):
    try:
        r = requests.get(f"http://ip-api.com/json/{ip}", timeout=3).json()
        if r.get("status") == "success":
            return r.get("city", "Unknown"), r.get("country", "Unknown")
    except:
        pass
    return "Unknown", "Unknown"

# ================= SMS (MOCK) =================

def send_sms(phone, message):
    # Hackathon-safe mock SMS
    print(f"[SMS SENT] {phone} : {message}")

# ================= STYLE =================

STYLE = """
<style>
body { font-family: Arial; background:#eef2f3; text-align:center; }
form { background:white; width:330px; margin:20px auto; padding:20px; border-radius:10px; }
input, button { width:90%; padding:10px; margin:8px; }
button { background:#d62828; color:white; font-size:16px; border:none; }
table { width:90%; margin:auto; border-collapse:collapse; background:white; }
th, td { padding:8px; border:1px solid #aaa; }
th { background:#222; color:white; }
a { text-decoration:none; }
</style>
"""

# ================= ROUTES =================

@app.route("/")
def home():
    return redirect("/login")

# -------- REGISTER --------

@app.route("/register", methods=["GET", "POST"])
def register():
    msg = ""
    if request.method == "POST":
        try:
            db = get_db()
            db.execute("""
                INSERT INTO users (username, email, password, role)
                VALUES (?,?,?,?)
            """, (request.form["u"], request.form["e"],
                  request.form["p"], "user"))
            db.commit()
            return redirect("/login")
        except:
            msg = "Username or Email already exists"
    return render_template_string(STYLE + """
    <form method="post">
        <h2>Register</h2>
        <input name="u" placeholder="Username" required>
        <input name="e" type="email" placeholder="Gmail ID" required>
        <input name="p" type="password" placeholder="Password" required>
        <button>Register</button>
        <p style="color:red;">{{msg}}</p>
        <a href="/login">Login</a>
    </form>
    """, msg=msg)

# -------- LOGIN --------

@app.route("/login", methods=["GET", "POST"])
def login():
    msg = ""
    if request.method == "POST":
        db = get_db()
        user = db.execute("""
            SELECT * FROM users
            WHERE (username=? OR email=?) AND password=?
        """, (request.form["u"], request.form["u"],
              request.form["p"])).fetchone()
        if user:
            session["user"] = user["username"]
            session["role"] = user["role"]
            return redirect("/admin" if user["role"] == "admin" else "/dashboard")
        msg = "Invalid credentials"
    return render_template_string(STYLE + """
    <form method="post">
        <h2>Login</h2>
        <input name="u" placeholder="Username or Gmail" required>
        <input name="p" type="password" placeholder="Password" required>
        <button>Login</button>
        <p style="color:red;">{{msg}}</p>
        <a href="/register">Register</a>
    </form>
    """, msg=msg)

# -------- DASHBOARD --------

@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect("/login")
    return render_template_string(STYLE + """
    <h2>Welcome {{u}}</h2>
    <form method="post" action="/sos">
        <button>🚨 SEND SOS</button>
    </form>
    <br>
    <a href="/contacts">Emergency Contacts</a><br>
    <a href="/logout">Logout</a>
    """, u=session["user"])

# -------- CONTACTS --------

@app.route("/contacts", methods=["GET", "POST"])
def contacts():
    if "user" not in session:
        return redirect("/login")
    db = get_db()
    if request.method == "POST":
        db.execute("""
            INSERT INTO contacts (username, name, phone)
            VALUES (?,?,?)
        """, (session["user"], request.form["name"], request.form["phone"]))
        db.commit()
    c = db.execute("""
        SELECT * FROM contacts WHERE username=?
    """, (session["user"],)).fetchall()
    return render_template_string(STYLE + """
    <form method="post">
        <h3>Add Emergency Contact</h3>
        <input name="name" placeholder="Name" required>
        <input name="phone" placeholder="Phone Number" required>
        <button>Add</button>
    </form>
    <h4>Saved Contacts</h4>
    {% for x in c %}
        {{x.name}} - {{x.phone}}<br>
    {% endfor %}
    <br><a href="/dashboard">Back</a>
    """, c=c)

# -------- SOS --------

@app.route("/sos", methods=["POST"])
def sos():
    if "user" not in session:
        return redirect("/login")

    ip = request.remote_addr
    city, country = get_location(ip)
    time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    db = get_db()
    db.execute("""
        INSERT INTO alerts (username, time, ip, city, country)
        VALUES (?,?,?,?,?)
    """, (session["user"], time, ip, city, country))

    contacts = db.execute("""
        SELECT phone FROM contacts WHERE username=?
    """, (session["user"],)).fetchall()

    msg = f"SOS ALERT! {session['user']} needs help. Location: {city}, {country}"

    if contacts:
        for c in contacts:
            send_sms(c["phone"], msg)

    db.commit()

    return render_template_string(STYLE + """
    <h2>🚨 SOS Sent Successfully</h2>
    <p>Emergency contacts notified.</p>
    <a href="/dashboard">Back</a>
    """)

# -------- ADMIN --------

@app.route("/admin")
def admin():
    if session.get("role") != "admin":
        return redirect("/login")
    db = get_db()
    alerts = db.execute("""
        SELECT * FROM alerts ORDER BY id DESC
    """).fetchall()
    return render_template_string(STYLE + """
    <h2>Admin Monitoring Dashboard</h2>
    <table>
        <tr>
            <th>User</th><th>Time</th><th>IP</th><th>Location</th>
        </tr>
        {% for a in alerts %}
        <tr>
            <td>{{a.username}}</td>
            <td>{{a.time}}</td>
            <td>{{a.ip}}</td>
            <td>{{a.city}}, {{a.country}}</td>
        </tr>
        {% endfor %}
    </table>
    <br><a href="/logout">Logout</a>
    """, alerts=alerts)

# -------- LOGOUT --------

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

# -------- CREATE ADMIN --------

@app.route("/create-admin")
def create_admin():
    db = get_db()
    db.execute("""
        INSERT OR IGNORE INTO users (username, email, password, role)
        VALUES ('admin','admin@gmail.com','admin123','admin')
    """)
    db.commit()
    return "Admin created → username: admin | password: admin123"

# ================= RUN =================

if __name__ == "__main__":
    app.run(debug=True)
