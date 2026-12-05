# Audit log (Activity log)

A permanent, read-only record of **who did what, and when** in the admin panel: price changes, new coins, icon uploads, shipped orders, permission changes, sign-ins.

## Where to find it

Sidebar: **Audit > Activity log**. The link only appears for users who are allowed to see it.

## Who can see it

Access is controlled by one permission:

> **audit | activity log entry | Can view activity log entry**

You decide who gets it:

1. Admin, **Groups**, **Add group**, name it `Auditors`.
2. In **Chosen permissions**, add *Can view activity log entry*, then save.
3. Admin, **Users**, open the person, tick **Staff status**, and add them to the `Auditors` group.

(You can also add the permission straight to a user under **User permissions**.)

Rules:

- **Superusers** can always see it, because Django gives superusers every permission.
- Everyone else needs the permission. Without it the link is hidden and the page returns 403.
- **Nobody can add, edit or delete entries through the admin, not even a superuser.** The only permission that exists for this model is "view".

## What is recorded

| Event | When |
|---|---|
| **Created** | A coin, user, group or staff profile is added in the admin |
| **Changed** | Any edit saved in the admin (including quick edits in a list). Only fields that actually changed are recorded, with the **before and after** value. Saving without changing anything is not logged |
| **Deleted** | An item is deleted. Its last values are kept |
| **Action** | Ship Coins (button and bulk action), and hide/show coins |
| **Signed in / Signed out** | Admin sign-ins and sign-outs |
| **Failed sign-in** | A wrong username or password. The attempted username is kept, the password never. One entry per address and username per minute, so bots cannot flood the log |

Audited screens: Coin Types, Orders, Staff Profiles, Users and Groups (including permission changes). Payments are read-only, so they have nothing to record.

## What each entry contains

| Field | Meaning |
|---|---|
| **Timestamp** | Date and time (Africa/Nairobi) |
| **Who** | Username at the time. Stays readable if the account is later renamed or deleted |
| **Action** | Created, Changed, Deleted, Action, Signed in, Signed out, Failed sign-in |
| **What** | The kind of item and its name, for example `Coin Type: Mashi` |
| **Summary** | One readable line, for example `Changed coin type 'Mashi': Step price kes 21 -> 24` |
| **Details** | Open an entry to see a Field / Before / After table |
| **IP address** | Where the request came from (see the note below) |
| **Browser and path** | The browser description and the admin page used (detail page) |

Passwords and password hashes are **never** written to the log.

## Reading the page

- **Filters** (right side): action, kind of item, date, person.
- **Search**: by username, item name, summary or IP address.
- **Date drill-down** at the top of the list.
- Click an entry for the full before and after values.

Example questions it answers:

| Question | How |
|---|---|
| Who changed Mashi's price? | Search `Mashi`, filter Action = Changed |
| What did one person do today? | Filter by the person and the date |
| Has anyone been guessing passwords? | Filter Action = Failed sign-in |
| Who gave this user more permissions? | Search the username, look for Changed on `User` or `Group` |

## What is not recorded

- Customer activity: orders created from the website and M-Pesa results. Those are in **Orders** and **Payments**.
- Changes made directly in the database, the Django shell or migrations.
- Pages that were only viewed.
- Sessions that simply expire after 10 minutes of inactivity.
- Anything that happened before the log was installed.

## IP addresses

On Render the first address in the `X-Forwarded-For` header is stored. It is a good guide, but treat it as informational: a client can add its own forwarded header.

## Retention and privacy

Entries contain staff usernames, IP addresses and browser details, so only trusted people should hold the view permission. To remove old entries:

```bash
python manage.py prune_auditlog --days 730 --dry-run   # only counts
python manage.py prune_auditlog --days 730             # deletes entries older than 2 years
```

## For developers

- Add an admin screen to the log: `class MyAdmin(AuditedModelAdmin, admin.ModelAdmin)` (import from `apps.audit.mixins`). Put the mixin first.
- Custom admin buttons and actions call `self.audit_action(request, obj, "summary", {"field": {"old": ..., "new": ...}})`.
- Leave extra fields out with `audit_exclude = ("field",)`. `password`, `last_login` and `updated_at` are always left out.
- A failure while writing the log never breaks the admin action; it is reported in the server log.
- Tests: `backend/apps/audit/tests.py`.
