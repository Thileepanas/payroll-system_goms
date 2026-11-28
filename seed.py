# seed.py
from app import app
from models import db, User, Setting, Party, Staff, Vendor
from config import Config
from decimal import Decimal
from datetime import date

def seed_data():
    with app.app_context():
        print("🔄 Database tables creating...")
        db.create_all()

        # 1. Create Default Users (Admin, HR, Employee)
        print("👤 Creating users...")
        users_to_create = [
            {"username": "admin", "password": "admin123", "role": "admin", "staff_id": None},
            {"username": "hr", "password": "hr123", "role": "hr", "staff_id": None},
            {"username": "employee", "password": "emp123", "role": "employee", "staff_id": None}
        ]

        for u_data in users_to_create:
            if not User.query.filter_by(username=u_data["username"]).first():
                user = User(
                    username=u_data["username"],
                    role=u_data["role"],
                    staff_id=u_data["staff_id"]
                )
                user.set_password(u_data["password"])
                db.session.add(user)
                print(f"   ✅ User created: {u_data['username']} / {u_data['password']}")
            else:
                print(f"   ⏩ User already exists: {u_data['username']}")

        # 2. Create Default Salary Settings
        print("⚙️ Creating default settings...")
        default_settings = {
            'basic_pct': str(Config.DEFAULT_BASIC_PCT),
            'hra_pct': str(Config.DEFAULT_HRA_PCT),
            'conveyance_pct': str(Config.DEFAULT_CONVEYANCE_PCT),
            'medical_pct': str(Config.DEFAULT_MEDICAL_PCT),
            'special_pct': str(Config.DEFAULT_SPECIAL_PCT)
        }

        for key, value in default_settings.items():
            if not Setting.query.filter_by(key=key).first():
                db.session.add(Setting(key=key, value=value))
                print(f"   ✅ Setting added: {key} = {value}%")

        # 3. Create Sample Data (Party, Vendor, Staff)
        print("📦 Creating sample data...")
        
        # Sample Party
        party = Party.query.filter_by(party_name="ABC Constructions").first()
        if not party:
            party = Party(
                party_name="ABC Constructions",
                contact_person="Mr. Ramesh",
                phone="9876543210",
                address="Guindy, Chennai - 600032",
                gst_no="33ABCDE1234F1Z5",
                is_active=True
            )
            db.session.add(party)
            db.session.commit() # Commit to get party.id
            print("   ✅ Sample Party created: ABC Constructions")

        # Sample Vendor
        vendor = Vendor.query.filter_by(vendor_name="XYZ Hardware").first()
        if not vendor:
            vendor = Vendor(
                vendor_name="XYZ Hardware",
                contact_person="Mr. Suresh",
                phone="9123456780",
                address="Parrys, Chennai - 600001",
                gst_no="33XYZAB5678G1Z2",
                category="Materials",
                is_active=True
            )
            db.session.add(vendor)
            print("   ✅ Sample Vendor created: XYZ Hardware")

        # Sample Staff (Linked to Party)
        if party:
            staff = Staff.query.filter_by(staff_code="EMP001").first()
            if not staff:
                staff = Staff(
                    staff_code="EMP001",
                    name="Karthik Raja",
                    category="Electrician",
                    phone="9988776655",
                    party_id=party.id,
                    salary_rate=Decimal("800.00"), # Per day
                    bill_rate=Decimal("1000.00"),  # Per day
                    join_date=date(2024, 1, 1),
                    is_active=True
                )
                db.session.add(staff)
                print("   ✅ Sample Staff created: Karthik Raja (EMP001)")

                # Link the employee user to this staff
                emp_user = User.query.filter_by(username="employee").first()
                if emp_user:
                    emp_user.staff_id = staff.id
                    print("   🔗 Employee user linked to Staff EMP001")

        # Commit all changes
        db.session.commit()
        print("🎉 Database seeding completed successfully!")

if __name__ == '__main__':
    seed_data()