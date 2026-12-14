# p3-social · extras: busqueda, seguidores y publicaciones de seguidos
# GET  ?action=search&q=texto  -> usuarios cuyo nombre empieza por q (y si los sigo)
# GET  ?action=following       -> a quien sigo
# GET  ?action=feed            -> publicaciones de la gente que sigo, la mas reciente primero
# GET  ?action=suggest         -> usuarios que aun no sigo (los mas seguidos y los nuevos primero)
# POST {action: follow|unfollow, username} con token
import os

import boto3
from botocore.config import Config

from p3common import get_conn, get_token, parse_body, respond, validate_session

BUCKET = os.environ["BUCKET"]
READ_SECONDS = 600
s3 = boto3.client("s3", config=Config(signature_version="s3v4"))


def presign(key):
    if not key:
        return None
    return s3.generate_presigned_url("get_object", Params={"Bucket": BUCKET, "Key": key},
                                     ExpiresIn=READ_SECONDS)


def search(cur, me, q):
    q = q.strip().lower()
    if not 1 <= len(q) <= 20:
        return respond(400, {"error": "Escribe entre 1 y 20 caracteres"})
    # el % y el _ de LIKE se escapan para que busquen el caracter tal cual
    pattern = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    cur.execute(
        "SELECT u.username, u.bio, u.avatar_key, "
        "EXISTS(SELECT 1 FROM seguidores WHERE follower_id = %s AND followed_id = u.id) AS is_following "
        "FROM usuarios u WHERE u.username LIKE %s AND u.id <> %s ORDER BY u.username LIMIT 20",
        (me["user_id"], pattern, me["user_id"]),
    )
    users = cur.fetchall()
    for u in users:
        u["avatar_url"] = presign(u.pop("avatar_key"))
        u["is_following"] = bool(u["is_following"])
    return respond(200, {"users": users})


def following(cur, me):
    cur.execute(
        "SELECT u.username, u.avatar_key FROM seguidores s JOIN usuarios u ON u.id = s.followed_id "
        "WHERE s.follower_id = %s ORDER BY u.username",
        (me["user_id"],),
    )
    users = cur.fetchall()
    for u in users:
        u["avatar_url"] = presign(u.pop("avatar_key"))
    return respond(200, {"users": users})


def suggest(cur, me):
    # sugerencias: ni yo ni a quien ya sigo; primero los que mas seguidores tienen y luego los nuevos
    cur.execute(
        "SELECT u.username, u.bio, u.avatar_key, "
        "(SELECT COUNT(*) FROM seguidores WHERE followed_id = u.id) AS followers, "
        "(SELECT COUNT(*) FROM publicaciones WHERE user_id = u.id) AS posts "
        "FROM usuarios u WHERE u.id <> %s AND u.username NOT LIKE 'prueba\\_%%' "
        "AND NOT EXISTS(SELECT 1 FROM seguidores WHERE follower_id = %s AND followed_id = u.id) "
        "ORDER BY followers DESC, u.created_at DESC LIMIT 6",
        (me["user_id"], me["user_id"]),
    )
    users = cur.fetchall()
    for u in users:
        u["avatar_url"] = presign(u.pop("avatar_key"))
        u["is_following"] = False
    return respond(200, {"users": users})


def feed(cur, me):
    # solo publicaciones de quien sigo; el user_id sale del token, no del cliente
    cur.execute(
        "SELECT p.id, p.texto, p.media_key, p.media_type, p.created_at, u.username, u.avatar_key, "
        "(SELECT COUNT(*) FROM reacciones WHERE post_id = p.id AND valor = 1) AS likes, "
        "(SELECT COUNT(*) FROM reacciones WHERE post_id = p.id AND valor = -1) AS dislikes, "
        "(SELECT valor FROM reacciones WHERE post_id = p.id AND user_id = %s) AS my_reaction, "
        "(SELECT COUNT(*) FROM comentarios WHERE post_id = p.id) AS comments "
        "FROM publicaciones p "
        "JOIN seguidores s ON s.followed_id = p.user_id AND s.follower_id = %s "
        "JOIN usuarios u ON u.id = p.user_id "
        "ORDER BY p.created_at DESC, p.id DESC LIMIT 50",
        (me["user_id"], me["user_id"]),
    )
    posts = cur.fetchall()
    for p in posts:
        p["media_url"] = presign(p.pop("media_key"))
        p["avatar_url"] = presign(p.pop("avatar_key"))
    return respond(200, {"posts": posts})


def follow(cur, me, username, on):
    cur.execute("SELECT id FROM usuarios WHERE username = %s", (username,))
    target = cur.fetchone()
    if target is None:
        return respond(404, {"error": "Ese usuario no existe"})
    if target["id"] == me["user_id"]:
        return respond(400, {"error": "No puedes seguirte a ti mismo"})
    if on:
        # INSERT IGNORE: seguir dos veces no da error ni duplica
        cur.execute("INSERT IGNORE INTO seguidores (follower_id, followed_id) VALUES (%s, %s)",
                    (me["user_id"], target["id"]))
    else:
        cur.execute("DELETE FROM seguidores WHERE follower_id = %s AND followed_id = %s",
                    (me["user_id"], target["id"]))
    print(f"user {me['user_id']} {'sigue' if on else 'deja de seguir'} a {target['id']}")
    return respond(200, {"username": username, "is_following": on})


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    conn = get_conn()
    try:
        me = validate_session(conn, get_token(event))
        if me is None:
            return respond(401, {"error": "Sesion no valida o caducada"})
        with conn.cursor() as cur:
            if method == "POST":
                body = parse_body(event)
                if body is None:
                    return respond(400, {"error": "JSON no valido"})
                action = body.get("action")
                if action not in ("follow", "unfollow"):
                    return respond(400, {"error": "action debe ser follow o unfollow"})
                return follow(cur, me, str(body.get("username", "")).strip().lower(), action == "follow")
            qs = event.get("queryStringParameters") or {}
            action = qs.get("action")
            if action == "search":
                return search(cur, me, qs.get("q", ""))
            if action == "following":
                return following(cur, me)
            if action == "feed":
                return feed(cur, me)
            if action == "suggest":
                return suggest(cur, me)
            return respond(400, {"error": "action debe ser search, following, feed o suggest"})
    finally:
        conn.close()
