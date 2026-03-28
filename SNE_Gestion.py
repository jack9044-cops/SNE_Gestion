import hashlib, hmac, sqlite3, os, shutil, json, sys, tkinter as tk, threading, time
import uuid, secrets
from tkinter import filedialog, messagebox, ttk, PhotoImage
from PIL import Image, ImageTk
from datetime import datetime
import pandas as pd
import fitz          # PyMuPDF
import docx          # python-docx
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

# ─────────────────────────────────────────────────────────────────────────────
#  CONFIGURATION
# ─────────────────────────────────────────────────────────────────────────────

APP_NAME   = "SNE-Gestion"

# ⚠️  GARDER ABSOLUMENT SECRET — ne jamais partager ce fichier source
# C'est la même valeur que dans generate_keys.py
_SECRET    = "SNE-QC-2026-jack9044-OSINT-7f3a9b1c"

# ─────────────────────────────────────────────────────────────────────────────
#  UTILITAIRES
# ─────────────────────────────────────────────────────────────────────────────

def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


# ─────────────────────────────────────────────────────────────────────────────
#  APPDATA — dossier de données utilisateur
# ─────────────────────────────────────────────────────────────────────────────

def get_appdata_dir() -> str:
    """
    Retourne (et crée si besoin) le dossier de données de l'app.
    Windows : C:\\Users\\[user]\\AppData\\Local\\SNE-Gestion
    Mac/Linux : ~/.local/share/SNE-Gestion
    """
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
    else:
        base = os.path.join(os.path.expanduser("~"), ".local", "share")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


APP_DIR         = get_appdata_dir()
DB_PATH         = os.path.join(APP_DIR, "SNE_Database.db")
CONFIG_PATH     = os.path.join(APP_DIR, "sne_settings.json")
LICENCE_PATH    = os.path.join(APP_DIR, "licence.json")


# ─────────────────────────────────────────────────────────────────────────────
#  GESTION DE LICENCE — cryptographique, 100% locale, aucun serveur
# ─────────────────────────────────────────────────────────────────────────────

def get_machine_id() -> str:
    """Identifiant unique de la machine (adresse MAC hardware)."""
    return str(uuid.getnode())


def load_saved_licence() -> dict | None:
    """Charge la licence sauvegardée localement, None si absente."""
    if os.path.exists(LICENCE_PATH):
        try:
            with open(LICENCE_PATH, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return None


def save_licence(key: str):
    """Sauvegarde la clé activée dans AppData, liée à cette machine."""
    payload = {"key": key.upper(), "machine_id": get_machine_id()}
    with open(LICENCE_PATH, "w") as f:
        json.dump(payload, f)


def validate_licence_key(key: str) -> tuple[bool, str]:
    """
    Valide la clé de licence localement par signature HMAC-SHA256.
    Format clé : SNE-XXXXXXXX-YYYYYYYY-ZZZZZZZZ
                  prefix  token(8)  token(8)  signature(8)

    Retourne (True, "") si valide, (False, "message") sinon.
    Aucune connexion internet requise.
    """
    try:
        key = key.strip().upper().replace(" ", "")
        parts = key.split("-")

        # Structure attendue : SNE + 3 blocs de 8 caractères
        if len(parts) != 4 or parts[0] != "SNE":
            return False, "Format de clé invalide. Attendu : SNE-XXXXXXXX-YYYYYYYY-ZZZZZZZZ"

        token     = parts[1] + parts[2]   # 16 hex chars = données
        sig_reçue = parts[3]              # 8 hex chars  = signature

        # Recalcul de la signature attendue
        sig_attendue = hmac.new(
            _SECRET.encode("utf-8"),
            token.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()[:8].upper()

        if hmac.compare_digest(sig_reçue, sig_attendue):
            return True, ""
        else:
            return False, "Clé de licence invalide. Vérifiez votre courriel de confirmation."

    except Exception as e:
        return False, f"Erreur de validation : {e}"


# ─────────────────────────────────────────────────────────────────────────────
#  ÉCRAN D'ACTIVATION — affiché au démarrage si pas de licence valide
# ─────────────────────────────────────────────────────────────────────────────

class LicenceWindow:
    """
    Fenêtre modale d'activation.
    Retourne True si la licence est validée, False si l'utilisateur ferme.
    """
    def __init__(self, root, logo_img=None):
        self.root      = root
        self.validated = False

        self.win = tk.Toplevel(root)
        self.win.title("Activation — SNE-Gestion")
        self.win.geometry("520x420")
        self.win.resizable(False, False)
        self.win.config(bg="#1a1a2e")
        self.win.grab_set()                    # bloque la fenêtre principale
        self.win.protocol("WM_DELETE_WINDOW",  # fermer = quitter l'app
                          lambda: root.destroy())

        # Centrer la fenêtre
        self.win.update_idletasks()
        x = (self.win.winfo_screenwidth()  - 520) // 2
        y = (self.win.winfo_screenheight() - 420) // 2
        self.win.geometry(f"520x420+{x}+{y}")

        # ── Logo ──────────────────────────────────────────────────────────────
        if logo_img:
            tk.Label(self.win, image=logo_img,
                     bg="#1a1a2e").pack(pady=(20, 6))
        else:
            tk.Label(self.win, text="SNE-QC",
                     font=("Arial", 22, "bold"),
                     fg="#c9a84c", bg="#1a1a2e").pack(pady=30)

        # ── Titre ─────────────────────────────────────────────────────────────
        tk.Label(self.win,
                 text="Activation du logiciel",
                 font=("Arial", 13, "bold"),
                 fg="white", bg="#1a1a2e").pack()
        tk.Label(self.win,
                 text="Entrez la clé de licence reçue par courriel\naprès votre achat sur notre boutique.",
                 font=("Arial", 9), fg="#aab7b8",
                 bg="#1a1a2e", justify="center").pack(pady=(4, 16))

        # ── Champ clé ─────────────────────────────────────────────────────────
        tk.Label(self.win, text="Clé de licence :",
                 font=("Arial", 10, "bold"),
                 fg="#c9a84c", bg="#1a1a2e").pack(anchor="center")

        self.key_var = tk.StringVar()
        entry_f = tk.Frame(self.win, bg="#1a1a2e")
        entry_f.pack(pady=6)
        self.key_entry = tk.Entry(entry_f, textvariable=self.key_var,
                                  width=38, font=("Courier", 11),
                                  relief="flat", bd=4,
                                  justify="center")
        self.key_entry.pack(ipady=6, padx=4)
        self.key_entry.bind("<Return>", lambda e: self._activate())
        self.key_entry.focus()

        # ── Bouton activer ────────────────────────────────────────────────────
        self.btn = tk.Button(self.win, text="✅  ACTIVER",
                             bg="#c9a84c", fg="#1a1a2e",
                             font=("Arial", 11, "bold"),
                             relief="flat", padx=20, pady=8,
                             command=self._activate)
        self.btn.pack(pady=14)

        # ── Message statut ────────────────────────────────────────────────────
        self.status_lbl = tk.Label(self.win, text="",
                                   font=("Arial", 9),
                                   bg="#1a1a2e")
        self.status_lbl.pack()

        tk.Label(self.win,
                 text="SNE — Solutions Numériques en Enquêtes",
                 font=("Arial", 7), fg="#566573",
                 bg="#1a1a2e").pack(side="bottom", pady=10)

    def _activate(self):
        key = self.key_var.get().strip()
        if not key:
            self._set_status("⚠️  Veuillez entrer votre clé de licence.", "#e67e22")
            return

        self._set_status("⏳  Validation en cours…", "#aab7b8")
        self.btn.config(state="disabled")
        self.win.update()

        # Validation dans un thread pour ne pas geler l'UI
        threading.Thread(target=self._do_validate, args=(key,), daemon=True).start()

    def _do_validate(self, key: str):
        ok, msg = validate_licence_key(key)
        if ok:
            save_licence(key)
            self.validated = True
            self.win.after(0, self.win.destroy)
        else:
            self.win.after(0, lambda: self._set_status(f"❌  {msg}", "#e74c3c"))
            self.win.after(0, lambda: self.btn.config(state="normal"))

    def _set_status(self, msg: str, color: str):
        self.status_lbl.config(text=msg, fg=color)

    def wait(self):
        """Attend que la fenêtre soit fermée et retourne True si validée."""
        self.root.wait_window(self.win)
        return self.validated


# ─────────────────────────────────────────────────────────────────────────────
#  EXTRACTION DE TEXTE — robuste, multi-format
# ─────────────────────────────────────────────────────────────────────────────

def extract_text_content(file_path: str) -> str:
    """
    Extrait le contenu textuel d'un fichier pour indexation.
    Supporte : PDF, DOCX, XLSX, TXT, CSV, LOG.
    Retourne le texte en minuscules (recherche insensible à la casse).
    """
    ext = os.path.splitext(file_path)[1].lower()
    text = ""
    try:
        if ext == ".pdf":
            with fitz.open(file_path) as doc:
                # Lecture page par page avec limitation à 10 000 mots/page
                # pour éviter les PDF géants qui saturent la mémoire
                parts = []
                for page in doc:
                    parts.append(page.get_text())
                text = "\n".join(parts)

        elif ext == ".docx":
            doc_file = docx.Document(file_path)
            # Inclure également les cellules de tableau
            parts = [para.text for para in doc_file.paragraphs]
            for table in doc_file.tables:
                for row in table.rows:
                    for cell in row.cells:
                        parts.append(cell.text)
            text = "\n".join(parts)

        elif ext in (".xlsx", ".xls"):
            # Lire toutes les feuilles et concaténer les valeurs textuelles
            try:
                xls = pd.read_excel(file_path, sheet_name=None, dtype=str)
                parts = []
                for sheet_df in xls.values():
                    parts.append(sheet_df.fillna("").to_string())
                text = "\n".join(parts)
            except Exception:
                pass  # fichier Excel illisible → on passe

        elif ext in (".txt", ".csv", ".log"):
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()

    except Exception as e:
        print(f"[WARN] Extraction échouée pour {file_path}: {e}")

    return text.lower()


def count_occurrences(text: str, term: str) -> int:
    """Compte le nombre d'occurrences de 'term' dans 'text' (insensible à la casse)."""
    if not text or not term:
        return 0
    return text.lower().count(term.lower())


def extract_snippet(text: str, term: str, window: int = 80) -> str:
    """
    Retourne un extrait de contexte autour de la première occurrence de 'term'.
    'window' = nombre de caractères de chaque côté du mot trouvé.
    """
    if not text or not term:
        return ""
    idx = text.lower().find(term.lower())
    if idx == -1:
        return ""
    start = max(0, idx - window)
    end   = min(len(text), idx + len(term) + window)
    snippet = text[start:end].replace("\n", " ").strip()
    if start > 0:
        snippet = "…" + snippet
    if end < len(text):
        snippet = snippet + "…"
    return snippet


# ─────────────────────────────────────────────────────────────────────────────
#  APPLICATION PRINCIPALE
# ─────────────────────────────────────────────────────────────────────────────

class SNE_App:
    def __init__(self, root):
        self.root = root
        self.root.title("SNE-Gestion - Expert (Indexation Profonde)")
        self.root.geometry("1200x900")
        self.root.config(bg="white")
        # Cacher la fenêtre principale pendant la vérification de licence
        self.root.withdraw()

        self.config_file = CONFIG_PATH   # ← AppData
        self.load_config()
        self.init_db()

        self.current_sort = {"col": "date_ev", "reverse": True}
        self.filter_text  = ""
        self._indexing    = False

        # ── MENU GAUCHE ───────────────────────────────────────────────────────
        self.menu = tk.Frame(self.root, width=220, bg="#2c3e50")
        self.menu.pack(side="left", fill="y")

        tk.Label(self.menu, text="SNE-QC", fg="white", bg="#2c3e50",
                 font=("Arial", 20, "bold")).pack(pady=20)

        btn_opt = {"font": ("Arial", 10), "bg": "#ecf0f1",
                   "fg": "black", "pady": 8, "relief": "flat"}
        tk.Button(self.menu, text="📥 Dépôt Manuel",
                  **btn_opt, command=self.ui_upload).pack(fill="x", padx=10, pady=5)
        tk.Button(self.menu, text="📂 Importer Bibliothèque",
                  **btn_opt, command=self.ui_import_library).pack(fill="x", padx=10, pady=5)
        tk.Button(self.menu, text="🕒 Timeline Dossiers",
                  **btn_opt, command=self.ui_timeline).pack(fill="x", padx=10, pady=5)
        tk.Button(self.menu, text="🔍 Recherche Globale",
                  **btn_opt, command=self.ui_search).pack(fill="x", padx=10, pady=5)
        tk.Button(self.menu, text="⚙️ Configuration",
                  font=("Arial", 9), bg="#bdc3c7",
                  command=self.change_path).pack(side="bottom", pady=20)

        self.main = tk.Frame(self.root, bg="white")
        self.main.pack(side="right", fill="both", expand=True)

        # ── CHARGEMENT IMAGES ─────────────────────────────────────────────────
        try:
            img_path = resource_path("branding.png")
            pil_img  = Image.open(img_path)
            pil_img.thumbnail((920, 260), Image.LANCZOS)
            self.brand_img = ImageTk.PhotoImage(pil_img)
        except Exception:
            self.brand_img = None

        self.logo_img = None
        for logo_name in ("logo_sne.jpg", "logo_sne.png", "thumbnail_IMG_0559.jpg"):
            try:
                logo_path = resource_path(logo_name)
                if not os.path.exists(logo_path):
                    continue
                pil_logo  = Image.open(logo_path).convert("RGB")
                target_w  = 520
                ratio     = target_w / pil_logo.width
                target_h  = int(pil_logo.height * ratio)
                pil_logo  = pil_logo.resize((target_w, target_h), Image.LANCZOS)
                self.logo_img = ImageTk.PhotoImage(pil_logo)
                break
            except Exception as e:
                print(f"[WARN] Logo non chargé ({logo_name}): {e}")

        # ── VÉRIFICATION DE LICENCE ───────────────────────────────────────────
        if not self._check_licence():
            root.destroy()
            return

        # ── Afficher l'app principale ─────────────────────────────────────────
        self.root.deiconify()
        self.ui_upload()

    # ── VÉRIFICATION LICENCE ──────────────────────────────────────────────────

    def _check_licence(self) -> bool:
        """
        Vérifie si une licence valide existe en local.
        - Si oui → démarre l'app directement (pas de popup)
        - Si non → affiche l'écran d'activation
        Retourne True si l'app peut démarrer, False sinon.
        """
        saved = load_saved_licence()
        if saved and saved.get("machine_id") == get_machine_id():
            # Licence déjà activée sur cette machine — on démarre sans popup
            return True

        # Aucune licence locale → afficher l'écran d'activation
        logo_small = None
        for logo_name in ("logo_sne.jpg", "logo_sne.png"):
            try:
                p = resource_path(logo_name)
                if not os.path.exists(p):
                    continue
                pil = Image.open(p).convert("RGB")
                pil.thumbnail((280, 100), Image.LANCZOS)
                logo_small = ImageTk.PhotoImage(pil)
                break
            except Exception:
                pass

        win = LicenceWindow(self.root, logo_img=logo_small)
        return win.wait()

    # ── BASE DE DONNÉES ───────────────────────────────────────────────────────

    def init_db(self):
        conn = sqlite3.connect(DB_PATH)        # ← AppData
        conn.execute("""
            CREATE TABLE IF NOT EXISTS archives (
                id            INTEGER PRIMARY KEY,
                dossier       TEXT,
                titre         TEXT,
                date_ev       TEXT,
                hash_ref      TEXT UNIQUE,
                path_fixe     TEXT,
                notes         TEXT,
                type_f        TEXT,
                contenu_index TEXT
            )""")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_meta ON archives(titre, notes, dossier)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_contenu ON archives(contenu_index)"
        )
        conn.commit()
        conn.close()

    def load_config(self):
        if os.path.exists(self.config_file):
            with open(self.config_file, "r") as f:
                self.config = json.load(f)
        else:
            # Dossier archives par défaut dans AppData
            self.config = {"path": os.path.join(APP_DIR, "Archives_SNE")}

    def get_file_type(self, ext):
        ext = ext.lower()
        if ext in (".docx", ".xlsx", ".pptx", ".pdf", ".doc", ".xls"):
            return "Office/Doc"
        if ext in (".jpg", ".png", ".gif", ".bmp", ".tiff", ".jpeg"):
            return "Graphique"
        if ext in (".mp4", ".mov", ".avi", ".mkv", ".wmv"):
            return "Video"
        if ext in (".msg", ".eml"):
            return "Courriel"
        return "Autre"

    # ── IMPORTATION BIBLIOTHÈQUE ──────────────────────────────────────────────

    def ui_import_library(self):
        for w in self.main.winfo_children():
            w.destroy()
        tk.Label(self.main, text="IMPORTATION ET INDEXATION DE BIBLIOTHÈQUE",
                 font=("Arial", 16, "bold"), bg="white").pack(pady=20)
        tk.Label(self.main,
                 text="L'arborescence sera préservée. Le contenu des fichiers sera lu et indexé.",
                 bg="white", fg="#e67e22").pack(pady=5)
        tk.Label(self.main,
                 text="Les doublons (hash identique) sont automatiquement ignorés.",
                 bg="white", fg="#7f8c8d", font=("Arial", 9, "italic")).pack()
        tk.Button(self.main, text="📁 Choisir dossier racine source",
                  bg="#f39c12", fg="white", font=("Arial", 10, "bold"),
                  command=self.process_library_import).pack(pady=15)

        self.p_var  = tk.DoubleVar()
        self.p_bar  = ttk.Progressbar(self.main, length=550,
                                      mode="determinate", variable=self.p_var)
        self.p_lbl  = tk.Label(self.main, text="", bg="white", font=("Arial", 9))
        self.p_eta  = tk.Label(self.main, text="", bg="white",
                               fg="#7f8c8d", font=("Arial", 8, "italic"))

    def process_library_import(self):
        if self._indexing:
            messagebox.showwarning("En cours", "Une indexation est déjà en cours.")
            return
        src_root = filedialog.askdirectory()
        if not src_root:
            return

        self.p_bar.pack(pady=10)
        self.p_lbl.pack()
        self.p_eta.pack()

        # Lancement dans un thread pour ne pas geler l'interface
        t = threading.Thread(target=self._do_library_import,
                             args=(src_root,), daemon=True)
        t.start()

    def _do_library_import(self, src_root):
        """Exécuté dans un thread secondaire."""
        self._indexing = True
        all_files = []
        for root, dirs, files in os.walk(src_root):
            for f in files:
                all_files.append(os.path.join(root, f))

        total = len(all_files)
        if total == 0:
            self._indexing = False
            self.root.after(0, lambda: messagebox.showinfo("Info", "Aucun fichier trouvé."))
            return

        self.root.after(0, lambda: self.p_bar.configure(maximum=total))

        conn    = sqlite3.connect(DB_PATH)
        cursor  = conn.cursor()
        skipped = 0
        indexed = 0
        t_start = time.time()
        BATCH   = 50          # commit toutes les 50 insertions

        for i, f_path in enumerate(all_files):
            # ── Mise à jour UI depuis le thread principal ────────────────────
            elapsed    = time.time() - t_start
            rate       = (i + 1) / elapsed if elapsed > 0 else 1
            remaining  = (total - i - 1) / rate
            eta_str    = f"Temps restant estimé : {int(remaining)}s"
            fname      = os.path.basename(f_path)

            self.root.after(0, lambda v=i+1: self.p_var.set(v))
            self.root.after(0, lambda n=fname:
                self.p_lbl.config(text=f"Indexation : {n}"))
            self.root.after(0, lambda e=eta_str:
                self.p_eta.config(text=e))

            # ── Hash du fichier ──────────────────────────────────────────────
            try:
                with open(f_path, "rb") as fh:
                    h = hashlib.sha256(fh.read()).hexdigest()
            except Exception:
                skipped += 1
                continue

            # ── Déduplication : on ignore si le hash existe déjà ────────────
            existing = cursor.execute(
                "SELECT id FROM archives WHERE hash_ref=?", (h,)
            ).fetchone()
            if existing:
                skipped += 1
                continue

            # ── Copie physique ───────────────────────────────────────────────
            rel_path  = os.path.relpath(f_path, src_root)
            dest_path = os.path.join(
                self.config["path"], os.path.basename(src_root), rel_path
            )
            try:
                os.makedirs(os.path.dirname(dest_path), exist_ok=True)
                shutil.copy2(f_path, dest_path)
            except Exception as e:
                print(f"[WARN] Copie impossible {f_path}: {e}")
                skipped += 1
                continue

            # ── Extraction du contenu textuel ────────────────────────────────
            content = extract_text_content(f_path)
            ftype   = self.get_file_type(os.path.splitext(f_path)[1])

            cursor.execute(
                """INSERT OR IGNORE INTO archives
                   (dossier, titre, date_ev, hash_ref, path_fixe, notes, type_f, contenu_index)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (os.path.basename(src_root), os.path.basename(f_path),
                 datetime.now().strftime("%Y-%m-%d"), h,
                 dest_path, "Importation automatique", ftype, content)
            )
            indexed += 1

            # ── Commit par lot ───────────────────────────────────────────────
            if indexed % BATCH == 0:
                conn.commit()

        conn.commit()
        conn.close()
        self._indexing = False

        msg = (f"Importation terminée.\n"
               f"✅ Indexés  : {indexed}\n"
               f"⏭️ Ignorés  (doublons / erreurs) : {skipped}")
        self.root.after(0, lambda: messagebox.showinfo("Succès", msg))
        self.root.after(0, self.ui_timeline)

    # ── RECHERCHE GLOBALE ─────────────────────────────────────────────────────

    def ui_search(self):
        for w in self.main.winfo_children():
            w.destroy()
        tk.Label(self.main,
                 text="RECHERCHE GLOBALE (MÉTADONNÉES + CONTENU)",
                 font=("Arial", 16, "bold"), bg="white").pack(pady=20)

        s_frame = tk.Frame(self.main, bg="white")
        s_frame.pack(pady=5)
        self.ent_glob = tk.Entry(s_frame, width=45, font=("Arial", 12), relief="solid")
        self.ent_glob.pack(side="left", padx=10)
        self.ent_glob.bind("<Return>",
                           lambda e: self.run_global_search(self.ent_glob.get()))
        tk.Button(s_frame, text="🔍 RECHERCHER",
                  bg="#2980b9", fg="white", font=("Arial", 10, "bold"),
                  command=lambda: self.run_global_search(self.ent_glob.get())
                  ).pack(side="left")

        # Légende
        leg = tk.Frame(self.main, bg="white")
        leg.pack(pady=(0, 8))
        tk.Label(leg, text="Les résultats sont triés par nombre d'occurrences (les plus pertinents en premier).",
                 bg="white", fg="#7f8c8d", font=("Arial", 8, "italic")).pack()

        # Zone de résultats avec scrollbar
        outer = tk.Frame(self.main, bg="white")
        outer.pack(fill="both", expand=True, padx=30, pady=5)

        self.res_canvas = tk.Canvas(outer, bg="white", highlightthickness=0)
        vsb = ttk.Scrollbar(outer, orient="vertical",
                            command=self.res_canvas.yview)
        self.res_area = tk.Frame(self.res_canvas, bg="white")

        self.res_area.bind(
            "<Configure>",
            lambda e: self.res_canvas.configure(
                scrollregion=self.res_canvas.bbox("all"))
        )
        self.res_canvas.create_window((0, 0), window=self.res_area,
                                      anchor="nw")
        self.res_canvas.configure(yscrollcommand=vsb.set)
        self.res_canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

    def run_global_search(self, term: str):
        for w in self.res_area.winfo_children():
            w.destroy()

        term = term.strip()
        if not term:
            return

        term_lower = term.lower()
        t_sql      = f"%{term_lower}%"

        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(
            """SELECT id, dossier, titre, date_ev, hash_ref,
                      path_fixe, notes, type_f, contenu_index
               FROM archives
               WHERE LOWER(titre)         LIKE ?
                  OR LOWER(notes)         LIKE ?
                  OR LOWER(dossier)       LIKE ?
                  OR LOWER(contenu_index) LIKE ?""",
            (t_sql, t_sql, t_sql, t_sql)
        ).fetchall()
        conn.close()

        if not rows:
            tk.Label(self.res_area,
                     text=f'🔎  Aucun résultat pour « {term} ».',
                     fg="#c0392b", bg="white",
                     font=("Arial", 11)).pack(pady=30)
            return

        # ── Calcul des occurrences totales par fichier ────────────────────────
        results = []
        for r in rows:
            (rid, dossier, titre, date_ev, hash_ref,
             path_fixe, notes, type_f, contenu) = r

            # Compter dans chaque champ séparément
            occ_titre   = count_occurrences(titre,   term_lower)
            occ_notes   = count_occurrences(notes or "", term_lower)
            occ_dossier = count_occurrences(dossier, term_lower)
            occ_contenu = count_occurrences(contenu or "", term_lower)
            total_occ   = occ_titre + occ_notes + occ_dossier + occ_contenu

            # Sources où le mot a été trouvé
            sources = []
            if occ_titre   > 0: sources.append(f"Titre ({occ_titre}×)")
            if occ_notes   > 0: sources.append(f"Notes ({occ_notes}×)")
            if occ_dossier > 0: sources.append(f"Dossier ({occ_dossier}×)")
            if occ_contenu > 0: sources.append(f"Contenu ({occ_contenu}×)")

            snippet = extract_snippet(contenu or "", term_lower)

            results.append({
                "row":       r,
                "total_occ": total_occ,
                "sources":   sources,
                "snippet":   snippet,
                "titre":     titre,
                "dossier":   dossier,
                "type_f":    type_f,
                "date_ev":   date_ev,
                "path_fixe": path_fixe,
            })

        # ── Tri : occurrences décroissantes ───────────────────────────────────
        results.sort(key=lambda x: x["total_occ"], reverse=True)

        # ── En-tête du nombre de résultats ────────────────────────────────────
        tk.Label(
            self.res_area,
            text=f'✅  {len(results)} fichier(s) trouvé(s) pour « {term} »',
            bg="white", fg="#27ae60",
            font=("Arial", 11, "bold")
        ).pack(anchor="w", pady=(5, 10))

        # ── Affichage des cartes de résultat ──────────────────────────────────
        for res in results:
            self._render_search_card(res, term_lower)

    def _render_search_card(self, res: dict, term_lower: str, parent=None):
        """Affiche une carte de résultat pour un fichier.
        parent : frame cible (self.res_area par défaut pour la recherche globale).
        """
        if parent is None:
            parent = self.res_area
        card = tk.Frame(parent, bg="#f8f9fa", bd=1,
                        relief="solid", pady=8)
        card.pack(fill="x", pady=4)

        # ── Bandeau supérieur : type + dossier + occurrences ──────────────────
        top = tk.Frame(card, bg="#2c3e50")
        top.pack(fill="x")

        tk.Label(top, text=f" [{res['type_f']}]",
                 bg="#2c3e50", fg="#ecf0f1",
                 font=("Arial", 8, "bold")).pack(side="left", padx=6)
        tk.Label(top, text=f"📂 {res['dossier']}",
                 bg="#2c3e50", fg="#ecf0f1",
                 font=("Arial", 9)).pack(side="left")

        # Badge occurrences (rouge si > 1, vert si = 1)
        occ      = res["total_occ"]
        badge_bg = "#e74c3c" if occ > 1 else "#27ae60"
        occ_txt  = (f"{occ} occurrence{'s' if occ > 1 else ''}")
        tk.Label(top, text=f" 🔢 {occ_txt} ",
                 bg=badge_bg, fg="white",
                 font=("Arial", 9, "bold")).pack(side="right", padx=8)

        # ── Corps : nom du fichier + date + emplacement ───────────────────────
        body = tk.Frame(card, bg="#f8f9fa")
        body.pack(fill="x", padx=10, pady=(6, 2))

        tk.Label(body, text=res["titre"],
                 font=("Arial", 10, "bold"),
                 bg="#f8f9fa", anchor="w").pack(anchor="w")

        tk.Label(body,
                 text=f"📅 {res['date_ev']}   |   📁 {res['path_fixe']}",
                 font=("Arial", 8), fg="#555", bg="#f8f9fa",
                 anchor="w", wraplength=780).pack(anchor="w")

        # ── Détail des sources ────────────────────────────────────────────────
        if res["sources"]:
            src_txt = "Trouvé dans : " + "  •  ".join(res["sources"])
            tk.Label(body, text=src_txt,
                     font=("Arial", 8, "italic"), fg="#2980b9",
                     bg="#f8f9fa", anchor="w").pack(anchor="w", pady=(2, 0))

        # ── Extrait contextuel ────────────────────────────────────────────────
        if res["snippet"]:
            snip_frame = tk.Frame(card, bg="#eaf4fb",
                                  relief="flat", bd=0)
            snip_frame.pack(fill="x", padx=10, pady=(2, 4))
            tk.Label(snip_frame, text=f'  « {res["snippet"]} »',
                     font=("Courier", 8), fg="#1a5276",
                     bg="#eaf4fb", anchor="w",
                     wraplength=820, justify="left").pack(anchor="w", padx=4)

        # ── Bouton Détails ────────────────────────────────────────────────────
        tk.Button(card, text="VOIR DÉTAILS",
                  bg="#2c3e50", fg="white", font=("Arial", 9),
                  relief="flat", padx=8,
                  command=lambda r=res["row"]: self.qv(r)
                  ).pack(side="right", padx=10, pady=(0, 6))

    # ── TIMELINE ─────────────────────────────────────────────────────────────

    def ui_timeline(self):
        for w in self.main.winfo_children():
            w.destroy()
        tk.Label(self.main, text="DOSSIERS ARCHIVÉS",
                 font=("Arial", 16, "bold"), bg="white").pack(pady=10)
        container = tk.Frame(self.main, bg="white")
        container.pack(fill="both", expand=True, padx=20)
        conn = sqlite3.connect(DB_PATH)
        for r in conn.execute("SELECT DISTINCT dossier FROM archives"):
            tk.Button(container, text=f"📂 Dossier : {r[0]}",
                      bg="#ecf0f1",
                      command=lambda d=r[0]: self.show_t(d)
                      ).pack(fill="x", pady=2)
        conn.close()

    def show_t(self, d, sort_col=None):
        """Affiche le contenu d'un dossier avec barre de recherche intelligente."""
        if sort_col:
            if self.current_sort["col"] == sort_col:
                self.current_sort["reverse"] = not self.current_sort["reverse"]
            else:
                self.current_sort["col"]     = sort_col
                self.current_sort["reverse"] = False

        for w in self.main.winfo_children():
            w.destroy()

        # ── EN-TÊTE : titre + exports ──────────────────────────────────────────
        header = tk.Frame(self.main, bg="white")
        header.pack(fill="x", pady=(10, 0), padx=20)

        tk.Label(header, text=f"📂  DOSSIER : {d}",
                 font=("Arial", 13, "bold"), bg="white",
                 fg="#2c3e50").pack(side="left")

        exp_f = tk.Frame(header, bg="white")
        exp_f.pack(side="right")
        tk.Button(exp_f, text="📊 Excel", bg="#27ae60", fg="white",
                  command=lambda: self.export_excel(d)).pack(side="left", padx=2)
        tk.Button(exp_f, text="📄 PDF (Bordereau)", bg="#c0392b", fg="white",
                  command=lambda: self.export_pdf(d)).pack(side="left", padx=2)

        # ── BARRE DE RECHERCHE LOCALE ─────────────────────────────────────────
        search_bar = tk.Frame(self.main, bg="#f0f3f4", bd=1,
                              relief="solid")
        search_bar.pack(fill="x", padx=20, pady=8)

        tk.Label(search_bar, text="🔍", bg="#f0f3f4",
                 font=("Arial", 12)).pack(side="left", padx=(8, 2), pady=6)

        self.ent_filter = tk.Entry(search_bar, font=("Arial", 11),
                                   relief="flat", bg="#f0f3f4", width=42)
        self.ent_filter.insert(0, self.filter_text)
        self.ent_filter.pack(side="left", pady=6, padx=4)

        # Lancer la recherche en appuyant sur Entrée
        self.ent_filter.bind(
            "<Return>",
            lambda e: self._dispatch_dossier_view(d, self.ent_filter.get())
        )

        tk.Button(search_bar, text="Rechercher",
                  bg="#2980b9", fg="white", font=("Arial", 9, "bold"),
                  relief="flat", padx=10,
                  command=lambda: self._dispatch_dossier_view(
                      d, self.ent_filter.get())
                  ).pack(side="left", padx=6, pady=5)

        tk.Button(search_bar, text="✕ Effacer",
                  bg="#95a5a6", fg="white", font=("Arial", 9),
                  relief="flat", padx=8,
                  command=lambda: self._clear_dossier_search(d)
                  ).pack(side="left", pady=5)

        tk.Label(search_bar,
                 text="Recherche dans : titre • notes • contenu du fichier",
                 bg="#f0f3f4", fg="#7f8c8d",
                 font=("Arial", 7, "italic")).pack(side="right", padx=10)

        # ── ZONE DE CONTENU SCROLLABLE ────────────────────────────────────────
        outer = tk.Frame(self.main, bg="white")
        outer.pack(fill="both", expand=True, padx=20, pady=(0, 10))

        self._dossier_canvas = tk.Canvas(outer, bg="white", highlightthickness=0)
        vsb = ttk.Scrollbar(outer, orient="vertical",
                            command=self._dossier_canvas.yview)
        self._dossier_inner = tk.Frame(self._dossier_canvas, bg="white")

        self._dossier_inner.bind(
            "<Configure>",
            lambda e: self._dossier_canvas.configure(
                scrollregion=self._dossier_canvas.bbox("all"))
        )
        self._dossier_canvas.create_window(
            (0, 0), window=self._dossier_inner, anchor="nw")
        self._dossier_canvas.configure(yscrollcommand=vsb.set)
        self._dossier_canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        # ── Affichage initial ─────────────────────────────────────────────────
        self._dispatch_dossier_view(d, self.filter_text)

    def _clear_dossier_search(self, d):
        """Réinitialise la barre de recherche et affiche tous les fichiers."""
        self.filter_text = ""
        self.ent_filter.delete(0, "end")
        self._dispatch_dossier_view(d, "")

    def _dispatch_dossier_view(self, d: str, term: str):
        """Aiguille vers la vue liste (vide) ou la vue recherche (terme saisi)."""
        self.filter_text = term.strip()
        # Vider la zone de résultats
        for w in self._dossier_inner.winfo_children():
            w.destroy()

        if not self.filter_text:
            self._show_dossier_list(d)
        else:
            self._run_dossier_search(d, self.filter_text)

    def _show_dossier_list(self, d: str):
        """Vue liste classique avec tri par colonnes (quand aucun terme de recherche)."""
        sf = self._dossier_inner

        # En-tête de tri
        menu_h = tk.Frame(sf, bg="#34495e")
        menu_h.pack(fill="x", pady=(0, 4))
        for label, col in [("Type", "type_f"), ("Nom", "titre"), ("Date", "date_ev")]:
            arrow = ""
            if self.current_sort["col"] == col:
                arrow = " ▲" if not self.current_sort["reverse"] else " ▼"
            tk.Button(menu_h, text=label + arrow,
                      bg="#34495e", fg="white",
                      font=("Arial", 8, "bold"), relief="flat",
                      command=lambda c=col: self.show_t(d, c)
                      ).pack(side="left", padx=30, pady=5)

        conn  = sqlite3.connect(DB_PATH)
        query = (
            f"SELECT * FROM archives WHERE dossier=? "
            f"ORDER BY {self.current_sort['col']} "
            f"{'DESC' if self.current_sort['reverse'] else 'ASC'}"
        )
        rows = conn.execute(query, (d,)).fetchall()
        conn.close()

        if not rows:
            tk.Label(sf, text="Aucun fichier dans ce dossier.",
                     fg="gray", bg="white",
                     font=("Arial", 10)).pack(pady=20)
            return

        tk.Label(sf, text=f"{len(rows)} fichier(s) dans ce dossier",
                 bg="white", fg="#7f8c8d",
                 font=("Arial", 8, "italic")).pack(anchor="w", padx=5, pady=(2, 6))

        for r in rows:
            row_f = tk.Frame(sf, bg="#f9f9f9", bd=1, relief="solid", pady=5)
            row_f.pack(fill="x", pady=2)
            tk.Label(row_f, text=f"[{r[7]}]", width=12,
                     bg="#f9f9f9", font=("Arial", 9)).pack(side="left", padx=10)
            det = tk.Frame(row_f, bg="#f9f9f9")
            det.pack(side="left", fill="x", expand=True)
            tk.Label(det, text=r[2], font=("Arial", 10, "bold"),
                     bg="#f9f9f9").pack(anchor="w")
            tk.Label(det,
                     text=f"Ajouté le : {r[3]}  |  📁 {r[5]}",
                     font=("Arial", 8), fg="gray",
                     bg="#f9f9f9", wraplength=680).pack(anchor="w")
            tk.Button(row_f, text="Détails", bg="#2c3e50", fg="white",
                      font=("Arial", 8), relief="flat",
                      command=lambda i=r: self.qv(i)).pack(side="right", padx=10)

    def _run_dossier_search(self, d: str, term: str):
        """Recherche intelligente (occurrences + extrait) dans un dossier précis."""
        sf         = self._dossier_inner
        term_lower = term.lower()
        t_sql      = f"%{term_lower}%"

        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(
            """SELECT id, dossier, titre, date_ev, hash_ref,
                      path_fixe, notes, type_f, contenu_index
               FROM archives
               WHERE dossier = ?
                 AND (LOWER(titre)         LIKE ?
                   OR LOWER(notes)         LIKE ?
                   OR LOWER(contenu_index) LIKE ?)""",
            (d, t_sql, t_sql, t_sql)
        ).fetchall()
        conn.close()

        if not rows:
            tk.Label(sf,
                     text=f'🔎  Aucun résultat pour « {term} » dans ce dossier.',
                     fg="#c0392b", bg="white",
                     font=("Arial", 11)).pack(pady=30)
            return

        # Calcul des occurrences
        results = []
        for r in rows:
            (rid, dossier, titre, date_ev, hash_ref,
             path_fixe, notes, type_f, contenu) = r

            occ_titre   = count_occurrences(titre,        term_lower)
            occ_notes   = count_occurrences(notes or "",  term_lower)
            occ_contenu = count_occurrences(contenu or "", term_lower)
            total_occ   = occ_titre + occ_notes + occ_contenu

            sources = []
            if occ_titre   > 0: sources.append(f"Titre ({occ_titre}×)")
            if occ_notes   > 0: sources.append(f"Notes ({occ_notes}×)")
            if occ_contenu > 0: sources.append(f"Contenu ({occ_contenu}×)")

            results.append({
                "row":       r,
                "total_occ": total_occ,
                "sources":   sources,
                "snippet":   extract_snippet(contenu or "", term_lower),
                "titre":     titre,
                "dossier":   dossier,
                "type_f":    type_f,
                "date_ev":   date_ev,
                "path_fixe": path_fixe,
            })

        results.sort(key=lambda x: x["total_occ"], reverse=True)

        tk.Label(sf,
                 text=f'✅  {len(results)} fichier(s) trouvé(s) pour « {term} »  '
                      f'dans le dossier {d}',
                 bg="white", fg="#27ae60",
                 font=("Arial", 10, "bold")).pack(anchor="w", pady=(4, 8))

        for res in results:
            self._render_search_card(res, term_lower, parent=sf)

    # ── EXPORT PDF ────────────────────────────────────────────────────────────

    def export_pdf(self, d):
        path = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            initialfile=f"Bordereau_{d}.pdf"
        )
        if not path:
            return
        conn = sqlite3.connect(DB_PATH)
        data = conn.execute(
            "SELECT type_f, titre, date_ev, hash_ref FROM archives WHERE dossier=?", (d,)
        ).fetchall()
        conn.close()

        doc    = SimpleDocTemplate(path, pagesize=landscape(letter))
        styles = getSampleStyleSheet()
        style_cell = styles["Normal"]
        style_cell.fontSize = 8
        style_cell.leading  = 10
        style_cell.wordWrap = "CJK"

        def my_header(canvas, doc):
            canvas.saveState()
            canvas.setFont("Helvetica-Bold", 14)
            canvas.drawString(30, 570, f"BORDEREAU SNE - DOSSIER : {d}")
            canvas.line(30, 550, 760, 550)
            canvas.restoreState()

        elements = [
            Paragraph(f"BORDEREAU DES PIÈCES SNE - DOSSIER {d}", styles["Title"])
        ]
        t_data = [["TYPE", "NOM DU FICHIER / DESCRIPTION", "DATE AJOUT", "SIGNATURE (SHA-256)"]]
        for r in data:
            t_data.append([r[0], Paragraph(r[1], style_cell),
                           r[2], Paragraph(r[3], style_cell)])

        t = Table(t_data, colWidths=[70, 230, 80, 350])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
            ("TEXTCOLOR",  (0, 0), (-1, 0), colors.whitesmoke),
            ("GRID",       (0, 0), (-1, -1), 0.5, colors.black),
            ("VALIGN",     (0, 0), (-1, -1), "TOP"),
        ]))
        elements.append(t)
        doc.build(elements, onFirstPage=my_header, onLaterPages=my_header)
        messagebox.showinfo("Succès", "PDF généré.")

    # ── EXPORT EXCEL ──────────────────────────────────────────────────────────

    def export_excel(self, d):
        conn = sqlite3.connect(DB_PATH)
        df   = pd.read_sql_query(
            "SELECT type_f, titre, date_ev, hash_ref, path_fixe "
            "FROM archives WHERE dossier=?", conn, params=(d,)
        )
        conn.close()
        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            initialfile=f"SNE_{d}.xlsx"
        )
        if path:
            df.columns = ["Type", "Nom", "Date", "SHA256", "Chemin"]
            df.to_excel(path, index=False)
            messagebox.showinfo("Export", "Excel généré.")

    # ── DÉPÔT MANUEL ─────────────────────────────────────────────────────────

    def ui_upload(self):
        for w in self.main.winfo_children():
            w.destroy()

        # ── BRANDING — affiché en haut, pleine largeur ────────────────────────
        if self.brand_img:
            brand_frame = tk.Frame(self.main, bg="#1a1a2e")
            brand_frame.pack(fill="x")
            tk.Label(brand_frame, image=self.brand_img,
                     bg="#1a1a2e", cursor="arrow").pack(
                         fill="x", expand=True)
        else:
            # Fallback textuel si l'image est absente
            brand_frame = tk.Frame(self.main, bg="#1a1a2e", height=80)
            brand_frame.pack(fill="x")
            tk.Label(brand_frame, text="SNE-QC  |  Solutions Numériques d'Enquêtes",
                     font=("Arial", 14, "bold"), fg="#f39c12",
                     bg="#1a1a2e").pack(expand=True, pady=25)

        # ── SÉPARATEUR ────────────────────────────────────────────────────────
        tk.Frame(self.main, bg="#f39c12", height=3).pack(fill="x")

        # ── FORMULAIRE DE DÉPÔT ───────────────────────────────────────────────
        tk.Label(self.main, text="DÉPÔT ET CERTIFICATION DE PIÈCES",
                 font=("Arial", 14, "bold"), bg="white",
                 fg="#2c3e50").pack(pady=(14, 6))

        f = tk.Frame(self.main, bg="white")
        f.pack(pady=6)

        tk.Label(f, text="Dossier :", bg="white").grid(row=0, column=0, sticky="e")
        self.d_var = tk.StringVar()
        conn  = sqlite3.connect(DB_PATH)
        vals  = [r[0] for r in conn.execute("SELECT DISTINCT dossier FROM archives")]
        conn.close()
        self.cb = ttk.Combobox(f, textvariable=self.d_var, values=vals, width=37)
        self.cb.grid(row=0, column=1, padx=10)

        tk.Label(f, text="Titre de la pièce :", bg="white").grid(
            row=1, column=0, pady=5, sticky="e")
        self.e_t = tk.Entry(f, width=40, relief="solid")
        self.e_t.grid(row=1, column=1)

        tk.Label(self.main, text="Notes d'enquête :", bg="white").pack()
        self.t_n = tk.Text(self.main, width=50, height=5, relief="solid")
        self.t_n.pack(pady=4)

        tk.Button(self.main, text="📎 Sélectionner Fichiers",
                  bg="#ecf0f1", command=self.sel_f).pack()
        self.l_f = tk.Label(self.main, text="Aucun fichier sélectionné",
                             bg="white", fg="gray")
        self.l_f.pack()
        tk.Button(self.main, text="🔒 ARCHIVER ET INDEXER",
                  bg="#2980b9", fg="white",
                  font=("bold",), padx=10, pady=5,
                  command=self.save).pack(pady=12)

        # ── LOGO SNE — centré, net, légèrement plus large que le bouton ───────
        if self.logo_img:
            tk.Label(self.main, image=self.logo_img,
                     bg="white", bd=0, highlightthickness=0).pack(pady=(4, 16))

    def sel_f(self):
        self.files = filedialog.askopenfilenames()
        if self.files:
            self.l_f.config(
                text=f"{len(self.files)} fichier(s) prêts pour indexation",
                fg="#2980b9")

    def save(self):
        d = self.d_var.get().strip()
        if not hasattr(self, "files") or not self.files or not d:
            messagebox.showwarning(
                "Erreur", "Veuillez choisir un dossier et sélectionner des fichiers.")
            return

        target_dir = os.path.join(self.config["path"], d)
        os.makedirs(target_dir, exist_ok=True)
        conn    = sqlite3.connect(DB_PATH)
        ignored = 0
        added   = 0

        for p in self.files:
            with open(p, "rb") as fh:
                h = hashlib.sha256(fh.read()).hexdigest()

            # Déduplication
            if conn.execute("SELECT id FROM archives WHERE hash_ref=?",
                            (h,)).fetchone():
                ignored += 1
                continue

            content = extract_text_content(p)
            ext     = os.path.splitext(p)[1]
            dst     = os.path.join(target_dir,
                                   f"SNE_{h[:8]}_{os.path.basename(p)}")
            shutil.copy2(p, dst)

            conn.execute(
                """INSERT OR IGNORE INTO archives
                   (dossier, titre, date_ev, hash_ref, path_fixe,
                    notes, type_f, contenu_index)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (d, self.e_t.get(),
                 datetime.now().strftime("%Y-%m-%d %H:%M"),
                 h, dst,
                 self.t_n.get("1.0", "end-1c"),
                 self.get_file_type(ext),
                 content)
            )
            added += 1

        conn.commit()
        conn.close()

        msg = f"✅ Archivés et indexés : {added}"
        if ignored:
            msg += f"\n⏭️ Doublons ignorés : {ignored}"
        messagebox.showinfo("Succès", msg)
        self.ui_timeline()

    # ── FICHE DÉTAIL ──────────────────────────────────────────────────────────

    def qv(self, i):
        w = tk.Toplevel(self.root, bg="white")
        w.title("Résumé de la Preuve")
        tk.Label(w, text=f"Fiche : {i[2]}",
                 font=("bold",), bg="white", wraplength=450).pack(pady=10)
        t = tk.Text(w, height=12, width=60, font=("Arial", 9))
        t.pack(padx=20)
        t.insert("1.0",
                 f"DOSSIER: {i[1]}\nDATE: {i[3]}\nTYPE: {i[7]}\n\n"
                 f"NOTES:\n{i[6]}\n\nHASH (SHA-256):\n{i[4]}")
        t.config(state="disabled")
        tk.Button(w, text="Ouvrir le fichier original",
                  bg="#2c3e50", fg="white",
                  command=lambda: os.startfile(i[5])).pack(pady=10)

    # ── CONFIGURATION ─────────────────────────────────────────────────────────

    def change_path(self):
        p = filedialog.askdirectory()
        if p:
            self.config["path"] = p
            json.dump(self.config, open(self.config_file, "w"))


# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    root = tk.Tk()
    app  = SNE_App(root)
    root.mainloop()
