# Notes

A private, local-first notes, checklists and reminders app designed for a phone running Termux.

## Features

- dashboard quick reminder creation with 10-minute, 1-hour, evening, tomorrow and custom-time choices
- one-off, daily, weekly and monthly recurring reminders
- smart Today, Upcoming and Overdue views with due-date ordering and live counts
- important reminders that stay pinned at the top
- quick checklists with one item per line
- checklist progress, one-tap tick/untick, item addition, deletion and completed-item cleanup
- search across titles, note text, checklist items and tags
- tags, colours, pinning, archive and trash
- snooze changes just this reminder; Done advances repeating reminders to the next future occurrence at their usual local time, even if completed early
- Android notifications through Termux:API
- SQLite persistence outside the repository
- JSON export (including checklist state), CSRF protection and a localhost health endpoint
- runit services for the web app, reminder worker and automatic deployment

## Termux

```bash
git clone https://github.com/aliahmed7866/Notes.git ~/Notes
cd ~/Notes
bash termux/install-service.sh
bash termux/install-auto-deploy.sh
```

Open http://127.0.0.1:8086 (existing installations use the port in `~/.config/notes/env`). To choose a different free port, run `NOTES_NEW_PORT=8098 bash termux/install-service.sh` in the Notes checkout. Data defaults to `~/.local/share/notes/notes.sqlite3`.

Install Termux:API from the same source/signature as Termux and allow notifications for Android reminders. Tapping a new notification—or its **Open** button—opens the matching note with its reminder details expanded. Tap-action diagnostics are written to `~/.local/state/notes/notification-actions.log`.

## Updating

When this feature is merged, the normal auto-deploy service will pull it. For a manual update:

```bash
cd ~/Notes
git pull --ff-only origin main
bash termux/install-service.sh
```

The database updates automatically on first start. Existing notes and reminders are preserved. For reminders snoozed before the update, the saved due time is the starting schedule because the original time was not recorded.

## Install as a phone app

Keep the Notes service running in Termux, open its local URL in Chrome, then use the in-app **Install app** button (or Chrome's **Install app / Add to Home screen** menu). The installed icon opens Notes in its own app window.

The Termux service, SQLite data, reminders and auto-deploy process are unchanged. If the service is stopped, the installed app shows a short offline message directing you to start Notes from the Admin Hub; private notes and live pages are not cached.
