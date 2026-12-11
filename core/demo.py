"""Test (demo) data, loaded and removed from Backup & Update.

Lets the office try every screen before real data goes in. Every demo record can be found again:
employees have a CNIC starting with 00000-, users a username starting with demo_, the rotation
pattern a name starting with "Demo". Removing deletes exactly those (and the leave, attendance,
roster and payroll records that belong to them), nothing else.
"""
import random
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

DEMO_CNIC_PREFIX = "00000-"
DEMO_USER_PREFIX = "demo_"
DEMO_PASSWORD = "Demo-1234"
DEMO_PATTERN = "Demo: 3-shift rotation"
DEMO_UNITS = ["East Zone", "West Zone", "South Zone", "PS Saddar", "PS Airport", "SSU Karachi", "Traffic HQ",
              "Police Lines"]

MEN = ["Muhammad Asif", "Imran Ali", "Zahid Hussain", "Naveed Ahmed", "Kashif Raza", "Shahid Iqbal", "Tariq Mehmood",
       "Faisal Khan", "Adnan Shah", "Rashid Mehmood", "Sajid Ali", "Waqar Ahmed", "Nadeem Abbas", "Bilal Akhtar",
       "Usman Ghani", "Asad Ullah", "Kamran Haider", "Junaid Iqbal", "Arif Hussain", "Saleem Akhtar", "Babar Ali",
       "Fahad Mustafa", "Irfan Qureshi", "Zeeshan Haider", "Hamid Raza", "Shakeel Ahmed", "Ghulam Murtaza",
       "Mushtaq Ahmed", "Sarfraz Khan", "Aamir Sohail", "Javed Iqbal", "Owais Raza"]
WOMEN = ["Sana Bibi", "Rubina Kousar", "Nasreen Akhtar", "Fozia Parveen", "Shazia Naz", "Saima Khatoon"]
FATHERS = ["Abdul Ghafoor", "Muhammad Hanif", "Ghulam Rasool", "Abdul Majeed", "Noor Muhammad", "Allah Ditta",
           "Muhammad Siddique", "Abdul Rasheed", "Fazal Din", "Muhammad Akram"]
DISTRICTS = ["Karachi East", "Karachi South", "Hyderabad", "Larkana", "Sukkur", "Thatta", "Badin", "Malir"]
BLOOD = ["A+", "B+", "O+", "AB+", "A-", "B-", "O-"]
BASIC = {17: 75000, 16: 62000, 14: 48000, 11: 38000, 9: 33000, 7: 30000, None: 28000}


def _names(base):
    """Unique names: the list first, then the same names with a number."""
    yield from base
    n = 2
    while True:
        for name in base:
            yield f"{name} {n}"
        n += 1


def demo_employees():
    from employees.models import Employee

    return Employee.objects.filter(cnic__startswith=DEMO_CNIC_PREFIX)


def is_loaded() -> bool:
    return demo_employees().exists()


def can_load() -> bool:
    """Only into an empty system, so test and real records never mix."""
    from employees.models import Employee

    return not Employee.objects.exists()


@transaction.atomic
def load(user=None) -> dict:
    from accounts.models import User
    from attendance import services as att
    from attendance.models import AttendanceRecord, EmployeeRotation, RotationPattern
    from core.models import Branch, Rank, Shift, Unit, WorkNature
    from employees.models import Employee, PostingStint
    from leaves import services as lsvc
    from leaves.models import LeaveApplication, LeaveType
    from payroll import services as psvc
    from payroll.models import EmployeePay, PayrollRun

    if not can_load():
        raise ValueError("Test data sirf khali system mein dala ja sakta hai (abhi employees mojood hain).")
    rnd = random.Random(15)
    today = timezone.localdate()
    rank = {r.short_name: r for r in Rank.objects.all()}
    shift = {s.code: s for s in Shift.objects.all()}
    branch = {b.name: b for b in Branch.objects.all()}
    work = {w.name: w for w in WorkNature.objects.all()}
    units = [Unit.objects.get_or_create(name=n)[0] for n in DEMO_UNITS]
    men, women = _names(MEN), _names(WOMEN)
    seq = iter(range(1, 1000))

    def person(rk, br, wk, sh, female=False, joined=None, age=None, missing=False):
        n = next(seq)
        dob_age = age or rnd.randint(24, 52)
        dob = date(today.year - dob_age, rnd.randint(1, 12), rnd.randint(1, 28))
        if age:   # 60th birthday about four months from today
            soon = today + timedelta(days=120)
            dob = soon.replace(year=soon.year - 60, day=1)
        e = Employee.objects.create(
            name=next(women) if female else next(men), father_name=rnd.choice(FATHERS),
            cnic=f"{DEMO_CNIC_PREFIX}{1000000 + n:07d}-{n % 10}", gender="F" if female else "M",
            date_of_birth=None if missing else dob, blood_group="" if missing else rnd.choice(BLOOD),
            domicile=rnd.choice(DISTRICTS), qualification=rnd.choice(["Matric", "Intermediate", "BA", "MA"]),
            mobile="" if missing else f"03{rnd.randint(0, 4)}{rnd.randint(0, 9)}-{rnd.randint(1000000, 9999999)}",
            alternate_mobile="" if missing or n % 3 else f"021-{rnd.randint(30000000, 39999999)}",
            belt_no="" if missing else f"{4100 + n}",
            rank=rank[rk], branch=branch.get(br), work_nature=work.get(wk), shift=shift.get(sh),
            date_of_joining=date(today.year - rnd.randint(2, max(3, dob_age - 20)), rnd.randint(1, 12), 1),
            emergency_name="" if missing else rnd.choice(FATHERS), emergency_relation="Walid",
        )
        PostingStint.objects.create(employee=e, posting_date=joined or today - timedelta(days=rnd.randint(200, 1500)),
                                    from_unit=rnd.choice(units), posting_order_no=f"OB-{rnd.randint(100, 999)}")
        return e

    people = []
    # DSP Office: DSP, two orderlies, a clerk
    people.append(person("DSP", "DSP Office", "Supervisor", "G", age=50))
    people += [person("PC", "DSP Office", "Orderly", "G") for _ in range(2)]
    people.append(person("Staff", "Office / Admin", "Office / Clerical", "G"))
    # Calling Center
    people.append(person("Insp", "Calling Center", "Supervisor", "G", age=59))          # retires soon
    people += [person("SI", "Calling Center", "Supervisor", s) for s in "MEN"]
    people += [person("ASI", "Calling Center", "Supervisor", s) for s in "MEN"]
    call_takers = [person("HC", "Calling Center", "Call Taker", s) for s in "MENM"]
    call_takers += [person("PC", "Calling Center", "Call Taker", "M", missing=(i == 2)) for i in range(9)]
    ladies = [person("LPC", "Calling Center", "Call Taker", s, female=True) for s in "MEME"]
    people += call_takers + ladies
    people.append(person("PC", "Calling Center", "Computer Operator", "G"))
    # Dispatch
    people += [person(rk, "Dispatch", "Dispatcher", s) for rk, s in (("HC", "M"), ("PC", "E"), ("PC", "N"), ("PC", "M"))]
    people += [person("DPC", "Dispatch", "Driver", s) for s in "MN"]
    # Transferred out last month, and one who came back
    gone = [person("PC", "Calling Center", "Call Taker", "E"), person("HC", "Dispatch", "Dispatcher", "N")]
    for g in gone:
        st = g.stints.get()
        st.transfer_date = (today.replace(day=1) - timedelta(days=rnd.randint(3, 20)))
        st.transfer_reason, st.to_unit = "transfer", rnd.choice(units)
        st.save()
    back = call_takers[0]
    first = back.stints.get()
    first.posting_date = today - timedelta(days=1400)
    first.transfer_date = today - timedelta(days=700)
    first.transfer_reason, first.to_unit = "transfer", units[0]
    first.save()
    PostingStint.objects.create(employee=back, posting_date=today - timedelta(days=400), from_unit=units[0])

    # Rotation for the Calling Center PCs (three groups a week apart) and a roster for this month and next week
    pattern = RotationPattern.objects.create(name=DEMO_PATTERN, sequence="M*6, O, E*6, O, N*6, O",
                                             description="Test data: hafta Morning, hafta Evening, hafta Night")
    pcs = [e for e in call_takers if e.rank.short_name == "PC"]
    for i, e in enumerate(pcs):
        EmployeeRotation.objects.create(employee=e, pattern=pattern, anchor_date=today - timedelta(days=(i % 3) * 7))
    month_start = today.replace(day=1)
    att.generate_roster(month_start, today + timedelta(days=13), employees=demo_employees())

    # Leave: this year's credits, then a mix of leaves
    year = lsvc.ensure_year(today.year)
    lsvc.run_credits(year)
    lt = {t.code: t for t in LeaveType.objects.all()}
    posted = [e for e in people if e.stints.filter(transfer_date__isnull=True).exists()]

    def leave(e, code, start, days, **kw):
        if code not in lt:
            return None
        end = start + timedelta(days=days - 1)
        year_end = date(today.year, 12, 31)
        if end > year_end:                       # keep the whole leave inside this leave year
            start, end = start - (end - year_end), year_end
        if start.year != today.year:
            return None
        app = LeaveApplication(employee=e, leave_type=lt[code], start_date=start, end_date=end,
                               reason=kw.pop("reason", "Ghar ka kaam"), sanctioned_by="DSP Police-15",
                               order_no=f"L-{rnd.randint(100, 999)}", **kw)
        try:
            app.full_clean()
        except Exception:
            return None
        return lsvc.save_application(app)

    for e in rnd.sample(posted, 14):
        leave(e, "CL", today - timedelta(days=rnd.randint(20, 300)), rnd.randint(1, 3))
    for e in rnd.sample(posted, 4):
        leave(e, "EL", today - timedelta(days=rnd.randint(40, 250)), rnd.randint(5, 12), reason="Gaon jana")
    leave(posted[5], "ML", today - timedelta(days=30), 4, reason="Bukhar")              # certificate missing
    leave(posted[6], "CL", today - timedelta(days=1), 3, reason="Shaadi")              # on leave today
    leave(ladies[1], "MAT", today - timedelta(days=100), 90, reason="Maternity")
    leave(pcs[3], "PAT", today - timedelta(days=15), 7, reason="Bachche ki paidaish")
    pend = LeaveApplication(employee=pcs[4], leave_type=lt["CL"], start_date=today + timedelta(days=3),
                            end_date=today + timedelta(days=4), reason="Rishtedar ki wafat")
    try:
        pend.full_clean()
        lsvc.submit_application(pend, user)
    except Exception:
        pass

    # Attendance for the last 7 days
    for back_days in range(7, 0, -1):
        d = today - timedelta(days=back_days)
        for r in att.day_plan(d):
            if r["off"]:
                status = "O"
            elif r["leave"]:
                status = "LV"
            else:
                status = rnd.choices(["P", "L", "A", "D"], weights=[85, 7, 5, 3])[0]
            AttendanceRecord.objects.create(employee=r["emp"], date=d, shift=r["shift"], status=status,
                                            marked_by=user)

    # Pay profiles and last month's payroll (draft)
    for e in people:
        EmployeePay.objects.create(employee=e, basic_pay=BASIC.get(e.effective_bps, 30000), payment_mode="cash")
    last = (month_start - timedelta(days=1)).replace(day=1)
    run, _ = PayrollRun.objects.get_or_create(month=last)
    if not run.is_final:
        psvc.generate(run)

    # Logins to try each role
    logins = []
    for role, uname, emp in (("clerk", "demo_clerk", None), ("viewer", "demo_viewer", None),
                             ("admin", "demo_officer", people[0]), ("employee", "demo_employee", pcs[1])):
        User.objects.create_user(uname, password=DEMO_PASSWORD, role=role, employee=emp,
                                 full_name=f"Test {role.title()}")
        logins.append((uname, role))
    return {"employees": demo_employees().count(), "logins": logins, "password": DEMO_PASSWORD}


@transaction.atomic
def remove() -> int:
    from accounts.models import User
    from attendance.models import RotationPattern
    from core.models import Unit
    from leaves.models import LeaveApplication
    from payroll.models import PayrollRun, Payslip

    emps = demo_employees()
    n = emps.count()
    LeaveApplication.objects.filter(employee__in=emps).delete()
    Payslip.objects.filter(employee__in=emps).delete()
    PayrollRun.objects.filter(payslips__isnull=True, status=PayrollRun.Status.DRAFT).delete()
    User.objects.filter(username__startswith=DEMO_USER_PREFIX).delete()
    User.objects.filter(employee__in=emps).update(employee=None)
    emps.delete()
    RotationPattern.objects.filter(name__startswith="Demo", assignments__isnull=True).delete()
    for u in Unit.objects.filter(name__in=DEMO_UNITS):
        if not u.sent_stints.exists() and not u.received_stints.exists():
            u.delete()
    return n
