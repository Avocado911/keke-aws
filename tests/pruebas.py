# Pruebas automaticas de la practica 3 (opcion B) contra lo desplegado en AWS
# Uso: python3 pruebas.py 2>&1 | tee ../evidencias/05-pruebas-automaticas.txt
# Pide las contrasenas de alice y bob por teclado; no imprime tokens ni URLs prefirmadas
# Ojo: la ultima prueba deja a bob bloqueado 5 minutos
import datetime
import getpass
import json
import os
import struct
import sys
import unittest
import urllib.error
import urllib.request
import zlib

# las direcciones salen de variables de entorno (en el repo no van las del despliegue real)
EC2 = os.environ.get("KEKE_EC2", "http://<ec2-public-ip>")
BUCKET_URL = os.environ.get("KEKE_BUCKET_URL", "https://<bucket>.s3.amazonaws.com")
API = {
    "login": os.environ.get("KEKE_LOGIN_URL", "https://<p3-login-url>/"),
    "validate": os.environ.get("KEKE_VALIDATE_URL", "https://<p3-validate-session-url>/"),
    "upload": os.environ.get("KEKE_UPLOAD_URL", "https://<p3-upload-url-url>/"),
    "create": os.environ.get("KEKE_CREATE_URL", "https://<p3-create-post-url>/"),
    "posts": os.environ.get("KEKE_POSTS_URL", "https://<p3-get-posts-url>/"),
}
PASSWORDS = {}


def http(url, method="GET", body=None, token=None, headers=None, raw=None):
    # peticion HTTP con la libreria estandar; devuelve (status, datos o bytes)
    h = {"Origin": EC2}
    h.update(headers or {})
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    if token:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            status, content = res.status, res.read()
    except urllib.error.HTTPError as e:
        status, content = e.code, e.read()
        e.close()  # cierro la respuesta de error para que no salgan avisos
    try:
        return status, json.loads(content)
    except ValueError:
        return status, content


def tiny_png():
    # PNG de 1x1 pixel hecho a mano, para no depender de ficheros
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b"")


def login(user, password):
    return http(API["login"], "POST", {"username": user, "password": password})


def publish(token, texto, content_type=None, payload=None):
    # flujo completo del frontend: URL de subida -> PUT a S3 -> crear publicacion
    key = None
    if content_type:
        st, up = http(API["upload"], "POST", {"content_type": content_type, "size": len(payload)}, token)
        assert st == 200, f"upload-url devolvio {st}: {up}"
        st, _ = http(up["upload_url"], "PUT", raw=payload, headers={"Content-Type": content_type})
        assert st == 200, f"PUT a S3 devolvio {st}"
        key = up["key"]
    st, data = http(API["create"], "POST", {"texto": texto, "key": key}, token)
    return st, data, key


class P3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tok = {}
        for user in ("alice", "bob"):
            st, data = login(user, PASSWORDS[user])
            assert st == 200, f"login de {user} devolvio {st}: {data}"
            cls.tok[user] = data["token"]
        cls.alice_keys = []

    def test_01_apache_sirve_el_frontend(self):
        st, html = http(EC2 + "/")
        self.assertEqual(st, 200)
        # se busca el titulo y config.js; assertTrue para no volcar toda la pagina si falla
        self.assertTrue(b"<title>keke?</title>" in html, "la EC2 no sirve la web de keke?")
        self.assertTrue(b'src="config.js"' in html, "falta config.js en la pagina")

    def test_02_login_malo_401(self):
        st, data = login("alice", "contrasena-incorrecta")
        self.assertEqual(st, 401)
        self.assertNotIn("token", data)
        login("alice", PASSWORDS["alice"])  # deja el contador de fallos a cero

    def test_03_login_bueno_da_token_de_1h(self):
        st, data = login("alice", PASSWORDS["alice"])
        self.assertEqual(st, 200)
        self.assertEqual(data["expires_in"], 3600)
        self.assertGreaterEqual(len(data["token"]), 40)

    def test_04_validate_session_ok(self):
        st, data = http(API["validate"], token=self.tok["alice"])
        self.assertEqual(st, 200)
        self.assertEqual(data["username"], "alice")

    def test_05_sin_token_401_en_todas(self):
        for name in ("validate", "posts"):
            self.assertEqual(http(API[name])[0], 401, name)
        self.assertEqual(http(API["upload"], "POST", {"content_type": "image/png", "size": 10})[0], 401)
        self.assertEqual(http(API["create"], "POST", {"texto": "hola"})[0], 401)

    def test_06_token_inventado_401(self):
        fake = "token-inventado-que-no-existe-en-rds-000000000"
        self.assertEqual(http(API["validate"], token=fake)[0], 401)
        self.assertEqual(http(API["posts"], token=fake)[0], 401)
        self.assertEqual(http(API["create"], "POST", {"texto": "hola"}, fake)[0], 401)

    @unittest.skipUnless(os.environ.get("TOKEN_CADUCADO"), "sin TOKEN_CADUCADO (caducar uno a mano en RDS)")
    def test_07_token_caducado_401(self):
        self.assertEqual(http(API["validate"], token=os.environ["TOKEN_CADUCADO"])[0], 401)

    def test_08_publicar_solo_texto(self):
        st, data, _ = publish(self.tok["alice"], "Prueba automatica: solo texto")
        self.assertEqual(st, 201)
        self.assertIn("id", data)

    def test_09_publicar_imagen(self):
        st, data, key = publish(self.tok["alice"], "Prueba automatica: imagen", "image/png", tiny_png())
        self.assertEqual(st, 201)
        self.assertTrue(key.startswith("users/"))
        P3.alice_keys.append(key)

    def test_10_publicar_video(self):
        # MP4 real (H.264, 4 s) generado con ffmpeg, guardado junto a este script
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "video-prueba.mp4"), "rb") as f:
            video = f.read()
        st, data, key = publish(self.tok["alice"], "Prueba automatica: video", "video/mp4", video)
        self.assertEqual(st, 201)
        P3.alice_keys.append(key)

    def test_11_tipo_y_tamano_no_permitidos(self):
        t = self.tok["alice"]
        self.assertEqual(http(API["upload"], "POST", {"content_type": "text/html", "size": 10}, t)[0], 400)
        big = 10 * 1024 * 1024 + 1
        self.assertEqual(http(API["upload"], "POST", {"content_type": "image/png", "size": big}, t)[0], 400)

    def test_12_texto_vacio_o_largo_400(self):
        t = self.tok["alice"]
        self.assertEqual(http(API["create"], "POST", {"texto": ""}, t)[0], 400)
        self.assertEqual(http(API["create"], "POST", {"texto": "x" * 1001}, t)[0], 400)

    def test_13_no_se_puede_usar_fichero_ajeno(self):
        self.assertTrue(P3.alice_keys, "hace falta la prueba 09")
        st, _ = http(API["create"], "POST", {"texto": "robo", "key": P3.alice_keys[0]}, self.tok["bob"])
        self.assertEqual(st, 403)

    def test_14_listado_privado_y_ordenado(self):
        st, a = http(API["posts"], token=self.tok["alice"])
        self.assertEqual(st, 200)
        st, b = http(API["posts"], token=self.tok["bob"])
        self.assertEqual(st, 200)
        ids_a = {p["id"] for p in a["posts"]}
        ids_b = {p["id"] for p in b["posts"]}
        self.assertTrue(ids_a)
        self.assertFalse(ids_a & ids_b, "bob ve publicaciones de alice")
        fechas = [p["created_at"] for p in a["posts"]]
        self.assertEqual(fechas, sorted(fechas, reverse=True))

    def test_15_s3_directo_denegado_y_prefirmada_valida(self):
        key = P3.alice_keys[0]
        st, _ = http(f"{BUCKET_URL}/{key}")
        self.assertEqual(st, 403)  # sin firma: el bucket es privado
        _, a = http(API["posts"], token=self.tok["alice"])
        url = next(p["media_url"] for p in a["posts"] if p["media_url"] and key.split("/")[-1] in p["media_url"])
        st, content = http(url)
        self.assertEqual(st, 200)
        self.assertEqual(content, tiny_png())

    def test_99_bloqueo_tras_3_fallos(self):
        codes = [login("bob", "mal-" + str(i))[0] for i in range(3)]
        self.assertEqual(codes, [401, 401, 423])
        st, _ = login("bob", PASSWORDS["bob"])  # ni con la buena entra durante 5 min
        self.assertEqual(st, 423)


if __name__ == "__main__":
    for user in ("alice", "bob"):
        PASSWORDS[user] = getpass.getpass(f"Contrasena de {user}: ")
    print(f"# Pruebas P3 · {datetime.datetime.now():%Y-%m-%d %H:%M} · frontend {EC2}")
    print("# Tokens y URLs prefirmadas no se imprimen\n", flush=True)
    unittest.main(argv=[sys.argv[0], "-v"])
