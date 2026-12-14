# Pruebas automaticas de los extras de la practica 3 contra lo desplegado en AWS
# Uso: python3 pruebas_extras.py 2>&1 | tee ../evidencias/06-pruebas-extras.txt
# Pide las contrasenas de alice y bob; crea un usuario prueba_xxxxxx con contrasena aleatoria
# Ojo: bob no puede estar bloqueado (esperar 5 min tras pruebas.py)
import datetime
import os
import getpass
import secrets
import sys
import unittest

from pruebas import EC2, API, BUCKET_URL, http, login, tiny_png, publish

# URLs de los extras (las mismas que web/config.js)
API.update({
    "register": os.environ.get("KEKE_REGISTER_URL", "https://<p3-register-url>/"),
    "logout": os.environ.get("KEKE_LOGOUT_URL", "https://<p3-logout-url>/"),
    "profile": os.environ.get("KEKE_PROFILE_URL", "https://<p3-profile-url>/"),
    "social": os.environ.get("KEKE_SOCIAL_URL", "https://<p3-social-url>/"),
    "interact": os.environ.get("KEKE_INTERACT_URL", "https://<p3-interact-url>/"),
})
PASSWORDS = {}
NEW_USER = "prueba_" + secrets.token_hex(3)
NEW_PASS = secrets.token_urlsafe(12)


def social(token, action, **params):
    return http(API["social"] + "?" + "&".join([f"action={action}"] + [f"{k}={v}" for k, v in params.items()]),
                token=token)


def interact_get(token, action, **params):
    return http(API["interact"] + "?" + "&".join([f"action={action}"] + [f"{k}={v}" for k, v in params.items()]),
                token=token)


class P3Extras(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tok = {}
        for user in ("alice", "bob"):
            st, data = login(user, PASSWORDS[user])
            assert st == 200, f"login de {user} devolvio {st}: {data}"
            cls.tok[user] = data["token"]
        # publicacion de alice sobre la que se prueba el feed, los likes y los comentarios
        st, data, _ = publish(cls.tok["alice"], "Prueba extras: publicacion de alice")
        assert st == 201, f"create-post devolvio {st}"
        cls.post_id = data["id"]

    # ---- fase 1: registro y cierre de sesion con revocacion ----
    def test_e01_registro_y_login(self):
        st, data = http(API["register"], "POST", {"username": NEW_USER, "password": NEW_PASS})
        self.assertEqual(st, 201)
        self.assertEqual(data["username"], NEW_USER)
        st, data = login(NEW_USER, NEW_PASS)
        self.assertEqual(st, 200)
        P3Extras.tok["nuevo"] = data["token"]

    def test_e02_registro_rechaza_datos_malos(self):
        reg = lambda u, p: http(API["register"], "POST", {"username": u, "password": p})[0]
        self.assertEqual(reg("alice", "otra-contrasena-larga"), 409)  # ya existe
        self.assertEqual(reg("ab", "contrasena-larga"), 400)            # usuario corto
        self.assertEqual(reg("<script>", "contrasena-larga"), 400)      # caracteres no permitidos
        self.assertEqual(reg("prueba_corta", "1234567"), 400)           # contrasena de 7

    def test_e03_logout_revoca_el_token(self):
        st, data = login("alice", PASSWORDS["alice"])
        tok = data["token"]
        self.assertEqual(http(API["validate"], token=tok)[0], 200)
        self.assertEqual(http(API["logout"], "POST", token=tok)[0], 200)
        self.assertEqual(http(API["validate"], token=tok)[0], 401)  # ya no vale en ningun sitio
        self.assertEqual(http(API["posts"], token=tok)[0], 401)
        self.assertEqual(http(API["logout"], "POST", token=tok)[0], 401)
        self.assertEqual(http(API["logout"], "POST")[0], 401)

    # ---- fase 2: perfil y avatar en S3 ----
    def test_e04_bio_y_avatar(self):
        t = self.tok["alice"]
        st, data = http(API["profile"], "POST", {"bio": "Perfil de prueba"}, t)
        self.assertEqual(st, 200)
        self.assertEqual(data["bio"], "Perfil de prueba")
        # avatar: URL de subida con purpose avatar -> PUT a S3 -> guardar la clave
        png = tiny_png()
        st, up = http(API["upload"], "POST", {"content_type": "image/png", "size": len(png), "purpose": "avatar"}, t)
        self.assertEqual(st, 200)
        self.assertIn("/avatar/", up["key"])
        self.assertEqual(http(up["upload_url"], "PUT", raw=png, headers={"Content-Type": "image/png"})[0], 200)
        st, data = http(API["profile"], "POST", {"avatar_key": up["key"]}, t)
        self.assertEqual(st, 200)
        self.assertTrue(data["avatar_url"])
        P3Extras.avatar_key = up["key"]
        # el avatar es privado: con la URL firmada se ve, sin firma no
        self.assertEqual(http(data["avatar_url"])[1], png)
        self.assertEqual(http(f"{BUCKET_URL}/{up['key']}")[0], 403)

    def test_e05_perfil_rechaza_datos_malos(self):
        t = self.tok["alice"]
        self.assertEqual(http(API["profile"], "POST", {"bio": "x" * 301}, t)[0], 400)
        st, _ = http(API["upload"], "POST", {"content_type": "video/mp4", "size": 100, "purpose": "avatar"}, t)
        self.assertEqual(st, 400)  # el avatar solo puede ser imagen
        # bob no puede poner como avatar un fichero de alice
        self.assertEqual(http(API["profile"], "POST", {"avatar_key": self.avatar_key}, self.tok["bob"])[0], 403)
        # y un avatar no se puede usar como fichero de una publicacion
        self.assertEqual(http(API["create"], "POST", {"texto": "x", "key": self.avatar_key}, t)[0], 400)
        self.assertEqual(http(API["profile"] + "?username=no_existe_nadie", token=t)[0], 404)
        self.assertEqual(http(API["profile"])[0], 401)

    # ---- fase 3: busqueda, seguidores y feed ----
    def test_e06_busqueda(self):
        st, data = social(self.tok["bob"], "search", q="ali")
        self.assertEqual(st, 200)
        self.assertIn("alice", [u["username"] for u in data["users"]])
        self.assertNotIn("bob", [u["username"] for u in data["users"]])  # uno mismo no sale
        st, data = social(self.tok["bob"], "search", q="%25")  # un % no es comodin
        self.assertEqual((st, data["users"]), (200, []))
        self.assertEqual(social(self.tok["bob"], "search", q="")[0], 400)
        self.assertEqual(social(None, "search", q="ali")[0], 401)

    def test_e07_seguir(self):
        t = self.tok["bob"]
        follow = lambda u, a="follow": http(API["social"], "POST", {"action": a, "username": u}, t)[0]
        self.assertEqual(follow("alice"), 200)
        self.assertEqual(follow("alice"), 200)           # seguir dos veces no duplica
        self.assertEqual(follow("bob"), 400)             # a uno mismo no
        self.assertEqual(follow("no_existe_nadie"), 404)
        st, data = social(t, "following")
        self.assertEqual([u["username"] for u in data["users"]].count("alice"), 1)
        st, data = http(API["profile"] + "?username=alice", token=t)
        self.assertTrue(data["is_following"])
        self.assertFalse(data["is_me"])

    def test_e08_feed_solo_de_seguidos(self):
        st, data = social(self.tok["bob"], "feed")
        self.assertEqual(st, 200)
        self.assertIn(self.post_id, [p["id"] for p in data["posts"]])
        self.assertTrue(all(p["username"] != "bob" for p in data["posts"]))
        fechas = [p["created_at"] for p in data["posts"]]
        self.assertEqual(fechas, sorted(fechas, reverse=True))
        st, data = social(self.tok["nuevo"], "feed")  # el nuevo no sigue a nadie
        self.assertEqual((st, data["posts"]), (200, []))

    # ---- fase 4: likes, dislikes y comentarios ----
    def test_e09_likes_y_dislikes(self):
        t, pid = self.tok["bob"], self.post_id
        react = lambda v, tok=t: http(API["interact"], "POST", {"action": "react", "post_id": pid, "valor": v}, tok)
        st, a = react(1)
        self.assertEqual((st, a["my_reaction"]), (200, 1))
        st, b = react(-1)  # cambiar de like a dislike: no suma dos
        self.assertEqual((b["likes"], b["dislikes"], b["my_reaction"]), (a["likes"] - 1, a["dislikes"] + 1, -1))
        st, c = react(0)   # quitar la reaccion
        self.assertEqual((c["dislikes"], c["my_reaction"]), (b["dislikes"] - 1, None))
        self.assertEqual(react(5)[0], 400)
        self.assertEqual(react(1, self.tok["nuevo"])[0], 404)  # no sigue a alice: no la ve
        react(1)

    def test_e10_comentarios(self):
        t, pid = self.tok["bob"], self.post_id
        comment = lambda txt, tok=t: http(API["interact"], "POST", {"action": "comment", "post_id": pid, "texto": txt}, tok)[0]
        self.assertEqual(comment("Comentario de prueba de bob"), 201)
        self.assertEqual(comment(""), 400)
        self.assertEqual(comment("x" * 501), 400)
        self.assertEqual(comment("hola", self.tok["nuevo"]), 404)
        st, data = interact_get(self.tok["alice"], "comments", post_id=pid)  # la autora los ve
        self.assertEqual(st, 200)
        self.assertIn(("bob", "Comentario de prueba de bob"), [(c["username"], c["texto"]) for c in data["comments"]])
        self.assertEqual(interact_get(self.tok["nuevo"], "comments", post_id=pid)[0], 404)

    def test_e11_contadores_en_mi_muro(self):
        st, data = interact_get(self.tok["alice"], "stats", ids=self.post_id)
        self.assertEqual(st, 200)
        s = data["stats"][0]
        self.assertGreaterEqual(s["likes"], 1)
        self.assertGreaterEqual(s["comments"], 1)
        st, data = interact_get(self.tok["nuevo"], "stats", ids=self.post_id)
        self.assertEqual((st, data["stats"]), (200, []))  # de lo que no ve, nada

    def test_e12_dejar_de_seguir_saca_del_feed(self):
        t = self.tok["bob"]
        self.assertEqual(http(API["social"], "POST", {"action": "unfollow", "username": "alice"}, t)[0], 200)
        st, data = social(t, "feed")
        self.assertNotIn(self.post_id, [p["id"] for p in data["posts"]])
        st, _ = http(API["interact"], "POST", {"action": "comment", "post_id": self.post_id, "texto": "x"}, t)
        self.assertEqual(st, 404)  # ya no la ve
        http(API["social"], "POST", {"action": "follow", "username": "alice"}, t)  # se deja como estaba

    # ---- sugerencias, borrado y moderacion ----
    def test_e13_sugerencias(self):
        st, data = social(self.tok["bob"], "suggest")
        self.assertEqual(st, 200)
        names = [u["username"] for u in data["users"]]
        self.assertNotIn("bob", names)    # uno mismo no
        self.assertNotIn("alice", names)  # bob ya sigue a alice
        self.assertFalse([n for n in names if n.startswith("prueba_")])  # ni usuarios de prueba
        self.assertEqual(http(API["social"] + "?action=suggest")[0], 401)

    def test_e14_borrar_comentario(self):
        st, data = http(API["interact"], "POST",
                        {"action": "comment", "post_id": self.post_id, "texto": "Comentario para borrar"}, self.tok["bob"])
        self.assertEqual(st, 201)
        cid = data["id"]
        delete = lambda tok: http(API["interact"], "POST", {"action": "delete_comment", "comment_id": cid}, tok)[0]
        self.assertEqual(delete(self.tok["nuevo"]), 404)  # un tercero no
        self.assertEqual(delete(self.tok["alice"]), 200)  # la autora de la publicacion si
        self.assertEqual(delete(self.tok["alice"]), 404)  # ya no existe

    def test_e15_borrar_publicacion(self):
        st, data, _ = publish(self.tok["alice"], "Prueba extras: publicacion para borrar", "image/png", tiny_png())
        self.assertEqual(st, 201)
        pid = data["id"]
        delete = lambda tok: http(API["interact"], "POST", {"action": "delete_post", "post_id": pid}, tok)[0]
        self.assertEqual(delete(self.tok["bob"]), 404)    # aunque la sigue, no es suya
        self.assertEqual(delete(self.tok["alice"]), 200)  # la autora si (y su fichero de S3)
        st, data = http(API["posts"], token=self.tok["alice"])
        self.assertNotIn(pid, [p["id"] for p in data["posts"]])

    def test_e16_moderacion_solo_admin(self):
        st, data = interact_get(self.tok["bob"], "me")
        self.assertEqual((st, data["is_admin"]), (200, False))
        self.assertEqual(interact_get(self.tok["bob"], "all")[0], 403)


if __name__ == "__main__":
    if not all(API[k] for k in ("register", "logout", "profile", "social", "interact")):
        sys.exit("Faltan URLs de los extras en API.update (arriba del todo)")
    for user in ("alice", "bob"):
        PASSWORDS[user] = getpass.getpass(f"Contrasena de {user}: ")
    print(f"# Pruebas de los extras P3 · {datetime.datetime.now():%Y-%m-%d %H:%M} · frontend {EC2}")
    print(f"# Usuario creado por las pruebas: {NEW_USER} (contrasena aleatoria, no se imprime)")
    print("# Tokens y URLs prefirmadas no se imprimen\n", flush=True)
    unittest.main(argv=[sys.argv[0], "-v"])
