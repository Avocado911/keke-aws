# p3-login · POST {username, password} -> token de sesion de 1 h
# Bloquea la cuenta 5 min tras 3 intentos fallidos seguidos
import hashlib
import hmac
import secrets

from p3common import get_conn, parse_body, respond, hash_token

MAX_FAILS = 3
LOCK_MINUTES = 5
SESSION_HOURS = 1


def check_password(password, user):
    # recalculo PBKDF2 con la sal e iteraciones guardadas y comparo en tiempo constante
    dk = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(user["salt"]), user["iterations"]
    )
    return hmac.compare_digest(dk.hex(), user["pass_hash"])


def lambda_handler(event, context):
    body = parse_body(event)
    if body is None:
        return respond(400, {"error": "JSON no valido"})
    username = str(body.get("username", "")).strip()
    password = str(body.get("password", ""))
    if not username or not password:
        return respond(400, {"error": "Faltan usuario o contrasena"})

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, username, pass_hash, salt, iterations, failed_attempts, "
                "locked_until, (locked_until > UTC_TIMESTAMP()) AS locked "
                "FROM usuarios WHERE username = %s",
                (username,),
            )
            user = cur.fetchone()

            # mismo mensaje si el usuario no existe o la contrasena falla
            if user is None:
                print(f"login fallido: usuario inexistente {username!r}")
                return respond(401, {"error": "Usuario o contrasena incorrectos"})

            if user["locked"]:
                print(f"login rechazado: cuenta bloqueada {username!r}")
                return respond(423, {"error": "Cuenta bloqueada temporalmente, prueba en unos minutos",
                                     "locked_until": user["locked_until"]})

            if not check_password(password, user):
                fails = user["failed_attempts"] + 1
                if fails >= MAX_FAILS:
                    # tercer fallo: bloqueo y reinicio el contador
                    cur.execute(
                        "UPDATE usuarios SET failed_attempts = 0, "
                        "locked_until = UTC_TIMESTAMP() + INTERVAL %s MINUTE WHERE id = %s",
                        (LOCK_MINUTES, user["id"]),
                    )
                    print(f"cuenta bloqueada {LOCK_MINUTES} min: {username!r}")
                    return respond(423, {"error": "Demasiados intentos: cuenta bloqueada 5 minutos"})
                cur.execute("UPDATE usuarios SET failed_attempts = %s WHERE id = %s",
                            (fails, user["id"]))
                print(f"login fallido {fails}/{MAX_FAILS}: {username!r}")
                return respond(401, {"error": "Usuario o contrasena incorrectos"})

            # login correcto: limpio el contador y creo la sesion
            cur.execute("UPDATE usuarios SET failed_attempts = 0, locked_until = NULL WHERE id = %s",
                        (user["id"],))
            token = secrets.token_urlsafe(32)  # 256 bits aleatorios
            cur.execute(
                "INSERT INTO sesiones (user_id, token_hash, expires_at) "
                "VALUES (%s, %s, UTC_TIMESTAMP() + INTERVAL %s HOUR)",
                (user["id"], hash_token(token), SESSION_HOURS),
            )
            print(f"login correcto: {username!r}")
            return respond(200, {"token": token, "username": user["username"],
                                 "expires_in": SESSION_HOURS * 3600})
    finally:
        conn.close()
