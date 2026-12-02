# Police-15 HRMS (HR, Leave aur aage chal kar Attendance/Payroll)

Django par bana hua system. Office ke server par chalta hai, **internet ke baghair** bhi poori tarah kaam karta hai (koi CDN ya online font nahi), aur zarurat ho to internet par bhi khola ja sakta hai.

## Abhi kya mojood hai (Phase 1)
- **Employee Record:** personal, service, contact (mobile, alternate, WhatsApp, emergency), photo, mobile number ki history
- **Posting / Transfer:** Police-15 par har aamad aur rawangi alag record. Ek employee kai dafa aa aur ja sakta hai; dates overlap nahi ho saktin
- **Dashboard:** nafri, aamad/rawangi, retirement alerts, adhoore records, rank-wise aur shift-wise strength
- **18 Reports:** Excel export aur Print/PDF ke saath
- **Feature Control:** Super Admin har module, feature aur report on/off kar sakta hai
- **Roles:** Super Admin, Admin, Clerk, Viewer
- **Audit Log:** har tabdeeli ka record (kisne, kab, purani aur nayi value)
- **Backup:** ek command se database aur photos ki zip

## Leave Management (Phase 2)
- **Leave types:** CL (20 din/saal, lapse, max 10 ek dafa, half day), EL (4 din/mahina, carry forward, max 120), Medical (20 din/saal, carry forward, certificate). Yeh Sindh Govt ke aam rules ke default hain. **Leave Settings** mein badlein, ya naye types (Maternity, Ex-Pakistan…) banayein.
- **Leave year:** 1 Jan se 31 Dec. Credits har roz khud lagte hain: saalana quota 1 Jan ko, EL har mahine.
- **Ledger:** har credit, chhutti, lapse aur adjustment ki alag entry. Balance hamesha durust rehta hai aur leave card mein poori history nazar aati hai.
- **Leave entry:** sanction order no., authority, certificate upload. Balance aur had khud check hoti hai. Overlap, posting se bahar ki dates aur do saal par phaili chhutti qabool nahi hoti.
- **Opening balances:** purane employees ka service book wala EL/Medical balance ek dafa darj karein (Leave → Opening balances).
- **Year-end closing:** saal khatam hone ke baad Leave Years → Year-end closing. CL lapse hogi, EL/Medical agle saal jayengi, aur naye saal ke credits lag jayenge.
- **9 leave reports**, dashboard par "Aaj chhutti par", aur employee profile mein Leave tab.

### Online leave approval aur self-service
- **Approval Chain** (Administration → Approval Chain): levels banayein, maslan 1. Shift In-charge, 2. DSP (sirf 5+ din), 3. SP (sirf 15+ din). Har level ke approvers chunein. Koi level na ho to koi bhi Admin approve karega.
- Clerk leave darj karte waqt chun sakta hai: "Approval ke liye bhejein" ya "Seedha darj karein" (jab sanction order pehle se mojood ho).
- Pending darkhwast ke din balance mein **reserve** ho jate hain. Aakhri manzoori par balance kat-ta hai.
- **Official ka apna login:** Users & Roles → New User → role "Employee (Self-service)" → Linked employee chunein. Official login kar ke sirf **My Portal** dekhega: apna balance, chhutti apply/wapas lena, apni duty (agle 14 din) aur haazri.
- **Mahana had (optional):** Leave Settings mein "Ek mahine mein zyada se zyada" (maslan CL 4). Khali = koi had nahi. Feature Control ka "Leave ki mahana had" switch is pabandi ko poori tarah on/off karta hai.

## Duty Roster aur Attendance (Phase 3)
- **Shift ki minimum nafri:** Master Data → Shifts → "Minimum nafri".
- **Rotation patterns:** maslan `M*6, O, E*6, O, N*6, O`. Rotation Assignment mein employees ko pattern aur "cycle shuru" ki tareekh dein (Group A/B/C ke liye mukhtalif).
- **Duty Roster:** mahina chun kar **Roster generate** karein. Kisi khane par click karke shift badlein (haath ki tabdeeli dobara generate par mehfooz rehti hai). Neeche har din har shift ki ginti; minimum se kam ho to laal.
- **Attendance:** har shift ka card (planned, chhutti, haazir, minimum). **Roll call** mein har employee: Present / Late / Absent / Leave / Duty outside. Chhutti wale khud "Leave" hote hain.
- **Reports:** daily summary, monthly register (P/L/A/LV), absentees (3+ din lagataar alert), late comers, attendance %, shift strength vs minimum.

## Pehli dafa setup (server computer par)
```bat
cd G:\Sbr\App\HRMS-FlowERP
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py createsuperuser
```
`createsuperuser` se Super Admin ka username aur password banayein.

## Roz chalana
`start_server.bat` par double-click karein. Screen par address nazar aayega, maslan:
```
This computer : http://127.0.0.1:8000
Office network: http://192.168.1.20:8000
```
Office ke doosre computer Chrome/Edge mein office network wala address kholein.

> Windows Firewall pehli dafa ijazat maange to **Private network** ki ijazat dein.
> Server computer ko har roz on karte hi system chalane ke liye `start_server.bat` ka shortcut `shell:startup` folder mein rakh dein.

## Internet par kholna (optional)
Sab se aasaan aur mehfooz tareeqa **Cloudflare Tunnel** hai. Is mein router mein port kholne ki zarurat nahi aur HTTPS khud mil jata hai.
1. Server par `cloudflared` install karein aur tunnel ko `http://localhost:8000` par point karein.
2. `.env` file banayein (`.env.example` copy karein) aur likhein:
   ```
   CSRF_TRUSTED_ORIGINS=https://aap-ka-address.example.com
   HTTPS=true
   ```
3. Server dobara chalayein.

Internet band ho jaye to bhi office network par system chalta rehta hai.

## Backup
- Fauran backup: `backup_now.bat` (file `backups\` folder mein banegi)
- Roz ka automatic backup: Windows **Task Scheduler** mein roz raat ke liye yeh command lagayein:
  `G:\Sbr\App\HRMS-FlowERP\.venv\Scripts\python.exe G:\Sbr\App\HRMS-FlowERP\manage.py backup`
- Backup ko doosri disk ya USB par rakhne ke liye `.env` mein `BACKUP_DIR=D:\HRMS-Backups` likhein.

Saara data `data\` folder mein hai: `db.sqlite3`, photos aur secret key.

## Naya module kaise judta hai (Leave, Attendance, Payroll)
System plug-in ki tarah bana hai. Naya module ek alag Django app hota hai jo apne `apps.py` ke `ready()` mein khud ko register karta hai:
```python
register_feature("attendance", "Attendance", "module", "...")    # Feature Control mein switch
register_nav("attendance", "Attendance", "attendance_home", icon="clock")
register_dashboard("attendance", attendance_dashboard)             # dashboard tiles
@report("absentees", "Absentee Report", "Attendance", ...)         # reports page par card
```
Phir `config/settings.py` ke `INSTALLED_APPS` mein app ka naam likhein aur `migrate` chalayein. Feature Control mein "Jald aa raha hai" wala switch asal switch ban jayega. Purane code mein koi tabdeeli nahi karni padti.
Har module ka data `employees.Employee` se juda hota hai, is liye ek hi employee record har jagah istemal hota hai.

## Folder structure
```
config/      settings, urls
accounts/    users aur roles
core/        feature switches, registry, audit log, master data (ranks, shifts, units), settings
employees/   employee record, posting/transfer, dashboard, reports
reports/     report engine (filters, Excel, print)
templates/ static/   design (CSS, icons). Sab local hai, internet ki zarurat nahi
```

## Tests
```bat
.venv\Scripts\python manage.py test
```
