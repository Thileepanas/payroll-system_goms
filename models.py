from datetime import datetime, date
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # admin, hr, employee
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=True)
    is_active_flag = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    staff = db.relationship('Staff', backref='user_account', foreign_keys=[staff_id])

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self):
        return self.is_active_flag


class Party(db.Model):
    __tablename__ = 'parties'
    id = db.Column(db.Integer, primary_key=True)
    party_name = db.Column(db.String(150), nullable=False)
    contact_person = db.Column(db.String(100))
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    gst_no = db.Column(db.String(30))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Staff(db.Model):
    __tablename__ = 'staff'
    id = db.Column(db.Integer, primary_key=True)
    staff_code = db.Column(db.String(30), unique=True, nullable=False)
    name = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    phone = db.Column(db.String(20))
    party_id = db.Column(db.Integer, db.ForeignKey('parties.id'), nullable=False)
    salary_rate = db.Column(db.Numeric(10, 2), nullable=False)
    bill_rate = db.Column(db.Numeric(10, 2), nullable=False)
    join_date = db.Column(db.Date, default=date.today)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    party = db.relationship('Party', backref='staff_members')


class Attendance(db.Model):
    __tablename__ = 'attendance'
    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False)
    party_id = db.Column(db.Integer, db.ForeignKey('parties.id'), nullable=False)
    att_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(5), nullable=False)  # P, A, L, WO, H, HD
    marked_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    staff = db.relationship('Staff', backref='attendance_records')
    party = db.relationship('Party')

    __table_args__ = (db.UniqueConstraint('staff_id', 'att_date', name='uq_staff_date'),)


class Overtime(db.Model):
    __tablename__ = 'overtime'
    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False)
    ot_date = db.Column(db.Date, nullable=False)
    other_site_id = db.Column(db.Integer, db.ForeignKey('parties.id'), nullable=False)
    hours = db.Column(db.Numeric(5, 2), nullable=False)
    ot_salary_rate = db.Column(db.Numeric(10, 2), nullable=False)
    ot_bill_rate = db.Column(db.Numeric(10, 2), nullable=False)
    remarks = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    staff = db.relationship('Staff', backref='overtime_records')
    other_site = db.relationship('Party')


class Leave(db.Model):
    __tablename__ = 'leaves'
    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False)
    from_date = db.Column(db.Date, nullable=False)
    to_date = db.Column(db.Date, nullable=False)
    leave_type = db.Column(db.String(30), nullable=False)
    reason = db.Column(db.Text)
    status = db.Column(db.String(20), default='pending')  # pending, approved, rejected
    approved_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    staff = db.relationship('Staff', backref='leave_records')


class Invoice(db.Model):
    __tablename__ = 'invoices'
    id = db.Column(db.Integer, primary_key=True)
    invoice_no = db.Column(db.String(50), unique=True, nullable=False)
    party_id = db.Column(db.Integer, db.ForeignKey('parties.id'), nullable=False)
    month = db.Column(db.Integer, nullable=False)
    year = db.Column(db.Integer, nullable=False)
    total_amount = db.Column(db.Numeric(12, 2), default=0)
    paid_amount = db.Column(db.Numeric(12, 2), default=0)
    status = db.Column(db.String(20), default='unpaid')  # unpaid, partial, paid
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    party = db.relationship('Party', backref='invoices')
    items = db.relationship('InvoiceItem', backref='invoice', cascade='all, delete-orphan')


class InvoiceItem(db.Model):
    __tablename__ = 'invoice_items'
    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey('invoices.id'), nullable=False)
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False)
    days = db.Column(db.Numeric(5, 2), nullable=False)
    rate = db.Column(db.Numeric(10, 2), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)

    staff = db.relationship('Staff')


class Payslip(db.Model):
    __tablename__ = 'payslips'
    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False)
    month = db.Column(db.Integer, nullable=False)
    year = db.Column(db.Integer, nullable=False)
    month_days = db.Column(db.Integer, nullable=False)
    payout_days = db.Column(db.Numeric(5, 2), nullable=False)
    fixed_gross = db.Column(db.Numeric(12, 2), nullable=False)
    basic = db.Column(db.Numeric(12, 2), nullable=False)
    hra = db.Column(db.Numeric(12, 2), nullable=False)
    conveyance = db.Column(db.Numeric(12, 2), nullable=False)
    medical = db.Column(db.Numeric(12, 2), nullable=False)
    special = db.Column(db.Numeric(12, 2), nullable=False)
    earned_basic = db.Column(db.Numeric(12, 2), nullable=False)
    earned_hra = db.Column(db.Numeric(12, 2), nullable=False)
    earned_conveyance = db.Column(db.Numeric(12, 2), nullable=False)
    earned_medical = db.Column(db.Numeric(12, 2), nullable=False)
    earned_special = db.Column(db.Numeric(12, 2), nullable=False)
    ot_amount = db.Column(db.Numeric(12, 2), default=0)
    epf = db.Column(db.Numeric(12, 2), default=0)
    esi = db.Column(db.Numeric(12, 2), default=0)
    pt = db.Column(db.Numeric(12, 2), default=0)
    tds = db.Column(db.Numeric(12, 2), default=0)
    total_deduction = db.Column(db.Numeric(12, 2), default=0)
    gross_earned = db.Column(db.Numeric(12, 2), default=0)
    net_salary = db.Column(db.Numeric(12, 2), default=0)
    other_payment = db.Column(db.Numeric(12, 2), default=0)
    status = db.Column(db.String(20), default='pending')  # pending, paid
    generated_at = db.Column(db.DateTime, default=datetime.utcnow)

    staff = db.relationship('Staff', backref='payslips')

    __table_args__ = (db.UniqueConstraint('staff_id', 'month', 'year', name='uq_staff_month_year'),)


class Vendor(db.Model):
    __tablename__ = 'vendors'
    id = db.Column(db.Integer, primary_key=True)
    vendor_name = db.Column(db.String(150), nullable=False)
    contact_person = db.Column(db.String(100))
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    gst_no = db.Column(db.String(30))
    category = db.Column(db.String(50))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Purchase(db.Model):
    __tablename__ = 'purchases'
    id = db.Column(db.Integer, primary_key=True)
    vendor_id = db.Column(db.Integer, db.ForeignKey('vendors.id'), nullable=False)
    party_id = db.Column(db.Integer, db.ForeignKey('parties.id'), nullable=False)
    bill_no = db.Column(db.String(50))
    bill_date = db.Column(db.Date, nullable=False)
    item_description = db.Column(db.Text)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    paid_amount = db.Column(db.Numeric(12, 2), default=0)
    status = db.Column(db.String(20), default='unpaid')
    bill_file = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    vendor = db.relationship('Vendor', backref='purchases')
    party = db.relationship('Party', backref='purchases')


class Document(db.Model):
    __tablename__ = 'documents'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(50))
    file_path = db.Column(db.String(255), nullable=False)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)


class Setting(db.Model):
    __tablename__ = 'settings'
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(50), unique=True, nullable=False)
    value = db.Column(db.String(255), nullable=False)