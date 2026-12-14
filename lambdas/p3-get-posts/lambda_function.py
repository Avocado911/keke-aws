# p3-get-posts · GET con token -> publicaciones del usuario, la mas reciente primero
# Cada fichero va con una URL prefirmada de lectura que caduca
import os

import boto3
from botocore.config import Config

from p3common import get_conn, get_token, respond, validate_session

BUCKET = os.environ["BUCKET"]
READ_SECONDS = 600  # las URLs de lectura valen 10 min
s3 = boto3.client("s3", config=Config(signature_version="s3v4"))


def lambda_handler(event, context):
    conn = get_conn()
    try:
        user = validate_session(conn, get_token(event))
        if user is None:
            return respond(401, {"error": "Sesion no valida o caducada"})
        with conn.cursor() as cur:
            # solo las del usuario del token, nunca las de otro
            cur.execute(
                "SELECT id, texto, media_key, media_type, created_at FROM publicaciones "
                "WHERE user_id = %s ORDER BY created_at DESC, id DESC LIMIT 50",
                (user["user_id"],),
            )
            posts = cur.fetchall()
    finally:
        conn.close()

    for p in posts:
        key = p.pop("media_key")
        p["media_url"] = s3.generate_presigned_url(
            "get_object", Params={"Bucket": BUCKET, "Key": key}, ExpiresIn=READ_SECONDS
        ) if key else None
    return respond(200, {"username": user["username"], "posts": posts})
