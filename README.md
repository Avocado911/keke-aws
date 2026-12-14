<p align="center">
  <img src="docs/assets/hero.svg" alt="keke?: a small social network on AWS serverless" width="100%">
</p>

**keke?** is a small social network I designed, built and deployed on AWS: people sign up, post text with a photo or a video, follow each other, react and comment. The backend is **10 Lambda functions** behind Function URLs, the data lives in a **private RDS MySQL** inside a VPC, and every photo and video goes **straight from the browser to a private S3 bucket** with presigned URLs, so files never pass through the backend.

No frameworks: Python 3.12 with the standard library plus PyMySQL and boto3 on the backend, and **vanilla HTML, CSS and JavaScript** (zero dependencies) on the frontend.

<p align="center">
  <img src="docs/assets/01-muro.webp" alt="keke? wall with the post box" width="32%">
  <img src="docs/assets/02-siguiendo.webp" alt="Following tab with posts, likes and comments" width="32%">
  <img src="docs/assets/03-explorar.webp" alt="Explore tab with users to follow" width="32%">
</p>
<p align="center"><sub>My wall · Following · Explore. Other users' names and posts are blurred.</sub></p>

## Contents

- [What it does](#what-it-does)
- [Architecture](#architecture)
- [The 10 Lambdas](#the-10-lambdas)
- [How the important flows work](#how-the-important-flows-work)
- [Security: what stops what](#security-what-stops-what)
- [Data model](#data-model)
- [Tests](#tests)
- [Repository layout](#repository-layout)
- [Deploying it yourself](#deploying-it-yourself)
- [What I would change at scale](#what-i-would-change-at-scale)

## What it does

| | Feature | How |
|---|---|---|
| <img src="docs/assets/icons/key-round.svg" width="32" height="32" alt=""> | **Sign up and log in** | Passwords stored as **PBKDF2-SHA256** (600,000 iterations, random salt). Login gives a random 256-bit token that lasts 1 hour |
| <img src="docs/assets/icons/shield-ban.svg" width="32" height="32" alt=""> | **Brute-force lockout** | 3 failed logins in a row lock the account for 5 minutes (`423 Locked`) |
| <img src="docs/assets/icons/log-out.svg" width="32" height="32" alt=""> | **Real logout** | The session is **revoked in the database**: a copied token stops working at once |
| <img src="docs/assets/icons/image-play.svg" width="32" height="32" alt=""> | **Posts with photo or video** | JPEG, PNG or WebP up to 10 MiB, MP4 up to 50 MiB, uploaded directly to S3 |
| <img src="docs/assets/icons/circle-user.svg" width="32" height="32" alt=""> | **Profile and avatar** | Bio and avatar image, stored in S3 under the user's own folder |
| <img src="docs/assets/icons/search.svg" width="32" height="32" alt=""> | **Search and suggestions** | Find users by name; "suggested for you" skips people you already follow |
| <img src="docs/assets/icons/user-plus.svg" width="32" height="32" alt=""> | **Follow / unfollow** | And a **Following** feed with the posts of the people you follow |
| <img src="docs/assets/icons/thumbs-up.svg" width="32" height="32" alt=""> | **Likes, dislikes and comments** | Only on your own posts or on posts of people you follow |
| <img src="docs/assets/icons/trash-2.svg" width="32" height="32" alt=""> | **Delete and moderation** | Delete your posts and comments; an admin tab sees and removes anything (the file in S3 goes too) |

## Architecture

<p align="center">
  <img src="docs/assets/architecture.svg" alt="Architecture: browser, EC2, ten Lambdas, RDS MySQL and S3 inside a VPC" width="100%">
</p>

The browser talks to three different places:

1. **EC2 (Apache)** only serves the static page: `index.html`, `app.js`, `style.css` and `config.js` with the Lambda URLs.
2. **The Lambdas**, through their HTTPS Function URLs, with JSON and an `Authorization: Bearer <token>` header. CORS only allows the frontend's origin.
3. **S3**, directly, with URLs that a Lambda signed for that user, that object and a few minutes.

The Lambdas run **inside the VPC** because RDS has no public access. The VPC has **no NAT gateway**, so the Lambdas have no way out to the internet; they reach S3 through a **Gateway VPC endpoint**. Every connection to RDS uses **TLS and checks that the certificate belongs to the real endpoint** (`ssl_verify_identity`).

Network rules, one security group per role:

| Security group | Inbound | Why |
|---|---|---|
| `p3-sg-ec2` | 80 from anywhere · 22 only from my IP | Public web, private SSH |
| `p3-sg-lambda` | **nothing** | Nobody connects to a Lambda over the network |
| `p3-sg-rds` | 3306 only from `p3-sg-ec2` and `p3-sg-lambda` | The database is reachable only from inside |

The code shared by all ten functions (DB connection, JSON responses, token parsing and session validation) lives once in a **Lambda layer**, `p3-layer`, together with PyMySQL and the RDS CA bundle. Session checking is therefore identical everywhere: the user always comes **from the token, never from what the client sends**.

## The 10 Lambdas

Five cover the core of the assignment and five are extras I added on top so it works like a real app. Together they expose **23 operations**. Full request and response formats are in [docs/API.md](docs/API.md).

| Lambda | Operations | What it does |
|---|---|---|
| `p3-login` | `POST` | Checks the password in constant time, applies the lockout, creates a 1-hour session |
| `p3-validate-session` | `GET` | Tells the page whether its token is still valid and whose it is |
| `p3-upload-url` | `POST` | Validates type and size and returns a presigned **PUT** URL; the server picks the key `users/<id>/<uuid>.<ext>` |
| `p3-create-post` | `POST` | Saves the post; if there is a file, asks S3 for its **real** owner folder, type and size, and deletes it if it lies |
| `p3-get-posts` | `GET` | My wall, newest first, with presigned **GET** URLs that expire in 10 minutes |
| `p3-register` | `POST` | Creates an account: names of 3-20 characters `a-z 0-9 _`, passwords of 8-128 that are not the name, same PBKDF2 as the rest |
| `p3-logout` | `POST` | Revokes the session in RDS |
| `p3-profile` | `GET` · `POST` | Reads any profile (bio, avatar, counters, do I follow them) and edits my own |
| `p3-social` | `search` · `following` · `feed` · `suggest` · `follow` · `unfollow` | Everything about finding and following people |
| `p3-interact` | `react` · `stats` · `comment` · `comments` · `delete_post` · `delete_comment` · `me` · `all` | Reactions, comments, deletion and moderation |

Grouping by topic (`p3-social`, `p3-interact`) with an `action` field keeps the number of functions, URLs and permissions small without mixing unrelated code.

## How the important flows work

**Uploading a photo or video.** The file never touches a Lambda: the Lambda only signs, and later checks what actually arrived.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant U as p3-upload-url
    participant S as S3 (private)
    participant C as p3-create-post
    participant D as RDS
    B->>U: POST {content_type, size} + token
    U->>D: validate session (SHA-256 of the token)
    U-->>B: presigned PUT URL for users/<my id>/<uuid>.ext (5 min)
    B->>S: PUT the file (Content-Type is part of the signature)
    B->>C: POST {texto, key} + token
    C->>C: key must start with users/<my id>/
    C->>S: HeadObject: real type and size
    alt type or size not allowed
        C->>S: DeleteObject (no garbage left)
        C-->>B: 400
    else ok
        C->>D: INSERT publicaciones
        C-->>B: 201 {id}
    end
```

**Logging in, with lockout.**

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant L as p3-login
    participant D as RDS
    B->>L: POST {username, password}
    L->>D: SELECT user, failed_attempts, locked_until
    alt locked
        L-->>B: 423 Locked
    else wrong password (3rd time in a row)
        L->>D: locked_until = now + 5 min
        L-->>B: 423 Locked
    else wrong password
        L->>D: failed_attempts + 1
        L-->>B: 401 (same message whether the user exists or not)
    else right password
        L->>D: reset counter · INSERT sesiones (SHA-256 of a 256-bit token, 1 h)
        L-->>B: 200 {token}
    end
```

**Seeing the feed.** `p3-social?action=feed` joins `seguidores` and `publicaciones` for the user in the token and signs a short-lived GET URL for each file; the browser then loads images and videos straight from S3. The internal S3 key is never sent to the client.

## Security: what stops what

| Threat | What stops it | Where |
|---|---|---|
| Stolen database dump | Only PBKDF2 hashes with salt; sessions stored as SHA-256 of the token | `sql/schema.sql`, `layer/p3common.py` |
| Password guessing | Lockout after 3 failures; same error for unknown user and wrong password; constant-time compare | `p3-login` |
| Copied token after logout | `revoked_at` in `sesiones`, checked on every call | `p3-logout`, `validate_session` |
| Acting as another user | The user ID always comes from the token, never from the request body | every Lambda |
| Writing into someone else's folder | The server decides the S3 key; `p3-create-post` rejects keys outside `users/<my id>/` | `p3-upload-url`, `p3-create-post` |
| Uploading a 2 GB "image" | Type and size are signed into the URL and re-checked with `HeadObject` afterwards | `p3-upload-url`, `p3-create-post` |
| Reading files without permission | Bucket private, public access blocked, SSE-S3; only presigned GETs of 10 minutes | S3, `p3-get-posts` |
| Commenting on strangers' posts | Reactions and comments only on your posts or on people you follow (`404` otherwise) | `p3-interact` |
| Fake admin | Admin is decided by an environment variable in the Lambda, not by the browser | `p3-interact` |
| XSS | Everything rendered with `textContent`, never `innerHTML` with user data; usernames limited to `a-z 0-9 _` at sign-up | `web/app.js`, `p3-register` |
| SQL injection | Parameterised queries everywhere; `%` in a search is escaped so it is not a wildcard | all Lambdas, `p3-social` |
| Sniffing the DB connection | TLS with certificate and hostname verification | `layer/p3common.py` |
| Reaching the DB from the internet | RDS not public; 3306 only from two security groups | VPC |

## Data model

Six InnoDB tables, all foreign keys `ON DELETE CASCADE`: deleting a post deletes its reactions and comments, and deleting a user deletes everything of theirs.

```mermaid
erDiagram
    usuarios ||--o{ sesiones : opens
    usuarios ||--o{ publicaciones : writes
    usuarios ||--o{ seguidores : "follows (follower_id)"
    usuarios ||--o{ seguidores : "is followed (followed_id)"
    usuarios ||--o{ reacciones : gives
    usuarios ||--o{ comentarios : writes
    publicaciones ||--o{ reacciones : receives
    publicaciones ||--o{ comentarios : receives
    usuarios {
        int id PK
        varchar username UK
        char pass_hash "PBKDF2-SHA256"
        char salt
        int iterations
        int failed_attempts
        datetime locked_until
        varchar bio
        varchar avatar_key
    }
    sesiones {
        char token_hash UK "SHA-256, never the token"
        datetime expires_at
        datetime revoked_at
    }
    publicaciones {
        varchar texto "max 1000"
        varchar media_key "users/id/uuid.ext"
        varchar media_type
        bigint media_size
    }
    seguidores {
        int follower_id PK
        int followed_id PK "CHECK not self"
    }
    reacciones {
        int user_id PK
        int post_id PK
        tinyint valor "1 or -1"
    }
    comentarios {
        int post_id
        varchar texto "max 500"
    }
```

Table and column names are in Spanish, as in the original assignment.

## Tests

**32 automated tests** with `unittest`, run against the real deployment (not mocks): HTTP status codes, signed vs. unsigned S3 access, lockout, revocation, ownership rules and the edge cases of every extra. Last run: **31 passed, 1 skipped on purpose** (the expired-token test needs a token that is more than an hour old, so it was checked by hand).

| Suite | What it covers |
|---|---|
| [`tests/pruebas.py`](tests/pruebas.py) · 16 | Apache serves the page · bad and good login, 1-hour token · no token or a made-up one gives `401` on **every** function · text, image and video posts · type, size and text limits · using someone else's file · private, sorted wall · S3 without signature `403`, presigned `200` · lockout after 3 failures |
| [`tests/pruebas_extras.py`](tests/pruebas_extras.py) · 16 | Sign-up rules, logout revocation, bio and avatar, search, follow, feed, likes, comments, unfollow, suggestions, deleting, moderation |

They need the deployed URLs in environment variables (see below) and ask for the test users' passwords on the keyboard: no credentials live in the repo. [`tests/demo_keke.py`](tests/demo_keke.py) fills the app with demo users, posts, follows, likes and comments, all through the same Lambdas the web uses.

## Repository layout

```
lambdas/<name>/lambda_function.py   the 10 functions
layer/p3common.py                   code shared through the p3-layer layer
sql/schema.sql                      users, sessions, posts
sql/schema_extras.sql               profile columns, follows, reactions, comments
sql/crear_usuarios.py               creates the first users (asks passwords, writes only hashes)
web/                                index.html, app.js, style.css, config.js
tests/                              the two test suites and the demo data script
docs/API.md                         every operation: request, response, status codes
docs/diagrams.py                    generates the SVGs in docs/assets
```

Code comments are in Spanish: this started as the final assignment of *Distributed Systems Programming* in my Software Engineering (Cybersecurity) degree at U-tad, 2026. The design, the extras and everything in this repo go beyond what was required.

## Deploying it yourself

Built and tested in an AWS Academy Learner Lab (`us-east-1`, `LabRole`), so permissions are the lab's; in a normal account each function would get its own minimal IAM role.

1. **Network**: the three security groups above and a **Gateway endpoint for S3** in the default VPC.
2. **RDS**: MySQL 8.4 (`db.t4g.micro` is enough), no public access, database `p3db`. From the EC2: `mysql ... p3db < sql/schema.sql`, then `sql/schema_extras.sql`, then create users with `python3 sql/crear_usuarios.py`.
3. **S3**: a private bucket with public access blocked, SSE-S3, and CORS allowing `PUT` and `GET` from the frontend origin with the `content-type` header.
4. **Layer**: on the EC2 (same x86_64 as Lambda), `pip install pymysql -t python/`, add `layer/p3common.py` to `python/` and the RDS `global-bundle.pem` at the root, zip it and publish it as `p3-layer`.
5. **Lambdas**: Python 3.12, the layer, inside the VPC with `p3-sg-lambda`, environment variables `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` (plus `BUCKET` where S3 is used and `ADMIN_USER` for `p3-interact`), and a Function URL with CORS restricted to the frontend origin.
6. **Frontend**: Apache on the EC2; copy `web/` to `/var/www/html` and put your Function URLs in `web/config.js`. Extras whose URL is left empty are simply hidden.
7. **Tests**: export `KEKE_EC2`, `KEKE_BUCKET_URL` and `KEKE_<NAME>_URL` for each function (for example `KEKE_LOGIN_URL`), then `python3 tests/pruebas.py` and `python3 tests/pruebas_extras.py`.

To clean up: delete the Lambdas and their URLs, the layer, the bucket (empty it first), the RDS instance, the EC2, the endpoint and the security groups, in that order.

## What I would change at scale

- **Connections**: each invocation opens and closes a MySQL connection. With real traffic I would reuse connections between invocations or put **RDS Proxy** in front.
- **Availability**: RDS Multi-AZ, and the frontend on S3 + CloudFront (which also gives HTTPS on a custom domain) instead of a single EC2.
- **Entry point**: API Gateway instead of Function URLs, to rate-limit per user and stop brute force before it reaches the login.
- **Housekeeping**: a job that deletes expired sessions and an S3 lifecycle rule for uploads that were never posted.
- **Pagination**: real cursors instead of the fixed limit of 50 posts.

---

Alfredo Muñoz · [portfolio](https://alfredomunoz.pages.dev/en/projects/red-social-aws/) · [GitHub](https://github.com/Avocado911)
