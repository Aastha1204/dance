# API reference

Generated from the live OpenAPI schema (`GET /api/openapi.json`; interactive docs at `/api/docs`).

All endpoints need a bearer token or the `df_token` cookie, except `POST /api/auth/login`, `GET /api/health` and the WhatsApp webhook. Owners can narrow every list to one branch with the `X-Branch-Id` header. Errors use `{"detail": ...}`. 401 means unauthenticated, 403 means outside your scope, 409 means a conflict or duplicate, 422 means validation failed.

## auth

| Method | Path | Summary |
|---|---|---|
| POST | `/api/auth/login` | Login |
| POST | `/api/auth/logout` | Logout |
| GET | `/api/auth/me` | Me |
| POST | `/api/auth/change-password` | Change Password |

## events

| Method | Path | Summary |
|---|---|---|
| GET | `/api/events` | List Events |
| POST | `/api/events` | Create Event |
| GET | `/api/events/{event_id}` | Get Event |
| PATCH | `/api/events/{event_id}` | Update Event |
| DELETE | `/api/events/{event_id}` | Delete Event |
| POST | `/api/events/check-conflicts` | Check Conflicts |
| POST | `/api/events/{event_id}/milestones` | Add Event Milestone |

## health

| Method | Path | Summary |
|---|---|---|
| GET | `/api/health` | Health |

## media

| Method | Path | Summary |
|---|---|---|
| POST | `/api/media/upload-url` | Request Upload |
| POST | `/api/media/{media_id}/complete` | Complete Upload |
| GET | `/api/media/{media_id}/download-url` | Download Url |
| DELETE | `/api/media/{media_id}` | Delete Media |

## notifications, AI, analytics, integrations

| Method | Path | Summary |
|---|---|---|
| GET | `/api/notifications` | List Notifications |
| GET | `/api/notifications/unread-count` | Unread Count |
| POST | `/api/notifications/{notification_id}/read` | Mark Read |
| POST | `/api/notifications/read-all` | Read All |
| GET | `/api/notifications/preferences` | Get Prefs |
| PUT | `/api/notifications/preferences` | Set Prefs |
| GET | `/api/notifications/deliveries` | Deliveries |
| POST | `/api/ai/ask` | Ai Ask |
| POST | `/api/ai/confirm` | Ai Confirm |
| GET | `/api/ai/insights` | Ai Insights |
| GET | `/api/ai/daily-summary` | Ai Daily Summary |
| POST | `/api/ai/daily-summary/send` | Send Daily Summary |
| GET | `/api/ai/logs` | Ai Logs |
| GET | `/api/analytics/dashboard` | Dashboard |
| GET | `/api/analytics/overview` | Analytics Overview |
| GET | `/api/analytics/export` | Export Report |
| GET | `/api/integrations/whatsapp/status` | Wa Status |
| GET | `/api/integrations/whatsapp/webhook` | Wa Verify |
| POST | `/api/integrations/whatsapp/webhook` | Wa Webhook |
| POST | `/api/integrations/whatsapp/test` | Wa Test |
| GET | `/api/automation/rules` | List Rules |
| PATCH | `/api/automation/rules/{key}` | Patch Rule |
| POST | `/api/automation/run/{key}` | Run Rule |

## organisation

| Method | Path | Summary |
|---|---|---|
| GET | `/api/branches` | List Branches |
| POST | `/api/branches` | Create Branch |
| GET | `/api/branches/{branch_id}` | Get Branch |
| PATCH | `/api/branches/{branch_id}` | Update Branch |
| DELETE | `/api/branches/{branch_id}` | Delete Branch |
| GET | `/api/departments` | List Departments |
| POST | `/api/departments` | Create Department |
| PATCH | `/api/departments/{dept_id}` | Update Department |
| DELETE | `/api/departments/{dept_id}` | Delete Department |
| GET | `/api/employees` | List Employees |
| POST | `/api/employees` | Create Employee |
| GET | `/api/employees/{profile_id}` | Get Employee |
| PATCH | `/api/employees/{profile_id}` | Update Employee |
| GET | `/api/clients` | List Clients |
| POST | `/api/clients` | Create Client |
| GET | `/api/settings/organization` | Get Org |
| PATCH | `/api/settings/organization` | Update Org |
| GET | `/api/audit-logs` | Audit Logs |
| GET | `/api/lookups` | Lookups |

## projects & tasks

| Method | Path | Summary |
|---|---|---|
| GET | `/api/projects` | List Projects |
| POST | `/api/projects` | Create Project |
| GET | `/api/projects/{project_id}` | Get Project |
| PATCH | `/api/projects/{project_id}` | Update Project |
| DELETE | `/api/projects/{project_id}` | Delete Project |
| POST | `/api/projects/{project_id}/members` | Add Member |
| DELETE | `/api/projects/{project_id}/members/{profile_id}` | Remove Member |
| POST | `/api/projects/{project_id}/milestones` | Add Milestone |
| PATCH | `/api/projects/{project_id}/milestones/{milestone_id}` | Update Milestone |
| GET | `/api/tasks` | List Tasks |
| POST | `/api/tasks` | Create Task |
| GET | `/api/tasks/{task_id}` | Get Task |
| PATCH | `/api/tasks/{task_id}` | Update Task |
| DELETE | `/api/tasks/{task_id}` | Delete Task |
| POST | `/api/tasks/{task_id}/comments` | Add Comment |
| GET | `/api/submissions` | List Submissions |
| POST | `/api/submissions` | Create Submission |
| GET | `/api/submissions/{submission_id}` | Get Submission |
| POST | `/api/submissions/{submission_id}/start-review` | Start Review |
| POST | `/api/submissions/{submission_id}/review` | Review Submission |
| GET | `/api/workspace` | Workspace |

## reception & attendance

| Method | Path | Summary |
|---|---|---|
| GET | `/api/students` | List Students |
| POST | `/api/students` | Register Student |
| GET | `/api/students/{student_id}` | Get Student |
| PATCH | `/api/students/{student_id}` | Update Student |
| DELETE | `/api/students/{student_id}` | Delete Student |
| POST | `/api/students/{student_id}/regenerate-qr` | Regenerate Qr |
| POST | `/api/students/{student_id}/enrollments` | Enroll |
| DELETE | `/api/students/{student_id}/enrollments/{batch_id}` | Unenroll |
| POST | `/api/students/{student_id}/memberships` | Add Membership |
| POST | `/api/payments` | Record Payment |
| POST | `/api/payments/{payment_id}/mark-paid` | Mark Paid |
| GET | `/api/batches` | List Batches |
| POST | `/api/batches` | Create Batch |
| GET | `/api/batches/{batch_id}` | Get Batch |
| PATCH | `/api/batches/{batch_id}` | Update Batch |
| DELETE | `/api/batches/{batch_id}` | Delete Batch |
| POST | `/api/attendance/check-in` | Qr Check In |
| POST | `/api/attendance/mark` | Mark Attendance |
| POST | `/api/attendance/bulk-mark` | Bulk Mark |
| GET | `/api/attendance` | List Attendance |
| GET | `/api/attendance/corrections` | List Corrections |
| POST | `/api/attendance/reconcile` | Run Reconcile |
| GET | `/api/attendance/summary` | Attendance Summary |
| GET | `/api/reception/dashboard` | Reception Dashboard |

## studios

| Method | Path | Summary |
|---|---|---|
| GET | `/api/studios` | List Studios |
| POST | `/api/studios` | Create Studio |
| PATCH | `/api/studios/{studio_id}` | Update Studio |
| POST | `/api/studios/{studio_id}/maintenance` | Add Maintenance |
| GET | `/api/studios/bookings` | List Bookings |
| POST | `/api/studios/{studio_id}/bookings` | Create Booking |
| POST | `/api/studios/bookings/{booking_id}/cancel` | Cancel Booking |
| GET | `/api/studios/{studio_id}/availability` | Availability |
