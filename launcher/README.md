# My Apps (launcher)

Ek chhoti app jis mein tamam products ke links hain: sab se upar TechFlow Minds website,
phir MedFlowERP aur baqi projects, har ek ke **User** aur **Platform** buttons ke saath.
Phone aur computer dono par install hoti hai (PWA) aur internet ke baghair bhi khul jati hai.

## Online karna (ek dafa, muft)
Render → **New → Static Site** → yeh repository (`HRMS-FlowERP`) → branch chunein →
- **Build command:** khali chhor dein
- **Publish directory:** `launcher`

Render ek address dega, maslan `https://my-apps-xxxx.onrender.com`.

## Install karna
- **Android (Chrome):** address kholein → upar "Install karein" button, ya menu ⋮ → *Install app / Add to Home screen*.
- **iPhone (Safari):** Share button → *Add to Home Screen*.
- **Computer (Chrome / Edge):** address bar mein install ka icon, ya "Install karein" button.

Install ke baad yeh alag app ki tarah apne icon se khulti hai.

## Link badalna ya naya project add karna
`launcher/index.html` mein `PROJECTS` ki list badlein (naam, tafseel, `user` link, `platform` link) aur push karein.
Render khud naya version laga dega.

Baghair server ke dekhna ho to `index.html` par double-click bhi kar sakte hain (is tarah install nahi hoti).
