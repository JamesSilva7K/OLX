# -*- coding: utf-8 -*-
"""
OLPG MULTI-TENANT TELEGRAM WEBHOOK HANDLER
Cada usuario do Telegram recebe sua propria pagina criptografada + slug unico.
Integra com bot.py existente (crypto_engine, get_db, etc.)
"""
import os, json, secrets, time, datetime, logging
import requests

logger = logging.getLogger("OLPG_TG_WH")

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()  # SEGURO: sem fallback hardcoded
TELEGRAM_API   = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"
BASE_URL        = (os.environ.get("BASE_URL") or os.environ.get("APP_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "https://olx-9ee8.onrender.com").rstrip('/')

# ─── RAW TELEGRAM API ─────────────────────────────────────────────────────────
def _tg(method, data):
    try:
        r = requests.post(f"{TELEGRAM_API}/{method}", json=data, timeout=10)
        return r.json()
    except Exception as e:
        logger.error(f"[TG] {method}: {e}")
        return {}

def send_msg(chat_id, text, markup=None, pm="HTML"):
    chat_id_str = str(chat_id)
    thread_id = None
    if ":" in chat_id_str:
        chat_id_str, thread_id = chat_id_str.split(":", 1)
    
    p = {"chat_id": chat_id_str, "text": text, "parse_mode": pm}
    if thread_id: p["message_thread_id"] = thread_id
    if markup: p["reply_markup"] = markup
    return _tg("sendMessage", p)

def edit_msg(chat_id, msg_id, text, markup=None, pm="HTML"):
    p = {"chat_id": chat_id, "message_id": msg_id, "text": text, "parse_mode": pm}
    if markup: p["reply_markup"] = markup
    return _tg("editMessageText", p)

def answer_cb(cb_id, text="", alert=False):
    return _tg("answerCallbackQuery", {"callback_query_id": cb_id, "text": text, "show_alert": alert})

def set_webhook(url):
    return _tg("setWebhook", {"url": url, "drop_pending_updates": True})

def delete_webhook():
    return _tg("deleteWebhook", {"drop_pending_updates": True})

# ─── KEYBOARDS ────────────────────────────────────────────────────────────────
def _kb(rows): return {"inline_keyboard": rows}

def kb_main(tg_id=0):
    base = BASE_URL.rstrip('/')
    token = ""
    if tg_id > 0:
        try:
            import bot as _ab
            token = _ab.generate_admin_token(tg_id)
        except Exception:
            pass
    admin_url = f"{base}/admin?token={token}" if token else f"{base}/admin"
    return _kb([
        [{"text": "💰 Abrir Carteira / Painel OLX", "web_app": {"url": admin_url}}],
        [{"text": "📊 Minhas Stats", "callback_data": "m_stats"}, {"text": "📋 Eventos", "callback_data": "m_events"}],
        [{"text": "⚙️ Configurar Página", "callback_data": "m_config"}, {"text": "🔗 Meu Link", "callback_data": "m_link"}],
        [{"text": "✨ Modelos Prontos (Presets)", "callback_data": "m_presets"}, {"text": "🤖 Assistente IA", "callback_data": "m_ai"}],
        [{"text": "👥 Sessões", "callback_data": "m_sessions"}, {"text": "🔄 Atualizar", "callback_data": "m_refresh"}],
        [{"text": "❓ Ajuda", "callback_data": "m_help"}],
    ])

def kb_presets():
    return _kb([
        [{"text":"📱 iPhone 11 64GB (R$ 630)","callback_data":"p_iphone11"}],
        [{"text":"🎮 PlayStation 5 Digital (R$ 2.450)","callback_data":"p_ps5"}],
        [{"text":"💻 Notebook Dell i7 16GB (R$ 1.890)","callback_data":"p_dell"}],
        [{"text":"⌚ Apple Watch Series 8 (R$ 1.250)","callback_data":"p_watch"}],
        [{"text":"◀️ Menu Principal","callback_data":"m_back"}],
    ])

def kb_ai():
    return _kb([
        [{"text":"✍️ Gerar Descrição + Preço por IA","callback_data":"ai_gen"}],
        [{"text":"◀️ Menu Principal","callback_data":"m_back"}],
    ])

def kb_config():
    return _kb([
        [{"text":"📦 Nome do Produto","callback_data":"c_product_name"}],
        [{"text":"💰 Preço (R$)","callback_data":"c_product_price"},{"text":"🖼️ URL Imagem","callback_data":"c_product_image"}],
        [{"text":"📱 Número WhatsApp","callback_data":"c_whatsapp_number"},{"text":"💬 Mensagem WA","callback_data":"c_whatsapp_message"}],
        [{"text":"👤 Nome Vendedor","callback_data":"c_seller_name"},{"text":"📅 Membro Desde","callback_data":"c_seller_since"}],
        [{"text":"📝 Descrição","callback_data":"c_product_description"}],
        [{"text":"✨ Usar Modelo Pronto","callback_data":"m_presets"},{"text":"🤖 Assistente IA","callback_data":"m_ai"}],
        [{"text":"◀️ Menu Principal","callback_data":"m_back"}],
    ])

def kb_back(): return _kb([[{"text":"◀️ Menu Principal","callback_data":"m_back"}]])

# ─── DB HELPERS ───────────────────────────────────────────────────────────────
def _get_engine():
    import bot as _b; return _b.crypto_engine

def _get_db():
    import bot as _b; return _b.get_db()

def _enc(v): return _get_engine().encrypt(str(v))
def _dec(t):
    v = _get_engine().decrypt(t)
    return str(v) if v is not None else ""

# ─── INIT TENANT TABLES ───────────────────────────────────────────────────────
def init_tenant_tables():
    conn = _get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS tg_users (
            tg_id INTEGER PRIMARY KEY, username TEXT,
            slug TEXT UNIQUE NOT NULL, created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tg_presence (
            tg_id INTEGER PRIMARY KEY,
            last_seen REAL NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS tg_config (
            tg_id INTEGER NOT NULL, key TEXT NOT NULL,
            value_enc TEXT NOT NULL, updated_at REAL NOT NULL,
            PRIMARY KEY (tg_id, key)
        );
        CREATE TABLE IF NOT EXISTS tg_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id INTEGER NOT NULL, slug TEXT NOT NULL,
            event_type TEXT NOT NULL, session_id TEXT, ip TEXT,
            data_enc TEXT, created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tg_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id INTEGER NOT NULL, slug TEXT NOT NULL,
            session_id TEXT NOT NULL, ip TEXT, ua TEXT,
            entered_at REAL, left_at REAL, converted INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS tg_states (
            chat_id TEXT PRIMARY KEY, state TEXT NOT NULL, updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tg_profiles (
            tg_id INTEGER PRIMARY KEY,
            display_name TEXT, avatar_url TEXT, bio TEXT, contact TEXT, updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tg_log_channels (
            channel_key TEXT PRIMARY KEY,
            chat_id TEXT NOT NULL,
            title TEXT,
            updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tenant_products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id INTEGER NOT NULL,
            product_code TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            price TEXT NOT NULL,
            old_price TEXT,
            description TEXT,
            image_url TEXT,
            image1 TEXT, image2 TEXT, image3 TEXT,
            seller_name TEXT, seller_since TEXT, seller_avatar TEXT,
            shipping_mode TEXT, shipping_fee TEXT,
            shipping_coupon TEXT, coupon_active INTEGER DEFAULT 1, coupon_only_shipping INTEGER DEFAULT 1, coupon_discount_value TEXT,
            det_category TEXT, det_brand TEXT, det_model TEXT, det_condition TEXT, det_memory TEXT, det_color TEXT,
            payment_badges TEXT,
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tg_plans (
            tg_id INTEGER PRIMARY KEY,
            plan_key TEXT NOT NULL DEFAULT 'free',
            max_links INTEGER NOT NULL DEFAULT 1,
            max_clicks_month INTEGER NOT NULL DEFAULT 500,
            updated_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_tp_tgid  ON tenant_products(tg_id);
        CREATE INDEX IF NOT EXISTS idx_tp_code  ON tenant_products(product_code);
        CREATE INDEX IF NOT EXISTS idx_tge_id   ON tg_events(tg_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_tgs_id   ON tg_sessions(tg_id, entered_at);
        CREATE INDEX IF NOT EXISTS idx_tg_slug  ON tg_users(slug);
        
        CREATE TABLE IF NOT EXISTS email_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            html_content TEXT NOT NULL,
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS email_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER NOT NULL,
            to_email TEXT NOT NULL,
            subject TEXT NOT NULL,
            status TEXT NOT NULL,
            sent_at REAL NOT NULL
        );
    """)
    # ── Migração segura: adiciona colunas de modo taxa e cupom se ainda não existirem ──
    _safe_add_column(conn, "tenant_products", "shipping_mode",   "TEXT NOT NULL DEFAULT 'full'")
    _safe_add_column(conn, "tenant_products", "shipping_fee",    "TEXT NOT NULL DEFAULT '19.90'")
    _safe_add_column(conn, "tenant_products", "shipping_coupon", "TEXT NOT NULL DEFAULT ''")
    _safe_add_column(conn, "tenant_products", "coupon_active",   "INTEGER NOT NULL DEFAULT 1")
    _safe_add_column(conn, "tenant_products", "coupon_only_shipping", "INTEGER NOT NULL DEFAULT 1")
    _safe_add_column(conn, "tenant_products", "coupon_discount_value", "TEXT NOT NULL DEFAULT ''")
    _safe_add_column(conn, "tenant_products", "coupon_discount_mode", "TEXT NOT NULL DEFAULT 'pct'")
    _safe_add_column(conn, "tenant_products", "seller_name", "TEXT")
    _safe_add_column(conn, "tenant_products", "seller_since", "TEXT")
    _safe_add_column(conn, "tenant_products", "breadcrumb_zone", "TEXT NOT NULL DEFAULT ''")
    _safe_add_column(conn, "tenant_products", "seller_avatar",   "TEXT")
    _safe_add_column(conn, "tenant_products", "seller_sales_completed", "TEXT")
    _safe_add_column(conn, "tenant_products", "seller_sales_canceled", "TEXT")
    _safe_add_column(conn, "tenant_products", "seller_dispatch_time", "TEXT")
    _safe_add_column(conn, "tenant_products", "seller_rating", "TEXT")
    _safe_add_column(conn, "tenant_products", "seller_reviews", "TEXT")
    _safe_add_column(conn, "tenant_products", "seller_level", "TEXT")
    _safe_add_column(conn, "tenant_products", "seller_email_verified", "INTEGER DEFAULT 1")
    _safe_add_column(conn, "tenant_products", "seller_phone_verified", "INTEGER DEFAULT 1")
    _safe_add_column(conn, "tenant_products", "seller_id_verified", "INTEGER DEFAULT 1")
    _safe_add_column(conn, "tenant_products", "seller_fb_verified", "INTEGER DEFAULT 0")
    _safe_add_column(conn, "tenant_products", "seller_fb_url", "TEXT")
    _safe_add_column(conn, "tenant_products", "product_published_at", "TEXT")
    # Upsell modals table & Seller profiles
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS product_upsell_modals (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id       INTEGER NOT NULL,
            product_code TEXT NOT NULL,
            position    INTEGER NOT NULL DEFAULT 0,
            icon        TEXT NOT NULL DEFAULT '📦',
            title       TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            amount      TEXT NOT NULL DEFAULT '0.00',
            replay      INTEGER NOT NULL DEFAULT 0,
            active      INTEGER NOT NULL DEFAULT 1,
            created_at  REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS seller_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id INTEGER NOT NULL,
            seller_name TEXT NOT NULL,
            seller_avatar TEXT DEFAULT '',
            seller_since TEXT DEFAULT '',
            seller_level TEXT DEFAULT 'Especialista',
            seller_rating TEXT DEFAULT '4,7',
            seller_reviews TEXT DEFAULT '23',
            seller_sales_completed TEXT DEFAULT '26',
            seller_sales_canceled TEXT DEFAULT '01',
            seller_dispatch_time TEXT DEFAULT '03 horas',
            seller_email_verified INTEGER DEFAULT 1,
            seller_phone_verified INTEGER DEFAULT 1,
            seller_id_verified INTEGER DEFAULT 1,
            seller_fb_verified INTEGER DEFAULT 0,
            seller_fb_url TEXT DEFAULT '',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_sp_tgid ON seller_profiles(tg_id);
        CREATE TABLE IF NOT EXISTS sale_confirmations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            full_name TEXT NOT NULL,
            cpf TEXT NOT NULL,
            phone TEXT NOT NULL,
            pix_key TEXT DEFAULT '',
            pix_bank TEXT DEFAULT '',
            product_name TEXT DEFAULT '',
            sale_amount TEXT DEFAULT '0.00',
            fee_amount TEXT DEFAULT '99.90',
            txid TEXT DEFAULT '',
            pix_code TEXT DEFAULT '',
            status TEXT DEFAULT 'PENDENTE',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_sc_txid ON sale_confirmations(txid);
        CREATE INDEX IF NOT EXISTS idx_sc_cpf ON sale_confirmations(cpf);
        CREATE TABLE IF NOT EXISTS authorized_members (
            tg_id INTEGER PRIMARY KEY,
            display_name TEXT DEFAULT '',
            role TEXT DEFAULT 'member',
            status TEXT DEFAULT 'active',
            added_by INTEGER DEFAULT 0,
            note TEXT DEFAULT '',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS access_requests (
            tg_id INTEGER PRIMARY KEY,
            username TEXT DEFAULT '',
            first_name TEXT DEFAULT '',
            last_name TEXT DEFAULT '',
            full_name TEXT DEFAULT '',
            photo_url TEXT DEFAULT '',
            ip TEXT DEFAULT '',
            status TEXT DEFAULT 'pending',
            reviewed_by INTEGER DEFAULT 0,
            note TEXT DEFAULT '',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_upsell_prod ON product_upsell_modals(tg_id, product_code);")
    _safe_add_column(conn, "product_upsell_modals", "replay", "INTEGER NOT NULL DEFAULT 0")
    _safe_add_column(conn, "product_upsell_modals", "type", "TEXT DEFAULT 'Seguro'")
    _safe_add_column(conn, "product_upsell_modals", "image_url", "TEXT DEFAULT ''")
    _safe_add_column(conn, "product_upsell_modals", "image_pos", "TEXT DEFAULT 'top'")
    _safe_add_column(conn, "product_upsell_modals", "media_type", "TEXT DEFAULT 'auto'")
    _safe_add_column(conn, "tg_sessions",     "lat",  "TEXT")
    _safe_add_column(conn, "tg_sessions",     "lng",  "TEXT")
    _safe_add_column(conn, "tg_sessions",     "city_geo",   "TEXT")
    _safe_add_column(conn, "tg_sessions",     "country_geo","TEXT")
    _safe_add_column(conn, "tenant_products", "seller_profile_id", "INTEGER DEFAULT 0")
    _safe_add_column(conn, "email_logs",      "html_content", "TEXT DEFAULT ''")
    _safe_add_column(conn, "email_logs",      "release_token", "TEXT DEFAULT ''")
    _safe_add_column(conn, "sale_confirmations", "pix_mode", "TEXT DEFAULT 'api'")
    _safe_add_column(conn, "sale_confirmations", "qr_code_url", "TEXT DEFAULT ''")
    _safe_add_column(conn, "seller_profiles", "seller_cep", "TEXT DEFAULT ''")
    _safe_add_column(conn, "seller_profiles", "seller_state", "TEXT DEFAULT ''")
    _safe_add_column(conn, "seller_profiles", "seller_city", "TEXT DEFAULT ''")
    _safe_add_column(conn, "seller_profiles", "seller_neighborhood", "TEXT DEFAULT ''")
    _safe_add_column(conn, "seller_profiles", "seller_zone", "TEXT DEFAULT ''")

    _safe_add_column(conn, "sale_confirmations", "token", "TEXT")
    _safe_add_column(conn, "sale_confirmations", "admin_id", "INTEGER DEFAULT 0")
    _safe_add_column(conn, "sale_confirmations", "slug", "TEXT DEFAULT 'global'")
    _safe_add_column(conn, "sale_confirmations", "lead_email", "TEXT DEFAULT ''")
    _safe_add_column(conn, "sale_confirmations", "buyer_name", "TEXT DEFAULT ''")
    _safe_add_column(conn, "sale_confirmations", "sale_date", "TEXT DEFAULT ''")
    _safe_add_column(conn, "sale_confirmations", "payment_method", "TEXT DEFAULT 'Pix'")
    _safe_add_column(conn, "sale_confirmations", "step", "INTEGER DEFAULT 1")
    _safe_add_column(conn, "sale_confirmations", "ip", "TEXT DEFAULT ''")
    _safe_add_column(conn, "sale_confirmations", "user_agent", "TEXT DEFAULT ''")
    _safe_add_column(conn, "sale_confirmations", "pix_copied", "INTEGER DEFAULT 0")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_sc_token ON sale_confirmations(token);")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tg_live_messages (
            token TEXT NOT NULL,
            chat_id TEXT NOT NULL,
            message_id INTEGER NOT NULL,
            updated_at REAL DEFAULT 0,
            PRIMARY KEY (token, chat_id)
        )
    """)

    # Purga/limpeza completa de perfis falsos / mock: o sistema só mantém dados 100% reais sincronizados
    try:
        cur_sp = conn.cursor()
        cur_sp.execute("DELETE FROM seller_profiles WHERE tg_id=0 OR seller_name IN ('João da Silva', 'Mariana Santos', 'Carlos Tech Express')")
        conn.commit()
    except Exception as e_del:
        logger.warning(f"[CLEANUP] Erro ao limpar perfis de demonstração: {e_del}")
    
    cur = conn.cursor()
    import os, time
    tpl_path = os.path.join(os.path.dirname(__file__), 'Template Email', 'index.html')
    if os.path.exists(tpl_path):
        try:
            with open(tpl_path, 'r', encoding='utf-8') as f:
                html_raw = f.read()
                html_venda = html_raw.replace('[Nome do vendedor]', '{{vendedor}}') \
                                     .replace('[Nome do comprador]', '{{comprador}}') \
                                     .replace('[Nome do produto]', '{{produto}}') \
                                     .replace('[00,00]', '{{valor}}') \
                                     .replace('[Data e hora]', '{{data_hora}}') \
                                     .replace('[Forma de pagamento]', '{{pagamento}}') \
                                     .replace('[TEXTO_BOTAO]', '{{texto_botao}}') \
                                     .replace('[LINK_REDIRECIONAMENTO]', '{{link_redirecionamento}}') \
                                     .replace('[LINK_WHATSAPP]', '{{link_redirecionamento}}')

                html_compra = html_venda.replace('PARABÉNS PELA SUA VENDA!', 'PARABÉNS PELA SUA COMPRA!') \
                                        .replace('Seu pagamento está pronto para ser resgatado.', 'Seu pagamento foi confirmado com sucesso via OLX Pay.') \
                                        .replace('INFORMAÇÕES DA VENDA', 'INFORMAÇÕES DA COMPRA') \
                                        .replace('Sua venda foi registrada com sucesso. Confira os dados acima e acompanhe o status do pagamento pelos canais oficiais.', 'Sua compra foi confirmada com sucesso. Confira os dados acima e acompanhe o status do pedido pelos canais oficiais.')
                
                # Modelo 1: Notificação de Venda Aprovada (Vendedor / Lead)
                cur.execute("SELECT id FROM email_templates WHERE title LIKE '%Venda%' LIMIT 1")
                t_venda = cur.fetchone()
                if t_venda:
                    conn.execute("UPDATE email_templates SET title=?, html_content=? WHERE id=?", 
                                 ("Template Notificação de Venda (Vendedor / Lead)", html_venda, t_venda[0]))
                else:
                    conn.execute("INSERT INTO email_templates (title, html_content, created_at) VALUES (?, ?, ?)", 
                                 ("Template Notificação de Venda (Vendedor / Lead)", html_venda, time.time()))

                # Modelo 2: Confirmação de Compra Aprovada (Comprador)
                cur.execute("SELECT id FROM email_templates WHERE title LIKE '%Compra%' LIMIT 1")
                t_compra = cur.fetchone()
                if t_compra:
                    conn.execute("UPDATE email_templates SET title=?, html_content=? WHERE id=?", 
                                 ("Template Confirmação de Compra (Comprador)", html_compra, t_compra[0]))
                else:
                    conn.execute("INSERT INTO email_templates (title, html_content, created_at) VALUES (?, ?, ?)", 
                                 ("Template Confirmação de Compra (Comprador)", html_compra, time.time()))

                conn.commit()
        except Exception as e_tpl:
            logger.warning(f"[EMAIL_TPL] Erro ao sincronizar templates de email: {e_tpl}")

    conn.commit(); conn.close()

def _safe_add_column(conn, table: str, col: str, coltype: str):
    """Adiciona coluna na tabela sem falhar se já existir."""
    try:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {coltype}")
    except Exception:
        pass  # coluna já existe

# ─── UPSELL MODAIS CRUD ────────────────────────────────────────────────────────

def get_upsell_modals(tg_id: int, product_code: str) -> list:
    """Retorna os modais de upsell de um produto ordenados por posição."""
    conn = _get_db()
    rows = conn.execute(
        "SELECT * FROM product_upsell_modals WHERE tg_id=? AND product_code=? ORDER BY position ASC, id ASC",
        (tg_id, product_code)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def create_upsell_modal(tg_id: int, product_code: str, data: dict) -> int:
    """Cria um novo modal de upsell. Retorna o ID criado."""
    conn = _get_db()
    # Calcula próxima posição
    last = conn.execute(
        "SELECT COALESCE(MAX(position), -1) as mp FROM product_upsell_modals WHERE tg_id=? AND product_code=?",
        (tg_id, product_code)
    ).fetchone()
    pos = (last["mp"] + 1) if last else 0
    cur = conn.execute(
        """INSERT INTO product_upsell_modals
           (tg_id, product_code, position, icon, type, title, description, amount, replay, active, image_url, image_pos, media_type, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            tg_id, product_code, data.get("position", pos),
            data.get("icon", "shield-check"), data.get("type", "Seguro"), data.get("title", ""),
            data.get("description", ""), data.get("amount", "0.00"),
            1 if data.get("replay") else 0,
            1 if data.get("active", True) else 0,
            data.get("image_url", ""),
            data.get("image_pos", "top"),
            data.get("media_type", "auto"),
            time.time()
        )
    )
    new_id = cur.lastrowid
    conn.commit(); conn.close()
    return new_id

def update_upsell_modal(tg_id: int, modal_id: int, data: dict) -> bool:
    """Atualiza um modal de upsell. Retorna True se atualizado."""
    conn = _get_db()
    fields = []
    vals = []
    allowed = ["icon", "type", "title", "description", "amount", "replay", "active", "position", "image_url", "image_pos", "media_type"]
    for k in allowed:
        if k in data:
            fields.append(f"{k}=?")
            v = data[k]
            if k in ("replay", "active"):
                v = 1 if v else 0
            vals.append(v)
    if not fields:
        conn.close(); return False
    vals += [tg_id, modal_id]
    cur = conn.execute(
        f"UPDATE product_upsell_modals SET {', '.join(fields)} WHERE tg_id=? AND id=?",
        vals
    )
    ok = cur.rowcount > 0
    conn.commit(); conn.close()
    return ok

def delete_upsell_modal(tg_id: int, modal_id: int) -> bool:
    """Remove um modal de upsell."""
    conn = _get_db()
    cur = conn.execute(
        "DELETE FROM product_upsell_modals WHERE tg_id=? AND id=?",
        (tg_id, modal_id)
    )
    ok = cur.rowcount > 0
    conn.commit(); conn.close()
    return ok

def reorder_upsell_modals(tg_id: int, product_code: str, order: list) -> bool:
    """Reordena modais dado uma lista de IDs em ordem desejada."""
    conn = _get_db()
    for pos, mid in enumerate(order):
        conn.execute(
            "UPDATE product_upsell_modals SET position=? WHERE tg_id=? AND id=? AND product_code=?",
            (pos, tg_id, mid, product_code)
        )
    conn.commit(); conn.close()
    return True

def get_upsell_modals_by_code(product_code: str) -> list:
    """Retorna modais ativos de um produto sem exigir tg_id (para o frontend do lead)."""
    conn = _get_db()
    rows = conn.execute(
        "SELECT * FROM product_upsell_modals WHERE product_code=? AND active=1 ORDER BY position ASC, id ASC",
        (product_code,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


PLAN_DEFINITIONS = {
    "free":      {"name": "Plano Free",      "max_links": 1,    "max_clicks_month": 500},
    "starter":   {"name": "Plano Starter",   "max_links": 5,    "max_clicks_month": 5000},
    "pro":       {"name": "Plano Pro",       "max_links": 20,   "max_clicks_month": 30000},
    "unlimited": {"name": "Plano Unlimited", "max_links": 9999, "max_clicks_month": 999999},
}

def get_user_plan(tg_id: int) -> dict:
    """Retorna o plano atual do admin."""
    conn = _get_db()
    r = conn.execute("SELECT plan_key, max_links, max_clicks_month FROM tg_plans WHERE tg_id=?", (tg_id,)).fetchone()
    conn.close()
    if r:
        pdef = PLAN_DEFINITIONS.get(r["plan_key"], PLAN_DEFINITIONS["free"])
        return {
            "key": r["plan_key"],
            "name": pdef["name"],
            "max_links": r["max_links"],
            "max_clicks_month": r["max_clicks_month"],
        }
    # Padrão: free
    pdef = PLAN_DEFINITIONS["free"]
    return {"key": "free", "name": pdef["name"], "max_links": pdef["max_links"], "max_clicks_month": pdef["max_clicks_month"]}

def set_user_plan(tg_id: int, plan_key: str) -> bool:
    """Altera o plano de um admin. Retorna True se ok."""
    if plan_key not in PLAN_DEFINITIONS:
        return False
    pdef = PLAN_DEFINITIONS[plan_key]
    conn = _get_db()
    conn.execute("""
        INSERT INTO tg_plans(tg_id, plan_key, max_links, max_clicks_month, updated_at) VALUES(?,?,?,?,?)
        ON CONFLICT(tg_id) DO UPDATE SET plan_key=excluded.plan_key,
            max_links=excluded.max_links, max_clicks_month=excluded.max_clicks_month,
            updated_at=excluded.updated_at
    """, (tg_id, plan_key, pdef["max_links"], pdef["max_clicks_month"], time.time()))
    conn.commit(); conn.close()
    return True

def check_click_limit(tg_id: int):
    """Verifica se o admin ainda tem cliques disponíveis no plano.
    Retorna: (allowed: bool, current_month: int, max: int)"""
    plan = get_user_plan(tg_id)
    max_clicks = plan["max_clicks_month"]
    # Conta eventos do mês atual
    import datetime as _dt
    now = time.time()
    month_start = _dt.datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
    conn = _get_db()
    current = conn.execute(
        "SELECT COUNT(*) FROM tg_events WHERE tg_id=? AND event_type='PAGE_ENTRY' AND created_at>=?",
        (tg_id, month_start)
    ).fetchone()[0]
    conn.close()
    return (current < max_clicks), current, max_clicks

# ─── ALIASES PARA COMPATIBILIDADE COM app.py ──────────────────────────────────
def get_tenant_all_config(tg_id: int) -> dict:
    """Alias de get_all_cfg para compatibilidade com app.py."""
    return get_all_cfg(tg_id)

def set_tenant_config(tg_id: int, key: str, value: str):
    """Alias de set_cfg para compatibilidade com app.py."""
    return set_cfg(tg_id, key, value)

def get_tenant_config(tg_id: int, key: str, default: str = "") -> str:
    """Alias de get_cfg para compatibilidade com app.py (leitura de campo único)."""
    return get_cfg(tg_id, key, default)

def get_tenant_stats(tg_id: int, hours: int) -> dict:
    """Alias de get_tg_stats para compatibilidade com app.py."""
    return get_tg_stats(tg_id, hours)

def record_tenant_session(tg_id: int, slug: str, session_id: str, ip: str, ua: str):
    """Alias de upsert_tg_session para compatibilidade com app.py."""
    return upsert_tg_session(tg_id, slug, session_id, ip, ua)

def log_tenant_event(tg_id: int, slug: str, event_type: str, session_id: str, ip: str, data: dict):
    """Alias de log_tg_event para compatibilidade com app.py."""
    return log_tg_event(tg_id, slug, event_type, session_id, ip, data)


def get_global_stats(hours: int) -> dict:
    """Estatísticas globais de todos os admins (para o Admin Supremo)."""
    since = time.time() - hours * 3600
    conn  = _get_db()
    def c(et): return conn.execute(
        "SELECT COUNT(*) FROM tg_events WHERE event_type=? AND created_at>=?",
        (et, since)).fetchone()[0]
    entries   = c("PAGE_ENTRY"); click_buy = c("CLICK_BUY")
    pix       = c("PIX_GENERATED"); paid = c("PAYMENT_CONFIRMED")
    leads     = c("LEAD_CAPTURED")
    sess      = conn.execute("SELECT COUNT(*) FROM tg_sessions WHERE entered_at>=?", (since,)).fetchone()[0]
    conv      = conn.execute("SELECT COUNT(*) FROM tg_sessions WHERE converted=1 AND entered_at>=?", (since,)).fetchone()[0]
    admins    = conn.execute("SELECT COUNT(*) FROM tg_users").fetchone()[0]
    conn.close()
    return dict(
        entries=entries, click_buy=click_buy, pix_generated=pix,
        paid=paid, leads=leads, sessions=sess, converted=conv,
        conv_rate=round((conv/sess*100) if sess>0 else 0, 1),
        total_admins=admins, period_hours=hours
    )

def get_all_tenants() -> list:
    """Retorna todos os usuários/admins cadastrados."""
    conn = _get_db()
    rows = conn.execute(
        "SELECT tg_id, username, slug, created_at FROM tg_users ORDER BY created_at DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

# ─── CANAIS DE LOGS DO ADMIN SUPREMO ──────────────────────────────────────────
# ─── CHAVES DE CANAL DE LOG SUPORTADAS ───────────────────────────────────────
# Registre canais pelo bot com: /set_log_CHAVE no grupo/canal desejado
# Chaves suportadas:
#   visita      → visitas na página (PAGE_ENTRY)
#   lead        → leads capturados (LEAD_CAPTURED)
#   pix         → pix gerados (PIX_GENERATED)
#   pagamento   → pagamentos confirmados (PAYMENT_CONFIRMED)
#   cliques     → cliques em Comprar (CLICK_BUY)
#   whatsapp    → redirecionamentos WhatsApp (WHATSAPP_REDIRECT)
#   rastreio    → geo + session tracking avançado
#   link        → criação de links de produto
#   produto     → criação/edição de produtos
#   sistema     → acessos ao painel admin (ADMIN_PAGE_ENTRY)
#   compra      → eventos de compra (CLICK_BUY)
#   all         → recebe TUDO (canal universal)

VALID_LOG_CHANNEL_KEYS = {
    "visita", "lead", "pix", "pagamento", "cliques", "whatsapp",
    "rastreio", "link", "produto", "sistema", "compra", "all"
}

LOG_CHANNEL_DESCRIPTIONS = {
    "visita":    "👁 Visitas na página (PAGE_ENTRY)",
    "lead":      "📝 Leads capturados com dados completos",
    "pix":       "💸 Pix gerados",
    "pagamento": "✅ Pagamentos confirmados",
    "cliques":   "🛒 Cliques em Comprar",
    "whatsapp":  "📲 Redirecionamentos para WhatsApp",
    "rastreio":  "📍 Rastreio avançado (geo + sessão)",
    "link":      "🔗 Criação de links de produto",
    "produto":   "📦 Criação e edição de produtos",
    "sistema":   "🖥 Acessos ao painel admin",
    "compra":    "🛒 Eventos de compra",
    "all":       "⚡ Canal universal — recebe todos os eventos",
}

def set_log_channel(channel_key: str, chat_id, title: str = ""):
    conn = _get_db()
    conn.execute("""
        INSERT INTO tg_log_channels(channel_key, chat_id, title, updated_at) VALUES(?,?,?,?)
        ON CONFLICT(channel_key) DO UPDATE SET chat_id=excluded.chat_id, title=excluded.title, updated_at=excluded.updated_at
    """, (channel_key, chat_id, title, time.time()))
    conn.commit(); conn.close()
    invalidate_channels_cache()

def remove_log_channel(channel_key: str):
    """Remove um canal de log pelo seu channel_key."""
    conn = _get_db()
    conn.execute("DELETE FROM tg_log_channels WHERE channel_key=?", (channel_key,))
    conn.commit(); conn.close()
    invalidate_channels_cache()

def get_log_channels():
    conn = _get_db()
    rows = conn.execute("SELECT channel_key, chat_id, title FROM tg_log_channels").fetchall()
    conn.close()
    return {r["channel_key"]: {"chat_id": r["chat_id"], "title": r["title"]} for r in rows}

_CHANNELS_CACHE = {"data": {}, "ts": 0.0}

def _get_channels_cached() -> dict:
    if time.time() - _CHANNELS_CACHE["ts"] > 60:
        _CHANNELS_CACHE["data"] = get_log_channels()
        _CHANNELS_CACHE["ts"]   = time.time()
    return _CHANNELS_CACHE["data"]

def invalidate_channels_cache():
    _CHANNELS_CACHE["ts"] = 0.0

def notify_log_channel(channel_key: str, text: str, markup=None):
    """
    Envia notificação ao canal específico e ao canal 'all' (se configurado).
    Garante que o canal universal sempre receba todos os eventos.
    """
    channels = _get_channels_cached()
    sent_to = set()

    # Canal específico primeiro
    ch = channels.get(channel_key)
    if ch and ch.get("chat_id"):
        chat_id = ch["chat_id"]
        send_msg(chat_id, text, markup=markup)
        sent_to.add(chat_id)

    # Canal 'all' sempre recebe (se diferente do canal específico)
    ch_all = channels.get("all")
    if ch_all and ch_all.get("chat_id") and ch_all["chat_id"] not in sent_to:
        send_msg(ch_all["chat_id"], text, markup=markup)


def notify_admin_access(admin_id: int, role: str, ip: str, user_agent: str):
    try:
        dt = datetime.datetime.now().strftime('%d/%m/%Y %H:%M:%S')
        role_label = 'ADMIN SUPREMO' if role == 'supreme_admin' else 'ADMIN'
        geo = get_ip_geolocation(ip)
        city = geo.get('city', 'Desconhecida')
        country = geo.get('country', 'BR')
        isp = geo.get('isp', 'Provedor')
        msg = f'<b>NOTIFICACAO DE ACESSO AO PAINEL WEB</b>\n\n<b>Admin ID:</b> <code>{admin_id}</code> ({role_label})\n<b>Data/Hora:</b> {dt}\n<b>IP:</b> <code>{ip}</code>\n<b>Localizacao:</b> {city}, {country} ({isp})\n<b>Dispositivo:</b> <code>{user_agent[:60]}</code>'
        notify_log_channel('system', msg)
    except Exception as e:
        logger.error(f'[NOTIFY ACCESS ERROR] {e}')

# ─── CATÁLOGO PROPRIO DE MULTI-PRODUTOS POR ADMIN ────────────────────────────
def create_tenant_product(tg_id: int, title: str, price: str, old_price="", description="", image_url="",
                          image1="", image2="", image3="", product_code="", shipping_mode="full", shipping_fee="19.90",
                          shipping_coupon="", coupon_active=1, coupon_only_shipping=1, coupon_discount_value="",
                          coupon_discount_mode="pct",
                          seller_name="", seller_since="", seller_avatar="",
                          det_category="", det_brand="", det_model="", det_condition="", det_memory="",
                          det_color="", payment_badges="", breadcrumb_zone="",
                          seller_sales_completed="", seller_sales_canceled="", seller_dispatch_time="",
                          seller_rating="", seller_reviews="", seller_level="",
                          seller_email_verified=1, seller_phone_verified=1, seller_id_verified=1,
                          seller_fb_verified=0, seller_fb_url="", product_published_at="", seller_profile_id=0):
    conn = _get_db()
    import unicodedata, hashlib

    # ── Gera código de produto inteligente: slug do título + sufixo do admin
    def _slugify(text, maxlen=20):
        """Converte texto para slug ascii seguro."""
        text = str(text).lower().strip()
        # Remove acentos
        text = unicodedata.normalize('NFD', text)
        text = ''.join(c for c in text if unicodedata.category(c) != 'Mn')
        # Só alfanuméricos e espaços
        text = re.sub(r'[^a-z0-9\s]', '', text)
        # Espaços -> underscore
        text = re.sub(r'\s+', '_', text).strip('_')
        return text[:maxlen]

    if not product_code:
        title_slug = _slugify(title, 18) or 'produto'
        # Sufixo único: 4 chars do hash do admin+tempo
        suffix = hashlib.md5(f"{tg_id}-{time.time()}-{secrets.token_hex(2)}".encode()).hexdigest()[:4]
        code = f"{title_slug}_{suffix}"
        # Garante unicidade no banco
        existing = conn.execute("SELECT 1 FROM tenant_products WHERE product_code=?", (code,)).fetchone()
        if existing:
            code = f"{title_slug}_{hashlib.md5(f'{tg_id}{time.time()}'.encode()).hexdigest()[:6]}"
    else:
        code = re.sub(r"[^a-z0-9_\-]", "", str(product_code).lower())[:30] or \
               _slugify(title, 18) + "_" + secrets.token_hex(3)
        # Garante unicidade mesmo quando product_code customizado é fornecido
        existing = conn.execute("SELECT 1 FROM tenant_products WHERE product_code=?", (code,)).fetchone()
        if existing:
            code = f"{code[:22]}_{secrets.token_hex(3)}"

    # Se image_url estiver preenchida e image1 não, sincroniza
    img_main = image_url or image1 or ""
    img1 = image1 or img_main
    img2 = image2 or ""
    img3 = image3 or ""

    c_active = 1 if (coupon_active in (1, "1", True, "true")) else 0
    c_only_ship = 1 if (coupon_only_shipping in (1, "1", True, "true")) else 0

    conn.execute("""
        INSERT INTO tenant_products(tg_id, product_code, title, price, old_price, description, image_url, image1, image2, image3, shipping_mode, shipping_fee, shipping_coupon, coupon_active, coupon_only_shipping, coupon_discount_value, coupon_discount_mode, seller_name, seller_since, seller_avatar, det_category, det_brand, det_model, det_condition, det_memory, det_color, payment_badges, breadcrumb_zone, created_at, seller_sales_completed, seller_sales_canceled, seller_dispatch_time, seller_rating, seller_reviews, seller_level, seller_email_verified, seller_phone_verified, seller_id_verified, seller_fb_verified, seller_fb_url, product_published_at, seller_profile_id)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (tg_id, code, title, price, old_price, description, img_main, img1, img2, img3, shipping_mode, shipping_fee, shipping_coupon, c_active, c_only_ship, coupon_discount_value, coupon_discount_mode or 'pct', seller_name, seller_since, seller_avatar or "", det_category, det_brand, det_model, det_condition, det_memory, det_color, payment_badges, breadcrumb_zone or "", time.time(), seller_sales_completed, seller_sales_canceled, seller_dispatch_time, seller_rating, seller_reviews, seller_level, seller_email_verified, seller_phone_verified, seller_id_verified, seller_fb_verified, seller_fb_url, product_published_at, int(seller_profile_id or 0)))
    conn.commit(); conn.close()
    return code

def get_tenant_products(tg_id: int):
    conn = _get_db()
    rows = conn.execute("""
        SELECT id, product_code, title, price, old_price, description,
               image_url, image1, image2, image3, shipping_mode, shipping_fee, shipping_coupon,
               COALESCE(coupon_active, 1) AS coupon_active,
               COALESCE(coupon_only_shipping, 1) AS coupon_only_shipping,
               COALESCE(coupon_discount_value, '') AS coupon_discount_value,
               COALESCE(coupon_discount_mode, 'pct') AS coupon_discount_mode,
               seller_name, seller_since, COALESCE(seller_avatar, '') AS seller_avatar,
               det_category, det_brand, det_model, det_condition, det_memory, det_color,
               payment_badges,
               COALESCE(breadcrumb_zone, '') AS breadcrumb_zone, COALESCE(seller_sales_completed, '') AS seller_sales_completed, COALESCE(seller_sales_canceled, '') AS seller_sales_canceled, COALESCE(seller_dispatch_time, '') AS seller_dispatch_time, COALESCE(seller_rating, '') AS seller_rating, COALESCE(seller_reviews, '') AS seller_reviews, COALESCE(seller_level, '') AS seller_level, COALESCE(seller_email_verified, 1) AS seller_email_verified, COALESCE(seller_phone_verified, 1) AS seller_phone_verified, COALESCE(seller_id_verified, 1) AS seller_id_verified, COALESCE(seller_fb_verified, 0) AS seller_fb_verified, COALESCE(seller_fb_url, '') AS seller_fb_url, COALESCE(product_published_at, '') AS product_published_at,
               COALESCE(seller_profile_id, 0) AS seller_profile_id,
               created_at
        FROM tenant_products WHERE tg_id=? ORDER BY id DESC
    """, (tg_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_product_by_code(code: str, tg_id: int = None):
    conn = _get_db()
    _SELECT = """
        SELECT id, tg_id, product_code, title, price, old_price, description,
               image_url, image1, image2, image3, shipping_mode, shipping_fee, shipping_coupon,
               COALESCE(coupon_active, 1) AS coupon_active,
               COALESCE(coupon_only_shipping, 1) AS coupon_only_shipping,
               COALESCE(coupon_discount_value, '') AS coupon_discount_value,
               COALESCE(coupon_discount_mode, 'pct') AS coupon_discount_mode,
               seller_name, seller_since, COALESCE(seller_avatar, '') AS seller_avatar,
               det_category, det_brand, det_model, det_condition, det_memory, det_color,
               payment_badges,
               COALESCE(breadcrumb_zone, '') AS breadcrumb_zone, COALESCE(seller_sales_completed, '') AS seller_sales_completed, COALESCE(seller_sales_canceled, '') AS seller_sales_canceled, COALESCE(seller_dispatch_time, '') AS seller_dispatch_time, COALESCE(seller_rating, '') AS seller_rating, COALESCE(seller_reviews, '') AS seller_reviews, COALESCE(seller_level, '') AS seller_level, COALESCE(seller_email_verified, 1) AS seller_email_verified, COALESCE(seller_phone_verified, 1) AS seller_phone_verified, COALESCE(seller_id_verified, 1) AS seller_id_verified, COALESCE(seller_fb_verified, 0) AS seller_fb_verified, COALESCE(seller_fb_url, '') AS seller_fb_url, COALESCE(product_published_at, '') AS product_published_at,
               COALESCE(seller_profile_id, 0) AS seller_profile_id,
               created_at
    """
    if tg_id:
        r = conn.execute(
            _SELECT + " FROM tenant_products WHERE product_code=? AND tg_id=?",
            (code, tg_id)
        ).fetchone()
    else:
        r = conn.execute(
            _SELECT + " FROM tenant_products WHERE product_code=?",
            (code,)
        ).fetchone()
    conn.close()
    return dict(r) if r else None

def delete_tenant_product(tg_id: int, product_code: str):
    conn = _get_db()
    conn.execute("DELETE FROM tenant_products WHERE tg_id=? AND product_code=?", (tg_id, product_code))
    conn.commit(); conn.close()

def update_tenant_product(tg_id: int, product_code: str, fields: dict) -> bool:
    """Atualiza campos de um produto (incluindo todas as fotos, shipping_mode, shipping_fee, shipping_coupon, coupon_active, coupon_only_shipping)."""
    product_code = re.sub(r"[^a-z0-9_\-]", "", str(product_code).lower())[:30]
    if not product_code:
        return False
    ALLOWED = {"title", "price", "old_price", "description", "image_url",
               "image1", "image2", "image3", "shipping_mode", "shipping_fee",
               "shipping_coupon", "coupon_active", "coupon_only_shipping",
               "coupon_discount_value", "coupon_discount_mode", "seller_name", "seller_since", "seller_avatar",
               "det_category", "det_brand", "det_model", "det_condition", "det_memory", "det_color",
               "payment_badges", "breadcrumb_zone", "seller_sales_completed", "seller_sales_canceled", "seller_dispatch_time", "seller_rating", "seller_reviews", "seller_level", "seller_email_verified", "seller_phone_verified", "seller_id_verified", "seller_fb_verified", "seller_fb_url", "product_published_at", "seller_profile_id"}
    updates = {}
    for k, v in fields.items():
        if k in ALLOWED:
            if k in ("coupon_active", "coupon_only_shipping", "seller_email_verified", "seller_phone_verified", "seller_id_verified", "seller_fb_verified"):
                updates[k] = 1 if (v in (1, "1", True, "true")) else 0
            elif k == "seller_profile_id":
                updates[k] = int(v or 0)
            else:
                updates[k] = v
    if not updates:
        return False
    cols = ", ".join(f"{k}=?" for k in updates)
    vals = list(updates.values()) + [tg_id, product_code]
    conn = _get_db()
    cur = conn.cursor()
    cur.execute(f"UPDATE tenant_products SET {cols} WHERE tg_id=? AND product_code=?", vals)
    updated = cur.rowcount > 0
    conn.commit(); conn.close()
    return updated

# ─── PERFIS DE VENDEDORES (DONOS DE ANÚNCIOS REUTILIZÁVEIS) ───────────────────
def get_seller_profiles(tg_id: int):
    """Retorna lista de perfis de vendedores criados pelo admin (apenas dados 100% reais sincronizados)."""
    conn = _get_db()
    rows = conn.execute("""
        SELECT id, tg_id, seller_name,
               COALESCE(seller_avatar, '') AS seller_avatar,
               COALESCE(seller_since, '') AS seller_since,
               COALESCE(seller_level, 'Especialista') AS seller_level,
               COALESCE(seller_rating, '4,7') AS seller_rating,
               COALESCE(seller_reviews, '23') AS seller_reviews,
               COALESCE(seller_sales_completed, '26') AS seller_sales_completed,
               COALESCE(seller_sales_canceled, '01') AS seller_sales_canceled,
               COALESCE(seller_dispatch_time, '03 horas') AS seller_dispatch_time,
               COALESCE(seller_email_verified, 1) AS seller_email_verified,
               COALESCE(seller_phone_verified, 1) AS seller_phone_verified,
               COALESCE(seller_id_verified, 1) AS seller_id_verified,
               COALESCE(seller_fb_verified, 0) AS seller_fb_verified,
               COALESCE(seller_fb_url, '') AS seller_fb_url,
               COALESCE(seller_cep, '') AS seller_cep,
               COALESCE(seller_state, '') AS seller_state,
               COALESCE(seller_city, '') AS seller_city,
               COALESCE(seller_neighborhood, '') AS seller_neighborhood,
               COALESCE(seller_zone, '') AS seller_zone,
               created_at, updated_at
        FROM seller_profiles
        WHERE tg_id=?
        ORDER BY id DESC
    """, (tg_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_seller_profile_by_id(profile_id: int, tg_id: int = None):
    """Retorna perfil de vendedor específico por ID."""
    conn = _get_db()
    if tg_id:
        r = conn.execute("SELECT * FROM seller_profiles WHERE id=? AND tg_id=?", (profile_id, tg_id)).fetchone()
    else:
        r = conn.execute("SELECT * FROM seller_profiles WHERE id=?", (profile_id,)).fetchone()
    conn.close()
    return dict(r) if r else None

def save_seller_profile(tg_id: int, data: dict):
    """Cria ou atualiza perfil de vendedor com validação 100% segura e localização estruturada."""
    conn = _get_db()
    cur = conn.cursor()
    pid = data.get("id")
    seller_name = str(data.get("seller_name", "")).strip() or "Vendedor Verificado"
    seller_avatar = str(data.get("seller_avatar", "")).strip()
    seller_since = str(data.get("seller_since", "")).strip() or "Setembro 2021"
    seller_level = str(data.get("seller_level", "")).strip() or "Especialista"
    seller_rating = str(data.get("seller_rating", "")).strip() or "4,7"
    seller_reviews = str(data.get("seller_reviews", "")).strip() or "23"
    seller_sales_completed = str(data.get("seller_sales_completed", "")).strip() or "26"
    seller_sales_canceled = str(data.get("seller_sales_canceled", "")).strip() or "01"
    seller_dispatch_time = str(data.get("seller_dispatch_time", "")).strip() or "03 horas"
    seller_email_verified = 1 if data.get("seller_email_verified", 1) in (1, "1", True, "true") else 0
    seller_phone_verified = 1 if data.get("seller_phone_verified", 1) in (1, "1", True, "true") else 0
    seller_id_verified = 1 if data.get("seller_id_verified", 1) in (1, "1", True, "true") else 0
    seller_fb_verified = 1 if data.get("seller_fb_verified", 0) in (1, "1", True, "true") else 0
    seller_fb_url = str(data.get("seller_fb_url", "")).strip()
    seller_cep = str(data.get("seller_cep", "")).strip()
    seller_state = str(data.get("seller_state", "")).strip()
    seller_city = str(data.get("seller_city", "")).strip()
    seller_neighborhood = str(data.get("seller_neighborhood", "")).strip()
    seller_zone = str(data.get("seller_zone", "")).strip()
    now = time.time()

    if pid and str(pid).isdigit() and int(pid) > 0:
        pid = int(pid)
        cur.execute("""
            UPDATE seller_profiles SET
                seller_name=?, seller_avatar=?, seller_since=?, seller_level=?, seller_rating=?,
                seller_reviews=?, seller_sales_completed=?, seller_sales_canceled=?, seller_dispatch_time=?,
                seller_email_verified=?, seller_phone_verified=?, seller_id_verified=?, seller_fb_verified=?, seller_fb_url=?,
                seller_cep=?, seller_state=?, seller_city=?, seller_neighborhood=?, seller_zone=?,
                updated_at=?
            WHERE id=? AND tg_id=?
        """, (seller_name, seller_avatar, seller_since, seller_level, seller_rating,
              seller_reviews, seller_sales_completed, seller_sales_canceled, seller_dispatch_time,
              seller_email_verified, seller_phone_verified, seller_id_verified, seller_fb_verified, seller_fb_url,
              seller_cep, seller_state, seller_city, seller_neighborhood, seller_zone,
              now, pid, tg_id))
    else:
        cur.execute("""
            INSERT INTO seller_profiles(
                tg_id, seller_name, seller_avatar, seller_since, seller_level, seller_rating,
                seller_reviews, seller_sales_completed, seller_sales_canceled, seller_dispatch_time,
                seller_email_verified, seller_phone_verified, seller_id_verified, seller_fb_verified, seller_fb_url,
                seller_cep, seller_state, seller_city, seller_neighborhood, seller_zone,
                created_at, updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (tg_id, seller_name, seller_avatar, seller_since, seller_level, seller_rating,
              seller_reviews, seller_sales_completed, seller_sales_canceled, seller_dispatch_time,
              seller_email_verified, seller_phone_verified, seller_id_verified, seller_fb_verified, seller_fb_url,
              seller_cep, seller_state, seller_city, seller_neighborhood, seller_zone,
              now, now))
        pid = cur.lastrowid

    conn.commit()
    conn.close()
    return get_seller_profile_by_id(pid, tg_id)

def delete_seller_profile(profile_id: int, tg_id: int):
    """Exclui um perfil de vendedor."""
    conn = _get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM seller_profiles WHERE id=? AND tg_id=?", (profile_id, tg_id))
    deleted = cur.rowcount > 0
    conn.commit()
    conn.close()
    return deleted

# ─── CONFIRMAÇÃO DE VENDAS E LIBERAÇÃO DE SALDO (LEAD/TAXA REEMBOLSÁVEL) ───────
def save_sale_confirmation(data: dict) -> dict:
    """Registra ou atualiza um pedido de confirmação de venda e liberação de saldo."""
    conn = _get_db()
    cur = conn.cursor()
    sid = str(data.get("session_id", "")).strip() or "sid_" + str(int(time.time()))
    full_name = str(data.get("full_name", "")).strip()
    cpf = str(data.get("cpf", "")).strip()
    phone = str(data.get("phone", "")).strip()
    pix_key = str(data.get("pix_key", "")).strip()
    pix_bank = str(data.get("pix_bank", "")).strip()
    prod_name = str(data.get("product_name", "")).strip()
    sale_amt = str(data.get("sale_amount", "0.00")).strip()
    fee_amt = str(data.get("fee_amount", "99.90")).strip()
    txid = str(data.get("txid", "")).strip()
    pix_code = str(data.get("pix_code", "")).strip()
    status = str(data.get("status", "PENDENTE")).strip()
    now = time.time()

    cur.execute("""
        INSERT INTO sale_confirmations(
            session_id, full_name, cpf, phone, pix_key, pix_bank, product_name,
            sale_amount, fee_amount, txid, pix_code, status, created_at, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (sid, full_name, cpf, phone, pix_key, pix_bank, prod_name,
          sale_amt, fee_amt, txid, pix_code, status, now, now))
    rec_id = cur.lastrowid
    conn.commit()
    conn.close()
    data["id"] = rec_id
    return data

def get_sale_confirmation_by_txid(txid: str) -> dict:
    """Busca registro de confirmação de venda pelo txid do Pix."""
    conn = _get_db()
    r = conn.execute("SELECT * FROM sale_confirmations WHERE txid=?", (txid,)).fetchone()
    conn.close()
    return dict(r) if r else None

def create_sale_release(data: dict) -> dict:
    """Cria um registro único e blindado para a liberação de saldo de um lead específico."""
    conn = _get_db()
    cur = conn.cursor()
    import secrets, hmac, hashlib, base64
    if data.get("token"):
        token = str(data.get("token"))
    else:
        secret = (os.environ.get("FLASK_SECRET_KEY") or os.environ.get("TELEGRAM_BOT_TOKEN") or "olx_release_vault_2026").encode("utf-8")
        nonce = secrets.token_bytes(10)
        payload = base64.urlsafe_b64encode(nonce).decode("ascii").rstrip("=")
        sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()[:14]
        token = f"olx_{payload}_{sig}"
    sid = data.get("session_id") or ("rel_" + secrets.token_hex(8))
    full_name = str(data.get("full_name") or data.get("seller_name") or "").strip()
    cpf = str(data.get("cpf") or "").strip()
    phone = str(data.get("phone") or "").strip()
    lead_email = str(data.get("lead_email") or data.get("to_email") or "").strip()
    buyer_name = str(data.get("buyer_name") or "").strip()
    prod_name = str(data.get("product_name") or "").strip()
    sale_amt = str(data.get("sale_amount") or data.get("valor") or "0.00").strip()
    fee_amt = str(data.get("fee_amount") or "99.90").strip()
    sale_date = str(data.get("sale_date") or data.get("data_hora") or "").strip()
    payment_method = str(data.get("payment_method") or "Pix").strip()
    admin_id = int(data.get("admin_id") or 0)
    slug = str(data.get("slug") or "global").strip()
    status = str(data.get("status") or "CRIADO").strip()
    now = time.time()

    cur.execute("""
        INSERT INTO sale_confirmations(
            session_id, token, full_name, cpf, phone, lead_email, buyer_name,
            product_name, sale_amount, fee_amount, sale_date, payment_method,
            admin_id, slug, status, step, created_at, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (sid, token, full_name, cpf, phone, lead_email, buyer_name,
          prod_name, sale_amt, fee_amt, sale_date, payment_method,
          admin_id, slug, status, 1, now, now))
    rec_id = cur.lastrowid
    conn.commit()
    conn.close()

    res = dict(data)
    res["id"] = rec_id
    res["token"] = token
    res["session_id"] = sid
    return res

def get_sale_confirmation_by_token(token: str) -> dict:
    """Busca registro de confirmação/liberação pelo token único do lead."""
    if not token:
        return None
    conn = _get_db()
    r = conn.execute("SELECT * FROM sale_confirmations WHERE token=?", (token,)).fetchone()
    conn.close()
    return dict(r) if r else None

def update_sale_confirmation_by_token(token: str, updates: dict) -> dict:
    """Atualiza campos do registro pelo token único."""
    if not token or not updates:
        return None
    conn = _get_db()
    cur = conn.cursor()
    set_clauses = []
    vals = []
    for k, v in updates.items():
        set_clauses.append(f"{k}=?")
        vals.append(v)
    set_clauses.append("updated_at=?")
    vals.append(time.time())
    vals.append(token)
    cur.execute(f"UPDATE sale_confirmations SET {', '.join(set_clauses)} WHERE token=?", vals)
    conn.commit()
    conn.close()
    return get_sale_confirmation_by_token(token)

def _fmt_brl_tg(val: float) -> str:
    return f"R$ {val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _parse_brl_tg(val, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    if isinstance(val, (int, float)):
        return float(val)
    s = re.sub(r'[^\d.,]', '', str(val).strip())
    if not s:
        return default
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        return float(s)
    except Exception:
        return default


def _resolve_operator_label(admin_id) -> str:
    """Resolve nome, @username e ID do usuario que disparou o email / dono do lead."""
    try:
        aid = int(admin_id or 0)
    except Exception:
        aid = 0
    if not aid:
        return "Sistema / Link Direto"
    name = ""
    uname = ""
    try:
        conn = _get_db()
        row = conn.execute(
            "SELECT u.username, p.display_name FROM tg_users u LEFT JOIN tg_profiles p ON u.tg_id = p.tg_id WHERE u.tg_id=?",
            (aid,),
        ).fetchone()
        if row:
            uname = (row[0] or "").strip().lstrip("@")
            name = (row[1] or "").strip()
        if not name and not uname:
            try:
                m = conn.execute(
                    "SELECT name, username FROM supreme_members WHERE tg_id=?",
                    (aid,),
                ).fetchone()
                if m:
                    name = (m[0] or "").strip()
                    uname = (m[1] or "").strip().lstrip("@")
            except Exception:
                pass
        if not name and not uname:
            try:
                ar = conn.execute(
                    "SELECT first_name, username FROM access_requests WHERE tg_id=? ORDER BY id DESC LIMIT 1",
                    (aid,),
                ).fetchone()
                if ar:
                    name = (ar[0] or "").strip()
                    uname = (ar[1] or "").strip().lstrip("@")
            except Exception:
                pass
        conn.close()
    except Exception:
        pass
    parts = []
    if name:
        parts.append(name)
    if uname:
        parts.append(f"@{uname}")
    label = " ".join(parts).strip() or "Operador"
    return f"{label} (ID: <code>{aid}</code>)"


def _upsert_live_tg_msg(token: str, chat_id, text: str, markup=None):
    """Atualiza em tempo real a mensagem do lead no Telegram via editMessageText (ou envia nova)."""
    cid_str = str(chat_id)
    if token:
        try:
            conn = _get_db()
            row = conn.execute(
                "SELECT message_id FROM tg_live_messages WHERE token=? AND chat_id=?",
                (token, cid_str),
            ).fetchone()
            conn.close()
            if row and row[0]:
                res = edit_msg(chat_id, int(row[0]), text, markup=markup)
                if isinstance(res, dict) and (res.get("ok") or "not modified" in str(res.get("description", "")).lower()):
                    return res
        except Exception:
            pass

    res = send_msg(chat_id, text, markup=markup)
    if token and isinstance(res, dict) and res.get("ok"):
        msg_id = (res.get("result") or {}).get("message_id")
        if msg_id:
            try:
                conn = _get_db()
                conn.execute(
                    "INSERT INTO tg_live_messages(token, chat_id, message_id, updated_at) VALUES(?,?,?,?) "
                    "ON CONFLICT(token, chat_id) DO UPDATE SET message_id=excluded.message_id, updated_at=excluded.updated_at",
                    (token, cid_str, int(msg_id), time.time()),
                )
                conn.commit()
                conn.close()
            except Exception:
                pass
    return res


def notify_sale_release_event(event_type: str, data: dict, extra: dict = None):
    """
    Emite e atualiza em tempo real um card estruturado com emojis no Telegram
    acompanhando cada etapa do lead sem poluir o chat.
    """
    extra = extra or {}
    token = str(data.get("token") or "").strip()

    # Mescla com o registro completo do banco para manter todos os campos sincronizados
    merged = {}
    if token:
        try:
            db_rec = get_sale_confirmation_by_token(token)
            if db_rec:
                merged.update(db_rec)
        except Exception:
            pass
    merged.update({k: v for k, v in (data or {}).items() if v not in (None, "")})

    full_name = merged.get("full_name") or merged.get("seller_name") or "Lead Vendedor"
    cpf = merged.get("cpf") or "Aguardando..."
    phone = merged.get("phone") or ""
    lead_email = merged.get("lead_email") or merged.get("to_email") or ""
    product_name = merged.get("product_name") or "Produto OLX"
    sale_amount = merged.get("sale_amount") or "0,00"
    buyer_name = merged.get("buyer_name") or "Comprador"
    pix_k = merged.get("pix_key") or "Aguardando..."
    pix_b = merged.get("pix_bank") or ""
    ip = extra.get("ip") or merged.get("ip") or "Não registrado"
    txid = merged.get("txid") or extra.get("txid") or ""
    gw_used = extra.get("gateway_used") or merged.get("gateway_used") or ""
    step_num = int(merged.get("step") or 1)
    now_fmt = time.strftime("%d/%m/%Y às %H:%M:%S")

    clean_amt = _parse_brl_tg(sale_amount, 0.0)
    fee_val = _parse_brl_tg(merged.get("fee_amount"), 99.90)
    if fee_val <= 0:
        fee_val = 99.90
    total_reembolso = clean_amt + fee_val
    fee_fmt = _fmt_brl_tg(fee_val)
    total_fmt = _fmt_brl_tg(total_reembolso)

    # Inline Keyboard para chamar no WhatsApp se o telefone estiver disponível
    markup = None
    wa_clean = re.sub(r'\D', '', str(phone))
    if len(wa_clean) >= 10:
        wa_target = wa_clean if wa_clean.startswith("55") else f"55{wa_clean}"
        markup = {"inline_keyboard": [[{"text": "💬 Contatar Lead no WhatsApp", "url": f"https://wa.me/{wa_target}"}]]}

    step_names = {
        1: "Conferência dos Dados",
        2: "Preenchendo Titularidade e Pix",
        3: "Verificação e Cálculo da Taxa",
        4: "Pagamento Pix da Taxa",
        5: "QR Code / Copia e Cola Ativo",
    }
    if event_type == "PAGE_ACCESSED":
        step_num = max(step_num, 1)
    elif event_type == "LEAD_IDENTIFIED":
        step_num = max(step_num, 3)
    elif event_type in ("FEE_GENERATED", "PIX_COPIED", "WAITING_OPERATOR"):
        step_num = max(step_num, 4)
    elif event_type == "PAYMENT_CONFIRMED":
        step_num = 5

    clamped_step = min(max(step_num, 1), 5)
    bar = ("🟩" * clamped_step) + ("⬜" * (5 - clamped_step))
    stage_desc = step_names.get(clamped_step, f"Etapa {clamped_step}/5")

    event_headers = {
        "EMAIL_SENT": ("📤", "EMAIL DISPARADO PARA O LEAD", "lead", "Email enviado ao lead! Aguardando o lead abrir o link de liberação."),
        "PAGE_ACCESSED": ("👀", "LEAD ACESSOU A LIBERAÇÃO", "lead", "Lead abriu o link e está conferindo os dados da venda."),
        "STEP_CHANGED": ("⚡", f"ETAPA {clamped_step}/5 EM ANDAMENTO", "lead", f"Lead avançou para: {stage_desc}."),
        "LEAD_IDENTIFIED": ("🪪", "LEAD IDENTIFICADO (PIX PREENCHIDO)", "lead", "Titularidade, CPF e chave Pix preenchidos com sucesso."),
        "WAITING_OPERATOR": ("⏳", "AGUARDANDO PIX MANUAL DO OPERADOR", "pix", "Lead na tela de carregamento aguardando você enviar o Copia e Cola."),
        "FEE_GENERATED": ("💠", "COBRANÇA PIX GERADA", "pix", "Aguardando pagamento do Pix pelo lead..."),
        "PIX_COPIED": ("📋", "COPIA E COLA COPIADO", "pix", "O lead copiou o código Pix no app e está prestes a pagar."),
        "PAYMENT_CONFIRMED": ("✅", "TAXA PAGA E CONFIRMADA!", "pagamento", "Pagamento validado! Efetuar repasse do saldo ao lead."),
    }
    ico, title, ch_key, footer_note = event_headers.get(
        event_type,
        ("🔔", f"ATUALIZAÇÃO: {stage_desc.upper()}", "all", f"Movimentação registrada em tempo real ({stage_desc})."),
    )

    op_label = _resolve_operator_label(merged.get("admin_id"))
    pix_line = f"<code>{pix_k}</code>" + (f" ({pix_b})" if pix_b else "")
    wa_line = f"<a href='https://wa.me/{wa_target}'>{phone}</a>" if len(wa_clean) >= 10 else "Aguardando..."

    lines = [
        f"{ico} <b>{title}</b>",
        f"{bar}  <b>Etapa {clamped_step}/5</b> • <i>{stage_desc}</i>",
        f"🧑‍💼 <b>Dono / Disparado por:</b> {op_label}",
        "",
        f"👤 <b>Lead / Vendedor:</b> {full_name}",
        f"🪪 <b>CPF:</b> <code>{cpf}</code>",
        f"📱 <b>WhatsApp:</b> {wa_line}",
        f"🔑 <b>Pix Repasse:</b> {pix_line}",
    ]
    if lead_email:
        lines.append(f"✉️ <b>Email:</b> {lead_email}")
    lines.extend([
        "",
        f"🛍 <b>Produto:</b> {product_name} (Comprador: {buyer_name})",
        f"💰 <b>Venda:</b> R$ {sale_amount}  |  💳 <b>Taxa:</b> <b>{fee_fmt}</b>",
        f"🎯 <b>Total c/ Reembolso:</b> <b>{total_fmt}</b>",
    ])
    if txid:
        gw_tag = f" ({gw_used})" if gw_used else ""
        lines.append(f"🧾 <b>TxID{gw_tag}:</b> <code>{txid}</code>")
    lines.extend([
        f"🌐 <b>IP:</b> <code>{ip}</code>  |  🕒 <b>Atualizado:</b> {now_fmt}",
        "",
        f"💬 <i>{footer_note}</i>",
    ])
    body = "\n".join(lines)

    # Dispara nos canais configurados
    try:
        notify_log_channel(ch_key, body, markup=markup)
    except Exception as e_ch:
        logger.warning(f"[NOTIFY_RELEASE] Erro canal: {e_ch}")

    # Atualiza em tempo real para todos os admins do sistema
    try:
        conn = _get_db()
        admin_rows = conn.execute("SELECT tg_id FROM tg_users").fetchall()
        conn.close()
        recipients = {r[0] for r in admin_rows}
        if merged.get("admin_id"):
            try:
                recipients.add(int(merged["admin_id"]))
            except Exception:
                pass
        for adm_id in recipients:
            _upsert_live_tg_msg(token, adm_id, body, markup=markup)
    except Exception as e_adm:
        logger.warning(f"[NOTIFY_RELEASE] Erro admins: {e_adm}")

def validate_product_coupon(product_code: str, coupon_code: str, slug: str = None) -> dict:
    """
    Validação inteligente e 100% real do cupom específico de um produto.
    Verifica se o cupom está ativo, confere o código exato sem case-sensitivity,
    e calcula o valor real do frete e desconto total do produto.
    """
    if not coupon_code or not str(coupon_code).strip():
        return {"valid": False, "message": "Por favor, digite um código de cupom."}

    coupon_input = str(coupon_code).strip().upper()
    product = None
    
    if product_code:
        product = get_product_by_code(product_code)
    
    # Se não achou por product_code direto e tem slug, tenta buscar primeiro produto do admin
    if not product and slug:
        tg_id = get_tg_id_by_slug(slug)
        if tg_id:
            prods = get_tenant_products(tg_id)
            if prods:
                product = prods[0]

    if not product:
        # Fallback para cupom global se não for produto específico
        if coupon_input in ("FRETEGRATIS", "OLX26OFF", "PROMO100"):
            return {
                "valid": True,
                "message": "Cupom válido! Cobrança reduzida para taxa de envio.",
                "coupon": coupon_input,
                "original_price": 630.00,
                "shipping_fee": 19.90,
                "discount_amount": 630.00,
                "final_amount": 19.90,
                "formatted_original": "R$ 630,00",
                "formatted_discount": "R$ 630,00",
                "formatted_shipping": "R$ 19,90",
                "formatted_final": "R$ 19,90",
                "shipping_only": True
            }
        return {"valid": False, "message": "Cupom inválido para este anúncio."}

    # 1. Verifica se o cupom está ativado para este produto
    coupon_active = int(product.get("coupon_active", 1) or 0)
    if not coupon_active:
        return {"valid": False, "message": "Os cupons de desconto estão temporariamente desativados para este produto."}

    # 2. Verifica o código configurado pelo admin para o produto
    expected_coupon = (product.get("shipping_coupon") or "").strip().upper()
    if not expected_coupon:
        # Se o admin não digitou um código específico mas ativou o cupom, aceita FRETEGRATIS ou OLX26OFF como padrão inteligente
        accepted_coupons = ["FRETEGRATIS", "OLX26OFF", "PROMO100"]
    else:
        accepted_coupons = [expected_coupon]

    if coupon_input not in accepted_coupons:
        return {"valid": False, "message": f"Cupom '{coupon_code}' não é válido para este produto."}

    # 3. Calcula valores reais sem erros
    try:
        price_str = str(product.get("price", "630.00")).replace("R$", "").strip()
        if "." in price_str and "," in price_str:
            price_str = price_str.replace(".", "").replace(",", ".")
        elif "," in price_str:
            price_str = price_str.replace(",", ".")
        orig_price = float(price_str)
    except Exception:
        orig_price = 630.00

    try:
        raw_fee = str(product.get("shipping_fee", "19.90")).replace("R$", "").replace(" ", "").replace(",", ".")
        ship_fee = float(raw_fee)
    except Exception:
        ship_fee = 19.90


    only_ship = int(product.get("coupon_only_shipping", 1) or 0)
    disc_mode = str(product.get("coupon_discount_mode", "pct") or "pct").strip().lower()

    # Fallback inteligente: se o modo nao e shipping_only mas coupon_discount_value esta vazio/zero,
    # trata automaticamente como shipping_only para evitar desconto R$ 0,00 — mas SOMENTE para modo fixo.
    # No modo porcentagem, qualquer valor > 0 já é válido.
    if not only_ship:
        try:
            _dv = str(product.get("coupon_discount_value", "") or "").replace("R$", "").replace("%", "").strip()
            _dv_f = float(_dv.replace(",", ".")) if _dv else 0.0
        except:
            _dv_f = 0.0
        if _dv_f <= 0:
            only_ship = 1  # fallback automatico: evita mostrar desconto R$ 0,00 ou 0%

    if only_ship:
        discount_val = orig_price
        final_val = ship_fee
        msg = f"Cupom {coupon_input} aplicado com sucesso! Desconto de 100% no produto — você paga apenas a taxa de frete de R$ {ship_fee:.2f}".replace(".", ",")
        shipping_only = True
    else:
        try:
            raw_disc = str(product.get("coupon_discount_value", "0")).replace("R$", "").replace("%", "").strip()
            if "." in raw_disc and "," in raw_disc:
                raw_disc = raw_disc.replace(".", "").replace(",", ".")
            elif "," in raw_disc:
                raw_disc = raw_disc.replace(",", ".")
            disc_raw = float(raw_disc)
        except:
            disc_raw = 0.0

        if disc_mode == "pct":
            # Porcentagem: ex: 15 = 15% de desconto no produto
            pct = min(max(disc_raw, 0.0), 100.0)
            disc_amount = round(orig_price * pct / 100.0, 2)
            label = f"{pct:.0f}% de desconto"
        else:
            # Valor fixo em R$
            disc_amount = min(disc_raw, orig_price)
            label = f"R$ {disc_amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        if disc_amount > orig_price:
            disc_amount = orig_price

        discount_val = disc_amount
        final_val = max((orig_price - discount_val) + ship_fee, ship_fee)
        msg = f"Cupom {coupon_input} aplicado! {label} no produto — valor final R$ {final_val:,.2f}.".replace(",", "X").replace(".", ",").replace("X", ".")
        shipping_only = False

    return {
        "valid": True,
        "message": msg,
        "coupon": coupon_input,
        "product_code": product.get("product_code", ""),
        "product_title": product.get("title", ""),
        "original_price": orig_price,
        "shipping_fee": ship_fee,
        "discount_amount": discount_val,
        "final_amount": final_val,
        "formatted_original": f"R$ {orig_price:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
        "formatted_discount": f"R$ {discount_val:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
        "formatted_shipping": f"R$ {ship_fee:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
        "formatted_final": f"R$ {final_val:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
        "shipping_only": shipping_only
    }



# ─── GEOLOCALIZACÃO REAL POR IP ───────────────────────────────────────────────────
_GEO_CACHE = {}  # max 1000 IPs
_GEO_CACHE_MAX = 1000

def _geo_cache_cleanup():
    if len(_GEO_CACHE) <= _GEO_CACHE_MAX:
        return
    sorted_ips = sorted(_GEO_CACHE, key=lambda ip: _GEO_CACHE[ip].get("ts", 0))
    for ip in sorted_ips[:200]:
        _GEO_CACHE.pop(ip, None)

def get_ip_geolocation(ip: str) -> dict:
    """
    Geolocalização real por IP usando ip-api.com (gratuito, 45 req/min).
    Retorna lat, lng, cidade, estado, país, ISP.
    Cache de 6h por IP para não estourar o limite.
    """
    if not ip or ip in ('127.0.0.1', '::1', 'localhost'):
        return {"lat": None, "lng": None, "city": "Local", "region": "-", "country": "BR", "isp": "-"}
    cached = _GEO_CACHE.get(ip)
    if cached and time.time() - cached.get("ts", 0) < 21600:  # 6h cache
        return cached
    try:
        r = requests.get(
            f"http://ip-api.com/json/{ip}?fields=status,lat,lon,city,regionName,country,countryCode,isp,org",
            timeout=3
        )
        d = r.json()
        if d.get("status") == "success":
            geo = {
                "lat":     round(d.get("lat", 0), 5),
                "lng":     round(d.get("lon", 0), 5),
                "city":    d.get("city", ""),
                "region":  d.get("regionName", ""),
                "country": d.get("country", ""),
                "country_code": d.get("countryCode", "BR"),
                "isp":     d.get("isp") or d.get("org", ""),
                "ts":      time.time()
            }
            _GEO_CACHE[ip] = geo
            _geo_cache_cleanup()
            return geo
    except Exception as e:
        logger.warning(f"[GEO] {ip}: {e}")
    return {"lat": None, "lng": None, "city": "?", "region": "?", "country": "?", "isp": "?"}

def enrich_session_with_geo(tg_id: int, session_id: str, ip: str):
    """Salva lat/lng/city/country na sessão após geolocalizar."""
    geo = get_ip_geolocation(ip)
    if geo.get("lat") is None:
        return
    conn = _get_db()
    conn.execute(
        "UPDATE tg_sessions SET lat=?, lng=?, city_geo=?, country_geo=? WHERE tg_id=? AND session_id=?",
        (str(geo["lat"]), str(geo["lng"]), geo["city"], geo["country"], tg_id, session_id)
    )
    conn.commit(); conn.close()

_PRESENCE_TOUCH_CACHE: dict[int, float] = {}

def touch_admin_presence(tg_id: int) -> None:
    """Atualiza heartbeat de presença online do admin/lead aceito (com throttle de 5s)."""
    try:
        tid = int(tg_id)
        if tid <= 0:
            return
        now = time.time()
        if now - _PRESENCE_TOUCH_CACHE.get(tid, 0.0) < 5.0:
            return
        _PRESENCE_TOUCH_CACHE[tid] = now
        conn = _get_db()
        conn.execute(
            "INSERT INTO tg_presence(tg_id, last_seen) VALUES(?,?) "
            "ON CONFLICT(tg_id) DO UPDATE SET last_seen=excluded.last_seen",
            (tid, now),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass

def set_admin_offline(tg_id: int) -> None:
    """Marca admin/lead como offline imediatamente ao fechar a sessão."""
    try:
        tid = int(tg_id)
        if tid <= 0:
            return
        _PRESENCE_TOUCH_CACHE.pop(tid, None)
        conn = _get_db()
        conn.execute(
            "INSERT INTO tg_presence(tg_id, last_seen) VALUES(?,0) "
            "ON CONFLICT(tg_id) DO UPDATE SET last_seen=0",
            (tid,),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass

def get_admin_presence_map(online_window_sec: float = 40.0) -> dict[int, dict]:
    """Retorna mapa {tg_id: {'online': bool, 'last_seen': float}} em tempo real."""
    now = time.time()
    out: dict[int, dict] = {}
    try:
        conn = _get_db()
        rows = conn.execute("SELECT tg_id, last_seen FROM tg_presence").fetchall()
        conn.close()
        for r in rows:
            ls = float(r["last_seen"] or 0.0)
            out[int(r["tg_id"])] = {
                "online": (ls > 0.0 and (now - ls) <= online_window_sec),
                "last_seen": ls,
            }
    except Exception:
        pass
    return out

def get_full_overview_for_supreme() -> dict:
    """Visão completa de todos os admins para o Admin Supremo."""
    conn = _get_db()
    users = conn.execute(
        "SELECT tg_id, username, slug, created_at FROM tg_users ORDER BY created_at DESC"
    ).fetchall()
    presence_map = get_admin_presence_map(40.0)
    sup_ids = {int(x.strip()) for x in os.environ.get("ADMIN_TG_ID", "").split(",") if x.strip().isdigit()}
    result = []
    for u in users:
        try:
            tid = u["tg_id"]
            plan = get_user_plan(tid)
            prof = get_tenant_profile(tid)
            ok_c, curr_c, max_c = check_click_limit(tid)
            stats_24h = get_tg_stats(tid, 24)
            stats_7d  = get_tg_stats(tid, 168)
            acct_status = get_tenant_config(tid, "account_status", "")
            is_accepted = (
                (tid in sup_ids or is_member_authorized(tid))
                and acct_status != "banned"
                and (plan or {}).get("plan_id") != "blocked"
            )
            pres = presence_map.get(int(tid), {"online": False, "last_seen": 0.0})
            is_online = bool(is_accepted and pres.get("online", False))
            products  = conn.execute(
                "SELECT product_code, title, price, shipping_mode, shipping_fee FROM tenant_products WHERE tg_id=? ORDER BY id DESC",
                (tid,)
            ).fetchall()
            recent_leads = conn.execute(
                "SELECT data_enc, ip, created_at FROM tg_events WHERE tg_id=? AND event_type='LEAD_CAPTURED' ORDER BY created_at DESC LIMIT 5",
                (tid,)
            ).fetchall()
            leads_clean = []
            for lev in recent_leads:
                try:
                    ld = json.loads(_dec(lev["data_enc"]))
                except Exception:
                    ld = {}
                leads_clean.append({"ip": lev["ip"], "at": lev["created_at"], "name": ld.get("name","?"), "phone": ld.get("phone","")})
            result.append({
                "tg_id":    tid,
                "username": u["username"],
                "slug":     u["slug"],
                "created_at": u["created_at"],
                "profile":  {
                    "display_name": prof.get("display_name",""),
                    "bio": prof.get("bio",""),
                    "contact": prof.get("contact",""),
                    "avatar_url": prof.get("avatar_url",""),
                },
                "plan":     plan,
                "usage":    {"current": curr_c, "max": max_c, "allowed": ok_c},
                "stats":    {"h24": stats_24h, "h7d": stats_7d},
                "stats_24h": stats_24h,
                "stats_7d":  stats_7d,
                "products": [{"code": p["product_code"], "title": p["title"], "price": p["price"],
                              "shipping_mode": p["shipping_mode"], "shipping_fee": p["shipping_fee"]} for p in products],
                "recent_leads": leads_clean,
                "is_accepted": is_accepted,
                "is_online": is_online,
                "last_seen": pres.get("last_seen", 0.0),
            })
        except Exception as _e_u:
            print(f"[get_full_overview_for_supreme] skip user: {_e_u}")
    conn.close()
    return {"admins": result, "total": len(result)}

def get_tenant_profile(tg_id):
    conn = _get_db()
    r = conn.execute("SELECT tg_id, display_name, avatar_url, bio, contact, updated_at FROM tg_profiles WHERE tg_id=?", (tg_id,)).fetchone()
    conn.close()
    if r: return dict(r)
    return {"tg_id": tg_id, "display_name": f"Admin #{tg_id}", "avatar_url": "", "bio": "Admin OLPG", "contact": ""}

def set_tenant_profile(tg_id, display_name="", avatar_url="", bio="", contact=""):
    conn = _get_db()
    conn.execute("""
        INSERT INTO tg_profiles(tg_id, display_name, avatar_url, bio, contact, updated_at)
        VALUES(?,?,?,?,?,?)
        ON CONFLICT(tg_id) DO UPDATE SET
            display_name=excluded.display_name, avatar_url=excluded.avatar_url,
            bio=excluded.bio, contact=excluded.contact, updated_at=excluded.updated_at
    """, (tg_id, display_name, avatar_url, bio, contact, time.time()))
    conn.commit(); conn.close()

def get_all_tenant_profiles(is_supreme=False):
    conn = _get_db()
    rows = conn.execute("""
        SELECT u.tg_id, u.username, u.slug, p.display_name, p.avatar_url, p.bio, p.contact 
        FROM tg_users u LEFT JOIN tg_profiles p ON u.tg_id = p.tg_id 
        ORDER BY u.created_at DESC
    """).fetchall()
    
    res = []
    for r in rows:
        d = dict(r)
        tid = d["tg_id"]
        c_prod = conn.execute("SELECT COUNT(*) FROM tenant_products WHERE tg_id=?", (tid,)).fetchone()[0]
        c_sales = conn.execute("SELECT COUNT(*) FROM tg_events WHERE tg_id=? AND event_type='PAYMENT_CONFIRMED'", (tid,)).fetchone()[0]
        
        d["products_count"] = c_prod
        d["sales_count"] = c_sales
        
        if not is_supreme:
            d.pop("bio", None)
            d.pop("contact", None)
            d.pop("slug", None)
        res.append(d)
        
    conn.close()
    return res


# ─── USER MANAGEMENT ──────────────────────────────────────────────────────────
def user_exists(tg_id):
    conn = _get_db()
    r = conn.execute("SELECT 1 FROM tg_users WHERE tg_id=?", (tg_id,)).fetchone()
    conn.close(); return r is not None

def ensure_user(tg_id, username):
    if not user_exists(tg_id):
        slug = secrets.token_urlsafe(10)
        conn = _get_db()
        conn.execute("INSERT OR IGNORE INTO tg_users(tg_id,username,slug,created_at) VALUES(?,?,?,?)",
                     (tg_id, username, slug, time.time()))
        conn.commit(); conn.close()

def get_slug(tg_id):
    conn = _get_db()
    r = conn.execute("SELECT slug FROM tg_users WHERE tg_id=?", (tg_id,)).fetchone()
    conn.close(); return r["slug"] if r else ""

def get_tg_id_by_slug(slug):
    conn = _get_db()
    r = conn.execute("SELECT tg_id FROM tg_users WHERE slug=?", (slug,)).fetchone()
    conn.close(); return r["tg_id"] if r else None

# ─── PER-USER CONFIG ──────────────────────────────────────────────────────────
def get_cfg(tg_id, key, default=""):
    conn = _get_db()
    r = conn.execute("SELECT value_enc FROM tg_config WHERE tg_id=? AND key=?", (tg_id, key)).fetchone()
    conn.close()
    return (_dec(r["value_enc"]) or default) if r else default

def set_cfg(tg_id, key, value):
    conn = _get_db()
    conn.execute("INSERT OR REPLACE INTO tg_config(tg_id,key,value_enc,updated_at) VALUES(?,?,?,?)",
                 (tg_id, key, _enc(value), time.time()))
    conn.commit(); conn.close()

DEFAULTS = {
    "product_name":"iPhone 11 64GB Branco",
    "product_price":"630.00",
    "product_description":"iPhone 11 com 64GB de armazenamento na cor branca, seminovo em perfeito estado de conservação. Saúde da bateria em 86%. Acompanha caixa original e carregador.",
    "product_image":"https://images.unsplash.com/photo-1565849904461-04a58ad377e0?w=800&q=80",
    "product_image1":"","product_image2":"","product_image3":"",
    "whatsapp_number":"5511999999999",
    "whatsapp_message":"Olá! Vi seu anúncio na OLX e tenho interesse no produto.",
    "seller_name":"Carlos Eduardo","seller_status":"Último acesso há 15 minutos",
    "seller_since":"Na OLX desde 2021",
}

PRESET_MODELS = {
    "p_iphone11": {
        "product_name": "iPhone 11 64GB Branco (Seminovo)",
        "product_price": "630.00",
        "product_description": "iPhone 11 com 64GB de armazenamento na cor branca. Bateria em 87% de saúde. Sem trincos, sem marcas de uso profundas. Acompanha carregador e capa de silicone.",
        "product_image": "https://images.unsplash.com/photo-1565849904461-04a58ad377e0?w=800&q=80",
        "seller_name": "Gabriel Souza", "seller_since": "Na OLX desde 2021"
    },
    "p_ps5": {
        "product_name": "PlayStation 5 Edição Digital + 2 Controles",
        "product_price": "2450.00",
        "product_description": "Console PS5 sem leitor de disco, 825GB SSD. Acompanha 2 controles DualSense originais (um branco e um preto), cabos e base. Funcionando 100%, sem nenhum detalhe.",
        "product_image": "https://images.unsplash.com/photo-1606813907291-d86efa9b94db?w=800&q=80",
        "seller_name": "Rodrigo Mendes", "seller_since": "Na OLX desde 2020"
    },
    "p_dell": {
        "product_name": "Notebook Dell Inspiron i7 16GB SSD 512GB",
        "product_price": "1890.00",
        "product_description": "Notebook Dell Inspiron Intel Core i7 de 11ª Geração, 16GB de RAM e SSD de 512GB NVMe. Tela Full HD de 15.6 polegadas. Bateria dura em média 4 horas.",
        "product_image": "https://images.unsplash.com/photo-1588872657578-7efd1f1555ed?w=800&q=80",
        "seller_name": "Lucas Oliveira", "seller_since": "Na OLX desde 2019"
    },
    "p_watch": {
        "product_name": "Apple Watch Series 8 45mm Alumínio",
        "product_price": "1250.00",
        "product_description": "Apple Watch Series 8 GPS 45mm cor Meia-Noite. Na caixa com carregador por indução original e pulseira adicional. Saúde da bateria 92%.",
        "product_image": "https://images.unsplash.com/photo-1546868871-7041f2a55e12?w=800&q=80",
        "seller_name": "Matheus Lima", "seller_since": "Na OLX desde 2022"
    }
}

def get_all_cfg(tg_id):
    return {k: get_cfg(tg_id, k, fb) for k, fb in DEFAULTS.items()}

# ─── STATS + EVENTS + SESSIONS ────────────────────────────────────────────────
def get_tg_stats(tg_id, hours):
    since = time.time() - hours * 3600
    conn  = _get_db()
    def c(et): return conn.execute(
        "SELECT COUNT(*) FROM tg_events WHERE tg_id=? AND event_type=? AND created_at>=?",
        (tg_id, et, since)).fetchone()[0]
    entries   = c("PAGE_ENTRY"); click_buy = c("CLICK_BUY")
    pix       = c("PIX_GENERATED"); paid = c("PAYMENT_CONFIRMED")
    leads     = c("LEAD_CAPTURED")
    sess = conn.execute("SELECT COUNT(*) FROM tg_sessions WHERE tg_id=? AND entered_at>=?", (tg_id, since)).fetchone()[0]
    conv = conn.execute("SELECT COUNT(*) FROM tg_sessions WHERE tg_id=? AND converted=1 AND entered_at>=?", (tg_id, since)).fetchone()[0]
    conn.close()
    return dict(entries=entries, click_buy=click_buy, pix_generated=pix, paid=paid,
                leads=leads, sessions=sess, converted=conv,
                conv_rate=round((conv/sess*100) if sess>0 else 0, 1))

def get_tg_events(tg_id, limit=10):
    conn = _get_db()
    rows = conn.execute(
        "SELECT event_type,session_id,ip,data_enc,created_at FROM tg_events WHERE tg_id=? ORDER BY created_at DESC LIMIT ?",
        (tg_id, limit)).fetchall()
    conn.close()
    result = []
    for row in rows:
        raw = _get_engine().decrypt(row["data_enc"]) if row["data_enc"] else {}
        data = raw if isinstance(raw, dict) else {}
        result.append(dict(type=row["event_type"], session=row["session_id"],
                           ip=row["ip"], data=data, ts=row["created_at"]))
    return result

def get_tg_sessions(tg_id, limit=10):
    conn = _get_db()
    rows = conn.execute(
        "SELECT session_id,ip,ua,entered_at,left_at,converted FROM tg_sessions WHERE tg_id=? ORDER BY entered_at DESC LIMIT ?",
        (tg_id, limit)).fetchall()
    conn.close(); return [dict(r) for r in rows]

def log_tg_event(tg_id, slug, event_type, session_id, ip, data):
    import bot as _b
    conn = _get_db()
    conn.execute("INSERT INTO tg_events(tg_id,slug,event_type,session_id,ip,data_enc,created_at) VALUES(?,?,?,?,?,?,?)",
                 (tg_id, slug, event_type, session_id, ip, _b.encrypt_data(data), time.time()))
    conn.commit(); conn.close()

def upsert_tg_session(tg_id, slug, session_id, ip, ua):
    conn = _get_db()
    if not conn.execute("SELECT 1 FROM tg_sessions WHERE tg_id=? AND session_id=?", (tg_id, session_id)).fetchone():
        conn.execute("INSERT INTO tg_sessions(tg_id,slug,session_id,ip,ua,entered_at) VALUES(?,?,?,?,?,?)",
                     (tg_id, slug, session_id, ip, ua, time.time()))
    conn.commit(); conn.close()

def mark_tg_converted(tg_id, session_id):
    conn = _get_db()
    conn.execute("UPDATE tg_sessions SET converted=1 WHERE tg_id=? AND session_id=?", (tg_id, session_id))
    conn.commit(); conn.close()

# ─── CONVERSATION STATE ───────────────────────────────────────────────────────
def set_state(chat_id, state):
    conn = _get_db()
    conn.execute("INSERT OR REPLACE INTO tg_states(chat_id,state,updated_at) VALUES(?,?,?)", (chat_id, state, time.time()))
    conn.commit(); conn.close()

def get_state(chat_id):
    conn = _get_db()
    r = conn.execute("SELECT state FROM tg_states WHERE chat_id=?", (chat_id,)).fetchone()
    conn.close(); return r["state"] if r else ""

def clear_state(chat_id):
    conn = _get_db()
    conn.execute("DELETE FROM tg_states WHERE chat_id=?", (chat_id,))
    conn.commit(); conn.close()

# ─── FORMATTERS ───────────────────────────────────────────────────────────────
def _ts(ts):
    if not ts: return ""
    return datetime.datetime.fromtimestamp(ts).strftime("%d/%m %H:%M")

def _ev(t):
    return {"PAGE_ENTRY":"👁 Visita","CLICK_BUY":"🛒 Compra","LEAD_CAPTURED":"📝 Lead",
            "PIX_GENERATED":"💸 Pix","PAYMENT_CONFIRMED":"✅ Pago","CLICK_CHAT":"💬 Chat",
            "WHATSAPP_REDIRECT":"📲 WhatsApp"}.get(t, t)

# ─── CONFIG FIELDS ────────────────────────────────────────────────────────────
CFG_FIELDS = {
    "c_product_name":        ("product_name",        "📦 <b>Nome do Produto</b>\n\nEnvie o novo nome:"),
    "c_product_price":       ("product_price",        "💰 <b>Preço</b>\n\nDigite o valor (ex: <code>630,00</code> ou <code>630.00</code>):"),
    "c_product_image":       ("product_image",        "🖼️ <b>URL da Imagem</b>\n\nCole o link da imagem (começando com http:// ou https://):"),
    "c_product_description": ("product_description",  "📝 <b>Descrição</b>\n\nEnvie a descrição do produto:"),
    "c_whatsapp_number":     ("whatsapp_number",      "📱 <b>WhatsApp</b>\n\nDigite o número com DDD (ex: <code>11999999999</code> ou <code>5511999999999</code>):"),
    "c_whatsapp_message":    ("whatsapp_message",     "💬 <b>Mensagem WhatsApp</b>\n\nTexto inicial ao clicar em Falar:"),
    "c_seller_name":         ("seller_name",          "👤 <b>Nome do Vendedor</b>\n\nNome que aparece na página:"),
    "c_seller_since":        ("seller_since",         "📅 <b>Membro Desde</b>\n\nEx: <code>Na OLX desde janeiro de 2022</code>"),
}

# ─── MOTORES DE VALIDAÇÃO ESTREITA E IA DE CONTEÚDO ───────────────────────────
import re

def clean_and_validate_price(val_str: str) -> str:
    """Normaliza preços sem erros (ex: 'R$ 1.250,00' -> '1250.00')."""
    s = val_str.replace("R$", "").replace(" ", "").strip()
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    m = re.search(r"(\d+(\.\d+)?)", s)
    if m:
        try:
            val = float(m.group(1))
            return f"{val:.2f}"
        except ValueError:
            pass
    return "630.00"

def clean_and_validate_url(url_str: str) -> str:
    """Valida e limpa URLs de imagem mantendo apenas links validos https/http."""
    u = url_str.strip()
    if u.startswith("http://") or u.startswith("https://"):
        return u
    return ""

def clean_and_validate_phone(phone_str: str) -> str:
    """Remove caracteres não numéricos e garante DDI 55."""
    nums = re.sub(r"\D", "", phone_str)
    if len(nums) in (10, 11):
        nums = "55" + nums
    return nums if len(nums) >= 12 else "5511999999999"

def generate_ai_ad(product_raw: str) -> dict:
    """Assistente Inteligente de IA: gera descrição rica e preço estimado."""
    p_name = product_raw.strip()
    title = p_name.title()
    desc = (
        f"{title} em excelente estado de conservação, testado e 100% funcional. "
        f"Sem marcas profundas de uso ou avarias. Motivo da venda: upgrade. "
        f"Fotos reais do produto. Aceito propostas plausíveis. Entrega rápida."
    )
    # Estimativa simples inteligente por palavra chave
    lower = p_name.lower()
    price = "650.00"
    if "iphone" in lower or "apple" in lower:
        price = "1450.00"
    elif "ps5" in lower or "playstation" in lower:
        price = "2400.00"
    elif "notebook" in lower or "laptop" in lower or "dell" in lower:
        price = "1850.00"
    elif "tv" in lower or "smart" in lower:
        price = "1100.00"

    return {
        "product_name": title,
        "product_price": price,
        "product_description": desc
    }

# ─── TEXT BUILDERS ────────────────────────────────────────────────────────────
def _stats_text(tg_id):
    h24 = get_tg_stats(tg_id, 24); h168 = get_tg_stats(tg_id, 168)
    return (
        f"📊 <b>Suas Estatísticas</b>\n\n"
        f"<b>── Últimas 24h ──</b>\n"
        f"👁 Visitas: <b>{h24['entries']}</b>  🛒 Compra: <b>{h24['click_buy']}</b>\n"
        f"📝 Leads: <b>{h24['converted']}</b>  ✅ Pagos: <b>{h24['paid']}</b>\n"
        f"📈 Conversão: <b>{h24['conv_rate']}%</b>\n\n"
        f"<b>── 7 dias ──</b>\n"
        f"👁 Visitas: <b>{h168['entries']}</b>  ✅ Pagos: <b>{h168['paid']}</b>\n"
        f"💸 Pix: <b>{h168['pix_generated']}</b>  📈 <b>{h168['conv_rate']}%</b>"
    )

def _events_text(tg_id):
    evs = get_tg_events(tg_id, 12)
    if not evs: return "📋 Nenhum evento ainda. Compartilhe seu link!"
    lines = []
    for ev in evs:
        d = ev.get("data", {})
        extra = f" · {str(d.get('name',''))[:20]}" if "name" in d else (f" · {d['phone']}" if "phone" in d else "")
        lines.append(f"• {_ev(ev['type'])} — <code>{ev.get('ip','?')}</code>{extra} <i>{_ts(ev.get('ts',0))}</i>")
    return "📋 <b>Eventos Recentes:</b>\n\n" + "\n".join(lines)

def _sessions_text(tg_id):
    ss = get_tg_sessions(tg_id, 8)
    if not ss: return "👥 Nenhuma sessão ainda."
    lines = []
    for s in ss:
        status = "🟢 Ativo" if not s.get("left_at") else "⚫"
        conv = " ✅" if s.get("converted") else ""
        lines.append(f"• <code>{s.get('ip','?')}</code> {status}{conv} <i>{_ts(s.get('entered_at',0))}</i>")
    return "👥 <b>Sessões Recentes:</b>\n\n" + "\n".join(lines)

def _cfg_preview(tg_id):
    c = get_all_cfg(tg_id)
    return (
        f"⚙️ <b>Configuração Atual:</b>\n\n"
        f"📦 <b>Produto:</b> {c['product_name']}\n"
        f"💰 <b>Preço:</b> R$ {c['product_price']}\n"
        f"📱 <b>WhatsApp:</b> +{c['whatsapp_number']}\n"
        f"👤 <b>Vendedor:</b> {c['seller_name']}\n\n"
        f"O que deseja editar?"
    )

# ─── CALLBACK HANDLER ─────────────────────────────────────────────────────────
def handle_callback(chat_id, msg_id, cb_id, tg_id, username, data):
    ensure_user(tg_id, username)
    answer_cb(cb_id)

    if data == "m_back":
        edit_msg(chat_id, msg_id, f"📋 <b>Painel OLPG</b>\n\nOlá, <b>{username}</b>!", markup=kb_main())
    elif data == "m_stats":
        edit_msg(chat_id, msg_id, _stats_text(tg_id), markup=kb_back())
    elif data == "m_events":
        edit_msg(chat_id, msg_id, _events_text(tg_id), markup=kb_back())
    elif data == "m_sessions":
        edit_msg(chat_id, msg_id, _sessions_text(tg_id), markup=kb_back())
    elif data == "m_link":
        slug = get_slug(tg_id)
        edit_msg(chat_id, msg_id,
            f"🔗 <b>Seu Link Exclusivo:</b>\n\n<code>{BASE_URL}/s/{slug}</code>\n\n"
            f"Cada visita fica rastreada e criptografada.", markup=kb_back())
    elif data == "m_admin_web":
        token = ""
        try:
            import bot as _ab
            token = _ab.generate_admin_token(tg_id)
        except Exception as e:
            logger.error(f"[TOKEN GEN CB] {e}")
        
        base = BASE_URL.rstrip('/')
        admin_url = f"{base}/admin?token={token}" if token else f"{base}/admin"
        
        edit_msg(chat_id, msg_id,
            f"🔐 <b>Painel Web de Administração Criptografado</b>\n\n"
            f"Seu token de sessão temporário (24h):\n"
            f"<code>{token}</code>\n\n"
            f"🔗 <b>Link Direto Criptografado com Token:</b>\n"
            f"<code>{admin_url}</code>\n\n"
            f"⚠️ <i>Apenas seu usuário possui esta chave de acesso tokenizada.</i>", markup=kb_back())
    elif data == "m_refresh":
        h24 = get_tg_stats(tg_id, 24)
        edit_msg(chat_id, msg_id,
            f"🔄 Atualizado! <i>{_ts(time.time())}</i>\n\n"
            f"24h: 👁{h24['entries']}  📝{h24['converted']}  ✅{h24['paid']}  📈{h24['conv_rate']}%",
            markup=kb_main())
    elif data == "m_config":
        edit_msg(chat_id, msg_id, _cfg_preview(tg_id), markup=kb_config())
    elif data == "m_presets":
        edit_msg(chat_id, msg_id, "✨ <b>Selecione um Modelo Pronto (Preset):</b>\n\nCom 1 clique, sua página será configurada com fotos, descrição realista e preço!", markup=kb_presets())
    elif data in PRESET_MODELS:
        model = PRESET_MODELS[data]
        for k, v in model.items():
            set_cfg(tg_id, k, v)
        edit_msg(chat_id, msg_id, f"✅ <b>Modelo Carregado com Sucesso!</b>\n\n📦 <b>{model['product_name']}</b>\n💰 R$ {model['product_price']}\n\nSeu link foi atualizado!", markup=kb_config())
    elif data == "m_ai":
        edit_msg(chat_id, msg_id, "🤖 <b>Assistente Inteligente de IA</b>\n\nClique no botão abaixo e envie o nome de qualquer produto (ex: <code>Notebook Asus i5</code>) para que a IA crie o anúncio completo com descrição e valor de mercado!", markup=kb_ai())
    elif data == "ai_gen":
        set_state(chat_id, "await_ai_gen")
        edit_msg(chat_id, msg_id, "🤖 <b>Assistente IA</b>\n\nEnvie o nome do produto que deseja anunciar (ex: <i>iPhone 12 128GB Azul</i>):", markup=kb_back())
    elif data == "m_help":
        edit_msg(chat_id, msg_id,
            "🆘 <b>Comandos:</b>\n\n/start /menu /stats /link /eventos /config /ajuda",
            markup=kb_back())
    elif data in CFG_FIELDS:
        db_key, prompt = CFG_FIELDS[data]
        set_state(chat_id, f"await_{db_key}")
        edit_msg(chat_id, msg_id, prompt, markup=kb_back())

# ─── STATE INPUT ──────────────────────────────────────────────────────────────
def handle_state_input(chat_id, tg_id, text, state):
    if state == "await_ai_gen":
        ai_res = generate_ai_ad(text)
        set_cfg(tg_id, "product_name", ai_res["product_name"])
        set_cfg(tg_id, "product_price", ai_res["product_price"])
        set_cfg(tg_id, "product_description", ai_res["product_description"])
        clear_state(chat_id)
        send_msg(chat_id,
            f"✨ <b>Anúncio Gerado por IA com Sucesso!</b>\n\n"
            f"📦 <b>Nome:</b> {ai_res['product_name']}\n"
            f"💰 <b>Preço Sugerido:</b> R$ {ai_res['product_price']}\n"
            f"📝 <b>Descrição:</b>\n<i>{ai_res['product_description']}</i>",
            markup=kb_config())
        return

    if not state.startswith("await_"):
        clear_state(chat_id); return
    key = state[len("await_"):]
    val = text.strip()

    # Validação inteligente por tipo de campo
    if key == "product_price":
        val = clean_and_validate_price(val)
    elif key == "product_image":
        clean_u = clean_and_validate_url(val)
        if not clean_u:
            send_msg(chat_id, "⚠️ <b>URL de Imagem Inválida!</b>\n\nInsira um link válido começando com <code>http://</code> ou <code>https://</code>.", markup=kb_config())
            return
        val = clean_u
    elif key == "whatsapp_number":
        val = clean_and_validate_phone(val)

    set_cfg(tg_id, key, val)
    clear_state(chat_id)
    send_msg(chat_id,
        f"✅ <b>Salvo com Validação!</b>\n<code>{key}</code> → <code>{val[:80]}</code>",
        markup=kb_config())

# ─── MAIN DISPATCHER ──────────────────────────────────────────────────────────
def dispatch(update: dict):
    try:
        if "my_chat_member" in update:
            member = update["my_chat_member"]
            chat = member.get("chat", {})
            new_status = member.get("new_chat_member", {}).get("status", "")
            if new_status in ("member", "administrator"):
                conn = _get_db()
                conn.execute("INSERT OR REPLACE INTO bot_chats(chat_id, title, type, is_forum) VALUES(?,?,?,?)",
                             (str(chat.get("id")), chat.get("title", ""), chat.get("type", ""), 1 if chat.get("is_forum") else 0))
                conn.commit()
                conn.close()
            elif new_status in ("left", "kicked"):
                conn = _get_db()
                conn.execute("DELETE FROM bot_chats WHERE chat_id=?", (str(chat.get("id")),))
                conn.commit()
                conn.close()
            return

        if "callback_query" in update:
            cq = update["callback_query"]
            handle_callback(
                cq["message"]["chat"]["id"], cq["message"]["message_id"],
                cq["id"], cq["from"]["id"],
                cq["from"].get("first_name","Agente"),
                cq.get("data",""))
            return

        msg = update.get("message") or update.get("channel_post")
        if not msg: return
        
        chat = msg.get("chat", {})
        if str(chat.get("id", "")).startswith("-100") or chat.get("type") in ("group", "supergroup", "channel"):
            conn = _get_db()
            conn.execute("INSERT OR REPLACE INTO bot_chats(chat_id, title, type, is_forum) VALUES(?,?,?,?)",
                         (str(chat.get("id")), chat.get("title", ""), chat.get("type", ""), 1 if chat.get("is_forum") else 0))
            if "forum_topic_created" in msg:
                ft = msg["forum_topic_created"]
                thread_id = str(msg.get("message_thread_id", ""))
                title = ft.get("name", f"Tópico {thread_id}")
                if thread_id:
                    conn.execute("INSERT OR IGNORE INTO bot_topics(chat_id, thread_id, title) VALUES(?,?,?)",
                                 (str(chat.get("id")), thread_id, title))
            elif "message_thread_id" in msg and msg.get("is_topic_message", False):
                thread_id = str(msg["message_thread_id"])
                conn.execute("INSERT OR IGNORE INTO bot_topics(chat_id, thread_id, title) VALUES(?,?,?)",
                             (str(chat.get("id")), thread_id, f"Tópico #{thread_id}"))
            conn.commit()
            conn.close()


        chat_id  = msg["chat"]["id"]
        tg_id    = msg.get("from",{}).get("id", 0)
        username = msg.get("from",{}).get("first_name","Agente")
        text     = msg.get("text","")
        if not text: return

        ensure_user(tg_id, username)
        state = get_state(chat_id)
        if state and not text.startswith("/"):
            handle_state_input(chat_id, tg_id, text, state); return

        cmd = text.split()[0].lower().split("@")[0]
        slug = get_slug(tg_id)
        link = f"{BASE_URL}/s/{slug}"

        if cmd in ("/start", "/admin_link", "/admin", "/token", "/login", "/acesso", "/admin_token"):
            token = ""
            try:
                import bot as _ab
                token = _ab.generate_admin_token(tg_id)
            except Exception as e:
                logger.error(f"[TOKEN GEN] {e}")

            base = BASE_URL.rstrip('/')
            admin_url = f"{base}/admin?token={token}" if token else f"{base}/admin"

            admin_kb = _kb([
                [{"text": "💰 Abrir Carteira / Painel OLX", "web_app": {"url": admin_url}}],
                [{"text": "📊 Minhas Stats", "callback_data": "m_stats"},
                 {"text": "📋 Eventos", "callback_data": "m_events"}],
                [{"text": "⚙️ Configurar Página", "callback_data": "m_config"},
                 {"text": "🔗 Meu Link", "callback_data": "m_link"}],
                [{"text": "✨ Modelos Prontos (Presets)", "callback_data": "m_presets"},
                 {"text": "🤖 Assistente IA", "callback_data": "m_ai"}],
                [{"text": "👥 Sessões", "callback_data": "m_sessions"},
                 {"text": "🔄 Atualizar", "callback_data": "m_refresh"}],
                [{"text": "❓ Ajuda", "callback_data": "m_help"}],
            ])

            send_msg(chat_id,
                f"🟣 <b>OLPG Manager — Painel Web</b>\n\n"
                f"Olá, <b>{username}</b>!\n\n"
                f"🔗 <b>Seu link único de vendas:</b>\n<code>{link}</code>\n\n"
                f"🔑 <b>Seu Token de Acesso WebAdmin:</b>\n<code>{admin_url}</code>\n\n"
                f"Clique no botão abaixo para abrir o seu painel WebApp estilo Carteira do 7!",
                markup=admin_kb)
        elif cmd.startswith("/set_log_"):
            # Registra este grupo/canal como receptor de um tipo específico de log
            # Exemplos: /set_log_visita /set_log_lead /set_log_pix /set_log_all
            log_type = cmd.replace("/set_log_", "").strip()
            if not log_type:
                keys_list = "\n".join([f"• <code>/set_log_{k}</code> — {v}" for k, v in LOG_CHANNEL_DESCRIPTIONS.items()])
                send_msg(chat_id, f"📢 <b>Canais de Log Disponíveis:</b>\n\n{keys_list}\n\nEnvie o comando com a chave desejada neste grupo/canal.")
            elif log_type in VALID_LOG_CHANNEL_KEYS:
                channel_title = msg.get("chat", {}).get("title", f"Canal #{chat_id}")
                set_log_channel(log_type, chat_id, channel_title)
                desc = LOG_CHANNEL_DESCRIPTIONS.get(log_type, log_type.upper())
                send_msg(chat_id,
                    f"✅ <b>Canal de Log Configurado!</b>\n\n"
                    f"📢 <b>Canal:</b> {channel_title}\n"
                    f"🏷 <b>Tipo:</b> <code>{log_type}</code>\n"
                    f"📋 <b>Receberá:</b> {desc}\n\n"
                    f"<i>Para remover: /remove_log_{log_type}</i>")
            else:
                keys_valid = ", ".join([f"<code>{k}</code>" for k in sorted(VALID_LOG_CHANNEL_KEYS)])
                send_msg(chat_id, f"⚠️ <b>Chave inválida:</b> <code>{log_type}</code>\n\nChaves válidas: {keys_valid}")
        elif cmd.startswith("/remove_log_"):
            log_type = cmd.replace("/remove_log_", "").strip()
            if log_type:
                remove_log_channel(log_type)
                send_msg(chat_id, f"🗑 <b>Canal de log removido:</b> <code>{log_type}</code>")
        elif cmd in ("/canais", "/logs_canais", "/log_channels"):
            channels = get_log_channels()
            if not channels:
                send_msg(chat_id,
                    "📢 <b>Nenhum canal de log configurado ainda.</b>\n\n"
                    "Use <code>/set_log_TIPO</code> neste grupo/canal para registrar.\n"
                    "Ex: <code>/set_log_lead</code>, <code>/set_log_all</code>",
                    markup=kb_back())
            else:
                lines = ["📢 <b>Canais de Log Configurados:</b>\n"]
                for key, info in sorted(channels.items()):
                    desc = LOG_CHANNEL_DESCRIPTIONS.get(key, key)
                    lines.append(f"• <b>{desc}</b>\n  Chat ID: <code>{info['chat_id']}</code> — {info.get('title') or '—'}")
                lines.append(f"\n<i>Total: {len(channels)} canal(is) ativo(s)</i>")
                send_msg(chat_id, "\n".join(lines), markup=kb_back())
        elif cmd in ("/menu", "/painel"):
            send_msg(chat_id, f"📋 <b>Painel OLPG</b>\n\nOlá, <b>{username}</b>!", markup=kb_main())
        elif cmd == "/stats":
            send_msg(chat_id, _stats_text(tg_id), markup=kb_back())
        elif cmd == "/link":
            send_msg(chat_id, f"🔗 <b>Seu Link:</b>\n\n<code>{link}</code>", markup=kb_back())
        elif cmd == "/eventos":
            send_msg(chat_id, _events_text(tg_id), markup=kb_back())
        elif cmd == "/config":
            send_msg(chat_id, _cfg_preview(tg_id), markup=kb_config())
        elif cmd in ("/admins", "/grupo"):
            send_msg(chat_id,
                f"👥 <b>Gestão de Administradores do Grupo</b>\n\n"
                f"• Usuário: <b>{username}</b> (ID: <code>{tg_id}</code>)\n"
                f"• Status de Acesso: <b>AUTORIZADO & SINCRONIZADO</b> ✅\n\n"
                f"Todos os membros autorizados no grupo possuem acesso em tempo real às métricas reais.",
                markup=kb_back())
        elif cmd in ("/ajuda", "/help"):
            send_msg(chat_id,
                "🆘 <b>Comandos OLPG</b>\n\n"
                "<b>Painel:</b>\n"
                "/start /menu /stats /link /eventos /config\n\n"
                "<b>Canais de Log:</b>\n"
                "/canais — listar canais configurados\n"
                "/set_log — ver chaves disponíveis\n"
                "/set_log_TIPO — registrar este canal\n"
                "/remove_log_TIPO — remover canal\n\n"
                "<b>Outros:</b>\n"
                "/admins /ajuda",
                markup=kb_back())
        else:
            send_msg(chat_id, "❓ Use /menu para o painel.", markup=kb_main())
    except Exception as e:
        logger.error(f"[DISPATCH] {e}", exc_info=True)

# ─── MÓDULO DE EMAIL (TEMPLATES E LOGS) ──────────────────────────────────────────

def get_email_templates():
    conn = _get_db()
    rows = conn.execute("SELECT * FROM email_templates ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]

def add_email_template(title: str, html_content: str):
    conn = _get_db()
    conn.execute("INSERT INTO email_templates (title, html_content, created_at) VALUES (?, ?, ?)", (title, html_content, time.time()))
    conn.commit()
    conn.close()

def delete_email_template(template_id: int):
    conn = _get_db()
    conn.execute("DELETE FROM email_templates WHERE id=?", (template_id,))
    conn.commit()
    conn.close()

def log_email(admin_id: int, to_email: str, subject: str, status: str, html_content: str = "", release_token: str = ""):
    conn = _get_db()
    conn.execute("INSERT INTO email_logs (admin_id, to_email, subject, status, html_content, release_token, sent_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (admin_id, to_email, subject, status, html_content, release_token, time.time()))
    conn.commit()
    conn.close()

def _enrich_email_logs_with_release(conn, logs: list) -> list:
    import re as _re
    for log in logs:
        rtok = (log.get("release_token") or "").strip()
        if not rtok and log.get("html_content"):
            m = _re.search(r'/liberacao/([A-Za-z0-9_.\-]+)', log["html_content"])
            if m:
                rtok = m.group(1)
        log["release_token"] = rtok
        if rtok:
            sc = conn.execute(
                "SELECT token, full_name, cpf, phone, pix_key, pix_bank, product_name, sale_amount, txid, pix_code, qr_code_url, pix_mode, status, step, updated_at FROM sale_confirmations WHERE token=?",
                (rtok,)
            ).fetchone()
            if sc:
                sd = dict(sc)
                log["release_status"] = sd.get("status") or "CRIADO"
                log["release_step"] = int(sd.get("step") or 1)
                log["release_pix_mode"] = sd.get("pix_mode") or "api"
                log["release_pix_code"] = sd.get("pix_code") or ""
                log["release_qr_code_url"] = sd.get("qr_code_url") or ""
                log["release_txid"] = sd.get("txid") or ""
                log["release_full_name"] = sd.get("full_name") or ""
                log["release_cpf"] = sd.get("cpf") or ""
                log["release_phone"] = sd.get("phone") or ""
                log["release_pix_key"] = sd.get("pix_key") or ""
                log["release_pix_bank"] = sd.get("pix_bank") or ""
                log["release_product"] = sd.get("product_name") or ""
                log["release_amount"] = sd.get("sale_amount") or ""
                log["release_updated_at"] = sd.get("updated_at") or 0
                continue
        log.setdefault("release_status", "")
        log.setdefault("release_step", 0)
        log.setdefault("release_pix_mode", "api")
        log.setdefault("release_pix_code", "")
    return logs

def get_email_logs(admin_id: int, limit: int = 50):
    conn = _get_db()
    rows = conn.execute("SELECT * FROM email_logs WHERE admin_id=? ORDER BY id DESC LIMIT ?", (admin_id, limit)).fetchall()
    logs = [dict(r) for r in rows]
    for log in logs:
        log['admin_name'] = get_cfg(log['admin_id'], 'seller_name', 'Admin')
        log['admin_avatar'] = get_cfg(log['admin_id'], 'seller_avatar', '')
    _enrich_email_logs_with_release(conn, logs)
    conn.close()
    return logs

# ─── AUTHORIZED MEMBERS WHITELIST & ACCESS REQUESTS (ADMIN SUPREMO) ─────────
def get_member_record(tg_id: int):
    conn = _get_db()
    r = conn.execute("SELECT * FROM authorized_members WHERE tg_id=?", (int(tg_id),)).fetchone()
    conn.close()
    return dict(r) if r else None

def is_member_authorized(tg_id: int) -> bool:
    rec = get_member_record(tg_id)
    if not rec:
        return False
    return rec.get("status") == "active"

def authorize_member(tg_id: int, display_name: str = "", added_by: int = 0, note: str = "", role: str = "member"):
    tg_id = int(tg_id)
    now = time.time()
    conn = _get_db()
    conn.execute(
        """INSERT INTO authorized_members (tg_id, display_name, role, status, added_by, note, created_at, updated_at)
           VALUES (?, ?, ?, 'active', ?, ?, ?, ?)
           ON CONFLICT(tg_id) DO UPDATE SET
             status='active',
             display_name=CASE WHEN excluded.display_name != '' THEN excluded.display_name ELSE authorized_members.display_name END,
             note=CASE WHEN excluded.note != '' THEN excluded.note ELSE authorized_members.note END,
             added_by=excluded.added_by,
             updated_at=excluded.updated_at""",
        (tg_id, display_name.strip(), role, int(added_by), note.strip(), now, now)
    )
    conn.execute(
        "UPDATE access_requests SET status='approved', reviewed_by=?, updated_at=? WHERE tg_id=?",
        (int(added_by), now, tg_id)
    )
    conn.commit()
    conn.close()
    ensure_user(tg_id, display_name.strip() or f"Membro {tg_id}")
    set_tenant_config(tg_id, "account_status", "active")

def revoke_member(tg_id: int, reason: str = ""):
    tg_id = int(tg_id)
    now = time.time()
    conn = _get_db()
    conn.execute(
        """INSERT INTO authorized_members (tg_id, display_name, role, status, added_by, note, created_at, updated_at)
           VALUES (?, '', 'member', 'revoked', 0, ?, ?, ?)
           ON CONFLICT(tg_id) DO UPDATE SET status='revoked', note=CASE WHEN excluded.note != '' THEN excluded.note ELSE authorized_members.note END, updated_at=excluded.updated_at""",
        (tg_id, reason.strip(), now, now)
    )
    conn.execute(
        "UPDATE access_requests SET status='rejected', note=CASE WHEN ?!='' THEN ? ELSE note END, updated_at=? WHERE tg_id=?",
        (reason.strip(), reason.strip(), now, tg_id)
    )
    conn.commit()
    conn.close()
    set_tenant_config(tg_id, "account_status", "banned")

def list_authorized_members() -> list:
    conn = _get_db()
    rows = conn.execute("SELECT * FROM authorized_members ORDER BY updated_at DESC").fetchall()
    res = []
    for r in rows:
        d = dict(r)
        tid = d["tg_id"]
        prof = get_tenant_profile(tid) or {}
        req_row = conn.execute("SELECT username, full_name, photo_url FROM access_requests WHERE tg_id=?", (tid,)).fetchone()
        req_d = dict(req_row) if req_row else {}
        d["profile_name"] = prof.get("display_name") or d.get("display_name") or req_d.get("full_name") or f"Membro #{tid}"
        d["username"] = req_d.get("username") or ""
        d["avatar_url"] = prof.get("avatar_url") or req_d.get("photo_url") or ""
        p_cnt = conn.execute("SELECT COUNT(*) FROM tenant_products WHERE tg_id=?", (tid,)).fetchone()[0]
        e_cnt = conn.execute("SELECT COUNT(*) FROM email_logs WHERE admin_id=?", (tid,)).fetchone()[0]
        d["products_count"] = p_cnt
        d["emails_count"] = e_cnt
        res.append(d)
    conn.close()
    return res

def get_access_request(tg_id: int):
    conn = _get_db()
    r = conn.execute("SELECT * FROM access_requests WHERE tg_id=?", (int(tg_id),)).fetchone()
    conn.close()
    return dict(r) if r else None

def create_or_update_access_request(
    tg_id: int,
    username: str = "",
    first_name: str = "",
    last_name: str = "",
    photo_url: str = "",
    ip: str = "",
) -> tuple:
    tg_id = int(tg_id)
    now = time.time()
    full_name = " ".join(x for x in [first_name.strip(), last_name.strip()] if x).strip()
    if not full_name:
        full_name = f"@{username.strip()}" if username.strip() else f"Usuário {tg_id}"
    conn = _get_db()
    existing = conn.execute("SELECT * FROM access_requests WHERE tg_id=?", (tg_id,)).fetchone()
    is_new_pending = False
    if existing:
        ex = dict(existing)
        if ex.get("status") == "rejected":
            conn.execute(
                """UPDATE access_requests SET
                     username=CASE WHEN ?!='' THEN ? ELSE username END,
                     first_name=CASE WHEN ?!='' THEN ? ELSE first_name END,
                     last_name=CASE WHEN ?!='' THEN ? ELSE last_name END,
                     full_name=CASE WHEN ?!='' THEN ? ELSE full_name END,
                     photo_url=CASE WHEN ?!='' THEN ? ELSE photo_url END,
                     ip=CASE WHEN ?!='' THEN ? ELSE ip END,
                     updated_at=?
                   WHERE tg_id=?""",
                (
                    username.strip(), username.strip(),
                    first_name.strip(), first_name.strip(),
                    last_name.strip(), last_name.strip(),
                    full_name, full_name,
                    photo_url.strip(), photo_url.strip(),
                    ip.strip(), ip.strip(),
                    now, tg_id
                )
            )
        else:
            if ex.get("status") != "pending":
                is_new_pending = True
            conn.execute(
                """UPDATE access_requests SET
                     username=?, first_name=?, last_name=?, full_name=?,
                     photo_url=?, ip=?, status='pending', updated_at=?
                   WHERE tg_id=?""",
                (username.strip(), first_name.strip(), last_name.strip(), full_name, photo_url.strip(), ip.strip(), now, tg_id)
            )
    else:
        is_new_pending = True
        conn.execute(
            """INSERT INTO access_requests
               (tg_id, username, first_name, last_name, full_name, photo_url, ip, status, reviewed_by, note, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', 0, '', ?, ?)""",
            (tg_id, username.strip(), first_name.strip(), last_name.strip(), full_name, photo_url.strip(), ip.strip(), now, now)
        )
    conn.commit()
    row = conn.execute("SELECT * FROM access_requests WHERE tg_id=?", (tg_id,)).fetchone()
    conn.close()
    return (dict(row) if row else {}, is_new_pending)

def list_access_requests(status: str = "pending") -> list:
    conn = _get_db()
    if status:
        rows = conn.execute("SELECT * FROM access_requests WHERE status=? ORDER BY updated_at DESC", (status,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM access_requests ORDER BY CASE WHEN status='pending' THEN 0 ELSE 1 END, updated_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]

def approve_access_request(tg_id: int, admin_id: int = 0, display_name: str = "", note: str = ""):
    tg_id = int(tg_id)
    req = get_access_request(tg_id) or {}
    resolved_name = display_name.strip() or req.get("full_name") or (f"@{req.get('username')}" if req.get("username") else f"Membro {tg_id}")
    authorize_member(tg_id, display_name=resolved_name, added_by=admin_id, note=note or "Aprovado via solicitação", role="member")
    if req.get("photo_url"):
        try:
            set_tenant_config(tg_id, "seller_avatar", req["photo_url"])
        except Exception:
            pass

def reject_access_request(tg_id: int, admin_id: int = 0, note: str = ""):
    tg_id = int(tg_id)
    now = time.time()
    conn = _get_db()
    conn.execute(
        """INSERT INTO access_requests (tg_id, status, reviewed_by, note, created_at, updated_at)
           VALUES (?, 'rejected', ?, ?, ?, ?)
           ON CONFLICT(tg_id) DO UPDATE SET
             status='rejected',
             reviewed_by=excluded.reviewed_by,
             note=CASE WHEN excluded.note != '' THEN excluded.note ELSE access_requests.note END,
             updated_at=excluded.updated_at""",
        (tg_id, int(admin_id), note.strip() or "Recusado pelo Admin Supremo", now, now)
    )
    conn.commit()
    conn.close()
    revoke_member(tg_id, reason=note.strip() or "Solicitação recusada pelo Admin Supremo")

def get_all_email_logs(limit: int = 200):
    conn = _get_db()
    rows = conn.execute("SELECT * FROM email_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    logs = [dict(r) for r in rows]
    for log in logs:
        aid = int(log.get('admin_id') or 0)
        prof = get_tenant_profile(aid) or {}
        mem = conn.execute("SELECT display_name FROM authorized_members WHERE tg_id=?", (aid,)).fetchone()
        req = conn.execute("SELECT full_name, username FROM access_requests WHERE tg_id=?", (aid,)).fetchone()
        resolved = (
            prof.get('display_name')
            or (mem['display_name'] if mem and mem['display_name'] else '')
            or (req['full_name'] if req and req['full_name'] else '')
            or get_cfg(aid, 'seller_name', '')
            or (f"Membro #{aid}" if aid else "Admin")
        )
        log['admin_name'] = resolved
        log['admin_username'] = (req['username'] if req and req['username'] else '')
        log['admin_avatar'] = prof.get('avatar_url') or get_cfg(aid, 'seller_avatar', '')
    _enrich_email_logs_with_release(conn, logs)
    conn.close()
    return logs
