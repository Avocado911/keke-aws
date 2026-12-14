// keke: frontend de la practica 3 (opcion B + extras); habla con las Lambdas por HTTPS
// El token (nunca la contraseña) se guarda en sessionStorage: aguanta una recarga, pero
// muere al cerrar la pestaña, caduca en RDS a la hora y el logout lo borra
const TOKEN_KEY = "keke.token";
let token = sessionStorage.getItem(TOKEN_KEY);
let me = null;  // nombre del usuario de la sesion
let isAdmin = false;  // solo para pintar botones: quien manda es p3-interact

const MAX_SIZES = {
  "image/jpeg": 10 * 1024 * 1024,
  "image/png": 10 * 1024 * 1024,
  "image/webp": 10 * 1024 * 1024,
  "video/mp4": 50 * 1024 * 1024,
};

const $ = (id) => document.getElementById(id);
const has = (name) => (name === "admin" ? isAdmin : Boolean(API[name]));  // extra desplegado si tiene URL

function showMsg(id, text, ok = false) {
  const el = $(id);
  el.textContent = text;
  el.className = "msg " + (ok ? "ok" : "error");
}

// icono del sprite de index.html: <svg class="icon"><use href="#i-nombre"></svg>
function icon(name) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(NS, "use");
  use.setAttribute("href", "#i-" + name);
  svg.append(use);
  return svg;
}

function el(tag, className, text) {
  const e = document.createElement(tag);
  if (className) e.className = className;
  if (text !== undefined) e.textContent = text;  // textContent: nada de HTML inyectado
  return e;
}

// llamada a una Lambda: mete el token si hay y devuelve {status, data}
async function call(url, method, body, query) {
  const headers = {};
  if (token) headers["Authorization"] = "Bearer " + token;
  if (body) headers["Content-Type"] = "application/json";
  if (query) url += "?" + new URLSearchParams(query);
  let res;
  try {
    res = await fetch(url, { method, headers, body: body ? JSON.stringify(body) : undefined });
  } catch {
    // sin red o bloqueado por CORS: fetch no devuelve respuesta
    return { status: 0, data: { error: "No hay conexión con el servidor" } };
  }
  let data = {};
  try { data = await res.json(); } catch { /* respuesta sin JSON */ }
  // 502/500: la Lambda ha fallado; el detalle esta en CloudWatch
  if (res.status >= 500 && !data.error) data.error = "El servidor ha fallado (" + res.status + ")";
  // si el servidor dice que la sesion no vale, vuelta al login
  if (res.status === 401 && token) {
    clearSession("La sesión ha caducado o no es válida: vuelve a entrar");
  }
  return { status: res.status, data };
}

function setToken(t) {
  token = t;
  if (t) sessionStorage.setItem(TOKEN_KEY, t);
  else sessionStorage.removeItem(TOKEN_KEY);
}

// avisos flotantes para errores y confirmaciones
function toast(text, ok = false) {
  const t = el("div", "toast " + (ok ? "ok" : "error"), text);
  $("toasts").append(t);
  setTimeout(() => t.classList.add("out"), 3500);
  setTimeout(() => t.remove(), 4000);
}

// esqueletos grises mientras llega la respuesta
function loading(listId, n = 2) {
  const list = $(listId);
  list.innerHTML = "";
  for (let i = 0; i < n; i++) list.append(el("li", "card skeleton"));
}

function errorItem(listId, r) {
  const list = $(listId);
  list.innerHTML = "";
  list.append(el("li", "card empty error", r.data.error || "Error " + r.status));
}

function clearSession(msg = "") {
  setToken(null);  // el cierre de sesion borra el token del navegador
  me = null;
  isAdmin = false;
  for (const id of ["posts", "feed-posts", "search-results", "suggestions", "following", "mod-posts"]) $(id).innerHTML = "";
  $("app-view").hidden = true;
  $("login-view").hidden = false;
  showMsg("login-msg", msg, msg === "Sesión cerrada");
}

// fechas de RDS (UTC) a la hora local del navegador
function formatDate(utc, onlyTime = false) {
  const d = new Date(String(utc).replace(" ", "T") + "Z");
  return onlyTime
    ? d.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleString("es-ES", { dateStyle: "medium", timeStyle: "short" });
}

// avatar: la imagen si hay URL prefirmada; si no, la inicial
function fillAvatar(span, username, url) {
  span.innerHTML = "";
  span.textContent = url ? "" : (username || "?")[0];
  if (url) {
    const img = el("img");
    img.src = url;
    img.alt = "Avatar de " + username;
    span.append(img);
  }
}

// ---- login y registro ----
let authMode = "login";
$("auth-tabs").hidden = !has("register");
for (const b of $("auth-tabs").querySelectorAll("button")) {
  b.addEventListener("click", () => {
    authMode = b.dataset.mode;
    for (const x of $("auth-tabs").querySelectorAll("button")) x.classList.toggle("active", x === b);
    const reg = authMode === "register";
    $("password2-label").hidden = !reg;
    $("password2").required = reg;
    $("password").autocomplete = reg ? "new-password" : "current-password";
    $("login-btn").textContent = reg ? "Crear cuenta" : "Entrar";
    showMsg("login-msg", "");
  });
}

// boton ocupado mientras espera (el login tarda ~1 s por PBKDF2)
$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("login-btn").disabled = true;
  try {
    await auth();
  } finally {
    $("login-btn").disabled = false;
  }
});

async function auth() {
  const username = $("username").value.trim();
  const password = $("password").value;
  if (authMode === "register") {
    if (password !== $("password2").value) return showMsg("login-msg", "Las contraseñas no coinciden");
    const r = await call(API.register, "POST", { username, password });
    if (r.status !== 201) return showMsg("login-msg", r.data.error || "Error " + r.status);
    $("password2").value = "";
    // cuenta creada: se entra con el mismo login de siempre
  }
  const { status, data } = await call(API.login, "POST", { username, password });
  $("password").value = "";  // la contraseña no se queda en la pagina
  if (status !== 200) return showMsg("login-msg", data.error || "Error " + status);
  setToken(data.token);
  await enterApp();
}


// comprueba la sesion con p3-validate-session y abre la parte privada
async function enterApp() {
  const { status, data } = await call(API.validateSession, "GET");
  if (status !== 200) {
    $("boot").hidden = true;
    $("login-view").hidden = false;
    return;
  }
  $("boot").hidden = true;
  me = data.username;
  $("who").textContent = data.username;
  fillAvatar($("avatar"), data.username, null);
  $("expires").textContent = formatDate(data.expires_at, true);
  $("login-view").hidden = true;
  $("app-view").hidden = false;
  showMsg("login-msg", "");
  // admin: lo pregunta a p3-interact (la decision la toma la Lambda con ADMIN_USER)
  if (has("interact")) {
    const w = await call(API.interact, "GET", null, { action: "me" });
    isAdmin = w.status === 200 && w.data.is_admin;
  }
  // pestañas: solo las de los extras desplegados
  const tabs = $("tabs").querySelectorAll("button");
  for (const t of tabs) t.hidden = Boolean(t.dataset.needs) && !has(t.dataset.needs);
  $("tabs").hidden = [...tabs].every((t) => t.hidden || t.dataset.tab === "wall");
  showTab("wall");
  if (has("profile")) {
    // en paralelo con el muro: no bloquea la pantalla
    call(API.profile, "GET").then((p) => {
      if (p.status === 200) fillAvatar($("avatar"), me, p.data.avatar_url);
    });
  }
}

// al cargar: si hay token de esta pestaña, se comprueba y se entra sin login
if (token) enterApp();
else {
  $("boot").hidden = true;
  $("login-view").hidden = false;
}

$("logout").addEventListener("click", async () => {
  // extra: si esta p3-logout, la sesion se revoca tambien en RDS
  if (has("logout") && token) await call(API.logout, "POST");
  clearSession("Sesión cerrada");
});

// ---- pestañas ----
function showTab(name, username = me) {
  for (const b of $("tabs").querySelectorAll("button")) b.classList.toggle("active", b.dataset.tab === name);
  for (const s of ["wall", "feed", "explore", "profile", "mod"]) $("tab-" + s).hidden = s !== name;
  if (name === "mod") loadMod();
  if (name === "wall") loadPosts();
  if (name === "feed") loadFeed();
  if (name === "explore") { loadSuggestions(); loadFollowing(); }
  if (name === "profile") loadProfile(username);
}
for (const b of $("tabs").querySelectorAll("button")) b.addEventListener("click", () => showTab(b.dataset.tab));  // perfil sin nombre = el mio

// ---- publicar: 1) pedir URL de subida 2) PUT directo a S3 3) crear la publicacion ----
$("texto").addEventListener("input", () => {
  $("counter").textContent = $("texto").value.length + " / 1000";
});
$("file").addEventListener("change", () => {
  const file = $("file").files[0];
  const preview = $("preview");
  preview.innerHTML = "";
  $("file-name").textContent = file ? file.name : "";
  preview.hidden = !file;
  if (!file) return;
  const m = el(file.type === "video/mp4" ? "video" : "img");
  m.src = URL.createObjectURL(file);  // vista previa local, no sube nada
  if (m.tagName === "VIDEO") m.controls = true;
  preview.append(m);
});

$("post-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("post-btn").disabled = true;
  try {
    await publish();
  } finally {
    $("post-btn").disabled = false;
  }
});

// sube un fichero a S3 con URL prefirmada; devuelve la clave o un mensaje de error
async function upload(file, purpose) {
  if (!(file.type in MAX_SIZES)) return { error: "Solo JPEG, PNG, WebP o MP4" };
  if (file.size > MAX_SIZES[file.type]) return { error: "Fichero demasiado grande" };
  const body = { content_type: file.type, size: file.size };
  if (purpose) body.purpose = purpose;
  const up = await call(API.uploadUrl, "POST", body);
  if (up.status !== 200) return { error: up.data.error || "Error " + up.status };
  // el Content-Type tiene que ser el mismo que se firmo en p3-upload-url
  const put = await fetch(up.data.upload_url, { method: "PUT", headers: { "Content-Type": file.type }, body: file });
  if (!put.ok) return { error: "S3 rechazó la subida (" + put.status + ")" };
  return { key: up.data.key };
}

async function publish() {
  const texto = $("texto").value.trim();
  const file = $("file").files[0];
  let key = null;
  if (file) {
    showMsg("post-msg", "Subiendo fichero...", true);
    const r = await upload(file);
    if (r.error) return showMsg("post-msg", r.error);
    key = r.key;
  }
  const { status, data } = await call(API.createPost, "POST", { texto, key });
  if (status !== 201) return showMsg("post-msg", data.error || "Error " + status);
  showMsg("post-msg", "Publicado", true);
  $("post-form").reset();
  $("preview").hidden = true;
  $("file-name").textContent = "";
  $("counter").textContent = "0 / 1000";
  await loadPosts();
}

// ---- tarjeta de una publicacion (muro y feed) ----
function postCard(p, showAuthor) {
  const li = el("li", "card post");
  const head = el("div", "post-head");
  if (showAuthor) {
    const av = el("span", "avatar small-av");
    fillAvatar(av, p.username, p.avatar_url);
    const name = el("button", "link", p.username);
    name.addEventListener("click", () => showTab("profile", p.username));
    head.append(av, name);
  }
  head.append(el("time", "", formatDate(p.created_at)));
  // papelera: en lo mio (el muro no trae autor) y, para el admin, en todo
  const mine = !showAuthor || p.username === me;
  if (has("interact") && (mine || isAdmin)) head.append(deleteButton(p, li));
  li.append(head, el("p", "", p.texto));
  if (p.media_url) {
    const m = el(p.media_type === "video/mp4" ? "video" : "img");
    m.src = p.media_url;  // URL prefirmada de lectura, caduca en 10 min
    if (m.tagName === "VIDEO") m.controls = true;
    else m.alt = "Imagen de la publicación";
    li.append(m);
  }
  if (has("interact")) li.append(actions(p));
  return li;
}

function deleteButton(p, li) {
  const b = el("button", "icon-btn");
  b.setAttribute("aria-label", "Borrar publicación");
  b.title = "Borrar publicación";
  b.append(icon("trash"));
  b.addEventListener("click", async () => {
    if (!confirm("¿Borrar esta publicación? No se puede deshacer")) return;
    const r = await call(API.interact, "POST", { action: "delete_post", post_id: p.id });
    if (r.status !== 200) return toast(r.data.error || "Error " + r.status);
    li.classList.add("leaving");
    setTimeout(() => li.remove(), 250);
    toast("Publicación borrada", true);
  });
  return b;
}

// likes, dislikes y comentarios (extra)
function actions(p) {
  const wrap = el("div");
  const bar = el("div", "actions");
  const like = el("button", "chip");
  const dislike = el("button", "chip down");
  const toggle = el("button", "chip comments-btn");
  like.setAttribute("aria-label", "Me gusta");
  dislike.setAttribute("aria-label", "No me gusta");
  toggle.setAttribute("aria-label", "Comentarios");
  const paint = (s) => {
    like.replaceChildren(icon("up"), String(s.likes || 0));
    dislike.replaceChildren(icon("down"), String(s.dislikes || 0));
    toggle.replaceChildren(icon("comment"), String(s.comments || 0));
    like.classList.toggle("on", s.my_reaction === 1);
    dislike.classList.toggle("on", s.my_reaction === -1);
    p.my_reaction = s.my_reaction;
    p.comments = s.comments;
  };
  paint(p);
  p.paint = paint;
  const react = async (v) => {
    const valor = p.my_reaction === v ? 0 : v;  // pulsar otra vez la quita
    const r = await call(API.interact, "POST", { action: "react", post_id: p.id, valor });
    if (r.status === 200) paint(r.data);
    else toast(r.data.error || "Error " + r.status);
  };
  like.addEventListener("click", () => react(1));
  dislike.addEventListener("click", () => react(-1));

  const box = el("div", "comments");
  box.hidden = true;
  toggle.addEventListener("click", async () => {
    box.hidden = !box.hidden;
    if (!box.hidden) await loadComments(p, box);
  });
  bar.append(like, dislike, toggle);
  wrap.append(bar, box);
  return wrap;
}

async function loadComments(p, box) {
  const r = await call(API.interact, "GET", null, { action: "comments", post_id: p.id });
  if (r.status !== 200) return toast(r.data.error || "Error " + r.status);
  box.innerHTML = "";
  const list = el("ul");
  for (const c of r.data.comments) {
    const li = el("li");
    li.append(el("strong", "", c.username), el("span", "", " " + c.texto), el("time", "", formatDate(c.created_at)));
    if (c.can_delete) {
      const del = el("button", "icon-btn small");
      del.setAttribute("aria-label", "Borrar comentario");
      del.append(icon("trash"));
      del.addEventListener("click", async () => {
        if (!confirm("¿Borrar este comentario?")) return;
        const r = await call(API.interact, "POST", { action: "delete_comment", comment_id: c.id });
        if (r.status !== 200) return toast(r.data.error || "Error " + r.status);
        p.paint({ ...p, comments: Math.max(0, (p.comments || 1) - 1) });
        await loadComments(p, box);
      });
      li.prepend(del);  // primero, para que flote arriba a la derecha
    }
    list.append(li);
  }
  const form = el("form", "comment-form");
  const input = el("input");
  input.placeholder = "Escribe un comentario";
  input.maxLength = 500;
  form.append(input, el("button", "btn ghost", "Enviar"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const texto = input.value.trim();
    if (!texto) return;
    const res = await call(API.interact, "POST", { action: "comment", post_id: p.id, texto });
    if (res.status === 201) {
      p.paint({ ...p, comments: (p.comments || 0) + 1 });
      await loadComments(p, box);
    } else toast(res.data.error || "Error " + res.status);
  });
  box.append(list, form);
}

// pide a p3-interact los contadores de una lista de publicaciones
async function addStats(posts) {
  if (!has("interact") || !posts.length) return;
  const r = await call(API.interact, "GET", null, { action: "stats", ids: posts.map((p) => p.id).join(",") });
  if (r.status !== 200) return;
  const byId = Object.fromEntries(r.data.stats.map((s) => [s.id, s]));
  for (const p of posts) Object.assign(p, byId[p.id] || {});
}

function fillList(listId, posts, showAuthor, emptyText) {
  const list = $(listId);
  list.innerHTML = "";
  for (const p of posts) list.append(postCard(p, showAuthor));
  if (!posts.length) list.append(el("li", "card empty", emptyText));
}

// ---- Mi muro (lo obligatorio) ----
async function loadPosts() {
  if (!$("posts").children.length) loading("posts");
  const r = await call(API.getPosts, "GET");
  if (r.status !== 200) return errorItem("posts", r);
  const data = r.data;
  await addStats(data.posts);
  fillList("posts", data.posts, false, "Todavía no has publicado nada");
}

// ---- Moderar (admin) ----
async function loadMod() {
  loading("mod-posts");
  const r = await call(API.interact, "GET", null, { action: "all" });
  if (r.status !== 200) return errorItem("mod-posts", r);
  await addStats(r.data.posts);
  fillList("mod-posts", r.data.posts, true, "No hay publicaciones");
}

// ---- Siguiendo ----
async function loadFeed() {
  loading("feed-posts");
  const r = await call(API.social, "GET", null, { action: "feed" });
  if (r.status !== 200) return errorItem("feed-posts", r);
  const data = r.data;
  await addStats(data.posts);
  fillList("feed-posts", data.posts, true, "Aún no sigues a nadie con publicaciones: búscalo en Explorar");
}

// ---- Explorar ----
function personRow(u) {
  const li = el("li", "card person");
  const av = el("span", "avatar small-av");
  fillAvatar(av, u.username, u.avatar_url);
  const name = el("button", "link", u.username);
  name.addEventListener("click", () => showTab("profile", u.username));
  const info = el("div", "person-info");
  info.append(name);
  if (u.bio) info.append(el("small", "", u.bio));
  if (u.followers !== undefined) {
    info.append(el("small", "meta", u.followers + " seguidores · " + u.posts + " publicaciones"));
  }
  li.append(av, info);
  if (u.is_following !== undefined) li.append(followButton(u.username, u.is_following));
  return li;
}

function followButton(username, following, onChange) {
  const b = el("button", "btn " + (following ? "ghost" : "primary"), following ? "Dejar de seguir" : "Seguir");
  b.addEventListener("click", async () => {
    const r = await call(API.social, "POST", { action: following ? "unfollow" : "follow", username });
    if (r.status !== 200) return toast(r.data.error || "Error " + r.status);
    following = r.data.is_following;
    b.className = "btn " + (following ? "ghost" : "primary");
    b.textContent = following ? "Dejar de seguir" : "Seguir";
    loadFollowing();
    toast(following ? "Ahora sigues a " + username : "Ya no sigues a " + username, true);
    if (onChange) onChange(following);
  });
  return b;
}

$("search-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = $("search-q").value.trim();
  if (!q) return;
  loading("search-results", 1);
  const r = await call(API.social, "GET", null, { action: "search", q });
  const list = $("search-results");
  list.innerHTML = "";
  if (r.status !== 200) return list.append(el("li", "card empty", r.data.error || "Error " + r.status));
  for (const u of r.data.users) list.append(personRow(u));
  if (!r.data.users.length) list.append(el("li", "card empty", "Nadie se llama así"));
});

// gente que aun no sigo: al seguir a alguien desaparece de aqui en la siguiente carga
async function loadSuggestions() {
  if (!$("suggestions").children.length) loading("suggestions", 2);
  const r = await call(API.social, "GET", null, { action: "suggest" });
  if (r.status !== 200) return errorItem("suggestions", r);
  const list = $("suggestions");
  list.innerHTML = "";
  for (const u of r.data.users) list.append(personRow(u));
  if (!r.data.users.length) list.append(el("li", "card empty", "Ya sigues a todo el mundo"));
}

async function loadFollowing() {
  if (!$("following").children.length) loading("following", 1);
  const r = await call(API.social, "GET", null, { action: "following" });
  if (r.status !== 200) return errorItem("following", r);
  const list = $("following");
  list.innerHTML = "";
  for (const u of r.data.users) list.append(personRow(u));
  if (!r.data.users.length) list.append(el("li", "card empty", "Todavía no sigues a nadie"));
}

// ---- Perfil ----
async function loadProfile(username) {
  if (!has("profile")) return;
  $("profile-card").classList.add("is-loading");
  $("profile-error").textContent = "";
  const r = await call(API.profile, "GET", null, { username });
  $("profile-card").classList.remove("is-loading");
  if (r.status !== 200) {
    $("p-name").textContent = "";
    $("profile-error").textContent = r.data.error || "Error " + r.status;
    return;
  }
  const data = r.data;
  fillAvatar($("p-avatar"), data.username, data.avatar_url);
  $("p-name").textContent = data.username;
  $("p-bio").textContent = data.bio || (data.is_me ? "Sin biografía todavía" : "");
  $("p-posts").textContent = data.posts + " publicaciones";
  const paintCounts = (d) => {
    $("p-followers").textContent = d.followers + " seguidores";
    $("p-following").textContent = d.following + " siguiendo";
  };
  paintCounts(data);
  $("profile-form").hidden = !data.is_me;
  $("bio").value = data.bio || "";
  const slot = $("p-follow");
  slot.hidden = data.is_me || !has("social");
  if (!slot.hidden) {
    const b = followButton(data.username, data.is_following, (on) => {
      data.followers += on ? 1 : -1;
      paintCounts(data);
    });
    b.id = "p-follow";
    slot.replaceWith(b);
  }
}

$("profile-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = { bio: $("bio").value.trim() };
  const file = $("avatar-file").files[0];
  if (file) {
    if (!file.type.startsWith("image/")) return showMsg("profile-msg", "El avatar tiene que ser una imagen");
    showMsg("profile-msg", "Subiendo avatar...", true);
    const r = await upload(file, "avatar");
    if (r.error) return showMsg("profile-msg", r.error);
    body.avatar_key = r.key;
  }
  const { status, data } = await call(API.profile, "POST", body);
  if (status !== 200) return showMsg("profile-msg", data.error || "Error " + status);
  showMsg("profile-msg", "");
  toast("Perfil guardado", true);
  $("avatar-file").value = "";
  fillAvatar($("avatar"), me, data.avatar_url);
  await loadProfile(me);
});
