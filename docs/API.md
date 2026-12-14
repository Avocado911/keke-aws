# API reference

Every function is called through its **Function URL** (HTTPS). Bodies are JSON. "Token" means the header `Authorization: Bearer <token>` returned by `p3-login`; the user is always taken from the token, never from the body. Errors come back as `{"error": "<message>"}`.

Common answers on every authenticated operation: `401` if the token is missing, made up, expired or revoked · `400` if the JSON is not valid.

## Core

### `p3-login`

`POST {"username", "password"}`

| Status | Body | When |
|---|---|---|
| `200` | `{"token", "username", "expires_in": 3600}` | Right password. The token is 256 random bits; only its SHA-256 is stored |
| `401` | | Wrong password **or** unknown user (same message, on purpose) |
| `423` | `{"locked_until"}` | Third failure in a row, or the account is still locked (5 minutes) |
| `400` | | Missing username or password |

### `p3-validate-session`

`GET` + token → `200 {"user_id", "username", "expires_at"}` · `401`.

### `p3-upload-url`

`POST {"content_type", "size", "purpose"?}` + token

| Field | Rules |
|---|---|
| `content_type` | `image/jpeg`, `image/png`, `image/webp` (up to 10 MiB) or `video/mp4` (up to 50 MiB) |
| `size` | Bytes, integer, within the limit of its type |
| `purpose` | `post` (default) or `avatar` (images only, goes to `users/<id>/avatar/`) |

`200 {"upload_url", "key", "expires_in": 300}`: a presigned **PUT** with the `Content-Type` signed in, valid for 5 minutes. The key `users/<id>/<uuid>.<ext>` is chosen by the server. `400` for a type or size that is not allowed.

### `p3-create-post`

`POST {"texto", "key"?}` + token

| Status | When |
|---|---|
| `201 {"id"}` | Saved |
| `400` | Text empty or longer than 1,000 characters · file does not exist in S3 · real type or size not allowed (the object is deleted) · the key is an avatar |
| `403` | The key is not inside `users/<my id>/` |

### `p3-get-posts`

`GET` + token → `200 {"username", "posts": [{"id", "texto", "media_type", "created_at", "media_url"}]}`. Only the user's own posts, newest first, at most 50. `media_url` is a presigned GET valid for 10 minutes; the S3 key is not sent.

## Extras

### `p3-register`

`POST {"username", "password"}` → `201 {"username"}` · `400` if the name is not 3-20 characters of `a-z`, `0-9` or `_`, or the password is not 8-128 characters or equals the name · `409` name taken. Does not log in: the client calls `p3-login` afterwards.

### `p3-logout`

`POST` + token → `200 {"revoked": true}`. From that moment the token gets `401` everywhere, even if someone copied it. `401` if it was already revoked or expired.

### `p3-profile`

| Call | Answer |
|---|---|
| `GET` + token, `?username=` optional (own profile if absent) | `200 {"username", "bio", "avatar_url", "posts", "followers", "following", "is_following", "is_me"}` · `404` |
| `POST {"bio"?, "avatar_key"?}` + token | `200` with the updated profile · `400` bio over 300 characters or file not valid · `403` avatar outside the user's folder |

### `p3-social`

All with token.

| Call | Answer |
|---|---|
| `GET ?action=search&q=` | `200 {"users": [{"username", "bio", "avatar_url", "is_following"}]}`: names starting with `q` (a `%` in `q` is literal) |
| `GET ?action=following` | Who I follow |
| `GET ?action=suggest` | Up to 6 users I do not follow yet, most followed and newest first, with `followers` and `posts` |
| `GET ?action=feed` | `200 {"posts": [{"id", "texto", "media_url", "media_type", "created_at", "username", "avatar_url", "likes", "dislikes", "my_reaction", "comments"}]}` |
| `POST {"action": "follow" \| "unfollow", "username"}` | `200 {"username", "is_following"}` · `400` following yourself · `404` unknown user. Following twice does not duplicate |

### `p3-interact`

All with token. Reacting and commenting are only allowed on your own posts or on posts by people you follow (`404` otherwise).

| Call | Answer |
|---|---|
| `POST {"action": "react", "post_id", "valor": 1 \| -1 \| 0}` | `200 {"id", "likes", "dislikes", "my_reaction", "comments"}`. `0` removes the reaction; switching like ↔ dislike never counts twice |
| `POST {"action": "comment", "post_id", "texto"}` | `201 {"id"}` · `400` empty or over 500 characters |
| `GET ?action=comments&post_id=` | `200 {"comments": [{"id", "username", "texto", "created_at", "can_delete"}]}`, oldest first |
| `GET ?action=stats&ids=1,2,3` | Counters for several posts at once |
| `POST {"action": "delete_post", "post_id"}` | `200 {"deleted"}`: author or admin; deletes the file in S3 and, by cascade, its reactions and comments |
| `POST {"action": "delete_comment", "comment_id"}` | `200`: the comment's author, the post's author or the admin |
| `GET ?action=me` | `200 {"username", "is_admin"}`, only used by the page to show buttons |
| `GET ?action=all` | `200 {"posts"}`: the last 50 posts of everyone, admin only (`403` otherwise) |

The admin is the user named in the `ADMIN_USER` environment variable of the Lambda: the browser cannot claim it.
