# HRMS-FlowERP — notes for Claude

## Owner's standing requests (apply to every new feature, without being asked)
The owner asked for these once and wants them in every app from now on. When the owner asks for another
general change ("har jaga", "sab software mein"), add it to this list in every app's CLAUDE.md.

1. **Password / PIN / secret key boxes have an eye button.** Hidden (dots) = crossed-eye icon; shown = open-eye icon.
   Every new password, PIN, API key or secret field gets it too (popups and dynamically added boxes included).
2. **Full CRUD wherever it is needed.** Anything users add (items, customers, suppliers/distributors, staff,
   expenses, orders, payments entered by mistake...) can be edited and deleted. A record that already has history
   (bills, ledger) is hidden/deactivated instead of hard-deleted and can be brought back; refuse while money is
   still owed on it.
3. **Sales tax only for registered businesses.** Settings has a "tax registered" switch with the tax number
   (STRN/NTN) and inclusive / exclusive mode. Not registered = no tax on bills at all.
4. **Attractive UI with light and dark mode.**
5. **Printed bills / receipts end with** (app name bold + italic):
   `<b><i>AppName</i></b> - powered by:` and on the next line `TechFlowMinds.com w.a: 0345 323 2545`.
6. **Login name boxes remember recent names.** Username / email / shop-or-institute code boxes on login screens
   show the last names used on this device in a dropdown (browser datalist from localStorage, max ~6), saved only
   after a successful login.
7. **Talk to the owner in simple Roman Urdu** with step-by-step guidance; code, comments and commits stay in English.
