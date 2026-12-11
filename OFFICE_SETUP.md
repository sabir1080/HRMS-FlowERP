# HRMS ko office ke network par chalana (aasan hidayat)

Yeh system **sirf office ke network** par chalega. Internet ya kisi aur jagah se koi isay nahi khol sakega.

Aap ko do cheezen chahiye:
- **Ek server computer.** Yeh woh computer hai jis par software aur saara data rahega.
- **Office ke baqi computers.** Yeh sirf Chrome ya Edge mein software kholenge. In par kuch install nahi karna.

---

## Qadam 1: Server computer chunein
- Windows 10 ya 11 ho, kam az kam 4 GB RAM.
- Yeh computer **office ke usi network** (LAN taar ya office WiFi) se juda ho jis par baqi computers hain.
- Yeh computer daftar ke auqaat mein **on rahe**. UPS ke saath ho to behtar hai.
- Yeh kisi mehfooz jagah, behtar ho to taale wale kamre mein ho.

## Qadam 2: Python install karein (sirf ek dafa)
1. Server computer par **python.org/downloads** kholein aur **Python 3.12** download karein.
2. Installer chalayein. **Sab se neeche "Add python.exe to PATH" par tick zaroor lagayein.**
3. "Install Now" dabayein.

> Is qadam aur Qadam 4 ke liye ek dafa internet chahiye. Iske baad software internet ke baghair chalta hai.

## Qadam 3: Software ka folder rakhein
- HRMS ka folder server ki kisi drive par copy karein, maslan `D:\HRMS`.
- Isi folder ke andar `data` folder banega. **Saara data isi mein hota hai.**

## Qadam 4: Pehli dafa chalayein
1. Folder mein **`start_server.bat`** par double-click karein.
2. Pehli dafa yeh zaroori cheezen khud install karega. Is mein kuch minute lagte hain.
3. Jab screen par **"HRMS is running"** aa jaye to window band kar dein.

## Qadam 5: Super Admin banayein (sirf ek dafa)
1. **`create_admin.bat`** par double-click karein.
2. Username likhein, maslan `admin`.
3. Mazboot password do dafa likhein. Password likhte waqt screen par kuch nazar nahi aata, yeh theek hai.
4. Yeh password **kahin likh kar mehfooz jagah** rakhein.

## Qadam 6: Network ko "Private" karein
1. Server par **Settings** kholein, phir **Network & Internet** mein jayein.
2. Apne network (Ethernet ya WiFi) par click karein.
3. **Network profile type** mein **Private** chunein.

## Qadam 7: Firewall set karein (sirf ek dafa)
1. **`firewall_setup.bat`** par **Right-click** karein aur **"Run as administrator"** chunein.
2. "Ho gaya" likha aa jaye to kaam mukammal hai.

Ab port 8000 **sirf isi office network** ke liye khula hai.

## Qadam 8: Server ka address pakka karwayein
Server ka address (maslan `192.168.1.20`) badalna nahi chahiye, warna baqi computers isay dhoond nahi payenge.
- Office ke network wale (IT) shakhs se kahein: *"Is computer ko fixed IP de dein (DHCP reservation)."*
- Ya router ki settings mein khud "DHCP reservation" kar dein.

## Qadam 9: Roz chalana
1. **`start_server.bat`** par double-click karein. Screen par aisa nazar aayega:
   ```
   This computer : http://127.0.0.1:8000
   Office network: http://192.168.1.20:8000
   ```
2. **Yeh kaali window band na karein.** Band karne se software ruk jata hai. Isay chhota (minimize) kar dein.
3. Har roz computer on hote hi software khud chale, iske liye yeh karein:
   - Keyboard par `Windows + R` dabayein, `shell:startup` likhein aur Enter dabayein.
   - Jo folder khulega, us mein `start_server.bat` ka **shortcut** rakh dein.

## Qadam 10: Baqi computers par kholna
1. Office ke kisi bhi computer par **Chrome ya Edge** kholein.
2. Server ki screen par jo "Office network" wala address hai, woh likhein, maslan `http://192.168.1.20:8000`.
3. Login karein.
4. Is page ko **Bookmark** kar lein, ya Desktop par shortcut bana lein.

---

## Software khud kya hifazat karta hai
- **Bahar se koi nahi khol sakta.** Office network ke bahar se aane wale ko "Access denied" milta hai.
- **5 dafa ghalat password** dalne par woh account 15 minute ke liye band ho jata hai.
- **30 minute** koi kaam na ho to user khud logout ho jata hai.
- Har tabdeeli **Audit Log** mein likhi jati hai: kisne, kab aur kya badla. Ghalat login ki koshishen bhi isi mein aati hain.

## Yeh kaam KABHI na karein ❌
- Router mein **port forwarding** na karein.
- Server par **AnyDesk, TeamViewer, Remote Desktop**, Cloudflare Tunnel ya ngrok na lagayein.
- Asal data **cloud (Render ya Neon)** par kabhi na dalein. Cloud wala sirf demo ke liye hai.
- **Password share** na karein. Har aadmi ka apna login ho.
- `data` folder kisi ko copy karke na dein, aur na email ya WhatsApp par bhejein.

## Backup aur data ki hifazat ✅
1. **Backup:** `backup_now.bat` par double-click karein. Backup ki file `backups` folder mein ban jayegi. Hafte mein kam az kam ek dafa backup lein aur isay ek **USB** mein copy kar lein.
2. **BitLocker:** server ki drive aur backup wali USB par BitLocker on karein. Agar computer ya USB chori ho jaye to data parha nahi ja sakega.
   - Iske liye File Explorer mein drive par Right-click karein, phir **"Turn on BitLocker"** chunein.
   - Jo **Recovery Key** mile, usay print karke band almari mein rakhein. Is ke baghair data wapas nahi milega.
3. Server ke Windows account par **mazboot password** rakhein, aur uthte waqt `Windows + L` daba kar screen lock karein.
4. **Hafte mein ek dafa** Administration → Audit Log dekh lein.

---

**Madad chahiye?** TechFlow Minds se rabta karein: WhatsApp **0345 323 1545** · techflowminds@gmail.com · techflowminds.com
