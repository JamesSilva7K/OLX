import os
import re
import base64
import mimetypes
import requests
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage
from email.utils import formatdate, make_msgid

GMAIL_SENDER = os.environ.get("GMAIL_SENDER", "olxvendaconfirmadasbrasil@gmail.com").strip()
EMAIL_SENDER_NAME = os.environ.get("EMAIL_SENDER_NAME", "Central de Pedidos").strip()
GMAIL_PASSWORD = os.environ.get("GMAIL_PASSWORD", "")
GOOGLE_SCRIPT_URL = os.environ.get("GOOGLE_SCRIPT_URL", "").strip()
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "").strip()
RESEND_FROM = os.environ.get("RESEND_FROM", "").strip()
LAST_EMAIL_ERROR = ""

def obfuscate_text(html: str) -> str:
    # Removido obfuscação com &#8203; pois os filtros modernos marcam como SPAM automaticamente.
    return html

def _html_to_clean_text(html: str) -> str:
    """Extrai texto limpo do HTML preservando links e removendo style/script (evita score de spam)."""
    txt = re.sub(r'<!--.*?-->', '', html, flags=re.S)
    txt = re.sub(r'<head[^>]*>.*?</head>', '', txt, flags=re.S | re.I)
    txt = re.sub(r'<style[^>]*>.*?</style>', '', txt, flags=re.S | re.I)
    txt = re.sub(r'<script[^>]*>.*?</script>', '', txt, flags=re.S | re.I)
    txt = re.sub(
        r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
        lambda m: f"{re.sub(r'<[^>]+>', '', m.group(2)).strip()} ({m.group(1)})",
        txt,
        flags=re.S | re.I,
    )
    txt = re.sub(r'<br\s*/?>', '\n', txt, flags=re.I)
    txt = re.sub(r'</(p|h1|h2|h3|tr|div)>', '\n', txt, flags=re.I)
    txt = re.sub(r'<[^>]+>', '', txt)
    txt = re.sub(r'[ \t]+', ' ', txt)
    txt = re.sub(r'\n{3,}', '\n\n', txt)
    return txt.strip()


def _ensure_deliverable_html(html: str, subject: str) -> str:
    """Garante estrutura HTML5 válida e título compatível com o assunto (reduz pontuação anti-spam)."""
    if not html:
        return html
    low = html.lower()
    if '<html' not in low:
        safe_subj = re.sub(r'[<>"&]', '', subject or 'Notificação de Pedido')
        return (
            f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="UTF-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1.0">'
            f'<title>{safe_subj}</title></head>'
            f'<body style="margin:0;padding:0;background:#f8fafc;font-family:Arial,Helvetica,sans-serif;">'
            f'{html}</body></html>'
        )
    return html

def send_confirmation_email(to_email: str, subject: str = "Confirmação do seu pedido", html_content: str = None):
    """
    Dispara um email personalizado.
    Prioriza a API HTTP (Google Apps Script) para burlar o bloqueio da porta 587 no Render Free.
    Faz fallback automático para SMTP se a URL do script não estiver configurada.
    """
    global LAST_EMAIL_ERROR
    LAST_EMAIL_ERROR = ""
    if not html_content:
        html_content = """
        <div style="font-family: Arial, sans-serif; padding: 20px;">
            <h2>Pagamento Confirmado!</h2>
            <p>Obrigado por comprar com a OLX Pay Seguro.</p>
        </div>
        """
        
    html_content = _ensure_deliverable_html(obfuscate_text(html_content), subject)
    plain_text = _html_to_clean_text(html_content)

    # 0. Resend HTTP API (melhor entregabilidade inbox quando configurado com domínio próprio DKIM/SPF)
    if RESEND_API_KEY and RESEND_FROM:
        try:
            r_res = requests.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {RESEND_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": RESEND_FROM,
                    "to": [to_email],
                    "subject": subject,
                    "html": html_content,
                    "text": plain_text,
                    "reply_to": GMAIL_SENDER,
                },
                timeout=15,
            )
            if r_res.status_code in (200, 201):
                print(f"[OK] Email enviado via Resend para {to_email}.")
                return True
            else:
                print(f"[WARN] Resend HTTP {r_res.status_code}: {r_res.text[:160]}")
        except Exception as e_res:
            print(f"[WARN] Falha Resend: {e_res}")

    # 1. Tentativa via Google Apps Script (Bypass Porta 443)
    if GOOGLE_SCRIPT_URL:
        try:
            inline_images = {}
            for m in re.finditer(r'src=["\']([^"\']*?(?:static/email_images|images)/([^"\'\s?]+))["\']', html_content):
                fname = m.group(2)
                if fname in inline_images:
                    continue
                fpath = os.path.join(os.path.dirname(__file__), 'static', 'email_images', fname)
                if os.path.exists(fpath):
                    try:
                        with open(fpath, 'rb') as f:
                            b64 = base64.b64encode(f.read()).decode('ascii')
                        mtype = mimetypes.guess_type(fpath)[0] or 'image/png'
                        inline_images[fname] = {"mimeType": mtype, "base64": b64}
                    except Exception:
                        pass
            base_payload = {
                "to_email": to_email,
                "subject": subject,
                "html_content": html_content,
                "text_body": plain_text,
                "sender_name": EMAIL_SENDER_NAME,
                "reply_to": GMAIL_SENDER,
            }
            payload = dict(base_payload)
            if inline_images:
                payload["inline_images"] = inline_images
            resp = requests.post(GOOGLE_SCRIPT_URL, json=payload, timeout=20)
            if resp.status_code != 200 and inline_images:
                resp = requests.post(GOOGLE_SCRIPT_URL, json=base_payload, timeout=20)
            if resp.status_code == 200:
                print(f"[OK] Email enviado com sucesso via APPS SCRIPT para {to_email}.")
                return True
            else:
                LAST_EMAIL_ERROR = f"Apps Script HTTP {resp.status_code}: {resp.text[:160]}"
                print(f"[ERRO] {LAST_EMAIL_ERROR}")
                return False
        except Exception as e:
            LAST_EMAIL_ERROR = f"Falha Apps Script: {e}"
            print(f"[ERRO] {LAST_EMAIL_ERROR}")
            return False

    # 2. Fallback via SMTP (Trava na porta 587 no Render Free)
    # Usa 'related' para embutir imagens e 'alternative' para texto puro e HTML
    sender_domain = GMAIL_SENDER.split('@')[-1] if '@' in GMAIL_SENDER else 'gmail.com'
    msg = MIMEMultipart('related')
    msg['Subject'] = subject
    msg['From'] = f"{EMAIL_SENDER_NAME} <{GMAIL_SENDER}>"
    msg['Reply-To'] = GMAIL_SENDER
    msg['To'] = to_email
    msg['Date'] = formatdate(localtime=True)
    msg['Message-ID'] = make_msgid(domain=sender_domain)
    msg['MIME-Version'] = '1.0'
    
    msg_alt = MIMEMultipart('alternative')
    msg.attach(msg_alt)

    # Versão text/plain limpa com links preservados
    msg_alt.attach(MIMEText(plain_text, 'plain', 'utf-8'))

    # Padrão para achar imagens em static/email_images ou ./images
    image_pattern = r'src=["\']([^"\']*?(?:static/email_images|images)/([^"\'\s?]+))["\']'
    
    # Função para trocar URL por cid:
    def replace_image(match):
        filename = match.group(2)
        return f'src="cid:{filename}"'

    new_html = re.sub(image_pattern, replace_image, html_content)
    msg_alt.attach(MIMEText(new_html, 'html', 'utf-8'))

    # Anexa as imagens encontradas no email (deduplicado)
    attached_files = set()
    for match in re.finditer(image_pattern, html_content):
        filename = match.group(2)
        if filename in attached_files:
            continue
        attached_files.add(filename)
        filepath = os.path.join(os.path.dirname(__file__), 'static', 'email_images', filename)
        if os.path.exists(filepath):
            try:
                with open(filepath, 'rb') as f:
                    img_data = f.read()
                img = MIMEImage(img_data)
                img.add_header('Content-ID', f'<{filename}>')
                img.add_header('X-Attachment-Id', filename)
                img.add_header('Content-Disposition', 'inline', filename=filename)
                msg.attach(img)
            except Exception as e:
                print(f"[ERRO] Falha ao anexar imagem {filename}: {e}")

    # 2. Conexão SMTP com blindagem de porta (465 SSL primária para evitar bloqueio da 587, com fallback para 587)
    smtp_server = os.environ.get("SMTP_SERVER", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", 465))

    # Tentativa primária: Porta 465 (SSL direto)
    try:
        if smtp_port == 465:
            server = smtplib.SMTP_SSL(smtp_server, 465, timeout=10)
        else:
            server = smtplib.SMTP(smtp_server, smtp_port, timeout=10)
            server.starttls()
            
        server.login(GMAIL_SENDER, GMAIL_PASSWORD)
        server.sendmail(GMAIL_SENDER, to_email, msg.as_string())
        server.quit()
        print(f"[OK] Email enviado com sucesso via SMTP ({smtp_port}) para {to_email}.")
        return True
    except Exception as e_primary:
        print(f"[WARN] Falha no envio SMTP pela porta {smtp_port}: {e_primary}. Tentando porta alternativa...")
        try:
            alt_port = 587 if smtp_port == 465 else 465
            if alt_port == 465:
                server = smtplib.SMTP_SSL(smtp_server, 465, timeout=10)
            else:
                server = smtplib.SMTP(smtp_server, 587, timeout=10)
                server.starttls()
            server.login(GMAIL_SENDER, GMAIL_PASSWORD)
            server.sendmail(GMAIL_SENDER, to_email, msg.as_string())
            server.quit()
            print(f"[OK] Email enviado com sucesso via SMTP ({alt_port}) para {to_email}.")
            return True
        except Exception as e_sec:
            LAST_EMAIL_ERROR = f"SMTP ({smtp_port}/{alt_port}): {e_sec}"
            print(f"[ERRO] Erro ao enviar via SMTP (portas 465 e 587 falharam): {e_sec}")
            return False
