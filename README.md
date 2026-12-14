# Office Secret Santa

Flask + SQLite site with a 3D (Three.js) background, candidate login, admin-controlled draw,
scratch-card reveal and Excel export.

## Run

    pip install -r requirements.txt
    python app.py

Open http://localhost:5000. Colleagues on the same network can use http://<your-pc-ip>:5000.
(Windows: double-click run.bat. Mac/Linux: ./run.sh)

## Admin login (change it!)

Default: admin@office.com / admin123

Set your own before first run:

    # Windows PowerShell
    $env:ADMIN_EMAIL="you@company.com"; $env:ADMIN_PASSWORD="StrongPass1"; python app.py
    # Mac/Linux
    ADMIN_EMAIL=you@company.com ADMIN_PASSWORD=StrongPass1 python app.py

Optional: ALLOWED_EMAIL_DOMAIN=yourcompany.com limits sign-ups to work emails.
The admin account is separate and does not take part in the draw.

## How it works

1. Candidates register (name, email, department, password, gift wish) and log in.
2. Admin sets the draw date and budget, then clicks "Finalize the draw" (min. 3 people).
   Pairings are random and nobody draws themselves. Registration closes.
3. On the draw date, each candidate's dashboard shows a scratch card with the person
   they gift and that person's gift wish. Before the date it shows a locked card and countdown.
   The match is never sent to the browser before the date (checked on the server).
4. Admin downloads the Excel (sheet "Draw" = who gifts whom, sheet "Gift list" = shopping and
   delivery checklist) and can see how many cards were scratched.
5. "Reset draw" deletes all pairings so you can re-run it.

## Files

    app.py              backend (routes, draw, Excel)
    templates/          pages
    static/css|js       styling, 3D scene (scene.js), countdown + scratch card (app.js)
    static/vendor       Three.js r128 (bundled, works offline except Google Fonts)
    santa.db            created automatically on first run

To start over completely, stop the app and delete santa.db.

## Deploy on Render

1. Push this folder to a GitHub repo.
2. Render dashboard > New > Blueprint > pick the repo. It reads `render.yaml`.
3. Enter ADMIN_EMAIL and ADMIN_PASSWORD when asked, then Apply.
4. Open the https://<name>.onrender.com URL and log in as admin.

Use a paid instance with the persistent disk (already in render.yaml). Free web services
have an ephemeral filesystem, so registrations and the draw would be wiped whenever the
service restarts or spins down after 15 idle minutes.
Keep the service at 1 instance (SQLite). APP_TIMEZONE (default Asia/Kolkata) decides when
"draw day" starts.
