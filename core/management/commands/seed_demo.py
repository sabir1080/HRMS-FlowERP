"""
Dummy (demo) data for testing every module.

    python manage.py seed_demo                 # demo employees + postings, leave, roster, attendance, payroll
    python manage.py seed_demo --with-users    # also demo logins (admin / clerk / viewer / employee)
    python manage.py seed_demo --clear         # remove ALL demo data again
    python manage.py seed_demo --reset         # clear, then create fresh

Every demo employee has a CNIC starting with 99999- and a belt no. starting with D-, so the demo
data can be removed later without touching real records. Demo logins are named demo_*.
"""
import random
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import Branch, Designation, Rank, Shift, Unit

DEMO_CNIC_PREFIX = "99999-"
DEMO_USER_PREFIX = "demo_"
DEMO_RUN_MARK = "Demo payroll (seed_demo)"

# name, father, gender, rank short name, branch, designation, shift, blood group, district
PEOPLE = [
    ("Ali Ahmed", "Ahmed Khan", "M", "SI", "Admin Branch", "Incharge", "General", "B+", "Karachi South"),
    ("Nadia Bibi", "Ghulam Rasool", "F", "LPC", "Operation Branch", "Call Operator", "Morning", "O+", "Hyderabad"),
    ("Imran Hussain", "Muhammad Hussain", "M", "Insp", "Operation Branch", "Incharge", "General", "A+", "Karachi East"),
    ("Kashif Mehmood", "Mehmood Ali", "M", "ASI", "Operation Branch", "Supervisor", "Night", "AB+", "Sukkur"),
    ("Sana Fatima", "Abdul Qadir", "F", "LPC", "Operation Branch", "Call Operator", "Evening", "B-", "Larkana"),
    ("Zubair Shah", "Syed Anwar Shah", "M", "PC", "Operation Branch", "Dispatcher", "Night", "O-", "Thatta"),
    ("Asif Ali", "Barkat Ali", "M", "HC", "Reader Branch", "Clerk", "General", "A-", "Karachi West"),
    ("Farhan Qureshi", "Javed Qureshi", "M", "PC", "Reader Branch", "Computer Operator", "General", "B+", "Hyderabad"),
    ("Rashid Khan", "Gul Khan", "M", "SI", "Training Branch", "Incharge", "General", "O+", "Mardan"),
    ("Bilal Akhtar", "Akhtar Hussain", "M", "ASI", "Training Branch", "Deputy Incharge", "General", "A+", "Badin"),
    ("Waqas Ahmed", "Mushtaq Ahmed", "M", "SI", "Deployment Branch", "Incharge", "Morning", "AB-", "Karachi Central"),
    ("Naveed Iqbal", "Iqbal Hussain", "M", "PC", "Deployment Branch", "Patrol Officer", "Evening", "B+", "Nawabshah"),
    ("Shahid Mehmood", "Sultan Mehmood", "M", "DPC", "Deployment Branch", "Driver", "Morning", "O+", "Jacobabad"),
    ("Tariq Jamil", "Jamil Ahmed", "M", "ASI", "Security Branch", "Incharge", "Night", "A+", "Karachi Malir"),
    ("Sajid Ali", "Wazir Ali", "M", "PC", "Security Branch", "Patrol Officer", "Night", "B+", "Dadu"),
    ("Arif Hussain", "Ghulam Hussain", "M", "PC", "Operation Branch", "Wireless Operator", "Morning", "O+", "Mirpurkhas"),
    ("Mumtaz Ali", "Sher Ali", "M", "Staff", "Admin Branch", "Generator Operator", "General", "A+", "Sanghar"),
    ("Javed Iqbal", "Muhammad Iqbal", "M", "Staff", "Admin Branch", "Electrician", "General", "B-", "Karachi Korangi"),
    ("Allah Ditta", "Noor Muhammad", "M", "Staff", "Admin Branch", "Ardali (Orderly)", "General", "O+", "Khairpur"),
    ("Pervaiz Masih", "Yousuf Masih", "M", "Staff", "Admin Branch", "Khakroob (Sweeper)", "General", "AB+", "Karachi South"),
    ("Ghulam Mustafa", "Allah Bux", "M", "Staff", "Admin Branch", "Naib Qasid", "General", "A-", "Shikarpur"),
    ("Abdul Rehman", "Abdul Rauf", "M", "HC", "Admin Branch", "Cook", "General", "B+", "Ghotki"),
    ("Rubina Kausar", "Muhammad Aslam", "F", "LPC", "Operation Branch", "Call Operator", "Night", "A+", "Karachi East"),
    ("Hamid Raza", "Raza Muhammad", "M", "PC", "Operation Branch", "Operator", "Evening", "O-", "Hyderabad"),
]
UNITS = ["PS Saddar", "PS Clifton", "PS Gulshan", "SSU Karachi", "Police Lines Garden", "Traffic Police",
         "CTD Sindh", "SPU", "PS Hyderabad City", "Rapid Response Force"]


class Command(BaseCommand):
    help = "Har module mein testing ke liye dummy data daalta hai (--clear se hata sakte hain)."

    def add_arguments(self, parser):
        parser.add_argument("--clear", action="store_true", help="Sirf demo data hatayein.")
        parser.add_argument("--reset", action="store_true", help="Demo data hata kar naya banayein.")
        parser.add_argument("--with-users", action="store_true",
                            help="Demo logins bhi banayein (demo_admin, demo_clerk, demo_viewer, demo_employee).")
        parser.add_argument("--password", default="Demo@12345", help="Demo logins ka password.")
        parser.add_argument("--seed", type=int, default=15, help="Random seed (har dafa ek jaisa data).")

    # ------------------------------------------------------------------ entry
    def handle(self, *args, **opts):
        from employees.models import Employee

        if opts["clear"] or opts["reset"]:
            self.clear()
            if opts["clear"]:
                return
        if Employee.objects.filter(cnic__startswith=DEMO_CNIC_PREFIX).exists():
            raise CommandError("Demo data pehle se mojood hai. Dobara banane ke liye --reset istemal karein.")

        self.rng = random.Random(opts["seed"])
        self.today = timezone.localdate()
        with transaction.atomic():
            emps = self.create_employees()
            self.create_postings(emps)
            self.change_mobiles(emps)
            self.create_leaves(emps)
            self.create_roster_and_attendance(emps)
            self.create_payroll(emps)
            if opts["with_users"]:
                self.create_users(emps, opts["password"])
        self.stdout.write(self.style.SUCCESS("Demo data ban gaya. Hatane ke liye: python manage.py seed_demo --clear"))

    def say(self, msg):
        self.stdout.write(f"  • {msg}")

    # ------------------------------------------------------------------ clear
    def clear(self):
        from accounts.models import User
        from employees.models import Employee
        from payroll.models import Payslip, PayrollRun

        with transaction.atomic():
            demo = Employee.objects.filter(cnic__startswith=DEMO_CNIC_PREFIX)
            Payslip.objects.filter(employee__in=demo).delete()  # payslip → employee is PROTECT
            PayrollRun.objects.filter(remarks=DEMO_RUN_MARK, payslips__isnull=True).delete()
            users = User.objects.filter(username__startswith=DEMO_USER_PREFIX, is_superuser=False).delete()[0]
            n = demo.count()
            demo.delete()  # postings, leave, ledger, roster, attendance, pay profiles go with it
        self.stdout.write(self.style.WARNING(f"{n} demo employees aur un ka tamam data hata diya"
                                             f"{f' ({users} demo users bhi)' if users else ''}."))

    # ------------------------------------------------------------------ employees
    def _master(self, model, name, **defaults):
        obj = model.objects.filter(name__iexact=name).first()
        return obj or model.objects.create(name=name, **defaults)

    def create_employees(self):
        from employees.models import Employee

        ranks = {r.short_name: r for r in Rank.objects.all() if r.short_name}
        fallback_rank = Rank.objects.order_by("-order").first()
        if fallback_rank is None:
            raise CommandError("Koi rank mojood nahi. Pehle 'python manage.py migrate' chalayein.")
        shifts = {s.name: s for s in Shift.objects.all()}
        rng, today = self.rng, self.today
        emps = []
        for i, (name, father, gender, rank, branch, desig, shift, blood, district) in enumerate(PEOPLE, 1):
            if i <= 2:
                age = 58 if i == 1 else 31        # Ali Ahmed: close to retirement (report testing)
            elif i == 3:
                age = 59                           # retires within months
            else:
                age = rng.randint(22, 55)
            dob = date(today.year - age, rng.randint(1, 12), rng.randint(1, 28))
            if i == 3:
                dob = date(today.year - 60, today.month, 1) + timedelta(days=75)
            joining = date(dob.year + rng.randint(19, 25), rng.randint(1, 12), rng.randint(1, 28))
            joining = min(joining, today - timedelta(days=400))
            first = name.split()[0].lower()
            incomplete = i in (21, 24)  # a couple of half-filled records for the "Incomplete Records" report
            emp = Employee.objects.create(
                name=name, father_name=father, gender=gender,
                cnic=f"{DEMO_CNIC_PREFIX}{i:07d}-{i % 10}",
                date_of_birth=None if incomplete else dob,
                blood_group="" if incomplete else blood,
                domicile=district.split()[0], qualification=rng.choice(["Matric", "Intermediate", "BA", "BSc", "MA"]),
                mobile=f"03{rng.randint(0, 4)}{rng.randint(0, 9)}-{rng.randint(1000000, 9999999)}",
                alternate_mobile="" if i % 3 else f"0333-{rng.randint(1000000, 9999999)}",
                whatsapp="" if i % 2 else f"0300-{rng.randint(1000000, 9999999)}",
                email=f"{first}.demo{i}@example.com" if i % 4 == 0 else "",
                emergency_name="" if incomplete else f"{father} (walid)",
                emergency_relation="" if incomplete else "Father",
                emergency_mobile="" if incomplete else f"0312-{rng.randint(1000000, 9999999)}",
                present_address=f"House {rng.randint(1, 300)}, Block {rng.choice('ABCDEFG')}, {district}",
                permanent_address=f"Mohalla {rng.choice(['Qasimabad', 'Latifabad', 'Gulshan', 'Saddar'])}, {district}",
                belt_no=f"D-{100 + i}", personnel_no=f"P15-DEMO-{i:03d}",
                rank=ranks.get(rank, fallback_rank),
                branch=self._master(Branch, branch, order=100),
                designation=self._master(Designation, desig, order=100),
                date_of_joining=None if incomplete else joining,
                shift=None if incomplete else shifts.get(shift),
                remarks="DEMO record (seed_demo)",
            )
            emps.append(emp)
        self.say(f"{len(emps)} employees (har branch, designation, rank aur shift ke saath)")
        return emps

    # ------------------------------------------------------------------ postings
    def create_postings(self, emps):
        from employees.models import Employee, PostingStint

        rng, today = self.rng, self.today
        units = [self._master(Unit, u, district="Karachi") for u in UNITS]

        def stint(emp, start, end=None, reason="", **kw):
            s = PostingStint(employee=emp, posting_date=start, from_unit=rng.choice(units),
                             posting_order_no=f"OB-{rng.randint(100, 999)}/{start.year}",
                             posting_order_date=start - timedelta(days=rng.randint(1, 7)), **kw)
            if end:
                s.transfer_date, s.transfer_reason = end, reason
                s.to_unit = rng.choice(units)
                s.transfer_order_no = f"TO-{rng.randint(100, 999)}/{end.year}"
                s.transfer_order_date = end - timedelta(days=rng.randint(1, 5))
            s.full_clean()
            s.save()

        transferred = {5: "transfer", 12: "retirement", 15: "suspension"}
        returned = 0
        for i, emp in enumerate(emps, 1):
            if i in transferred:
                start = today - timedelta(days=rng.randint(500, 1500))
                stint(emp, start, today - timedelta(days=rng.randint(20, 120)), transferred[i])
                status = PostingStint.REASON_TO_STATUS.get(transferred[i])
                if status:
                    emp.service_status = status
                    emp.save(update_fields=["service_status"])
                continue
            if i % 5 == 0:  # came back to Police-15 a second time
                old = today - timedelta(days=rng.randint(2200, 3000))
                stint(emp, old, old + timedelta(days=rng.randint(300, 700)), "attachment")
                returned += 1
            long_posting = i in (1, 3, 7, 9)  # > 3 years, for the Long Posting report
            days_ago = rng.randint(1300, 2000) if long_posting else rng.randint(90, 1000)
            stint(emp, today - timedelta(days=days_ago))
        posted = Employee.objects.filter(pk__in=[e.pk for e in emps]).posted().count()
        self.say(f"Postings: {posted} abhi posted, {len(transferred)} transfer/retire/suspend, "
                 f"{returned} dobara posting wale")

    def change_mobiles(self, emps):
        for emp in emps[:4]:
            emp.mobile = f"0345-{self.rng.randint(1000000, 9999999)}"
            emp.save()
        self.say("4 employees ke mobile badle (Mobile history ke liye)")

    # ------------------------------------------------------------------ leave
    def create_leaves(self, emps):
        from employees.models import Employee
        from leaves.models import LeaveApplication, LeaveType
        from leaves.services import ensure_year, save_application, set_opening_balance, submit_application

        today, rng = self.today, self.rng
        year = ensure_year(today.year)
        if not year.is_open:
            self.say(f"{year} band hai, leave data nahi dala")
            return
        types = {t.code: t for t in LeaveType.objects.filter(is_active=True)}
        posted = list(Employee.objects.filter(pk__in=[e.pk for e in emps]).posted()
                      .filter(service_status="active"))
        opening = {"CL": Decimal(20), "EL": Decimal(48), "ML": Decimal(20)}
        for emp in posted:
            for code, days in opening.items():
                if code in types:
                    set_opening_balance(emp, types[code], days, year)

        made = {"approved": 0, "pending": 0, "rejected": 0}
        plans = [("CL", 2, "approved"), ("EL", 5, "approved"), ("ML", 3, "approved"), ("CL", 1, "pending"),
                 ("EL", 4, "pending"), ("CL", 2, "rejected")]
        for n, emp in enumerate(posted):
            code, length, status = plans[n % len(plans)]
            lt = types.get(code)
            if lt is None:
                continue
            if status == "pending":
                start = today + timedelta(days=rng.randint(3, 20))
            else:
                start = today - timedelta(days=rng.randint(15, 200))
            start = max(start, year.start_date)
            end = min(start + timedelta(days=length - 1), year.end_date)
            app = LeaveApplication(employee=emp, leave_type=lt, start_date=start, end_date=end,
                                   reason=rng.choice(["Ghar ka kaam", "Shadi mein shirkat", "Beemari",
                                                      "Bachon ka school", "Gaon jana hai"]),
                                   address_during_leave=emp.present_address[:200])
            try:
                if status == "pending":
                    app.status = LeaveApplication.Status.PENDING
                    app.full_clean()
                    submit_application(app, None)
                else:
                    app.status = LeaveApplication.Status.APPROVED
                    app.order_no = f"LV-{rng.randint(100, 999)}/{today.year}"
                    app.order_date = start - timedelta(days=2)
                    app.sanctioned_by = "SP Police-15"
                    app.full_clean()
                    if status == "rejected":
                        app.status = LeaveApplication.Status.REJECTED
                        app.cancel_reason = "Duty ki zaroorat (demo)"
                    save_application(app)
                made[status] += 1
            except ValidationError as e:
                self.say(f"Chhutti chhor di ({emp.name}): {'; '.join(e.messages)}")
        self.say(f"Leave: opening balances + {made['approved']} approved, {made['pending']} pending, "
                 f"{made['rejected']} rejected")

    # ------------------------------------------------------------------ roster / attendance
    def create_roster_and_attendance(self, emps):
        from attendance.models import AttendanceRecord, EmployeeRotation, RosterEntry, RotationPattern
        from attendance.services import generate_roster
        from employees.models import Employee
        from leaves.models import LeaveApplication

        today, rng = self.today, self.rng
        demo = Employee.objects.filter(pk__in=[e.pk for e in emps])
        pattern = RotationPattern.objects.filter(is_active=True, sequence__icontains="N").first()
        rotated = 0
        if pattern:
            for n, emp in enumerate(demo.posted().filter(shift__name__in=["Morning", "Evening", "Night"])):
                EmployeeRotation.objects.create(employee=emp, pattern=pattern,
                                                anchor_date=today - timedelta(days=7 * (n % 3)))
                rotated += 1
        start, end = today - timedelta(days=14), today + timedelta(days=14)
        created, _ = generate_roster(start, end, employees=demo)

        on_leave = set()
        for a in LeaveApplication.objects.filter(employee__in=demo, status="approved",
                                                 end_date__gte=start, start_date__lte=today):
            d = a.start_date
            while d <= a.end_date:
                on_leave.add((a.employee_id, d))
                d += timedelta(days=1)
        records = []
        for r in RosterEntry.objects.filter(employee__in=demo, date__range=(start, today)).select_related("shift"):
            if (r.employee_id, r.date) in on_leave:
                status = "LV"
            elif r.is_off:
                status = "O"
            else:
                status = rng.choices(["P", "L", "A", "D"], weights=[80, 8, 6, 6])[0]
            time_in = None
            if status in ("P", "L") and r.shift and r.shift.start_time:
                mins = rng.randint(-10, 5) if status == "P" else rng.randint(15, 70)
                base = timezone.datetime.combine(r.date, r.shift.start_time) + timedelta(minutes=mins)
                time_in = base.time()
            records.append(AttendanceRecord(employee_id=r.employee_id, date=r.date, shift=r.shift, status=status,
                                            time_in=time_in, remarks="Demo" if status != "P" else ""))
        AttendanceRecord.objects.bulk_create(records, ignore_conflicts=True)
        self.say(f"Roster: {created} din ({rotated} rotation par) · Haazri: {len(records)} entries (pichhle 2 hafte)")

    # ------------------------------------------------------------------ payroll
    def create_payroll(self, emps):
        from payroll.models import EmployeePay, EmployeePayHead, PayHead, PayrollRun
        from payroll.services import generate, previous_month

        rng = self.rng
        heads = {h.code: h for h in PayHead.objects.all()}
        banks = ["HBL", "UBL", "MCB", "Sindh Bank", "National Bank", "Meezan Bank"]
        for emp in emps:
            bps = emp.effective_bps or 5
            basic = 18000 + bps * 2600 + rng.randint(0, 12) * 500
            pay = EmployeePay.objects.create(
                employee=emp, basic_pay=basic, payment_mode="bank" if rng.random() < 0.85 else "cash",
                bank_name=rng.choice(banks), branch=f"{rng.choice(['Saddar', 'Clifton', 'Gulshan'])} branch",
                account_no=f"PK{rng.randint(10, 99)}DEMO{rng.randint(10**11, 10**12 - 1)}",
                gpf_no=f"GPF-{rng.randint(10000, 99999)}", personal_pay=0 if rng.random() < 0.8 else 1500,
                remarks="Demo pay profile")
            # Employee-wise amounts, so no global pay-head rate is changed.
            amounts = {"HRA": round(basic * 0.45), "CA": 2856 if bps <= 15 else 5000, "MA": 1500,
                       "ARA": round(basic * 0.25), "PRA": 3000 + bps * 100,
                       "GPF": round(basic * 0.08), "BF": 600, "GI": 400 + bps * 20,
                       "IT": 0 if bps < 14 else rng.choice([1500, 2500])}
            for code, amount in amounts.items():
                if code in heads and amount:
                    EmployeePayHead.objects.create(pay=pay, head=heads[code], amount=amount)
        self.say(f"{len(emps)} pay profiles (bank, GPF, allowances/deductions)")

        month = previous_month(self.today)
        if PayrollRun.objects.filter(month=month).exists():
            self.say(f"{month:%B %Y} ka payroll pehle se hai; demo payroll nahi banaya")
            return
        run = PayrollRun.objects.create(month=month, remarks=DEMO_RUN_MARK)
        n = generate(run)
        self.say(f"Payroll {month:%B %Y} (draft): {n} payslips")

    # ------------------------------------------------------------------ users
    def create_users(self, emps, password):
        from accounts.models import User

        by_name = {e.name: e for e in emps}
        specs = [("demo_admin", "admin", "Imran Hussain"), ("demo_clerk", "clerk", "Asif Ali"),
                 ("demo_viewer", "viewer", None), ("demo_employee", "employee", "Nadia Bibi")]
        for username, role, emp_name in specs:
            emp = by_name.get(emp_name)
            user = User.objects.create_user(username, password=password, role=role, employee=emp,
                                            full_name=emp.name if emp else "Demo Viewer",
                                            designation=str(emp.designation) if emp and emp.designation else "")
            self.say(f"Login: {user.username} / {password} ({user.get_role_display()})")
        self.stdout.write(self.style.WARNING("  Yeh demo logins live server par na chhorein: --clear se hata dein."))
