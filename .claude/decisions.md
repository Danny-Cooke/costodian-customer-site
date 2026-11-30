---
name: sign-up-portal-decisions
description: The decisions taken for the customer sign-up portal from 17 to 25 November 2026, in order, each marked as Dan's or as Claude's choice stated to Dan
metadata:
  type: decisions
---

# Customer sign-up portal: decisions

In date order. "Dan" means he decided it. "Claude" means a choice made while building and
told to him, which he can change. The fuller record, with the product-wide decisions, is
in `../automation-portal/.claude/decisions/decision-log.md`.

## 17 November 2026: the first site

- **Dan.** Sign-up is self-service, not vetted. Payment at sign-up is what covers the
  cost of creating an account.
- **Dan.** The journey is sign up, then company information and the agreement inside
  the portal, then the account is created.
- **Dan.** Every value is in tfvars or GitHub values; names are composed, never typed.
- **Dan.** The site is for both legally aided and privately funded work. It states
  features without saying how they work inside. It never names a hosting or AI supplier:
  data is held in the UK.
- **Dan.** Bills are "drafted in minutes, not days". Unmeasured; noted in the README.

## 18 November 2026: a real, free sign-up

- **Dan.** The product is named Costodian.
- **Dan.** Sign-up is real and free; no payment step for now.
- **Dan.** Permissions are segregated: one role per function, one pipeline role per
  service, no role that does everything.
- **Dan.** Everything is built by the GitHub pipeline with OIDC; state is in a bucket in
  the same account; one value per fact; every resource is tagged.
- **Dan.** Fee earners are not entered here; they belong to the product's own user
  management.
- **Dan.** Two roles. Owners accept the agreement, pay, and decide who the owners and
  administrators are. Administrators keep the details and answers up to date. Both are
  administrators of the product by default, and the product takes that list from here.
- **Claude.** More than one owner is allowed and a firm always has one. The password
  goes straight to the sign-in service and is never stored by us.

## 22 to 24 November 2026: a record per customer

- **Dan.** Bootstrap and Destroy run in GitHub too. Only a one-off seed is applied from
  a person's machine.
- **Dan.** Each customer has a table and key of its own, numbered sequentially and
  pre-created as a pool. Cost per customer is not a concern.
- **Dan.** A parameter per customer number holds a small JSON label.
- **Dan.** A customer's records are kept until seven years after their last case was
  finished, and never deleted while they are a customer.
- **Dan.** Sign-up holds what identifies the firm. How a firm charges its own clients
  (the legal aid positions, private rates) is set up in the product.
- **Dan.** A version drop-down, recorded with the firm. Versions are tags, starting at
  v1.0; customers choose to upgrade.
- **Claude.** Nothing deletes automatically. A firm cannot move back to an older
  version. The customer number is carried on the sign-in and not shown to the browser.
  Each request uses credentials limited to one customer's table.

## 24 November 2026: a sign-up for each kind of account

- **Dan.** Each kind of organisation has its own sign-up, chosen from an account type
  drop-down, with questions that belong to that kind. Seven kinds.
- **Dan.** The answers are stored in one usable shape for the Account Factory.
- **Dan.** Two portals to come: one for the five solicitor kinds, one for the two costs
  kinds.
- **Claude.** One `account` record for every kind. VAT is asked on Company information,
  not at sign-up. "Are you insured?" is recorded, not enforced. Partners, members and
  directors are one text box.
- Rests on `context/signup-practice-types.md` and
  `context/clsb-costs-lawyer-regulation.md`. The Costs Lawyer Standards Board regulates
  individuals, not businesses.

## 24 and 25 November 2026: building a customer's account

Agreed in outline; not built. Detail in `context/account-factory-hand-off.md`.

- **Dan.** A "Build portal" box on the home page, not clickable until details, company
  information and the agreement are all done.
- **Dan.** Costodian is run as a managed service: customers are not given access to
  their AWS account. The break-glass email is ours.
- **Dan.** Infrastructure is keyed by customer number, so a change of name or phone
  number renames nothing.
- **Dan.** One file per customer in the Account Factory's request repository.
- **Dan.** A shared front end, with each customer's data in its own account.
- **Claude, agreed by Dan.** The label is the truth and the request file a copy; a
  change to the label starts the workflow; approval is its own parameter that only an
  operator can write.
- **Claude.** No load balancer unless something needs a long-running server: the
  services in use already run across the London zones.

## 25 November 2026: where the notes live

- **Dan.** Everything about the sign-up portal (context, road map) is kept in this
  repository. References to the product's earlier name are replaced.
- **Dan.** The repository is renamed to follow the product's name. Done the same day:
  the name is now composed from the product's name and a suffix, not typed; the seed was
  re-run and the Bootstrap and Site workflows run, because the roles trust the
  repository by name.

## 25 November 2026: the UID, sign-in for the portal, and dormant customers

- **Dan.** The customer site's users are separate from the portal's. The customer site
  has one central pool. Each customer's portal has its own pool in their own AWS
  account, created at Build. The person who signed up is invited to it as overall
  administrator. One email address belongs to one customer for now.
- **Dan.** The portal's shared sign-in page asks for the customer number, email and
  password, and directs the sign-in to that customer's own pool.
- **Dan.** Every customer has a UID: six random digits, never duplicated, never changed,
  stored in the table and on the label and passed to the Account Factory; called `uid`
  in code. When a customer leaves, the UID and the customer number are retired.
- **Dan.** A registry table keeps track of UIDs.
- **Dan.** A `dormant` status for a customer who has stopped their subscription for a
  time without leaving.
- **Claude.** The registry is keyed on the UID, because uniqueness is only enforced on a
  key. It reuses the emptied shared table. The UID is six digits from 100000, so it never
  starts with a nought. Issued UIDs stay in the registry for ever. The UID names
  everything made at Build; the sequential number stays inside the sign-up system. The
  UID is shown to customers as "UID"; the words "customer number" are never shown, and
  neither is the sequential number. It is an address, not a secret: the
  lookup will be rate-limited and give one error for every kind of wrong sign-in.
- **Claude.** A dormant customer keeps everything and their retention clock does not
  run. Dormant and left are held: nothing the customer saves changes them.

## 25 November 2026: where this repository belongs

- **Dan.** He is building a full minimum viable product. This repository is the
  customer site and will always live in the same AWS account as the Account Factory, in
  the production organisation.
- **Dan.** It must be deployable again from a different repository, into a different
  account, with a different GitHub sign-in. Assessed the same day: yes as a second `dev`;
  production needs the environment made a parameter (road map, "Portability").
- **Dan.** People see the UID, never a customer number.

## 25 November 2026: the Account Factory request

All Dan's unless marked.

- **Everything the customer site holds about a customer is passed in the request's
  custom fields.** A rule. A change on the customer site (a phone number, say) must flow
  through to the customer's account. Passwords and the change history are not customer
  information and are not passed.
- **Account name:** `customer-<customer number>-<uid>`, for example
  `customer-0001-587076`. The word comes from the same `customer` component value the
  table name uses. Hyphens are Claude's choice; the characters Control Tower accepts in
  an account name were not confirmed from the documentation.
- **Organisational unit:** `Workloads`. It has to be created and registered with Control
  Tower in the next organisation first (road map, "Portability").
- **Root email:** plus addressing on a mailbox we own, `aws+<account name>@<domain>`.
  The pattern is a value. Owed: a test that AWS accepts the `+` (the CreateAccount rules
  read on 25 November do not forbid it and do not say it is allowed) and that the mail
  host delivers it.
- **Centralised root access is to be enabled** in the organisation, so customer accounts
  have no root credentials. It is an organisation setting and belongs with the landing
  zone, not this repository. Not verified: that accounts vended through the Account
  Factory are created without root credentials as ones created directly are.
- **We run this as a service:** customers get no access to the AWS account. The
  break-glass SSO user is on an address we control.
- **Break-glass SSO user: one per customer account,** `aws+<account name>-bg@<domain>`,
  for example `aws+customer-0001-587076-bg@cm-it.co.uk`. The `-bg` suffix is a value.
  It cannot be changed on an account once vended.
- **The event side lives in this repository:** the rule, the workflow and the function
  that records the outcome.
- **Claude, agreed in discussion:** one file per customer in the request repository,
  named by UID; a fixed `main.tf` with one request per file; every save bumps a revision
  on the label, and the workflow reads the full record from the customer's table; a
  separate `builds/<number>` parameter written only by the workflow; tags carry no firm
  name and nothing about a person.

Sources read 25 November 2026: the Account Factory pages of the Control Tower user
guide (provision, update, customisation options, components, multiple requests) and
the `aft-account-request` module's `variables.tf` and `ddb.tf`; the SES endpoints table;
the IAM user guide on centralised root access; the Organizations `CreateAccount`
reference. Deployed here: Account Factory 1.23.0 on CodeCommit, request repository
empty.

## 30 November 2026: funding and billing set-up are the portal's, not this site's (Dan)

Dan: "on the sign up site they need to sign up and pay. but the billing questions around
LAA and private funding needs to be done in the portal ... the only things to manage from
the customer site is billing and overall admins and company details. all the SRA
information needs to be done here in the portal."

Removed from Company information: the funding types (legal aid, private) and the whole
billing set-up section (LAA account number, office region, VAT registration and number,
bills a month, invoice contact). Company information now asks for the version only.
The portal holds the firm's legal aid choices (London rates or not, rounding, hearings,
VAT), its private cost profiles, and each person's own regulator and number.

Kept here, as Claude read "company details": the questions at sign-up that say who the
firm is, including the firm's own SRA number, company number and ICO number. They
identify who the agreement is with. Each solicitor's own SRA number is not asked here.

Not carried anywhere yet: the LAA account number and the VAT number. The portal does not
ask for them; they will be wanted when a bill or claim has to show them. Answers already
saved by a firm stay in its record and are no longer shown or checked.

## 30 November 2026: the page is Product version; newest by default; automatic upgrade; release notes (Dan)

Dan: Company information holds only the version now, so its title becomes Product
version. A firm that signs up is always on the latest version. A tick box lets a firm be
upgraded automatically. Each version has release notes saying what changed or was added
"without giving away the underlying platform"; version 1's note is "Platform version 1."

Built as: the version is set to the newest at sign-up; automatic upgrade is worked out
when the account is read, so no job has to visit every firm when a tag is made; notes
live in `site.json` and the build refuses one that names what the product is built on.
Claude's choices: the tick box starts unticked; the page's address and its internal name
(`company`) are unchanged; automatic upgrade is listed in the README under "Stated on
the site, not yet built", because nothing yet moves a firm's own portal to a version.

