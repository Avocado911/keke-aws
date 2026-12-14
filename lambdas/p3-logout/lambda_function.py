# p3-logout · POST con token -> revoca la sesion en RDS (mejora opcional del enunciado)
# Despues de esto el token ya no vale aunque alguien lo hubiera copiado
from p3common import get_conn, get_token, hash_token, respond


def lambda_handler(event, context):
    token = get_token(event)
    if not token:
        return respond(401, {"error": "Sesion no valida o caducada"})
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE sesiones SET revoked_at = UTC_TIMESTAMP() "
                "WHERE token_hash = %s AND revoked_at IS NULL AND expires_at > UTC_TIMESTAMP()",
                (hash_token(token),),
            )
            revoked = cur.rowcount
    finally:
        conn.close()
    if not revoked:
        return respond(401, {"error": "Sesion no valida o caducada"})
    print("sesion revocada")
    return respond(200, {"revoked": True})
