# p3-register · POST {username, password} -> crea la cuenta (extra: registro)
# Mismo PBKDF2 que crear_usuarios.py; no abre sesion, despues se entra con p3-login
import hashlib
import os
import re

import pymysql

from p3common import get_conn, parse_body, respond

ITERATIONS = 600_000
USERNAME_RE = re.compile(r"^[a-z0-9_]{3,20}$")  # minusculas, numeros y _
MIN_PASSWORD = 8


def lambda_handler(event, context):
    body = parse_body(event)
    if body is None:
        return respond(400, {"error": "JSON no valido"})
    username = str(body.get("username", "")).strip().lower()
    password = str(body.get("password", ""))
    if not USERNAME_RE.match(username):
        return respond(400, {"error": "Usuario de 3 a 20 caracteres: minusculas, numeros o _"})
    if len(password) < MIN_PASSWORD or len(password) > 128:
        return respond(400, {"error": f"La contrasena debe tener entre {MIN_PASSWORD} y 128 caracteres"})
    if password.lower() == username:
        return respond(400, {"error": "La contrasena no puede ser el usuario"})

    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            # el UNIQUE de username decide si ya existe: sin carrera entre comprobar e insertar
            cur.execute(
                "INSERT INTO usuarios (username, pass_hash, salt, iterations) VALUES (%s, %s, %s, %s)",
                (username, dk.hex(), salt.hex(), ITERATIONS),
            )
            user_id = cur.lastrowid
    except pymysql.err.IntegrityError:
        return respond(409, {"error": "Ese usuario ya existe"})
    finally:
        conn.close()
    print(f"usuario registrado: {username!r} (id {user_id})")
    return respond(201, {"username": username})
