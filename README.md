# Police-15, Calling Center, Airport, Karachi

**HRMS** (HR, Leave, Attendance aur Payroll)

Django par bana hua system. Office ke server par chalta hai, **internet ke baghair** bhi poori tarah kaam karta hai (koi CDN ya online font nahi), aur zarurat ho to internet par bhi khola ja sakta hai.

## Abhi kya mojood hai (Phase 1)
- **Employee Record:** personal, service, contact (mobile, alternate, WhatsApp, emergency), photo, mobile number ki history
- **Posting / Transfer:** Police-15, Calling Center par har aamad aur rawangi alag record. Ek employee kai dafa aa aur ja sakta hai; dates overlap nahi ho saktin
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

## Payroll (Phase 4)
- **Pehli dafa on karein:** purane system mein Payroll "Jald aa raha hai" tha. `migrate` ke baad Feature Control mein **Payroll** ka switch on karein.
- **Pay Scales (BPS):** Administration → Pay Scales. Latest Revised Pay Scales notification se har BPS ka minimum, increment aur maximum darj karein.
- **Pay Heads:** Administration → Pay Heads. HRA, Conveyance, Medical, Adhoc Relief, Police Risk, GPF, Benevolent Fund, Group Insurance, Income Tax pehle se bane hain magar **raqam 0** hai. Notification ke mutabiq raqam ya basic ka % likhein. Har head ko BPS range (maslan sirf 1-15) par mehdood kar sakte hain.
- **Pay Profiles:** har employee ki basic pay, personal pay, bank/account, GPF no. Kisi head ki employee-wise raqam (maslan Income Tax) ya "Lagu nahi" bhi yahin.
- **Mahana payroll:** Payroll → mahina chunein → "Payroll banayein". Posted dinon ke hisaab se hissa-wari tankhwah (beech mahine aamad/rawangi), bila tankhwah chhutti (LWP/EOL codes) aur optional ghair-haazri ki katauti khud lagti hai. Draft mein arrears/recovery ki ek-martaba entry dal sakte hain; dobara generate par woh mehfooz rehti hai.
- **Finalize:** sirf Admin. Finalize ke baad payslips lock ho jati hain aur official ko **My Portal** mein apni payslip nazar aati hai. Super Admin zarurat par reopen kar sakta hai.
- **Annual increment:** Pay Profiles → Annual increment (aam taur par 1 December). Scale ke maximum tak ek increment lagta hai.
- **Reports:** Salary sheet, Bank advice, Head-wise summary, Annual salary register, Month-to-month change, Adhoore pay profiles. Salary sheet Excel aur print bhi.
- **Privacy:** tankhwah sirf Super Admin, Admin aur Clerk dekh sakte hain. Viewer ko payroll nazar nahi aata.

## Aam sahuliyat
- **Light / Dark mode:** upar wale bar mein chaand/suraj ka button (login page par bhi). Pasand isi computer par yaad rehti hai. Print aur PDF hamesha light (safed) mein niklte hain.
- **Print footer:** har print/PDF aur payslip ke aakhir mein ***HRMS-FlowERP*** - powered by: TechFlowMinds.com w.a: 0345 323 1545
- **Delete ya Inactive:** Leave types, Pay heads aur Users ab hataye ja sakte hain. Jis cheez ka purana record ho (chhutti, payslip, login), woh delete nahi hoti balke Inactive/Disabled ho jati hai, aur Edit karke "Active" tick karne se wapas aa jati hai.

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

## Sirf office network (hifazat)
Yeh police ka data hai, is liye system **sirf office ke network** par chalta hai. Poori aasan hidayat: **[OFFICE_SETUP.md](OFFICE_SETUP.md)**.
- **Network lock:** software sirf office network (private address: `192.168.x.x`, `10.x.x.x`, `172.16-31.x.x`) ke computers ko jawab deta hai. Bahar se aane wale ko "Access denied" milta hai. Apna network aur tang karna ho to `.env` mein `ALLOWED_NETWORKS=192.168.1.0/24`.
- **Firewall:** `firewall_setup.bat` (Run as administrator) port 8000 sirf office network ke liye kholta hai.
- **Login lock:** 5 dafa ghalat password par woh username 15 minute ke liye band.
- **Auto logout:** 30 minute koi kaam na ho to khud logout.
- **Internet par na kholein:** router mein port forwarding, Cloudflare Tunnel, ngrok, AnyDesk/TeamViewer server par na lagayein.

## Cloud demo (sirf farzi data)
`render.yaml` sirf client ko **demo** dikhane ke liye hai. Is par **kabhi asal data na dalein.** Web service free plan par chalti hai aur database Neon par hai.
- Render service ke **Environment** mein `DATABASE_URL` = Neon ka connection string (`postgresql://...?sslmode=require`).
- `ADMIN_USERNAME` / `ADMIN_PASSWORD`: pehla Super Admin khud ban jata hai, agar pehle se koi na ho.
- Free plan: 15 minute koi na aaye to service so jati hai (pehli dafa khulne mein ~1 minute). Photos aur certificates har deploy par mit jate hain, kyunke free plan mein disk nahi hoti.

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
leaves/      leave types, ledger, approvals
attendance/  duty roster, roll call
payroll/     pay scales, pay heads, payroll runs, payslips
reports/     report engine (filters, Excel, print)
templates/ static/   design (CSS, icons). Sab local hai, internet ki zarurat nahi
```

## Tests
```bat
.venv\Scripts\python manage.py test
```
