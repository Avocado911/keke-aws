# p3-interact · extras: likes/dislikes y comentarios
# Solo se puede reaccionar o comentar en publicaciones propias o de alguien a quien sigo
# POST {action: react, post_id, valor: 1 | -1 | 0}  (0 quita la reaccion)
# POST {action: comment, post_id, texto}
# GET  ?action=comments&post_id=N   -> comentarios, el mas antiguo primero
# GET  ?action=stats&ids=1,2,3      -> likes, dislikes, mi reaccion y n.º de comentarios
# POST {action: delete_post, post_id}       -> borra la publicacion (autor o admin) y su fichero de S3
# POST {action: delete_comment, comment_id} -> borra el comentario (su autor, el de la publicacion o admin)
# GET  ?action=me                   -> {is_admin}: la web solo lo usa para pintar botones
# GET  ?action=all                  -> moderacion: las ultimas 50 publicaciones de todos (solo admin)
# El admin es el usuario de la variable de entorno ADMIN_USER: lo decide la Lambda, no el navegador
import os

import boto3
from botocore.config import Config

from p3common import get_conn, get_token, parse_body, respond, validate_session

MAX_COMMENT = 500
BUCKET = os.environ["BUCKET"]
ADMIN_USER = os.environ.get("ADMIN_USER", "")
READ_SECONDS = 600
s3 = boto3.client("s3", config=Config(signature_version="s3v4"))


def is_admin(me):
    return bool(ADMIN_USER) and me["username"] == ADMIN_USER


def presign(key):
    if not key:
        return None
    return s3.generate_presigned_url("get_object", Params={"Bucket": BUCKET, "Key": key},
                                     ExpiresIn=READ_SECONDS)


def can_see(cur, me, post_id):
    # la misma regla que el muro y el feed: es mia o sigo a su autor; el admin las ve todas
    user_id = me["user_id"]
    if is_admin(me):
        cur.execute("SELECT 1 FROM publicaciones WHERE id = %s", (post_id,))
        return cur.fetchone() is not None
    cur.execute(
        "SELECT 1 FROM publicaciones p WHERE p.id = %s AND (p.user_id = %s OR EXISTS("
        "SELECT 1 FROM seguidores WHERE follower_id = %s AND followed_id = p.user_id))",
        (post_id, user_id, user_id),
    )
    return cur.fetchone() is not None


def to_id(value):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def react(cur, me, post_id, valor):
    if valor not in (1, -1, 0):
        return respond(400, {"error": "valor debe ser 1, -1 o 0"})
    if valor == 0:
        cur.execute("DELETE FROM reacciones WHERE user_id = %s AND post_id = %s", (me["user_id"], post_id))
    else:
        # una reaccion por persona: si ya habia, se cambia
        cur.execute(
            "INSERT INTO reacciones (user_id, post_id, valor) VALUES (%s, %s, %s) "
            "ON DUPLICATE KEY UPDATE valor = VALUES(valor)",
            (me["user_id"], post_id, valor),
        )
    print(f"user {me['user_id']} reacciona {valor} a post {post_id}")
    return respond(200, stats(cur, me, [post_id])[0])


def comment(cur, me, post_id, texto):
    texto = str(texto or "").strip()
    if not 1 <= len(texto) <= MAX_COMMENT:
        return respond(400, {"error": f"El comentario debe tener entre 1 y {MAX_COMMENT} caracteres"})
    cur.execute("INSERT INTO comentarios (post_id, user_id, texto) VALUES (%s, %s, %s)",
                (post_id, me["user_id"], texto))
    comment_id = cur.lastrowid
    print(f"comentario {comment_id} de user {me['user_id']} en post {post_id}")
    return respond(201, {"id": comment_id})


def comments(cur, me, post_id):
    # can_delete: lo puede borrar su autor, el autor de la publicacion o el admin
    cur.execute(
        "SELECT c.id, c.texto, c.created_at, u.username, "
        "(c.user_id = %s OR p.user_id = %s) AS can_delete FROM comentarios c "
        "JOIN usuarios u ON u.id = c.user_id JOIN publicaciones p ON p.id = c.post_id "
        "WHERE c.post_id = %s ORDER BY c.created_at, c.id LIMIT 100",
        (me["user_id"], me["user_id"], post_id),
    )
    rows = cur.fetchall()
    for c in rows:
        c["can_delete"] = bool(c["can_delete"]) or is_admin(me)
    return respond(200, {"comments": rows})


def delete_post(cur, me, post_id):
    cur.execute("SELECT user_id, media_key FROM publicaciones WHERE id = %s", (post_id,))
    post = cur.fetchone()
    # 404 tambien si no es mia: no se revela si existe
    if post is None or (post["user_id"] != me["user_id"] and not is_admin(me)):
        return respond(404, {"error": "Publicacion no encontrada"})
    # reacciones y comentarios se van solos por el ON DELETE CASCADE
    cur.execute("DELETE FROM publicaciones WHERE id = %s", (post_id,))
    if post["media_key"]:
        s3.delete_object(Bucket=BUCKET, Key=post["media_key"])  # el fichero no se queda huerfano
    print(f"post {post_id} borrado por user {me['user_id']}{' (admin)' if is_admin(me) else ''}")
    return respond(200, {"deleted": post_id})


def delete_comment(cur, me, comment_id):
    cur.execute(
        "SELECT c.user_id, p.user_id AS post_owner FROM comentarios c "
        "JOIN publicaciones p ON p.id = c.post_id WHERE c.id = %s",
        (comment_id,),
    )
    c = cur.fetchone()
    if c is None or me["user_id"] not in (c["user_id"], c["post_owner"]) and not is_admin(me):
        return respond(404, {"error": "Comentario no encontrado"})
    cur.execute("DELETE FROM comentarios WHERE id = %s", (comment_id,))
    print(f"comentario {comment_id} borrado por user {me['user_id']}")
    return respond(200, {"deleted": comment_id})


def all_posts(cur, me):
    # vista de moderacion: lo de todo el mundo, solo para el admin
    if not is_admin(me):
        return respond(403, {"error": "Solo el administrador"})
    cur.execute(
        "SELECT p.id, p.texto, p.media_key, p.media_type, p.created_at, u.username, u.avatar_key "
        "FROM publicaciones p JOIN usuarios u ON u.id = p.user_id "
        "ORDER BY p.created_at DESC, p.id DESC LIMIT 50"
    )
    posts = cur.fetchall()
    for p in posts:
        p["media_url"] = presign(p.pop("media_key"))
        p["avatar_url"] = presign(p.pop("avatar_key"))
    return respond(200, {"posts": posts})


def stats(cur, me, ids):
    # solo de las que puedo ver; las demas no aparecen en la respuesta (el admin, todas)
    marks = ", ".join(["%s"] * len(ids))
    cur.execute(
        "SELECT p.id, "
        "(SELECT COUNT(*) FROM reacciones WHERE post_id = p.id AND valor = 1) AS likes, "
        "(SELECT COUNT(*) FROM reacciones WHERE post_id = p.id AND valor = -1) AS dislikes, "
        "(SELECT valor FROM reacciones WHERE post_id = p.id AND user_id = %s) AS my_reaction, "
        "(SELECT COUNT(*) FROM comentarios WHERE post_id = p.id) AS comments "
        f"FROM publicaciones p WHERE p.id IN ({marks}) AND (%s OR p.user_id = %s OR EXISTS("
        "SELECT 1 FROM seguidores WHERE follower_id = %s AND followed_id = p.user_id))",
        (me["user_id"], *ids, is_admin(me), me["user_id"], me["user_id"]),
    )
    return cur.fetchall()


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
                if action == "delete_comment":
                    comment_id = to_id(body.get("comment_id"))
                    if comment_id is None:
                        return respond(400, {"error": "Hace falta comment_id"})
                    return delete_comment(cur, me, comment_id)
                post_id = to_id(body.get("post_id"))
                if action not in ("react", "comment", "delete_post") or post_id is None:
                    return respond(400, {"error": "Hace falta action (react, comment o delete_post) y post_id"})
                if action == "delete_post":
                    return delete_post(cur, me, post_id)
                # 404 tanto si no existe como si no la puedo ver: no se revela cual
                if not can_see(cur, me, post_id):
                    return respond(404, {"error": "Publicacion no encontrada"})
                if action == "react":
                    return react(cur, me, post_id, body.get("valor"))
                return comment(cur, me, post_id, body.get("texto"))

            qs = event.get("queryStringParameters") or {}
            action = qs.get("action")
            if action == "comments":
                post_id = to_id(qs.get("post_id"))
                if post_id is None or not can_see(cur, me, post_id):
                    return respond(404, {"error": "Publicacion no encontrada"})
                return comments(cur, me, post_id)
            if action == "stats":
                ids = [to_id(x) for x in str(qs.get("ids", "")).split(",") if x]
                if not ids or None in ids or len(ids) > 50:
                    return respond(400, {"error": "ids: de 1 a 50 numeros separados por comas"})
                return respond(200, {"stats": stats(cur, me, ids)})
            if action == "me":
                return respond(200, {"username": me["username"], "is_admin": is_admin(me)})
            if action == "all":
                return all_posts(cur, me)
            return respond(400, {"error": "action debe ser comments, stats, me o all"})
    finally:
        conn.close()
