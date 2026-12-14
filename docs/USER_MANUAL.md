# DanceFlow AI — User manual

Sign in at `/login`. What you see depends on your role. All times are shown in IST.

## Owner

* **Dashboard (Command centre).** Live KPIs: branches, staff, active projects, pending approvals, overdue tasks, today's events, today's attendance and fees due. Below them: AI insights (computed from data, not generated text), branch performance chart and table, today's events, the approval queue, overdue work, upcoming deadlines, project progress, attendance trend, employee activity and recent activity.
* **Branch switcher** (top bar). Narrows every page to one branch, or shows all branches.
* **Daily summary.** Open "Daily summary" on the dashboard to preview it. "Send to my WhatsApp" queues it. Without WhatsApp credentials, the app tells you it was *simulated* and **not** delivered.
* **Branches / Departments / Employees.** Create and edit them, assign managers and heads, and deactivate staff.
* **Analytics.** Branch, department, employee, project, attendance and revenue reports with date filters. Export each one as **CSV** or **PDF**.
* **Settings → Automation & integrations.** Enable or disable rules, use "Run now", and send a WhatsApp test. **Audit log** lists sensitive actions.

## Branch manager

Same as the owner, but limited to your branches. You can create projects, tasks and events, manage studios and batches, and approve submissions in your branches.

## Department head

* **Submissions.** Review the queue for your department. Open an item to watch the MP4 proof, then **Approve** (the reported % becomes the approved %, and task and project progress update) or **Reject** (a note is required, and the employee is notified).
* **Tasks / Projects.** Create and assign tasks in your department, and drag cards across the Kanban board.

## Employee (dancer / choreographer / editor)

* **My workspace** (dashboard). Today's work, tasks due soon, items awaiting approval, and recent feedback.
* **Submit daily update.** Pick a task, then describe the work done, the % complete and what is still pending. Attach an **MP4** (500 MB max). The upload shows progress. Videos are stored privately and played back only through short-lived links.
* Move your own tasks between *Not started*, *In progress* and *Blocked*. Only reviewers can mark work approved.

## Receptionist

* **Reception desk** (dashboard). Today's classes, whether each check-in window is open, checked-in count, absences (shown only after a class's window closes), pending fees and expiring memberships.
* **Attendance → QR check-in.** Scan a student's QR card with the camera (Chrome/Edge on Android or desktop) or a USB scanner, or paste the code. Duplicates and scans outside the window are refused with a clear message.
* **Roster & manual marking.** Mark present, late or excused. Changing an existing mark needs a reason, and the change is logged under *Corrections log*.
* **Students.** Register a student (a parent/guardian is required for minors), enroll them in batches, add memberships and payments, and print or regenerate the QR card.

## Everyone

* **Notifications** (bell icon). In-app inbox. **Deliveries** shows each WhatsApp/email attempt and its real status (`simulated`, `queued`, `sent`, `delivered`, `read` or `failed`).
* **AI Assistant.** Ask about operations, for example "Which projects are delayed?". Answers come only from database queries scoped to your role, and the tools used are shown under each answer. Actions such as sending reminders always ask you to **Confirm** first.
* **Settings.** Profile, WhatsApp phone, password (local auth) and notification preferences per channel.

## Events & studios

* **Events.** The calendar has day, week, month and list views. As you schedule an event, conflicts are checked live. A **studio** double-booking is always blocked. An **employee** clash can be overridden with "Schedule anyway" (managers only, and the override is audited). Weekly recurring classes create one event per occurrence, and each occurrence is checked.
* **Studios.** Day timeline per studio, bookings, and maintenance blocks.

## Voice commands (owners, branch managers, department heads)

Press the red mic button (bottom right) and say or type a command such as "16 December 5 PM Andheri dance class". The event is added to the calendar with you as the assignee, and you are reminded about a day before and about an hour before. Use Undo on the result if it was heard wrongly. Incomplete commands add nothing, and clashes are never overwritten. For a locked phone, create a token in Settings -> Phone voice shortcut and follow the steps there.
