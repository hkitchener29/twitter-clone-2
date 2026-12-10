# Starter files

Follow the [lab instructions](https://csci40.rtealwitter.com/backend/lab.html).

# Pickleball Fanatics

A message board for pickleball fans. Members can sign up, log in, post
messages, and read what everyone else has posted.

**Live site:** (https://twitter-clone-pb.onrender.com/)

## Features for grading

- **Search:** a search box on the Home page filters posts by their
  text. If nothing matches, the page says so.
- **Edit and delete:** members can edit or delete their own posts.
  The server checks that the logged-in member owns the post, so other members
  can't change it. Edited posts are marked "(edited)".
- **Profiles:** click any author's name to see their profile, with
  a description and their recent posts. Only the owner can edit their own
  description.

## Run locally

```
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload
```

Then open http://127.0.0.1:8000/. The database (`social.db`) is created
automatically from `schema.sql` the first time the server starts, so there is
no separate setup step.

## Run the tests

```
python -m pytest
```

The tests use temporary databases, so they never change `social.db`. They
check signing up, logging in, and posting, rejected requests (wrong password
and logged-out posting), and a SQL injection attempt.

## After a Render reset

Render's free plan erases the SQLite database whenever the site sleeps or
redeploys. The app recreates an empty database from `schema.sql` when that
happens. To restore demo content, open the live site, click Sign up to create
an account, log in, and add a few posts with New post.