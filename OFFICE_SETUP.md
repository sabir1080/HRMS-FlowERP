# HRMS: install, istemal aur update (aasan hidayat)

Koi `.bat` file chalane ki zarurat nahi. Pehli dafa ek **Setup** file chalti hai, baqi sab kaam HRMS ke andar **buttons** se hota hai.

## Do computer, do kaam

| | **Development computer** (aap ka) | **Production computer** (daftar ka) |
|---|---|---|
| Kaam | Naya kaam banana aur test karna | Asal kaam aur asal data |
| Data | Sirf farzi (test) data | Asal employees ka data |
| Kaun kholega | Sirf aap | Sirf woh computer |

HRMS **sirf usi computer par khulta hai jahan install hai**. Agar kisi aur computer (maslan Incharge sahib) ko ijazat deni ho to neeche "Doosre computer se HRMS kholna" dekhein. Internet se HRMS kabhi nahi khulta.

---

## Files kahan se milengi
Har nayi tabdeeli ke baad GitHub par khud ek naya **Release** banta hai, jis mein do files hoti hain:

| File | Kab chahiye |
|---|---|
| **HRMS-Setup-....exe** | Pehli dafa install karne ke liye |
| **HRMS-update-....zip** | Pehle se lage HRMS ko naya karne ke liye |

Yeh dono files development computer par GitHub ke **Releases** page se download karein aur USB mein daal lein.

---

## Pehli dafa install (production computer)
1. USB lagayein aur **HRMS-Setup-....exe** par double-click karein.
2. Agar Windows "Windows protected your PC" dikhaye, to **More info** dabayein, phir **Run anyway** dabayein.
3. **Next**, phir **Install**, phir **Finish** dabayein. HRMS khud khul jayega.
4. Browser mein **"Super Admin banayein"** ka page aayega:
   - apna naam, username (maslan `admin`) aur mazboot password likhein,
   - password kagaz par likh kar mehfooz jagah rakhein,
   - **Super Admin banayein** dabayein.
5. Ho gaya. Desktop par **HRMS** ka icon ban chuka hai.

> Is mein na Python install karni hai, na internet chahiye. Sab kuch Setup ke andar hai.

## Roz ka istemal
- Desktop par **HRMS** icon par double-click karein. Browser khud khul jayega.
- Koi kaali window nahi aati. HRMS peeche khamoshi se chalta rehta hai.
- Agar browser band ho jaye to icon dobara dabayein.

## Administration → Backup & Update (sirf Super Admin)

| Button | Kya karta hai |
|---|---|
| **Abhi backup banayein** | Usi waqt backup banata hai. Iske ilawa HRMS **har roz khud** bhi ek backup banata hai. |
| **Download** | Backup computer mein save hota hai. Isay **USB** mein copy karke band almari mein rakhein. |
| **Wapas lagayein** | Purane backup ka data wapas lata hai. Mojooda data ka backup pehle khud banta hai. |
| **USB se backup wapas lagayein** | Naye computer par ya data kharab hone par: USB wala backup chunein, `RESTORE` likhein, button dabayein. |
| **Naya update lagayein** | `HRMS-update-....zip` chunein aur button dabayein. Backup khud banta hai, HRMS ek minute mein naya ho kar wapas aa jata hai. **Data ko kuch nahi hota.** |
| **Restart** / **HRMS band karein** | HRMS ko restart ya band karta hai. Dobara kholne ke liye Desktop ka icon dabayein. |
| **Windows ke saath shuru** | On karein to computer on hote hi HRMS khud chal jata hai. |

---

## Doosre computer se HRMS kholna (maslan Incharge Police-15)
Aap jin computers ka IP likhenge, **sirf wahi** daftar ke network par HRMS khol sakenge. Har shakhs apne **login aur role** ke mutabiq kaam karega (Viewer sirf dekhega, Clerk entry karega...).

**Production computer par (Super Admin):**
1. Jis computer ko ijazat deni hai, us par `Windows + R` dabayein, `cmd` likhein, phir `ipconfig` likhein. **IPv4 Address** likh lein (maslan `192.168.1.35`).
2. HRMS mein **Administration → Doosre Computers → Computer add karein**: naam (maslan "Incharge ka computer") aur IP likh kar **Save** karein.
3. **On karein** dabayein. HRMS kuch second mein restart ho kar wapas aa jayega.
4. **Firewall update karein** dabayein. Windows "Yes/No" poochega: **Yes**. (Yeh button production computer par khud baith kar dabayein.) Agar Windows "Allow access" bhi poochay to **Allow access** dabayein.
5. Page par jo address likha hai (maslan `http://192.168.1.20:8000`), woh note kar lein.
6. Us shakhs ke liye **Users & Roles** mein login banayein (maslan role **Viewer**).

**Doosre computer par:** Chrome kholein, upar wala address likhein, login karein. Bookmark bana lein.

- Kisi computer se ijazat wapas: list mein **Band** karein ya **Delete** dabayein. Asar fauran hota hai. Phir Firewall update karein.
- Sab band: **Band karein** dabayein. HRMS phir sirf production computer par khulega.
- Dono computers ko **fixed IP** dilwayein (IT shakhs router mein "DHCP reservation" kar de), warna IP badalne par list update karni padegi.
- Production computer on ho aur HRMS chal raha ho, tabhi doosre computer khol sakte hain.

---

## Hifazat ✅
- **5 dafa ghalat password** dalne par woh account 15 minute ke liye band ho jata hai.
- **30 minute** koi kaam na ho to user khud logout ho jata hai.
- Har tabdeeli **Audit Log** mein likhi jati hai: backup, update aur restore bhi.
- Har shakhs ka **apna login** ho. Password share na karein.

### Production computer ke liye
1. Hafte mein kam az kam ek dafa backup **Download** karke USB mein rakhein.
2. Production computer ki drive aur backup wali USB par **BitLocker** on karein:
   - File Explorer mein drive par Right-click karein, phir **"Turn on BitLocker"** chunein.
   - Jo **Recovery Key** mile, usay print karke band almari mein rakhein.
3. Windows account par **mazboot password** rakhein, aur uthte waqt `Windows + L` daba kar screen lock karein.

### Yeh kaam KABHI na karein ❌
- Production computer par **AnyDesk, TeamViewer ya Remote Desktop** na lagayein.
- Asal data cloud (Render ya Neon) ya GitHub par kabhi na dalein. GitHub par sirf software ka code hai, data nahi.
- Backup file kisi ko na dein, aur na email ya WhatsApp par bhejein.

---

**Madad chahiye?** TechFlow Minds: WhatsApp **0345 323 1545** · techflowminds@gmail.com · techflowminds.com
