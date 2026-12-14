# Codigo comun de las 5 Lambdas de la practica 3 (va dentro de la capa p3-layer)
# La capa se monta en /opt: este fichero queda en /opt/python y el certificado en /opt
import base64
import hashlib
import json
import os

import pymysql

CA_PATH = "/opt/global-bundle.pem"  # CA de RDS para verificar el TLS

# tipos permitidos y su tamano maximo (enunciado: imagen 10 MiB, video 50 MiB)
ALLOWED_TYPES = {
    "image/jpeg": ("jpg", 10 * 1024 * 1024),
    "image/png": ("png", 10 * 1024 * 1024),
    "image/webp": ("webp", 10 * 1024 * 1024),
    "video/mp4": ("mp4", 50 * 1024 * 1024),
}
MAX_TEXT = 1000


def get_conn():
    # conexion a RDS siempre con TLS y comprobando que el certificado es del endpoint real
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=3306,
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ["DB_NAME"],
        ssl={"ca": CA_PATH},
        ssl_verify_cert=True,
        ssl_verify_identity=True,
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
        connect_timeout=5,
    )


def respond(status, body):
    # las cabeceras CORS las pone la Function URL, aqui no se repiten
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, default=str),
    }


def parse_body(event):
    # la Function URL puede mandar el cuerpo en base64
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode()
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def hash_token(token):
    # en RDS solo se guarda el SHA-256 del token, nunca el token
    return hashlib.sha256(token.encode()).hexdigest()


def get_token(event):
    # el token llega en la cabecera Authorization: Bearer <token>
    headers = event.get("headers") or {}
    auth = headers.get("authorization") or headers.get("Authorization") or ""
    if not auth.startswith("Bearer "):
        return None
    token = auth[7:].strip()
    return token or None


def validate_session(conn, token):
    # devuelve el usuario si el token existe, no ha caducado y no esta revocado
    # el id de usuario sale de aqui, nunca de lo que mande el cliente
    if not token:
        return None
    with conn.cursor() as cur:
        cur.execute(
            "SELECT s.user_id, u.username, s.expires_at "
            "FROM sesiones s JOIN usuarios u ON u.id = s.user_id "
            "WHERE s.token_hash = %s AND s.revoked_at IS NULL "
            "AND s.expires_at > UTC_TIMESTAMP()",
            (hash_token(token),),
        )
        return cur.fetchone()
