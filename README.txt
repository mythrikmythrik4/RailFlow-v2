RailFlow - Tatkal and High-Demand Ticket Booking (academic prototype)

NEW IN VERSION 2
  Real train photos, new design, Ticket status, How it works and World trains pages.

PHOTOS
  run.bat downloads them from Wikimedia Commons on first start (needs internet).
  From VS Code: run "python get_photos.py" once, then "python app.py".
  Do not like one? Replace that file in static/photos with your own picture
  using the same name (example: bolt_1.jpg), or delete it and run get_photos.py
  after editing the search words at the top of that file. If you use your own
  picture, remove its entry from static/photos/credits.json.
  Without photos the site shows the train picture from your presentation.

HOW TO RUN (Windows)
1. Install Python 3.9 or newer from python.org. Tick "Add Python to PATH".
2. Unzip the RailFlow folder (do not run it from inside the zip).
3. Double-click run.bat. Internet is needed the first time, to install Flask.
4. The browser opens http://127.0.0.1:5000  (if the page is not ready, refresh).
5. Keep the black window open. Close it to stop the website.

Mac / Linux, or the VS Code terminal:
    cd RailFlow
    python -m pip install -r requirements.txt      (use python3 on Mac/Linux)
    python app.py

DEMO SCRIPT FOR YOUR REVIEW (about 5 minutes)
1. Objectives page: read the three objectives.
2. Trains page: search Bengaluru to Mysuru, open "Route information".
3. Queue room: press "Simulate Tatkal rush", then pick a train and class,
   answer the sum, and watch your position come down.
4. Book on "Tatkal Rush Demo Special", 3A, two passengers. Pay (success).
5. In a Private/Incognito window book one more on the same train and class:
   it goes to the waiting list. Cancel the first ticket: the second person
   is given a seat hold automatically.
6. Make another booking and press "Simulate failure", then "Retry".
7. Duplicate prevention page: run all three tests.

FILES
  app.py       web pages (Flask routes)
  engine.py    queue, seat hold, waiting list, duplicate prevention (SQLite)
  data.py      stations, routes, trains and train templates (add trains here)
  templates/   HTML pages
  get_photos.py downloads photos; photos.py chooses which one to show
  static/      style.css and app.js
  railflow.db  created automatically on first run

LIMITS TO STATE HONESTLY
  Train names, timings, fares and seats are sample data. Payment is simulated.
  The bot check is rule based, not AI. Load balancing is only an illustration.
  Passengers with the same name, age and gender are treated as one person;
  a real system would check an ID instead.

SEPARATE ADMIN AND USER LOGIN
-----------------------------
Open /login to choose User Login, User Registration, or Admin Login.
Users register with their name, email, and password (minimum 6 characters).
The admin username is "admin" (or ADMIN_USERNAME). Set ADMIN_PASSWORD to choose
the password. If it is not set, a new random password is printed in the black
window (terminal) every time the app starts.
Admin pages: /admin, /bookings, and /duplicates.
User booking and queue actions require a user account.
