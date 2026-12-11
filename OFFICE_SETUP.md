# HRMS: install aur update (aasan hidayat)

## Do computer, do kaam

| | **Development computer** (aap ka) | **Production computer** (daftar ka) |
|---|---|---|
| Kaam | Naya kaam banana aur test karna | Asal kaam aur asal data |
| Data | Sirf farzi (test) data | Asal employees ka data |
| Kaun kholega | Sirf aap | Sirf woh computer, kisi aur computer se nahi khulta |

**Standalone:** software sirf usi computer par khulta hai jahan install hai. Network ke doosre computer, internet ya koi aur jagah se isay **koi nahi khol sakta**. Is liye firewall ya network ki koi setting nahi karni padti.

Naya code development computer se production computer tak **USB** se jata hai. Asal data kabhi production computer se bahar nahi aata.

---

## Hissa 1: Production computer par pehli dafa install

### Qadam 1: Development computer par zip banayein
1. HRMS folder mein **`make_release.bat`** par double-click karein.
2. Folder mein `HRMS-update-....zip` naam ki file ban jayegi. Isay **USB** mein copy karein.

### Qadam 2: Production computer par Python install karein (sirf ek dafa)
1. **python.org/downloads** se **Python 3.12** download karein.
2. Installer chalayein. **Sab se neeche "Add python.exe to PATH" par tick zaroor lagayein.**
3. "Install Now" dabayein.

> Is qadam aur Qadam 4 ke liye **sirf pehli dafa** internet chahiye. Iske baad software internet ke baghair chalta hai.

### Qadam 3: Software ka folder banayein
1. Production computer par ek folder banayein, maslan `D:\HRMS`.
2. USB se zip file is folder mein copy karein.
3. Zip par Right-click karein, **"Extract All..."** chunein, jagah `D:\HRMS` rakhein aur **Extract** dabayein.

### Qadam 4: Pehli dafa chalayein
1. **`start_server.bat`** par double-click karein. Pehli dafa yeh zaroori cheezen khud install karega, is mein kuch minute lagte hain.
2. Browser khud khul jayega. Ab kaali window band kar dein.

### Qadam 5: Super Admin banayein (sirf ek dafa)
1. **`create_admin.bat`** par double-click karein.
2. Username likhein, maslan `admin`.
3. Mazboot password do dafa likhein. Password likhte waqt screen par kuch nazar nahi aata, yeh theek hai.
4. Yeh password kagaz par likh kar mehfooz jagah rakhein.

### Qadam 6: Desktop par shortcut banayein (sirf ek dafa)
1. **`make_shortcut.bat`** par double-click karein.
2. Desktop par **HRMS** ka icon ban jayega.

---

## Hissa 2: Roz ka istemal (production computer)
1. Desktop par **HRMS** icon par double-click karein.
2. Browser khud khul jayega. Login karein.
3. Neeche taskbar par ek **kaali window** chhoti (minimize) ho kar chalti rahegi. **Isay band na karein.** Band karne se HRMS ruk jata hai.
4. Agar browser band ho jaye to HRMS icon dobara dabayein. Software pehle se chal raha hoga to sirf browser khul jayega.

---

## Hissa 3: Naya update lagana (development computer se production computer)
1. **Development computer:** apna kaam GitHub par commit karein, phir **`make_release.bat`** chalayein. Nayi zip USB mein copy karein.
2. **Production computer:** zip ko `D:\HRMS` folder mein rakhein. Isay khud **extract na karein**.
3. HRMS ki **kaali window band** karein.
4. **`install_update.bat`** par double-click karein. Yeh khud yeh kaam karega:
   - pehle **backup** banayega (`backups` folder mein),
   - phir naya code lagayega,
   - phir database update karega.
5. "Update mukammal" likha aa jaye to Desktop ka HRMS icon chalayein.

> Update mein asal data (`data` folder) aur settings (`.env`) ko haath nahi lagta. Agar update ke dauraan koi masla ho to purana data `backups` folder mein mehfooz hota hai.

---

## Hissa 4: Development computer
- Yahan bhi software standalone chalta hai, lekin is ka data production se **bilkul alag** hai. Yahan sirf farzi naam aur farzi data dalein.
- Production ka `data` folder ya backup **kabhi** development computer par copy na karein.

---

## Hifazat ✅
- **5 dafa ghalat password** dalne par woh account 15 minute ke liye band ho jata hai.
- **30 minute** koi kaam na ho to user khud logout ho jata hai.
- Har tabdeeli **Audit Log** mein likhi jati hai: kisne, kab aur kya badla.

### Production computer ke liye
1. **Backup:** hafte mein kam az kam ek dafa `backup_now.bat` chalayein. Is se `backups` folder mein file banegi. Isay ek **USB** mein copy karke band almari mein rakhein.
2. **BitLocker:** production computer ki drive aur backup wali USB par BitLocker on karein. Agar computer ya USB chori ho jaye to data parha nahi ja sakega.
   - File Explorer mein drive par Right-click karein, phir **"Turn on BitLocker"** chunein.
   - Jo **Recovery Key** mile, usay print karke band almari mein rakhein. Is ke baghair data wapas nahi milega.
3. Windows account par **mazboot password** rakhein, aur uthte waqt `Windows + L` daba kar screen lock karein.
4. Har shakhs ka **apna login** ho. Password share na karein.

### Yeh kaam KABHI na karein ❌
- Production computer par **AnyDesk, TeamViewer ya Remote Desktop** na lagayein.
- Asal data **cloud (Render ya Neon)** par kabhi na dalein. Cloud wala sirf demo ke liye hai.
- `data` folder ya backup kisi ko copy karke na dein, aur na email ya WhatsApp par bhejein.

---

## Agar baad mein kai computers se chalana ho (network mode)
Abhi iski zarurat nahi. Agar kabhi doosre computers se bhi kholna ho, ya officials ko apna login (My Portal) dena ho:
1. Production computer ke HRMS folder mein `.env` file mein likhein: `SERVER_MODE=network`
2. `ALLOWED_NETWORKS` mein sirf apne office ka hissa likhein, maslan `ALLOWED_NETWORKS=127.0.0.1/32,192.168.1.0/24`
3. `firewall_setup.bat` ko **Run as administrator** se chalayein, aur computer ko fixed IP dilwayein.

Yeh karne se pehle TechFlow Minds se mashwara kar lein.

---

**Madad chahiye?** TechFlow Minds: WhatsApp **0345 323 1545** · techflowminds@gmail.com · techflowminds.com
