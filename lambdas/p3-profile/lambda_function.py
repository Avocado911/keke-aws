# p3-profile · extra: perfil y avatar en S3
# GET  ?username=x (sin parametro, el propio) -> bio, avatar, contadores y si lo sigo
# POST {bio?, avatar_key?} con token          -> cambia la bio y/o el avatar del usuario del token
import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from p3common import ALLOWED_TYPES, get_conn, get_token, parse_body, respond, validate_session

BUCKET = os.environ["BUCKET"]
READ_SECONDS = 600
MAX_BIO = 300
s3 = boto3.client("s3", config=Config(signature_version="s3v4"))


def avatar_url(key):
    # el avatar tambien es privado: se ve con URL prefirmada de 10 min
    if not key:
        return None
    return s3.generate_presigned_url("get_object", Params={"Bucket": BUCKET, "Key": key},
                                     ExpiresIn=READ_SECONDS)


def get_profile(conn, me, username):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT u.id, u.username, u.bio, u.avatar_key, u.created_at, "
            "(SELECT COUNT(*) FROM publicaciones WHERE user_id = u.id) AS posts, "
            "(SELECT COUNT(*) FROM seguidores WHERE followed_id = u.id) AS followers, "
            "(SELECT COUNT(*) FROM seguidores WHERE follower_id = u.id) AS following, "
            "EXISTS(SELECT 1 FROM seguidores WHERE follower_id = %s AND followed_id = u.id) AS is_following "
            "FROM usuarios u WHERE u.username = %s",
            (me["user_id"], username),
        )
        p = cur.fetchone()
    if p is None:
        return respond(404, {"error": "Ese usuario no existe"})
    p["avatar_url"] = avatar_url(p.pop("avatar_key"))
    p["is_me"] = p.pop("id") == me["user_id"]
    p["is_following"] = bool(p["is_following"])
    return respond(200, p)


def update_profile(conn, me, body):
    sets, params = [], []
    old_avatar = None
    if "bio" in body:
        bio = str(body.get("bio") or "").strip()
        if len(bio) > MAX_BIO:
            return respond(400, {"error": f"La bio tiene como mucho {MAX_BIO} caracteres"})
        sets.append("bio = %s")
        params.append(bio or None)
    if "avatar_key" in body:
        key = body.get("avatar_key")
        # solo un avatar subido a la carpeta avatar/ del propio usuario
        if not isinstance(key, str) or not key.startswith(f"users/{me['user_id']}/avatar/"):
            return respond(403, {"error": "Ese fichero no es tu avatar"})
        try:
            head = s3.head_object(Bucket=BUCKET, Key=key)
        except ClientError:
            return respond(400, {"error": "El fichero no existe en S3"})
        ctype = head.get("ContentType")
        if not str(ctype).startswith("image/") or ctype not in ALLOWED_TYPES \
                or head["ContentLength"] > ALLOWED_TYPES[ctype][1]:
            s3.delete_object(Bucket=BUCKET, Key=key)
            return respond(400, {"error": "El avatar tiene que ser JPEG, PNG o WebP de 10 MiB como mucho"})
        with conn.cursor() as cur:
            cur.execute("SELECT avatar_key FROM usuarios WHERE id = %s", (me["user_id"],))
            old_avatar = cur.fetchone()["avatar_key"]
        sets.append("avatar_key = %s")
        params.append(key)
    if not sets:
        return respond(400, {"error": "Nada que cambiar (bio o avatar_key)"})

    with conn.cursor() as cur:
        cur.execute(f"UPDATE usuarios SET {', '.join(sets)} WHERE id = %s", (*params, me["user_id"]))
    if old_avatar and old_avatar != body.get("avatar_key"):
        s3.delete_object(Bucket=BUCKET, Key=old_avatar)  # el avatar viejo no se queda en el bucket
    print(f"perfil actualizado de user {me['user_id']}: {', '.join(s.split(' ')[0] for s in sets)}")
    return get_profile(conn, me, me["username"])


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    conn = get_conn()
    try:
        me = validate_session(conn, get_token(event))
        if me is None:
            return respond(401, {"error": "Sesion no valida o caducada"})
        if method == "POST":
            body = parse_body(event)
            if body is None:
                return respond(400, {"error": "JSON no valido"})
            return update_profile(conn, me, body)
        qs = event.get("queryStringParameters") or {}
        return get_profile(conn, me, str(qs.get("username") or me["username"]).lower())
    finally:
        conn.close()
