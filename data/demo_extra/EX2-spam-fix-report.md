# Report: Password reset emails were going to spam
Date: 2026-06-20
Project: Website
Written by: Neha Kapoor (Website team lead)

## The problem
For two weeks, many customers said they never got their password reset email. Most of them found it in their spam folder.

## Why it happened
We had started sending emails from a new address, help@kestrel-labs.example. Email providers did not trust this new address yet, because we had not added it to our domain's list of approved senders (the SPF setting).

## How we fixed it
We added MailBox to our domain's approved senders list. The next day, emails went to the inbox again. MailBox itself was working fine.

## Lesson learned
Whenever a team starts sending email from a new address, add it to the domain's approved senders list first. Changing the email service does not fix this.
