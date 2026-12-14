# Usuarios de ejemplo para que keke? no se vea vacia: avatar, bio, publicaciones con imagen,
# seguidores, likes y comentarios. Todo por las mismas Lambdas que usa la web (nada directo a RDS)
# Uso: python3 demo_keke.py  (las contrasenas se guardan en ../../demo-keke-usuarios.txt, fuera de la entrega)
# Para borrarlos: DELETE FROM p3db.usuarios WHERE username IN (...);  (los ON DELETE CASCADE limpian el resto)
import os
import secrets
import struct
import zlib

from pruebas import API, http, login
from pruebas_extras import API as _  # noqa: F401  (rellena API con las URLs de los extras)

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "demo-keke-usuarios.txt")

# nombre, bio, color (r, g, b) del avatar y sus publicaciones (texto, con imagen o no)
USERS = [
    ("lucia_m", "Diseño, café y fotos de atardeceres", (124, 92, 255), [
        ("Primer post en keke? A ver qué tal esto", False),
        ("El cielo de hoy no estaba nada mal", True),
    ]),
    ("dani_runner", "Corriendo hasta que el cuerpo diga basta", (34, 211, 238), [
        ("10 km antes de clase. Mañana más", False),
        ("Ruta nueva por el parque", True),
    ]),
    ("nerea_foto", "Fotografía analógica y no tan analógica", (255, 107, 129), [
        ("Revelando el carrete de la semana pasada", True),
        ("¿Alguien sabe dónde comprar película de 35 mm barata?", False),
    ]),
    ("marcos_dev", "Programo cosas. A veces funcionan", (74, 222, 128), [
        ("Desplegado a la primera. No me lo creo ni yo", False),
        ("Mi setup después de ordenar la mesa", True),
    ]),
]

FOLLOWS = [("lucia_m", "nerea_foto"), ("lucia_m", "marcos_dev"), ("dani_runner", "lucia_m"),
           ("nerea_foto", "lucia_m"), ("nerea_foto", "dani_runner"), ("marcos_dev", "lucia_m"),
           ("marcos_dev", "dani_runner")]

COMMENTS = ["Qué pasada", "Totalmente de acuerdo", "jajaja", "Me encanta", "Esto hay que repetirlo"]


def png(w, h, color):
    # PNG hecho a mano: degradado diagonal del color hacia oscuro (sin librerias)
    r0, g0, b0 = color
    rows = []
    for y in range(h):
        row = bytearray(b"\x00")
        for x in range(w):
            f = 1 - 0.6 * (x / w + y / h) / 2
            row += bytes((int(r0 * f), int(g0 * f), int(b0 * f)))
        rows.append(bytes(row))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


def upload(token, data, purpose=None):
    body = {"content_type": "image/png", "size": len(data)}
    if purpose:
        body["purpose"] = purpose
    st, up = http(API["upload"], "POST", body, token)
    assert st == 200, up
    st, _ = http(up["upload_url"], "PUT", raw=data, headers={"Content-Type": "image/png"})
    assert st == 200, st
    return up["key"]


def main():
    tokens, posts = {}, []
    with open(OUT, "a") as f:
        for name, bio, color, user_posts in USERS:
            pw = secrets.token_urlsafe(12)
            st, data = http(API["register"], "POST", {"username": name, "password": pw})
            if st != 201:
                print(f"{name}: no creado ({st} {data.get('error')}), se salta")
                continue
            f.write(f"{name} {pw}\n")
            st, data = login(name, pw)
            tokens[name] = data["token"]
            key = upload(tokens[name], png(96, 96, color), "avatar")
            http(API["profile"], "POST", {"bio": bio, "avatar_key": key}, tokens[name])
            for texto, with_image in user_posts:
                key = upload(tokens[name], png(600, 360, color)) if with_image else None
                st, data = http(API["create"], "POST", {"texto": texto, "key": key}, tokens[name])
                posts.append((name, data["id"]))
            print(f"{name}: creado con avatar y {len(user_posts)} publicaciones")
    for a, b in FOLLOWS:
        if a in tokens and b in tokens:
            http(API["social"], "POST", {"action": "follow", "username": b}, tokens[a])
    # cada usuario da like y comenta alguna publicacion de quien sigue
    for i, (a, b) in enumerate(FOLLOWS):
        for author, post_id in posts:
            if author == b and a in tokens:
                http(API["interact"], "POST", {"action": "react", "post_id": post_id, "valor": 1}, tokens[a])
        target = [pid for author, pid in posts if author == b]
        if target and a in tokens:
            http(API["interact"], "POST", {"action": "comment", "post_id": target[-1],
                                           "texto": COMMENTS[i % len(COMMENTS)]}, tokens[a])
    print(f"seguimientos, likes y comentarios hechos; contrasenas en {os.path.abspath(OUT)}")


if __name__ == "__main__":
    main()
