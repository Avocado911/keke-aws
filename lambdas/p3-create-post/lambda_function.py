# p3-create-post · POST {texto, key?} con token -> guarda la publicacion en RDS
# Si hay fichero, comprueba en S3 que existe, que es del usuario y su tipo y tamano reales
import os

import boto3
from botocore.exceptions import ClientError

from p3common import (ALLOWED_TYPES, MAX_TEXT, get_conn, get_token, parse_body,
                      respond, validate_session)

BUCKET = os.environ["BUCKET"]
s3 = boto3.client("s3")


def lambda_handler(event, context):
    body = parse_body(event)
    if body is None:
        return respond(400, {"error": "JSON no valido"})
    texto = str(body.get("texto", "")).strip()
    key = body.get("key") or None
    if not texto or len(texto) > MAX_TEXT:
        return respond(400, {"error": f"El texto debe tener entre 1 y {MAX_TEXT} caracteres"})

    conn = get_conn()
    try:
        user = validate_session(conn, get_token(event))
        if user is None:
            return respond(401, {"error": "Sesion no valida o caducada"})

        media_type = media_size = None
        if key is not None:
            # dueno: la clave tiene que estar en la carpeta del usuario autenticado
            if not isinstance(key, str) or not key.startswith(f"users/{user['user_id']}/"):
                return respond(403, {"error": "El fichero no es tuyo"})
            # extra perfil: la carpeta avatar/ es solo para el avatar, no para publicaciones
            if "/avatar/" in key:
                return respond(400, {"error": "Ese fichero es un avatar"})
            # existencia, tipo y tamano: lo que dice S3, no lo que dice el cliente
            try:
                head = s3.head_object(Bucket=BUCKET, Key=key)
            except ClientError:
                return respond(400, {"error": "El fichero no existe en S3"})
            media_type = head.get("ContentType")
            media_size = head["ContentLength"]
            if media_type not in ALLOWED_TYPES or media_size > ALLOWED_TYPES[media_type][1]:
                s3.delete_object(Bucket=BUCKET, Key=key)  # no dejo basura en el bucket
                return respond(400, {"error": "Tipo o tamano no permitido"})

        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO publicaciones (user_id, texto, media_key, media_type, media_size) "
                "VALUES (%s, %s, %s, %s, %s)",
                (user["user_id"], texto, key, media_type, media_size),
            )
            post_id = cur.lastrowid
        print(f"publicacion {post_id} de user {user['user_id']} (fichero: {key})")
        return respond(201, {"id": post_id})
    finally:
        conn.close()
