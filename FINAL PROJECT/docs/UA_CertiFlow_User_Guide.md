# UA CertiFlow
## User Guide and System Workflow

**Project:** UA CertiFlow: Seminar Registration and Digital Certificate Issuance Management System  
**Framework:** Django  
**Database:** SQLite

---

## 1. What is UA CertiFlow?

UA CertiFlow is a web application for publishing seminars, registering attendees, recording attendance, and issuing digital certificates. Users can create accounts with a University of the Assumption email address, browse seminars, and manage their own registrations.

The application has three main data records:

- **Seminar:** event title, description, date and time, venue, seat capacity, and creator.
- **Registration:** connects an attendee to a seminar and records whether they are registered or attended.
- **Certificate:** a unique digital certificate issued for an attended registration.

The relationships are:

```text
User ── creates ──> Seminar
User ── registers for ──> Seminar
Registration ── may receive ──> Certificate
```

## 2. Starting the website

From PowerShell, open the project folder and start Django:

```powershell
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in a browser. Keep the terminal running while you use the website. Press **Ctrl+C** in that terminal to stop the server.

## 3. Creating an account and signing in

1. Open the website and choose **Create a UA account**.
2. Enter an email address ending in `@ua.edu.ph`.
3. Enter your numeric Student ID (for example, `2013000122`).
4. Choose your role: Student, Officer, Teacher, or Dean.
5. Choose and confirm a password. The signup form shows a strength indicator as you type, and Django checks the password before creating the account.
6. Submit the form. Student accounts are enabled immediately. Officer, Teacher, and Dean roles remain pending until an administrator approves them in Django Admin.
7. To return later, sign in with the UA email address and password. If you forget it, select **Forgot password?** on the login page and request a reset link.
8. Select **Log out** when finished.

Email verification codes are not part of the current signup flow.
When running locally, reset email contents (including the link) appear in the terminal running `python manage.py runserver`. A deployed site needs SMTP email settings so the link is delivered to the account email address.

## 4. Creating and managing seminars

Only approved Officers, Teachers, Deans, and Django administrators can create or manage seminars. Students can browse the seminar list but cannot create, edit, or delete seminars.

1. Open **Seminars** from the navigation bar.
2. Select **Create seminar**.
3. Enter a title, description, future date and time, venue, and seat capacity.
4. Save the seminar.
5. The seminar appears in the seminar list and on the dashboard's upcoming-seminars section.

Approved staff and administrators can edit or delete seminars from the seminar list.

**Important:** Registration choices include upcoming seminars only. If the registration dropdown is empty, create a seminar with a future date first.

## 5. Registering for a seminar

Students can register themselves:

1. Open **Seminars** and choose **Register for seminar** on an upcoming event.
2. Confirm the Student ID shown from your account.
3. Check the available seats and select **Register for seminar**.
4. Open **My registrations** to see the seminar and registration status.

Approved Officers, Teachers, Deans, and administrators can register students or staff on their behalf:

1. Open **Seminars** or **Seminar registrations**, then select **Create registration**.
2. Select a participant. The list includes student and staff accounts, their role, and their Student ID when one is set.
3. Choose an upcoming seminar and select **Save registration**.
4. Review the record in **Seminar registrations**.

Each student can register only once for a particular seminar. Registration is blocked if the seminar is full. Students can cancel their own registrations; approved staff can edit and delete registrations.

## 6. Recording attendance and issuing a certificate

Attendance is recorded by a staff member or administrator:

1. Sign in to Django Admin at `http://127.0.0.1:8000/admin/`.
2. Open **Registrations**.
3. Find the attendee's registration and change its status from **Registered** to **Attended**.
4. Save the record.
5. The attendee signs in to UA CertiFlow and opens **My registrations**.
6. Select **Get certificate** for the attended seminar.
7. The certificate page displays the attendee, seminar, issue date, and unique certificate code. Use **Print certificate** to print or save it as a PDF through the browser.

An attendee can access only their own certificate.

## 7. Dashboard

The dashboard summarizes the signed-in user's activity:

- Number of the user's registrations.
- Number of certificates issued to that user.
- Number of seminars the user organizes.
- A short list of upcoming seminars.
- Recent registrations.

## 8. Administrator access

Django Admin is available at `http://127.0.0.1:8000/admin/`. Regular accounts created through the signup page are not administrators.

Create an administrator account from the project folder:

```powershell
python manage.py createsuperuser
```

Follow the prompts to set a username, email, and password. To reset an existing administrator password:

```powershell
python manage.py changepassword YOUR_ADMIN_USERNAME
```

An administrator can manage users, seminars, registrations, and certificates. Staff permissions are required to access the admin site. Administrators can approve staff role requests by opening **Student profiles**, selecting the account, and enabling **Role approved**. Existing users should also have a Student Profile with a numeric Student ID before staff can create registrations for them.

## 9. JSON API and live availability

The project provides authenticated JSON endpoints:

- `GET /api/seminars/` — returns seminar information, registration counts, and remaining seats.
- `GET /api/seminars/<id>/availability/` — returns availability for one seminar.

The registration form uses JavaScript `fetch()` to call the per-seminar availability endpoint when a seminar is selected. Django returns JSON, and the page updates the seat count without a full reload.

## 10. How a request works

```text
Browser page or Fetch request
              ↓
Django URL routes the request to a view
              ↓
The view checks login access and validates submitted form data
              ↓
Django ORM reads or writes related records in SQLite
              ↓
Django returns an HTML page or a JSON response
```

Forms use CSRF protection. Login-required pages redirect visitors who are not signed in to the login page.

## 11. Common issues

| Issue | What to do |
|---|---|
| Seminar dropdown is empty | Create a seminar with a future date and time. Only upcoming seminars can be selected. |
| Create Registration is not visible | Only administrators and approved Officer, Teacher, or Dean accounts can create registrations. |
| Student is missing from Create Registration | Add or complete that user's Student Profile and numeric Student ID in Django Admin. |
| Cannot edit or delete a seminar | Only the user who created that seminar can manage it. |
| No **Get certificate** button | Ask an administrator to mark your registration as **Attended**. |
| Cannot open Django Admin | Sign in with a staff/superuser account; an attendee account is not enough. |
| Admin says username does not exist | Run `python manage.py createsuperuser` to create an administrator. |
| Server is not responding | Start it from the project folder with `python manage.py runserver` and check for errors in the terminal. |

## 12. Presentation summary

UA CertiFlow digitizes the seminar lifecycle: an organizer publishes an event, attendees register while seats remain, staff records attendance, and eligible attendees receive a uniquely identified certificate. Django handles authentication, validation, access control, database operations, HTML pages, and the JSON API. SQLite stores the related seminar, registration, and certificate records.
