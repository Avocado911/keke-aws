# p3-validate-session · GET con Authorization: Bearer <token>
# Dice si la sesion sigue valida y de quien es
from p3common import get_conn, get_token, respond, validate_session


def lambda_handler(event, context):
    conn = get_conn()
    try:
        user = validate_session(conn, get_token(event))
    finally:
        conn.close()
    if user is None:
        return respond(401, {"error": "Sesion no valida o caducada"})
    return respond(200, {"user_id": user["user_id"], "username": user["username"],
                         "expires_at": user["expires_at"]})
