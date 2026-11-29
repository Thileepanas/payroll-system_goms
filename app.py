import os
import calendar
from datetime import datetime, date
from decimal import Decimal
from functools import wraps
from flask_migrate import Migrate
from werkzeug.security import generate_password_hash
from flask import (Flask, render_template, request, redirect, url_for,
                   flash, session, send_file, abort)
from flask_login import (LoginManager, login_user, logout_user,
                         login_required, current_user)
from werkzeug.utils import secure_filename
from sqlalchemy import func

from config import Config
from models import (db, User, Party, Staff, Attendance, Overtime, Leave,
                    Invoice, InvoiceItem, Payslip, Vendor, Purchase,
                    Document, Setting)

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app) 

migrate = Migrate(app, db)
with app.app_context():
    db.create_all()
    
    existing_user = User.query.filter(func.lower(User.username) == 'admin').first()
    
    if not existing_user:
        admin = User(
            username='admin', 
            password_hash=generate_password_hash('Goms@123'), 
            role='admin', 
            is_active_flag=True
        )
        db.session.add(admin)
        db.session.commit()
        print("Admin user created successfully!")
    else:
        existing_user.password_hash = generate_password_hash('Goms@123')
        db.session.commit()
        print("Admin password updated successfully!")

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please login to continue.'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ==================== ROLE DECORATORS ====================
def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('login'))
            if current_user.role not in roles:
                abort(403)
            return f(*args, **kwargs)
        return wrapper
    return decorator


# ==================== HELPERS ====================
def get_setting(key, default=None):
    s = Setting.query.filter_by(key=key).first()
    return s.value if s else default


def salary_split():
    return {
        'basic': float(get_setting('basic_pct', Config.DEFAULT_BASIC_PCT)),
        'hra': float(get_setting('hra_pct', Config.DEFAULT_HRA_PCT)),
        'conveyance': float(get_setting('conveyance_pct', Config.DEFAULT_CONVEYANCE_PCT)),
        'medical': float(get_setting('medical_pct', Config.DEFAULT_MEDICAL_PCT)),
        'special': float(get_setting('special_pct', Config.DEFAULT_SPECIAL_PCT)),
    }


def allowed_file(filename):
    return '.' in filename and \
        filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']


def save_upload(file, subfolder=''):
    if not file or file.filename == '':
        return None
    if not allowed_file(file.filename):
        return None
    fname = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{secure_filename(file.filename)}"
    folder = os.path.join(app.config['UPLOAD_FOLDER'], subfolder)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, fname)
    file.save(path)
    return os.path.join(subfolder, fname)


# ==================== AUTH ====================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password) and user.is_active:
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('Invalid username or password', 'danger')
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


@app.route('/')
@login_required
def dashboard():
    if current_user.role == 'admin':
        return redirect(url_for('admin_dashboard'))
    if current_user.role == 'hr':
        return redirect(url_for('hr_dashboard'))
    return redirect(url_for('employee_dashboard'))


@app.route('/admin/dashboard')
@role_required('admin')
def admin_dashboard():
    today = date.today()
    stats = {
        'parties': Party.query.filter_by(is_active=True).count(),
        'staff': Staff.query.filter_by(is_active=True).count(),
        'vendors': Vendor.query.filter_by(is_active=True).count(),
        'documents': Document.query.count(),
    }
    month = today.month
    year = today.year
    payroll = db.session.query(func.coalesce(func.sum(Payslip.net_salary), 0)) \
        .filter(Payslip.month == month, Payslip.year == year).scalar()
    billing = db.session.query(func.coalesce(func.sum(Invoice.total_amount), 0)) \
        .filter(Invoice.month == month, Invoice.year == year).scalar()
    purchase = db.session.query(func.coalesce(func.sum(Purchase.amount), 0)) \
        .filter(func.extract('month', Purchase.bill_date) == month,
                func.extract('year', Purchase.bill_date) == year).scalar()
    profit = float(billing) - float(payroll) - float(purchase)

    party_breakdown = []
    for p in Party.query.filter_by(is_active=True).all():
        bill = db.session.query(func.coalesce(func.sum(Invoice.total_amount), 0)) \
            .filter(Invoice.party_id == p.id, Invoice.month == month,
                    Invoice.year == year).scalar()
        sal = db.session.query(func.coalesce(func.sum(Payslip.net_salary), 0)) \
            .join(Staff, Payslip.staff_id == Staff.id) \
            .filter(Staff.party_id == p.id, Payslip.month == month,
                    Payslip.year == year).scalar()
        mat = db.session.query(func.coalesce(func.sum(Purchase.amount), 0)) \
            .filter(Purchase.party_id == p.id,
                    func.extract('month', Purchase.bill_date) == month,
                    func.extract('year', Purchase.bill_date) == year).scalar()
        party_breakdown.append({
            'name': p.party_name,
            'bill': float(bill),
            'salary': float(sal),
            'material': float(mat),
            'profit': float(bill) - float(sal) - float(mat),
        })
    return render_template('admin_dashboard.html', stats=stats,
                           payroll=float(payroll), billing=float(billing),
                           purchase=float(purchase), profit=profit,
                           party_breakdown=party_breakdown,
                           month=month, year=year)


@app.route('/hr/dashboard')
@role_required('hr', 'admin')
def hr_dashboard():
    today = date.today()
    present = Attendance.query.filter_by(att_date=today, status='P').count()
    absent = Attendance.query.filter_by(att_date=today, status='A').count()
    pending_leaves = Leave.query.filter_by(status='pending').count()
    month = today.month
    year = today.year
    payroll = db.session.query(func.coalesce(func.sum(Payslip.net_salary), 0)) \
        .filter(Payslip.month == month, Payslip.year == year).scalar()
    return render_template('hr_dashboard.html', present=present, absent=absent,
                           pending_leaves=pending_leaves,
                           payroll=float(payroll), month=month, year=year)


@app.route('/employee/dashboard')
@role_required('employee')
def employee_dashboard():
    if not current_user.staff_id:
        flash('Your account is not linked to a staff record.', 'warning')
        return render_template('employee_dashboard.html', staff=None, payslips=[], attendance=[])
    staff = Staff.query.get(current_user.staff_id)
    payslips = Payslip.query.filter_by(staff_id=staff.id) \
        .order_by(Payslip.year.desc(), Payslip.month.desc()).limit(12).all()
    today = date.today()
    start = date(today.year, today.month, 1)
    attendance = Attendance.query.filter_by(staff_id=staff.id) \
        .filter(Attendance.att_date >= start) \
        .order_by(Attendance.att_date).all()
    return render_template('employee_dashboard.html', staff=staff,
                           payslips=payslips, attendance=attendance)


# ==================== PARTY ====================
@app.route('/parties')
@role_required('admin', 'hr')
def party_list():
    parties = Party.query.order_by(Party.party_name).all()
    return render_template('party_list.html', parties=parties)


@app.route('/parties/new', methods=['GET', 'POST'])
@role_required('admin')
def party_new():
    if request.method == 'POST':
        p = Party(
            party_name=request.form['party_name'],
            contact_person=request.form.get('contact_person'),
            phone=request.form.get('phone'),
            address=request.form.get('address'),
            gst_no=request.form.get('gst_no'),
        )
        db.session.add(p)
        db.session.commit()
        flash('Party created', 'success')
        return redirect(url_for('party_list'))
    return render_template('party_form.html', party=None)


@app.route('/parties/<int:pid>/edit', methods=['GET', 'POST'])
@role_required('admin')
def party_edit(pid):
    p = Party.query.get_or_404(pid)
    if request.method == 'POST':
        p.party_name = request.form['party_name']
        p.contact_person = request.form.get('contact_person')
        p.phone = request.form.get('phone')
        p.address = request.form.get('address')
        p.gst_no = request.form.get('gst_no')
        p.is_active = bool(request.form.get('is_active'))
        db.session.commit()
        flash('Party updated', 'success')
        return redirect(url_for('party_list'))
    return render_template('party_form.html', party=p)


# ==================== STAFF ====================
@app.route('/staff')
@role_required('admin', 'hr')
def staff_list():
    q = request.args.get('q', '').strip()
    party_id = request.args.get('party_id', type=int)
    query = Staff.query
    if q:
        query = query.filter(db.or_(Staff.name.ilike(f'%{q}%'),
                                    Staff.staff_code.ilike(f'%{q}%')))
    if party_id:
        query = query.filter(Staff.party_id == party_id)
    staff = query.order_by(Staff.name).all()
    parties = Party.query.filter_by(is_active=True).order_by(Party.party_name).all()
    return render_template('staff_list.html', staff=staff, parties=parties,
                           q=q, party_id=party_id)


@app.route('/staff/new', methods=['GET', 'POST'])
@role_required('admin', 'hr')
def staff_new():
    if request.method == 'POST':
        code = request.form['staff_code'].strip()
        if Staff.query.filter_by(staff_code=code).first():
            flash('Staff code already exists', 'danger')
            return redirect(url_for('staff_new'))
        s = Staff(
            staff_code=code,
            name=request.form['name'],
            category=request.form['category'],
            phone=request.form.get('phone'),
            party_id=int(request.form['party_id']),
            salary_rate=Decimal(request.form['salary_rate']),
            bill_rate=Decimal(request.form['bill_rate']),
            join_date=datetime.strptime(request.form['join_date'], '%Y-%m-%d').date()
            if request.form.get('join_date') else date.today(),
        )
        db.session.add(s)
        db.session.commit()
        flash('Staff created', 'success')
        return redirect(url_for('staff_list'))
    parties = Party.query.filter_by(is_active=True).order_by(Party.party_name).all()
    return render_template('staff_form.html', staff=None, parties=parties)


@app.route('/staff/<int:sid>/edit', methods=['GET', 'POST'])
@role_required('admin', 'hr')
def staff_edit(sid):
    s = Staff.query.get_or_404(sid)
    if request.method == 'POST':
        s.name = request.form['name']
        s.category = request.form['category']
        s.phone = request.form.get('phone')
        s.party_id = int(request.form['party_id'])
        s.salary_rate = Decimal(request.form['salary_rate'])
        s.bill_rate = Decimal(request.form['bill_rate'])
        if request.form.get('join_date'):
            s.join_date = datetime.strptime(request.form['join_date'], '%Y-%m-%d').date()
        s.is_active = bool(request.form.get('is_active'))
        db.session.commit()
        flash('Staff updated', 'success')
        return redirect(url_for('staff_list'))
    parties = Party.query.filter_by(is_active=True).order_by(Party.party_name).all()
    return render_template('staff_form.html', staff=s, parties=parties)


@app.route('/staff/<int:sid>')
@role_required('admin', 'hr')
def staff_detail(sid):
    s = Staff.query.get_or_404(sid)
    today = date.today()
    month = request.args.get('month', today.month, type=int)
    year = request.args.get('year', today.year, type=int)
    att = Attendance.query.filter_by(staff_id=s.id) \
        .filter(func.extract('month', Attendance.att_date) == month,
                func.extract('year', Attendance.att_date) == year) \
        .order_by(Attendance.att_date).all()
    ot = Overtime.query.filter_by(staff_id=s.id) \
        .filter(func.extract('month', Overtime.ot_date) == month,
                func.extract('year', Overtime.ot_date) == year).all()
    payslip = Payslip.query.filter_by(staff_id=s.id, month=month, year=year).first()
    return render_template('staff_detail.html', staff=s, attendance=att,
                           overtime=ot, payslip=payslip, month=month, year=year)
# ==================== ATTENDANCE ====================
@app.route('/attendance', methods=['GET', 'POST'])
@role_required('admin', 'hr')
def attendance():
    today = date.today()
    month = request.args.get('month', today.month, type=int)
    year = request.args.get('year', today.year, type=int)
    party_id = request.args.get('party_id', type=int)

    if request.method == 'POST':
        att_date = datetime.strptime(request.form['att_date'], '%Y-%m-%d').date()
        party_id_post = int(request.form['party_id'])
        staff_list = Staff.query.filter_by(party_id=party_id_post, is_active=True).all()
        for s in staff_list:
            status = request.form.get(f'status_{s.id}')
            if not status:
                continue
            rec = Attendance.query.filter_by(staff_id=s.id, att_date=att_date).first()
            if rec:
                rec.status = status
                rec.party_id = party_id_post
            else:
                rec = Attendance(staff_id=s.id, party_id=party_id_post,
                                 att_date=att_date, status=status,
                                 marked_by=current_user.id)
                db.session.add(rec)
        db.session.commit()
        for s in staff_list:
            update_payslip_if_exists(s, att_date)
        flash('Attendance saved', 'success')
        return redirect(url_for('attendance', month=att_date.month,
                                year=att_date.year, party_id=party_id_post))

    parties = Party.query.filter_by(is_active=True).order_by(Party.party_name).all()
    staff_list = []
    existing = {}
    selected_date = request.args.get('att_date')
    if party_id:
        staff_list = Staff.query.filter_by(party_id=party_id, is_active=True).order_by(Staff.name).all()
        if selected_date:
            d = datetime.strptime(selected_date, '%Y-%m-%d').date()
            for a in Attendance.query.filter_by(party_id=party_id, att_date=d).all():
                existing[a.staff_id] = a.status
    return render_template('attendance.html', parties=parties, party_id=party_id,
                           staff_list=staff_list, existing=existing,
                           selected_date=selected_date, month=month, year=year)


@app.route('/attendance/report')
@role_required('admin', 'hr')
def attendance_report():
    today = date.today()
    month = request.args.get('month', today.month, type=int)
    year = request.args.get('year', today.year, type=int)
    party_id = request.args.get('party_id', type=int)

    query = Staff.query.filter_by(is_active=True)
    if party_id:
        query = query.filter(Staff.party_id == party_id)
    staff_list = query.order_by(Staff.name).all()

    num_days = calendar.monthrange(year, month)[1]
    report = []
    for s in staff_list:
        att = Attendance.query.filter_by(staff_id=s.id) \
            .filter(func.extract('month', Attendance.att_date) == month,
                    func.extract('year', Attendance.att_date) == year).all()
        day_map = {a.att_date.day: a.status for a in att}
        counts = {'P': 0, 'A': 0, 'L': 0, 'WO': 0, 'H': 0, 'HD': 0}
        for st in day_map.values():
            if st in counts:
                counts[st] += 1
        report.append({'staff': s, 'day_map': day_map, 'counts': counts})

    parties = Party.query.filter_by(is_active=True).order_by(Party.party_name).all()
    return render_template('attendance_report.html', report=report,
                           num_days=num_days, month=month, year=year,
                           parties=parties, party_id=party_id,
                           codes=Config.ATTENDANCE_CODES)


# ==================== OVERTIME ====================
@app.route('/overtime', methods=['GET', 'POST'])
@role_required('admin', 'hr')
def overtime():
    if request.method == 'POST':
        s = Staff.query.get(int(request.form['staff_id']))
        ot = Overtime(
            staff_id=s.id,
            ot_date=datetime.strptime(request.form['ot_date'], '%Y-%m-%d').date(),
            other_site_id=int(request.form['other_site_id']),
            hours=Decimal(request.form['hours']),
            ot_salary_rate=Decimal(request.form['ot_salary_rate']),
            ot_bill_rate=Decimal(request.form['ot_bill_rate']),
            remarks=request.form.get('remarks'),
        )
        db.session.add(ot)
        db.session.commit()
        update_payslip_if_exists(s, ot.ot_date)
        flash('Overtime entry saved', 'success')
        return redirect(url_for('overtime'))

    today = date.today()
    month = request.args.get('month', today.month, type=int)
    year = request.args.get('year', today.year, type=int)
    records = Overtime.query.filter(
        func.extract('month', Overtime.ot_date) == month,
        func.extract('year', Overtime.ot_date) == year
    ).order_by(Overtime.ot_date.desc()).all()
    staff_list = Staff.query.filter_by(is_active=True).order_by(Staff.name).all()
    parties = Party.query.filter_by(is_active=True).order_by(Party.party_name).all()
    return render_template('overtime.html', records=records, staff_list=staff_list,
                           parties=parties, month=month, year=year)


@app.route('/overtime/<int:oid>/delete', methods=['POST'])
@role_required('admin', 'hr')
def overtime_delete(oid):
    o = Overtime.query.get_or_404(oid)
    staff = o.staff
    ot_date = o.ot_date
    db.session.delete(o)
    db.session.commit()
    update_payslip_if_exists(staff, ot_date)
    flash('Overtime entry deleted', 'success')
    return redirect(url_for('overtime'))


# ==================== LEAVE ====================
@app.route('/leaves')
@role_required('admin', 'hr')
def leave_list():
    status = request.args.get('status', 'pending')
    q = Leave.query
    if status != 'all':
        q = q.filter_by(status=status)
    leaves = q.order_by(Leave.created_at.desc()).all()
    return render_template('leave_list.html', leaves=leaves, status=status)


@app.route('/leaves/new', methods=['GET', 'POST'])
@login_required
def leave_new():
    if request.method == 'POST':
        staff_id = int(request.form['staff_id']) if current_user.role in ('admin', 'hr') \
            else current_user.staff_id
        lv = Leave(
            staff_id=staff_id,
            from_date=datetime.strptime(request.form['from_date'], '%Y-%m-%d').date(),
            to_date=datetime.strptime(request.form['to_date'], '%Y-%m-%d').date(),
            leave_type=request.form['leave_type'],
            reason=request.form.get('reason'),
        )
        db.session.add(lv)
        db.session.commit()
        update_payslip_if_exists(lv.staff, lv.from_date)
        flash('Leave applied', 'success')
        return redirect(url_for('leave_list') if current_user.role in ('admin', 'hr')
                        else url_for('employee_dashboard'))
    staff_list = Staff.query.filter_by(is_active=True).order_by(Staff.name).all() \
        if current_user.role in ('admin', 'hr') else []
    return render_template('leave_form.html', staff_list=staff_list)


@app.route('/leaves/<int:lid>/<action>', methods=['POST'])
@role_required('admin', 'hr')
def leave_action(lid, action):
    lv = Leave.query.get_or_404(lid)
    if action not in ('approve', 'reject'):
        abort(400)
    lv.status = 'approved' if action == 'approve' else 'rejected'
    lv.approved_by = current_user.id
    if action == 'approve':
        d = lv.from_date
        while d <= lv.to_date:
            rec = Attendance.query.filter_by(staff_id=lv.staff_id, att_date=d).first()
            if rec:
                rec.status = 'L'
            else:
                db.session.add(Attendance(staff_id=lv.staff_id,
                                          party_id=lv.staff.party_id,
                                          att_date=d, status='L',
                                          marked_by=current_user.id))
            d = date.fromordinal(d.toordinal() + 1)
    db.session.commit()
    flash(f'Leave {lv.status}', 'success')
    return redirect(url_for('leave_list'))


# ==================== PAYROLL ====================
def calculate_payslip(staff, month, year):
    num_days = calendar.monthrange(year, month)[1]
    att = Attendance.query.filter_by(staff_id=staff.id) \
        .filter(func.extract('month', Attendance.att_date) == month,
                func.extract('year', Attendance.att_date) == year).all()
    day_map = {a.att_date.day: a.status for a in att}
    present = sum(1 for s in day_map.values() if s == 'P')
    half = sum(1 for s in day_map.values() if s == 'HD')
    leave_paid = sum(1 for s in day_map.values() if s == 'L')
    week_off = sum(1 for s in day_map.values() if s == 'WO')
    holiday = sum(1 for s in day_map.values() if s == 'H')
    payout_days = Decimal(present) + Decimal(half) * Decimal('0.5') + Decimal(leave_paid) + Decimal(week_off) + Decimal(holiday)

    fixed_gross = Decimal(staff.salary_rate)
    per_day_salary = (fixed_gross / Decimal(num_days)).quantize(Decimal('0.01'))
    split = salary_split()
    basic = (fixed_gross * Decimal(split['basic']) / Decimal(100)).quantize(Decimal('0.01'))
    hra = (fixed_gross * Decimal(split['hra']) / Decimal(100)).quantize(Decimal('0.01'))
    conveyance = (fixed_gross * Decimal(split['conveyance']) / Decimal(100)).quantize(Decimal('0.01'))
    medical = (fixed_gross * Decimal(split['medical']) / Decimal(100)).quantize(Decimal('0.01'))
    special = (fixed_gross * Decimal(split['special']) / Decimal(100)).quantize(Decimal('0.01'))

    ratio = payout_days / Decimal(num_days) if num_days else Decimal(0)
    earned_basic = (basic * ratio).quantize(Decimal('0.01'))
    earned_hra = (hra * ratio).quantize(Decimal('0.01'))
    earned_conveyance = (conveyance * ratio).quantize(Decimal('0.01'))
    earned_medical = (medical * ratio).quantize(Decimal('0.01'))
    earned_special = (special * ratio).quantize(Decimal('0.01'))
    gross_earned = (earned_basic + earned_hra + earned_conveyance +
                    earned_medical + earned_special).quantize(Decimal('0.01'))

    ot_total = Decimal(0)
    ots = Overtime.query.filter_by(staff_id=staff.id) \
        .filter(func.extract('month', Overtime.ot_date) == month,
                func.extract('year', Overtime.ot_date) == year).all()
    for o in ots:
        ot_total += (Decimal(o.hours) * Decimal(o.ot_salary_rate))
    ot_total = ot_total.quantize(Decimal('0.01'))

    epf = (earned_basic * Decimal(Config.PF_PCT) / Decimal(100)).quantize(Decimal('0.01'))
    esi = Decimal(0)
    if gross_earned <= Decimal(Config.ESI_WAGE_LIMIT):
        esi = (gross_earned * Decimal(str(Config.ESI_PCT)) / Decimal(100)).quantize(Decimal('0.01'))
    pt = Decimal(Config.PT_MONTHLY)
    tds = Decimal(0)
    total_ded = (epf + esi + pt + tds).quantize(Decimal('0.01'))
    net = (gross_earned + ot_total - total_ded).quantize(Decimal('0.01'))

    return {
        'month_days': num_days, 'payout_days': payout_days,
        'fixed_gross': fixed_gross,
        'basic': basic, 'hra': hra, 'conveyance': conveyance,
        'medical': medical, 'special': special,
        'earned_basic': earned_basic, 'earned_hra': earned_hra,
        'earned_conveyance': earned_conveyance, 'earned_medical': earned_medical,
        'earned_special': earned_special,
        'ot_amount': ot_total, 'gross_earned': gross_earned,
        'epf': epf, 'esi': esi, 'pt': pt, 'tds': tds,
        'total_deduction': total_ded, 'net_salary': net,
    }

# ==================== HELPER TO AUTO-UPDATE PAYSLIP ====================
def update_payslip_if_exists(staff, date_obj):
    ps = Payslip.query.filter_by(staff_id=staff.id, month=date_obj.month, year=date_obj.year).first()
    if ps:
        calc = calculate_payslip(staff, date_obj.month, date_obj.year)
        for k, v in calc.items():
            setattr(ps, k, v)
        db.session.commit()

@app.route('/payroll/generate', methods=['POST'])
@role_required('admin', 'hr')
def payroll_generate():
    month = int(request.form['month'])
    year = int(request.form['year'])
    party_id = request.form.get('party_id', type=int)
    query = Staff.query.filter_by(is_active=True)
    if party_id:
        query = query.filter(Staff.party_id == party_id)
    staff_list = query.all()
    count = 0
    for s in staff_list:
        calc = calculate_payslip(s, month, year)
        ps = Payslip.query.filter_by(staff_id=s.id, month=month, year=year).first()
        if not ps:
            ps = Payslip(staff_id=s.id, month=month, year=year)
            db.session.add(ps)
        for k, v in calc.items():
            setattr(ps, k, v)
        count += 1
    db.session.commit()
    flash(f'Payroll generated for {count} staff', 'success')
    return redirect(url_for('payslip_list', month=month, year=year))


@app.route('/payslips')
@role_required('admin', 'hr')
def payslip_list():
    today = date.today()
    month = request.args.get('month', today.month, type=int)
    year = request.args.get('year', today.year, type=int)
    payslips = Payslip.query.filter_by(month=month, year=year) \
        .join(Staff).order_by(Staff.name).all()
    parties = Party.query.filter_by(is_active=True).order_by(Party.party_name).all()
    return render_template('payslip_list.html', payslips=payslips,
                           month=month, year=year, parties=parties)


@app.route('/payslips/<int:pid>')
@login_required
def payslip_view(pid):
    ps = Payslip.query.get_or_404(pid)
    if current_user.role == 'employee' and current_user.staff_id != ps.staff_id:
        abort(403)
    return render_template('payslip_view.html', ps=ps, staff=ps.staff)


@app.route('/payslips/<int:pid>/mark-paid', methods=['POST'])
@role_required('admin', 'hr')
def payslip_mark_paid(pid):
    ps = Payslip.query.get_or_404(pid)
    ps.status = 'paid'
    db.session.commit()
    flash('Payslip marked as paid', 'success')
    return redirect(request.referrer or url_for('payslip_list'))
# ==================== INVOICE ====================
@app.route('/invoices')
@role_required('admin', 'hr')
def invoice_list():
    today = date.today()
    month = request.args.get('month', today.month, type=int)
    year = request.args.get('year', today.year, type=int)
    invoices = Invoice.query.filter_by(month=month, year=year) \
        .join(Party).order_by(Party.party_name).all()
    return render_template('invoice_list.html', invoices=invoices,
                           month=month, year=year)


@app.route('/invoices/generate', methods=['POST'])
@role_required('admin', 'hr')
def invoice_generate():
    month = int(request.form['month'])
    year = int(request.form['year'])
    party_id = int(request.form['party_id'])
    party = Party.query.get_or_404(party_id)
    
    # அந்த மாசத்துல எத்தனை நாள் இருக்குனு கணக்கிடுறோம் (28, 30, 31)
    num_days = calendar.monthrange(year, month)[1]
    
    inv = Invoice.query.filter_by(party_id=party_id, month=month, year=year).first()
    if inv:
        InvoiceItem.query.filter_by(invoice_id=inv.id).delete()
    else:
        seq = Invoice.query.filter_by(month=month, year=year).count() + 1
        inv = Invoice(
            invoice_no=f"INV-{year}{month:02d}-{seq:04d}",
            party_id=party_id, month=month, year=year,
        )
        db.session.add(inv)
        db.session.flush()

    staff_list = Staff.query.filter_by(party_id=party_id, is_active=True).all()
    total = Decimal(0)
    
    for s in staff_list:
        att = Attendance.query.filter_by(staff_id=s.id) \
            .filter(func.extract('month', Attendance.att_date) == month,
                    func.extract('year', Attendance.att_date) == year).all()
        day_map = {a.att_date.day: a.status for a in att}
        present = sum(1 for v in day_map.values() if v == 'P')
        half = sum(1 for v in day_map.values() if v == 'HD')
        leave = sum(1 for v in day_map.values() if v == 'L')
        days = Decimal(present) + Decimal(half) * Decimal('0.5') + Decimal(leave)
        
        if days <= 0:
            continue
            
        daily_bill_rate = (Decimal(s.bill_rate) / Decimal(num_days)).quantize(Decimal('0.01'))
        
        amt = (days * daily_bill_rate).quantize(Decimal('0.01'))
        
        db.session.add(InvoiceItem(invoice_id=inv.id, staff_id=s.id,
                                   days=days, rate=daily_bill_rate, amount=amt))
        total += amt

    ots = Overtime.query.filter_by(other_site_id=party_id) \
        .filter(func.extract('month', Overtime.ot_date) == month,
                func.extract('year', Overtime.ot_date) == year).all()
    for o in ots:
        amt = (Decimal(o.hours) * Decimal(o.ot_bill_rate)).quantize(Decimal('0.01'))
        total += amt

    inv.total_amount = total
    db.session.commit()
    flash(f'Invoice generated: {inv.invoice_no} — Total ₹{total}', 'success')
    return redirect(url_for('invoice_view', iid=inv.id))

@app.route('/invoices/<int:iid>')
@role_required('admin', 'hr')
def invoice_view(iid):
    inv = Invoice.query.get_or_404(iid)
    return render_template('invoice_view.html', inv=inv)


@app.route('/invoices/<int:iid>/payment', methods=['POST'])
@role_required('admin')
def invoice_payment(iid):
    inv = Invoice.query.get_or_404(iid)
    amt = Decimal(request.form['amount'])
    inv.paid_amount = (Decimal(inv.paid_amount) + amt).quantize(Decimal('0.01'))
    if inv.paid_amount >= inv.total_amount:
        inv.status = 'paid'
    elif inv.paid_amount > 0:
        inv.status = 'partial'
    db.session.commit()
    flash('Payment recorded', 'success')
    return redirect(url_for('invoice_view', iid=iid))


# ==================== VENDOR ====================
@app.route('/vendors')
@role_required('admin')
def vendor_list():
    vendors = Vendor.query.order_by(Vendor.vendor_name).all()
    return render_template('vendor_list.html', vendors=vendors)


@app.route('/vendors/new', methods=['GET', 'POST'])
@role_required('admin')
def vendor_new():
    if request.method == 'POST':
        v = Vendor(
            vendor_name=request.form['vendor_name'],
            contact_person=request.form.get('contact_person'),
            phone=request.form.get('phone'),
            address=request.form.get('address'),
            gst_no=request.form.get('gst_no'),
            category=request.form.get('category'),
        )
        db.session.add(v)
        db.session.commit()
        flash('Vendor created', 'success')
        return redirect(url_for('vendor_list'))
    return render_template('vendor_form.html', vendor=None)


@app.route('/vendors/<int:vid>/edit', methods=['GET', 'POST'])
@role_required('admin')
def vendor_edit(vid):
    v = Vendor.query.get_or_404(vid)
    if request.method == 'POST':
        v.vendor_name = request.form['vendor_name']
        v.contact_person = request.form.get('contact_person')
        v.phone = request.form.get('phone')
        v.address = request.form.get('address')
        v.gst_no = request.form.get('gst_no')
        v.category = request.form.get('category')
        v.is_active = bool(request.form.get('is_active'))
        db.session.commit()
        flash('Vendor updated', 'success')
        return redirect(url_for('vendor_list'))
    return render_template('vendor_form.html', vendor=v)


# ==================== PURCHASE ====================
@app.route('/purchases')
@role_required('admin')
def purchase_list():
    today = date.today()
    month = request.args.get('month', today.month, type=int)
    year = request.args.get('year', today.year, type=int)
    purchases = Purchase.query.filter(
        func.extract('month', Purchase.bill_date) == month,
        func.extract('year', Purchase.bill_date) == year
    ).order_by(Purchase.bill_date.desc()).all()
    return render_template('purchase_list.html', purchases=purchases,
                           month=month, year=year)


@app.route('/purchases/new', methods=['GET', 'POST'])
@role_required('admin')
def purchase_new():
    if request.method == 'POST':
        file_path = save_upload(request.files.get('bill_file'), 'purchases')
        p = Purchase(
            vendor_id=int(request.form['vendor_id']),
            party_id=int(request.form['party_id']),
            bill_no=request.form.get('bill_no'),
            bill_date=datetime.strptime(request.form['bill_date'], '%Y-%m-%d').date(),
            item_description=request.form.get('item_description'),
            amount=Decimal(request.form['amount']),
            bill_file=file_path,
        )
        db.session.add(p)
        db.session.commit()
        flash('Purchase recorded', 'success')
        return redirect(url_for('purchase_list'))
    vendors = Vendor.query.filter_by(is_active=True).order_by(Vendor.vendor_name).all()
    parties = Party.query.filter_by(is_active=True).order_by(Party.party_name).all()
    return render_template('purchase_form.html', vendors=vendors, parties=parties)


@app.route('/purchases/<int:pid>/payment', methods=['POST'])
@role_required('admin')
def purchase_payment(pid):
    p = Purchase.query.get_or_404(pid)
    amt = Decimal(request.form['amount'])
    p.paid_amount = (Decimal(p.paid_amount) + amt).quantize(Decimal('0.01'))
    if p.paid_amount >= p.amount:
        p.status = 'paid'
    elif p.paid_amount > 0:
        p.status = 'partial'
    db.session.commit()
    flash('Payment recorded', 'success')
    return redirect(url_for('purchase_list'))


# ==================== DOCUMENTS ====================
@app.route('/documents')
@role_required('admin')
def document_list():
    docs = Document.query.order_by(Document.uploaded_at.desc()).all()
    return render_template('document_list.html', docs=docs)


@app.route('/documents/upload', methods=['POST'])
@role_required('admin')
def document_upload():
    file_path = save_upload(request.files.get('file'), 'documents')
    if not file_path:
        flash('Invalid file', 'danger')
        return redirect(url_for('document_list'))
    doc = Document(
        title=request.form['title'],
        category=request.form.get('category'),
        file_path=file_path,
        uploaded_by=current_user.id,
    )
    db.session.add(doc)
    db.session.commit()
    flash('Document uploaded', 'success')
    return redirect(url_for('document_list'))


@app.route('/documents/<int:did>/download')
@role_required('admin', 'hr')
def document_download(did):
    doc = Document.query.get_or_404(did)
    path = os.path.join(app.config['UPLOAD_FOLDER'], doc.file_path)
    if not os.path.exists(path):
        abort(404)
    return send_file(path, as_attachment=True)


# ==================== SETTINGS ====================
@app.route('/settings', methods=['GET', 'POST'])
@role_required('admin')
def settings():
    if request.method == 'POST':
        for key in ['basic_pct', 'hra_pct', 'conveyance_pct', 'medical_pct', 'special_pct']:
            val = request.form.get(key)
            if val:
                s = Setting.query.filter_by(key=key).first()
                if s:
                    s.value = val
                else:
                    db.session.add(Setting(key=key, value=val))
        db.session.commit()
        flash('Settings saved', 'success')
        return redirect(url_for('settings'))
    return render_template('settings.html', split=salary_split())


# ==================== EXCEL / PDF EXPORT ====================
@app.route('/export/salary-excel')
@role_required('admin', 'hr')
def export_salary_excel():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    today = date.today()
    month = request.args.get('month', today.month, type=int)
    year = request.args.get('year', today.year, type=int)
    payslips = Payslip.query.filter_by(month=month, year=year) \
        .join(Staff).order_by(Staff.name).all()

    wb = Workbook()
    ws = wb.active
    ws.title = f"Salary {month}-{year}"
    ws['A1'] = app.config['COMPANY_NAME']
    ws['A1'].font = Font(bold=True, size=14)
    ws['A2'] = f"SALARY DETAILS — {calendar.month_name[month]} {year}"
    ws['A2'].font = Font(bold=True, size=12)

    headers = ['S.No', 'Emp Code', 'Name', 'Month Days', 'Payout Days',
               'Fixed Gross', 'Basic', 'HRA', 'Conveyance', 'Medical',
               'Special', 'Earned Basic', 'Earned HRA', 'Earned Conv',
               'Earned Med', 'Earned Spl', 'OT', 'Gross Earned',
               'EPF', 'ESI', 'PT', 'TDS', 'Total Ded', 'Net Salary', 'Status']
    for i, h in enumerate(headers, 1):
        c = ws.cell(row=4, column=i, value=h)
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = PatternFill('solid', fgColor='1F4E78')
        c.alignment = Alignment(horizontal='center', wrap_text=True)

    for idx, ps in enumerate(payslips, 1):
        row = [idx, ps.staff.staff_code, ps.staff.name, ps.month_days,
               float(ps.payout_days), float(ps.fixed_gross), float(ps.basic),
               float(ps.hra), float(ps.conveyance), float(ps.medical),
               float(ps.special), float(ps.earned_basic), float(ps.earned_hra),
               float(ps.earned_conveyance), float(ps.earned_medical),
               float(ps.earned_special), float(ps.ot_amount),
               float(ps.gross_earned), float(ps.epf), float(ps.esi),
               float(ps.pt), float(ps.tds), float(ps.total_deduction),
               float(ps.net_salary), ps.status]
        for i, v in enumerate(row, 1):
            ws.cell(row=4 + idx, column=i, value=v)

    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 14

    buf = os.path.join(app.config['UPLOAD_FOLDER'], 'salary_export.xlsx')
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    wb.save(buf)
    return send_file(buf, as_attachment=True,
                     download_name=f"salary_{year}_{month:02d}.xlsx")


@app.route('/export/salary-pdf')
@role_required('admin', 'hr')
def export_salary_pdf():
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    today = date.today()
    month = request.args.get('month', today.month, type=int)
    year = request.args.get('year', today.year, type=int)
    payslips = Payslip.query.filter_by(month=month, year=year) \
        .join(Staff).order_by(Staff.name).all()

    buf = os.path.join(app.config['UPLOAD_FOLDER'], 'salary_report.pdf')
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    doc = SimpleDocTemplate(buf, pagesize=landscape(A3),
                            leftMargin=8*mm, rightMargin=8*mm,
                            topMargin=10*mm, bottomMargin=10*mm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('t', parent=styles['Heading1'], fontSize=14, alignment=1)
    sub_style = ParagraphStyle('s', parent=styles['Heading2'], fontSize=11, alignment=1)

    elements = [
        Paragraph(app.config['COMPANY_NAME'], title_style),
        Paragraph(f"SALARY DETAILS — {calendar.month_name[month]} {year}", sub_style),
        Spacer(1, 6),
    ]
    headers = ['S.No', 'Code', 'Name', 'M.Days', 'P.Days', 'Fixed',
               'Basic', 'HRA', 'Conv', 'Med', 'Spl', 'E.Basic', 'E.HRA',
               'E.Conv', 'E.Med', 'E.Spl', 'OT', 'Gross', 'EPF', 'ESI',
               'PT', 'TDS', 'Total Ded', 'NET', 'Status']
    data = [headers]
    for idx, ps in enumerate(payslips, 1):
        data.append([
            idx, ps.staff.staff_code, ps.staff.name, ps.month_days,
            float(ps.payout_days), float(ps.fixed_gross), float(ps.basic),
            float(ps.hra), float(ps.conveyance), float(ps.medical),
            float(ps.special), float(ps.earned_basic), float(ps.earned_hra),
            float(ps.earned_conveyance), float(ps.earned_medical),
            float(ps.earned_special), float(ps.ot_amount),
            float(ps.gross_earned), float(ps.epf), float(ps.esi),
            float(ps.pt), float(ps.tds), float(ps.total_deduction),
            float(ps.net_salary), ps.status,
        ])
    t = Table(data, repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1F4E78')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 7),
        ('FONTSIZE', (0, 1), (-1, -1), 6),
        ('GRID', (0, 0), (-1, -1), 0.3, colors.grey),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F2F2F2')]),
    ]))
    elements.append(t)
    doc.build(elements)
    return send_file(buf, as_attachment=True,
                     download_name=f"salary_{year}_{month:02d}.pdf")

# ==================== USER MANAGEMENT ====================
@app.route('/users')
@role_required('admin')
def user_list():
    users = User.query.order_by(User.username).all()
    return render_template('user_list.html', users=users)

@app.route('/users/new', methods=['GET', 'POST'])
@role_required('admin')
def user_new():
    if request.method == 'POST':
        username = request.form['username'].strip()
        if User.query.filter_by(username=username).first():
            flash('Username already exists!', 'danger')
            return redirect(url_for('user_new'))
        
        role = request.form['role']
        staff_id = request.form.get('staff_id')
        
        user = User(
            username=username,
            role=role,
            staff_id=int(staff_id) if staff_id else None
        )
        user.set_password(request.form['password'])
        db.session.add(user)
        db.session.commit()
        flash('User created successfully!', 'success')
        return redirect(url_for('user_list'))
    
    staff_list = Staff.query.filter_by(is_active=True).order_by(Staff.name).all()
    return render_template('user_form.html', user=None, staff_list=staff_list)

@app.route('/users/<int:uid>/edit', methods=['GET', 'POST'])
@role_required('admin')
def user_edit(uid):
    user = User.query.get_or_404(uid)
    if request.method == 'POST':
        user.role = request.form['role']
        staff_id = request.form.get('staff_id')
        user.staff_id = int(staff_id) if staff_id else None
        
        if request.form.get('password'):
            user.set_password(request.form['password'])
            
        db.session.commit()
        flash('User updated successfully!', 'success')
        return redirect(url_for('user_list'))
        
    staff_list = Staff.query.filter_by(is_active=True).order_by(Staff.name).all()
    return render_template('user_form.html', user=user, staff_list=staff_list)

# ==================== MAIN ====================
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)