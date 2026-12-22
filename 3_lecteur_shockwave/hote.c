/* =====================================================================================
 * hote.c — un « navigateur » minuscule qui fait tourner le vrai lecteur Shockwave
 * =====================================================================================
 *
 * usage (sous Wine) :  hote.exe C:\films\oeuvre\film.dcr largeur hauteur [nom=valeur ...]
 *
 * POURQUOI ?
 * Pour porter fidèlement une œuvre, il faut la voir tourner telle qu'elle était. Le lecteur
 * Shockwave d'Adobe existe encore (installeur Windows), mais aucun navigateur actuel n'accepte
 * plus les « plugins » NPAPI. Ce programme joue donc le rôle du navigateur, et seulement ce
 * rôle : il charge le plugin, lui donne une fenêtre, et lui livre les fichiers qu'il demande.
 * On le compile pour Windows 32 bits (mingw) et on le lance avec Wine sous Linux.
 *
 * COMMENT MARCHE UN PLUGIN NPAPI (Netscape Plugin API, 1995)
 * Le plugin est une DLL. Le navigateur et lui échangent des tables de fonctions :
 *   - NP_GetEntryPoints : le plugin remplit la table P de SES fonctions (NPP_New pour créer
 *     une instance, NPP_SetWindow pour recevoir la fenêtre, NPP_NewStream / NPP_Write pour
 *     recevoir un fichier...) ;
 *   - NP_Initialize : le navigateur lui donne la table B des fonctions du NAVIGATEUR
 *     (NPN_GetURL pour demander un fichier, NPN_GetValue pour obtenir la fenêtre...).
 * Puis :  NPP_New (avec les attributs de la balise <embed> : src, width, height...)
 *         -> NPP_SetWindow -> on livre le .dcr par NPP_NewStream / NPP_Write.
 * Quand le film demande un autre fichier (un son .swa, une distribution .cct, un film lancé
 * par « play movie » ou gotoNetMovie), le plugin appelle NPN_GetURL(Notify) : on le cherche
 * dans le dossier du film et on le livre de la même façon.
 * gotoNetPage (ouvrir une page web) est seulement noté dans le journal C:\hote.log.
 *
 * Les types ci-dessous recopient les définitions officielles de npapi.h (simplifiées).
 */
#include <windows.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <ole2.h>

typedef unsigned char NPBool;
typedef int16_t NPError;
typedef int16_t NPReason;
typedef char *NPMIMEType;
typedef struct { void *pdata; void *ndata; } NPP_t, *NPP;
typedef struct { void *pdata; void *ndata; const char *url; uint32_t end; uint32_t lastmodified; void *notifyData; const char *headers; } NPStream;
typedef struct { uint16_t top, left, bottom, right; } NPRect;
typedef struct { void *window; int32_t x, y; uint32_t width, height; NPRect clipRect; int type; } NPWindow;

typedef NPError (*NPP_NewProc)(NPMIMEType, NPP, uint16_t, int16_t, char **, char **, void *);
typedef NPError (*NPP_DestroyProc)(NPP, void **);
typedef NPError (*NPP_SetWindowProc)(NPP, NPWindow *);
typedef NPError (*NPP_NewStreamProc)(NPP, NPMIMEType, NPStream *, NPBool, uint16_t *);
typedef NPError (*NPP_DestroyStreamProc)(NPP, NPStream *, NPReason);
typedef void (*NPP_StreamAsFileProc)(NPP, NPStream *, const char *);
typedef int32_t (*NPP_WriteReadyProc)(NPP, NPStream *);
typedef int32_t (*NPP_WriteProc)(NPP, NPStream *, int32_t, int32_t, void *);
typedef void (*NPP_URLNotifyProc)(NPP, const char *, NPReason, void *);

typedef struct {
  uint16_t size, version;
  NPP_NewProc newp; NPP_DestroyProc destroy; NPP_SetWindowProc setwindow;
  NPP_NewStreamProc newstream; NPP_DestroyStreamProc destroystream; NPP_StreamAsFileProc asfile;
  NPP_WriteReadyProc writeready; NPP_WriteProc write; void *print; void *event;
  NPP_URLNotifyProc urlnotify; void *javaClass; void *getvalue; void *setvalue;
  void *extra[16];
} NPPluginFuncs;

typedef struct { uint16_t size, version; void *f[80]; } NPNetscapeFuncs;

/* ---------- état global ---------- */
static NPPluginFuncs P;      /* les fonctions du plugin */
static NPNetscapeFuncs B;    /* les nôtres, données au plugin */
static NPP_t inst;
static HWND hwnd;
static char base[MAX_PATH];  /* dossier du film : on y cherche les fichiers demandés */
static FILE *journal;

#define LOG(...) do { fprintf(journal, __VA_ARGS__); fflush(journal); } while (0)

/* ---------- livraison d'un flux depuis un fichier local ----------
 * Le plugin demande des adresses (http://site/dossier/son.swa, file:///..., ou relatives) ;
 * on les transforme en chemin dans le dossier du film : seul le dernier élément compte.
 * Les demandes sont mises en file d'attente et servies depuis la boucle de messages
 * (le plugin n'aime pas recevoir un fichier pendant qu'il est en train de le demander). */
typedef struct req { char url[1024]; char path[MAX_PATH]; void *notify; int notifier; struct req *next; } req;
static req *file_att = NULL;

static void chemin_local(const char *url, char *out) {
  const char *u = url;
  if (!strncmp(u, "file:///", 8)) u += 8;
  else if (!strncmp(u, "file://", 7)) u += 7;
  if (strstr(u, "://")) {            /* adresse web : on prend le dernier élément dans le dossier de base */
    const char *s = strrchr(u, '/');
    snprintf(out, MAX_PATH, "%s\\%s", base, s ? s + 1 : u);
  } else if (u[1] == ':' || u[1] == '|') {
    snprintf(out, MAX_PATH, "%c:%s", u[0], u + 2);
  } else snprintf(out, MAX_PATH, "%s\\%s", base, u);
  for (char *p = out; *p; p++) { if (*p == '/') *p = '\\'; }
  /* %20 -> espace */
  char tmp[MAX_PATH]; int j = 0;
  for (int i = 0; out[i] && j < MAX_PATH - 1; i++) {
    if (out[i] == '%' && out[i + 1] && out[i + 2]) { char h[3] = { out[i + 1], out[i + 2], 0 }; tmp[j++] = (char)strtol(h, 0, 16); i += 2; }
    else tmp[j++] = out[i];
  }
  tmp[j] = 0; strcpy(out, tmp);
}

/* Envoie un fichier au plugin, morceau par morceau, comme le ferait un navigateur qui
 * télécharge : NPP_NewStream, puis NPP_WriteReady / NPP_Write jusqu'au bout,
 * puis NPP_DestroyStream ; enfin NPP_URLNotify si le plugin voulait être prévenu. */
static int livrer(const char *url, const char *path, void *notify, int notifier) {
  FILE *f = fopen(path, "rb");
  if (!f) {
    LOG("absent: %s (%s)\n", url, path);
    if (notifier && P.urlnotify) P.urlnotify(&inst, url, 1, notify);
    return 0;
  }
  fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
  char *buf = malloc(n ? n : 1); fread(buf, 1, n, f); fclose(f);
  NPStream *s = calloc(1, sizeof(NPStream));
  s->url = _strdup(url); s->end = (uint32_t)n; s->notifyData = notify;
  const char *mime = "application/x-director";
  if (strstr(path, ".txt") || strstr(path, ".TXT")) mime = "text/plain";
  uint16_t stype = 1;
  NPError e = P.newstream(&inst, (NPMIMEType)mime, s, 0, &stype);
  LOG("flux %s (%ld octets) newstream=%d stype=%d\n", url, n, e, stype);
  if (e == 0) {
    long off = 0;
    while (off < n) {
      int32_t r = P.writeready(&inst, s);
      if (r <= 0) { MSG m; while (PeekMessage(&m, 0, 0, 0, PM_REMOVE)) { TranslateMessage(&m); DispatchMessage(&m); } Sleep(5); continue; }
      if (r > n - off) r = n - off;
      int32_t w = P.write(&inst, s, off, r, buf + off);
      if (w < 0) break;
      off += w;
    }
    if (stype == 3 || stype == 4) P.asfile(&inst, s, path);
    P.destroystream(&inst, s, 0);
  }
  if (notifier && P.urlnotify) P.urlnotify(&inst, url, e == 0 ? 0 : 1, notify);
  free(buf);
  return 1;
}

/* ---------- fonctions du navigateur (table B) ----------
 * L'ordre du tableau f[] dans main() doit suivre exactement l'ordre de npapi.h.
 * La plupart ne font rien : le plugin Shockwave ne s'en sert pas, ou s'en passe.
 * Les fonctions « NPObject / NPIdentifier » servent au plugin pour lire
 * window.location.href (l'adresse de la page) : on lui répond « page.html » dans le
 * dossier du film. */
static NPError np_geturl_commun(NPP n, const char *url, const char *target, void *notify, int notifier) {
  LOG("GetURL%s %s cible=%s\n", notifier ? "Notify" : "", url, target ? target : "(null)");
  if (target) {                      /* gotoNetPage : on le note seulement */
    if (notifier && P.urlnotify) P.urlnotify(&inst, url, 0, notify);
    return 0;
  }
  req *r = calloc(1, sizeof(req));
  strncpy(r->url, url, 1023); chemin_local(url, r->path); r->notify = notify; r->notifier = notifier;
  req **q = &file_att; while (*q) q = &(*q)->next; *q = r;
  PostMessage(hwnd, WM_USER + 1, 0, 0);
  return 0;
}
static NPError np_geturl(NPP n, const char *url, const char *target) { return np_geturl_commun(n, url, target, 0, 0); }
static NPError np_geturlnotify(NPP n, const char *url, const char *target, void *nd) { return np_geturl_commun(n, url, target, nd, 1); }
static NPError np_posturl(NPP n, const char *url, const char *t, uint32_t l, const char *b, NPBool f) { LOG("PostURL %s\n", url); return 1; }
static NPError np_posturlnotify(NPP n, const char *url, const char *t, uint32_t l, const char *b, NPBool f, void *nd) { LOG("PostURLNotify %s\n", url); return 1; }
static NPError np_requestread(void *s, void *r) { return 1; }
static NPError np_newstream(NPP n, NPMIMEType m, const char *t, NPStream **s) { return 1; }
static int32_t np_write(NPP n, NPStream *s, int32_t l, void *b) { return -1; }
static NPError np_destroystream(NPP n, NPStream *s, NPReason r) { return 0; }
static void np_status(NPP n, const char *m) { LOG("status: %s\n", m); }
static const char *np_useragent(NPP n) { return "Mozilla/5.0 (Windows; U; Windows NT 5.1; fr; rv:1.9.2) Gecko/20100101 Firefox/3.6"; }
static void *np_memalloc(uint32_t s) { return malloc(s); }
static void np_memfree(void *p) { free(p); }
static uint32_t np_memflush(uint32_t s) { return 0; }
static void np_reload(NPBool b) {}
static void *np_null(void) { return 0; }
typedef struct { void *cls; uint32_t ref; } NPObject;
static void *nombres[4096]; static int nnoms = 0;
static void *np_getstringid(const char *n) {
  for (int i = 0; i < nnoms; i++) if (!strcmp((char *)nombres[i], n)) return nombres[i];
  LOG("ident %s\n", n); nombres[nnoms] = _strdup(n); return nombres[nnoms++];
}
static void np_getstringids(const char **n, int32_t c, void **ids) { for (int i = 0; i < c; i++) ids[i] = np_getstringid(n[i]); }
static void *np_getintid(int32_t i) { return (void *)(intptr_t)((i << 1) | 1); }
static NPBool np_idisstring(void *id) { return !((intptr_t)id & 1); }
static char *np_utf8fromid(void *id) { return np_idisstring(id) ? _strdup((char *)id) : 0; }
static int32_t np_intfromid(void *id) { return (int32_t)((intptr_t)id >> 1); }
static NPObject *np_createobject(NPP n, void *cls) { NPObject *o = calloc(1, 64); o->cls = cls; o->ref = 1; return o; }
static NPObject *np_retain(NPObject *o) { if (o) o->ref++; return o; }
static void np_release(NPObject *o) { if (o && o->ref) o->ref--; }
static NPBool np_false(void) { return 0; }
static void np_releasevariant(void *v) {}
static NPObject fenetre = { 0, 1 };
static NPObject emplacement = { 0, 1 };
static char page_url[MAX_PATH + 32];
typedef struct { int type; int pad; union { NPBool b; int32_t i; double d; struct { const char *s; uint32_t l; } str; NPObject *o; } v; } NPVariant;
static NPBool np_getproperty(NPP n, NPObject *o, void *id, NPVariant *r) {
  const char *nom = np_idisstring(id) ? (const char *)id : "#";
  LOG("getproperty %s.%s\n", o == &fenetre ? "window" : o == &emplacement ? "location" : "?", nom);
  memset(r, 0, sizeof *r);
  if (o == &fenetre && !strcmp(nom, "location")) { r->type = 6; r->v.o = &emplacement; emplacement.ref++; return 1; }
  if (o == &emplacement && (!strcmp(nom, "href") || !strcmp(nom, "toString"))) {
    char *c = malloc(strlen(page_url) + 1); strcpy(c, page_url); r->type = 5; r->v.str.s = c; r->v.str.l = strlen(c); return 1; }
  r->type = 0; return 0;
}
static NPError np_getvalue(NPP n, int var, void *val) {
  LOG("GetValue %d\n", var);
  if (var == 3) { *(HWND *)val = hwnd; return 0; }            /* NPNVnetscapeWindow */
  if (var == 15 || var == 16) { *(void **)val = &fenetre; fenetre.ref++; return 0; }
  if (var == 14) { *(void **)val = 0; return 1; }
  if (var == 17 || var == 18) { *(NPBool *)val = 0; return 0; }
  return 1;
}
static NPError np_setvalue(NPP n, int var, void *val) { LOG("SetValue %d\n", var); return 0; }
static void np_invalrect(NPP n, NPRect *r) {}
static void np_invalregion(NPP n, void *r) {}
static void np_forceredraw(NPP n) {}
static int stub_zero(void) { return 0; }


/* La fenêtre : WM_USER+1 = « des fichiers attendent d'être livrés ». */
static LRESULT CALLBACK wndproc(HWND h, UINT m, WPARAM w, LPARAM l) {
  if (m == WM_USER + 1) {
    while (file_att) { req *r = file_att; file_att = r->next; livrer(r->url, r->path, r->notify, r->notifier); free(r); }
    return 0;
  }
  if (m == WM_DESTROY) { PostQuitMessage(0); return 0; }
  return DefWindowProc(h, m, w, l);
}

int main(int argc, char **argv) {
  if (argc < 4) { printf("usage: hote fichier.dcr largeur hauteur [nom=valeur...]\n"); return 1; }
  journal = fopen("C:\\hote.log", "w"); OleInitialize(NULL);
  char full[MAX_PATH]; GetFullPathName(argv[1], MAX_PATH, full, 0);
  strcpy(base, full); char *s = strrchr(base, '\\'); if (s) *s = 0;
  int W = atoi(argv[2]), H = atoi(argv[3]);

  /* 1. Charger le plugin. Il est installé par l'installeur Shockwave 11.5 (« Full »)
   *    dans system32\\Adobe\\Shockwave 11 ; ses Xtras (sons, texte, réseau...) sont à côté. */
  SetDllDirectory("C:\\windows\\system32\\Adobe\\Shockwave 11");
  HMODULE lib = LoadLibraryEx("C:\\windows\\system32\\Adobe\\Shockwave 11\\Plugin.dll", 0, LOAD_WITH_ALTERED_SEARCH_PATH);
  if (!lib) { LOG("LoadLibrary échoue %lu\n", GetLastError()); return 2; }
  typedef NPError (WINAPI *GEP)(NPPluginFuncs *);
  typedef NPError (WINAPI *INI)(NPNetscapeFuncs *);
  GEP gep = (GEP)GetProcAddress(lib, "NP_GetEntryPoints"); if (!gep) gep = (GEP)GetProcAddress(lib, MAKEINTRESOURCE(21));
  INI ini = (INI)GetProcAddress(lib, "NP_Initialize"); if (!ini) ini = (INI)GetProcAddress(lib, MAKEINTRESOURCE(19));
  LOG("lib=%p gep=%p ini=%p\n", lib, gep, ini);
  /* 2. Échanger les tables de fonctions */
  memset(&P, 0, sizeof P); P.size = sizeof(NPPluginFuncs);
  LOG("GetEntryPoints=%d\n", gep(&P));
  memset(&B, 0, sizeof B);
  B.size = sizeof B; B.version = 19;
  void *f[] = { np_geturl, np_posturl, np_requestread, np_newstream, np_write, np_destroystream, np_status,
    np_useragent, np_memalloc, np_memfree, np_memflush, np_reload, np_null, np_null, np_geturlnotify,
    np_posturlnotify, np_getvalue, np_setvalue, np_invalrect, np_invalregion, np_forceredraw,
    np_getstringid, np_getstringids, np_getintid, np_idisstring, np_utf8fromid, np_intfromid, np_createobject,
    np_retain, np_release, np_false, np_false, np_false, np_getproperty, np_false, np_false, np_false, np_false,
    np_releasevariant, stub_zero };
  int k = sizeof f / sizeof f[0];
  for (int i = 0; i < 80; i++) B.f[i] = i < k ? f[i] : (void *)stub_zero;
  LOG("Initialize=%d\n", ini(&B));

  /* 3. Une fenêtre sans bord, collée en haut à gauche de l'écran (pour les captures),
   *    et une fenêtre fille qui sera celle du plugin. */
  WNDCLASS wc = { 0 }; wc.lpfnWndProc = wndproc; wc.hInstance = GetModuleHandle(0); wc.lpszClassName = "hoteSW";
  wc.hbrBackground = (HBRUSH)GetStockObject(BLACK_BRUSH); wc.hCursor = LoadCursor(0, IDC_ARROW);
  RegisterClass(&wc);
  RECT rc = { 0, 0, W, H }; AdjustWindowRect(&rc, WS_POPUP, FALSE);
  HWND top = CreateWindow("hoteSW", "shockwave", WS_POPUP | WS_VISIBLE | WS_CLIPCHILDREN, 0, 0, W, H, 0, 0, wc.hInstance, 0);
  hwnd = CreateWindow("hoteSW", "plugin", WS_CHILD | WS_VISIBLE | WS_CLIPCHILDREN | WS_CLIPSIBLINGS, 0, 0, W, H, top, 0, wc.hInstance, 0);

  /* 4. Créer l'instance avec les attributs de <embed>, lui donner la fenêtre
   *    (deux fois : certaines versions ne dessinent qu'au second appel), livrer le film. */
  char url[MAX_PATH + 16]; snprintf(url, sizeof url, "file:///%s", full);
  for (char *p = url; *p; p++) if (*p == '\\') *p = '/';
  snprintf(page_url, sizeof page_url, "%s", url); { char *d = strrchr(page_url, '/'); if (d) strcpy(d + 1, "page.html"); }
  char *an[32], *av[32]; int n = 0;
  char sw[16], sh[16]; sprintf(sw, "%d", W); sprintf(sh, "%d", H);
  an[n] = "src"; av[n++] = url; an[n] = "width"; av[n++] = sw; an[n] = "height"; av[n++] = sh;
  an[n] = "type"; av[n++] = "application/x-director";
  for (int i = 4; i < argc && n < 30; i++) { char *e = strchr(argv[i], '='); if (!e) continue; *e = 0; an[n] = argv[i]; av[n++] = e + 1; }
  NPError e = P.newp("application/x-director", &inst, 1, (int16_t)n, an, av, 0);
  LOG("NPP_New=%d size=%d version=%d\n", e, P.size, P.version);
  for (int t = 0; t < 50; t++) { MSG mm; while (PeekMessage(&mm, 0, 0, 0, PM_REMOVE)) { TranslateMessage(&mm); DispatchMessage(&mm); } Sleep(20); }
  NPWindow win = { 0 }; win.window = hwnd; win.width = W; win.height = H;
  win.clipRect.right = W; win.clipRect.bottom = H; win.type = 1;
  LOG("SetWindow=%d\n", P.setwindow(&inst, &win));
  for (int t = 0; t < 50; t++) { MSG mm; while (PeekMessage(&mm, 0, 0, 0, PM_REMOVE)) { TranslateMessage(&mm); DispatchMessage(&mm); } Sleep(20); }
  LOG("SetWindow2=%d\n", P.setwindow(&inst, &win));
  livrer(url, full, 0, 0);

  /* 5. Boucle de messages Windows : le plugin y fait vivre le film. */
  MSG m;
  while (GetMessage(&m, 0, 0, 0) > 0) { TranslateMessage(&m); DispatchMessage(&m); }
  return 0;
}
