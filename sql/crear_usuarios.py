# Genera los INSERT de los usuarios de prueba con PBKDF2 + sal.
# Uso en la EC2: python3 crear_usuarios.py > usuarios.sql
# (pide las contrasenas por teclado, no quedan en ningun fichero salvo su hash)
import getpass
import hashlib
import os
import sys

ITERATIONS = 600_000  # recomendacion OWASP para PBKDF2-SHA256

def hash_password(password):
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return dk.hex(), salt.hex()

print("USE p3db;")
for username in ("alice", "bob"):
    pw = getpass.getpass(f"Contrasena para {username}: ", stream=sys.stderr)
    h, s = hash_password(pw)
    print(f"INSERT INTO usuarios (username, pass_hash, salt, iterations) "
          f"VALUES ('{username}', '{h}', '{s}', {ITERATIONS});")
