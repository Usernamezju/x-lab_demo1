import os
import sqlite3
import json
import csv
import io
from flask import Flask, render_template, request, redirect, url_for, flash, session, Response
from functools import wraps
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'xlab-demo-secret-2026')

DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'feedback.db')

DISHES = ['番茄炒蛋', '宫保鸡丁', '红烧肉', '清炒时蔬', '麻婆豆腐', '蛋炒饭', '牛肉炒饭', '其他']
COMPLAINTS = ['口味不符合预期', '菜品种类太少', '等待时间过长', '食材不够新鲜', '分量不足', '操作界面不好用', '其他']
COOP_TYPES = ['购买数据报告', '运营咨询合作', '联合研发', '设备投放合作', '其他']


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dish_name TEXT NOT NULL,
            overall_rating INTEGER NOT NULL,
            taste_rating INTEGER NOT NULL,
            variety_rating INTEGER NOT NULL,
            price_rating INTEGER NOT NULL,
            would_return TEXT NOT NULL,
            main_complaint TEXT,
            suggestion TEXT,
            user_identity TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS enterprise_contact (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company TEXT NOT NULL,
            contact_name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT,
            cooperation_type TEXT,
            message TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    conn.commit()
    conn.close()


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated


@app.route('/')
def index():
    conn = get_db()
    total = conn.execute('SELECT COUNT(*) as c FROM feedback').fetchone()['c']
    avg_row = conn.execute('SELECT AVG(overall_rating) as a FROM feedback').fetchone()
    avg = round(avg_row['a'], 1) if avg_row['a'] else 0
    return_count = conn.execute("SELECT COUNT(*) as c FROM feedback WHERE would_return='yes'").fetchone()['c']
    return_rate = round(return_count / total * 100, 1) if total > 0 else 0
    conn.close()
    return render_template('index.html', total=total, avg=avg, return_rate=return_rate)


@app.route('/feedback', methods=['GET', 'POST'])
def feedback():
    if request.method == 'POST':
        d = request.form
        conn = get_db()
        conn.execute('''
            INSERT INTO feedback
            (dish_name, overall_rating, taste_rating, variety_rating, price_rating,
             would_return, main_complaint, suggestion, user_identity)
            VALUES (?,?,?,?,?,?,?,?,?)
        ''', (
            d.get('dish_name', '其他'),
            int(d.get('overall_rating', 3)),
            int(d.get('taste_rating', 3)),
            int(d.get('variety_rating', 3)),
            int(d.get('price_rating', 3)),
            d.get('would_return', 'maybe'),
            d.get('main_complaint', ''),
            d.get('suggestion', ''),
            d.get('user_identity', '本科生'),
        ))
        conn.commit()
        conn.close()
        return redirect(url_for('feedback_success'))
    return render_template('feedback.html', dishes=DISHES, complaints=COMPLAINTS)


@app.route('/feedback/success')
def feedback_success():
    return render_template('feedback_success.html')


@app.route('/enterprise', methods=['GET', 'POST'])
def enterprise():
    if request.method == 'POST':
        d = request.form
        conn = get_db()
        conn.execute('''
            INSERT INTO enterprise_contact
            (company, contact_name, email, phone, cooperation_type, message)
            VALUES (?,?,?,?,?,?)
        ''', (
            d.get('company', ''),
            d.get('contact_name', ''),
            d.get('email', ''),
            d.get('phone', ''),
            d.get('cooperation_type', ''),
            d.get('message', ''),
        ))
        conn.commit()
        conn.close()
        flash('感谢联系！我们将在24小时内回复。', 'success')
        return redirect(url_for('enterprise'))
    return render_template('enterprise.html', coop_types=COOP_TYPES)


@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if session.get('admin_logged_in'):
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        if request.form.get('password') == os.environ.get('ADMIN_PASSWORD', 'xlab2026'):
            session['admin_logged_in'] = True
            return redirect(url_for('dashboard'))
        flash('密码错误', 'error')
    return render_template('admin_login.html')


@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('index'))


@app.route('/admin/dashboard')
@login_required
def dashboard():
    conn = get_db()
    feedbacks = conn.execute('SELECT * FROM feedback ORDER BY created_at DESC').fetchall()
    enterprise_contacts = conn.execute('SELECT * FROM enterprise_contact ORDER BY created_at DESC').fetchall()
    conn.close()

    total = len(feedbacks)
    if total > 0:
        avg_overall = round(sum(f['overall_rating'] for f in feedbacks) / total, 1)
        avg_taste   = round(sum(f['taste_rating']   for f in feedbacks) / total, 1)
        avg_variety = round(sum(f['variety_rating'] for f in feedbacks) / total, 1)
        avg_price   = round(sum(f['price_rating']   for f in feedbacks) / total, 1)
        rating_dist = [0, 0, 0, 0, 0]
        for f in feedbacks:
            rating_dist[f['overall_rating'] - 1] += 1
        dish_count = {}
        for f in feedbacks:
            dish_count[f['dish_name']] = dish_count.get(f['dish_name'], 0) + 1
        complaint_count = {}
        for f in feedbacks:
            if f['main_complaint']:
                complaint_count[f['main_complaint']] = complaint_count.get(f['main_complaint'], 0) + 1
        return_rate = round(
            sum(1 for f in feedbacks if f['would_return'] == 'yes') / total * 100, 1)
    else:
        avg_overall = avg_taste = avg_variety = avg_price = 0
        rating_dist = [0, 0, 0, 0, 0]
        dish_count = {}
        complaint_count = {}
        return_rate = 0

    return render_template('dashboard.html',
        feedbacks=feedbacks[:30],
        total=total,
        avg_overall=avg_overall, avg_taste=avg_taste,
        avg_variety=avg_variety, avg_price=avg_price,
        rating_dist=json.dumps(rating_dist),
        dish_labels=json.dumps(list(dish_count.keys())),
        dish_values=json.dumps(list(dish_count.values())),
        complaint_labels=json.dumps(list(complaint_count.keys())),
        complaint_values=json.dumps(list(complaint_count.values())),
        return_rate=return_rate,
        enterprise_contacts=enterprise_contacts,
    )


@app.route('/admin/export')
@login_required
def export_data():
    conn = get_db()
    rows = conn.execute('SELECT * FROM feedback ORDER BY created_at DESC').fetchall()
    conn.close()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(['ID','菜品','综合','口味','品种','性价比','回头','主要问题','建议','身份','时间'])
    for r in rows:
        w.writerow([r['id'], r['dish_name'], r['overall_rating'], r['taste_rating'],
                    r['variety_rating'], r['price_rating'], r['would_return'],
                    r['main_complaint'], r['suggestion'], r['user_identity'], r['created_at']])
    return Response(
        '\ufeff' + out.getvalue(),
        mimetype='text/csv; charset=utf-8-sig',
        headers={'Content-Disposition': 'attachment; filename=feedback.csv'}
    )


if __name__ == '__main__':
    init_db()
    port = int(os.environ.get('PORT', 5000))
    print(f'AI Cooking Feedback Platform - http://127.0.0.1:{port}')
    app.run(debug=False, host='0.0.0.0', port=port)
