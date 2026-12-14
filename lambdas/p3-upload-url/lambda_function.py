# p3-upload-url · POST {content_type, size, purpose?} con token -> URL prefirmada de subida a S3
# La clave la decide el servidor: users/<id>/<uuid>.<ext>, asi nadie escribe en carpeta ajena
# Extra perfil: con purpose "avatar" solo admite imagen y la clave va a users/<id>/avatar/
import os
import uuid

import boto3
from botocore.config import Config

from p3common import ALLOWED_TYPES, get_conn, get_token, parse_body, respond, validate_session

BUCKET = os.environ["BUCKET"]
UPLOAD_SECONDS = 300  # la URL de subida vale 5 min
s3 = boto3.client("s3", config=Config(signature_version="s3v4"))


def lambda_handler(event, context):
    conn = get_conn()
    try:
        user = validate_session(conn, get_token(event))
    finally:
        conn.close()
    if user is None:
        return respond(401, {"error": "Sesion no valida o caducada"})

    body = parse_body(event)
    if body is None:
        return respond(400, {"error": "JSON no valido"})
    content_type = body.get("content_type")
    size = body.get("size")
    if content_type not in ALLOWED_TYPES:
        return respond(400, {"error": "Tipo no permitido (JPEG, PNG, WebP o MP4)"})
    ext, max_size = ALLOWED_TYPES[content_type]
    if not isinstance(size, int) or size <= 0 or size > max_size:
        return respond(400, {"error": f"Tamano no permitido (maximo {max_size // (1024 * 1024)} MiB)"})

    purpose = body.get("purpose", "post")
    if purpose not in ("post", "avatar"):
        return respond(400, {"error": "purpose debe ser post o avatar"})
    if purpose == "avatar" and not content_type.startswith("image/"):
        return respond(400, {"error": "El avatar tiene que ser una imagen"})

    folder = f"users/{user['user_id']}/" + ("avatar/" if purpose == "avatar" else "")
    key = f"{folder}{uuid.uuid4()}.{ext}"
    # el Content-Type va firmado: el navegador tiene que mandar el mismo
    url = s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": BUCKET, "Key": key, "ContentType": content_type},
        ExpiresIn=UPLOAD_SECONDS,
    )
    print(f"URL de subida para user {user['user_id']}: {key}")
    return respond(200, {"upload_url": url, "key": key, "expires_in": UPLOAD_SECONDS})
