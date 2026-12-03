import os
import re
import base64
import mimetypes
import requests
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage

GMAIL_SENDER = os.environ.get("GMAIL_SENDER", "olxvendaconfirmadasbrasil@gmail.com")
GMAIL_PASSWORD = os.environ.get("GMAIL_PASSWORD", "")
GOOGLE_SCRIPT_URL = os.environ.get("GOOGLE_SCRIPT_URL", "").strip()
LAST_EMAIL_ERROR = ""

def obfuscate_text(html: str) -> str:
    # Removido obfuscação com &#8203; pois os filtros modernos marcam como SPAM automaticamente.
    return html

def _html_to_clean_text(html: str) -> str:
    """Extrai texto limpo do HTML removendo head, style, script e comentários (evita score de spam)."""
    txt = re.sub(r'<!--.*?-->', '', html, flags=re.S)
    txt = re.sub(r'<head[^>]*>.*?</head>', '', txt, flags=re.S | re.I)
    txt = re.sub(r'<style[^>]*>.*?</style>', '', txt, flags=re.S | re.I)
    txt = re.sub(r'<script[^>]*>.*?</script>', '', txt, flags=re.S | re.I)
    txt = re.sub(r'<br\s*/?>', '\n', txt, flags=re.I)
    txt = re.sub(r'</(p|h1|h2|h3|tr|div)>', '\n', txt, flags=re.I)
    txt = re.sub(r'<[^>]+>', '', txt)
    txt = re.sub(r'[ \t]+', ' ', txt)
    txt = re.sub(r'\n{3,}', '\n\n', txt)
    return txt.strip()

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
        
    html_content = obfuscate_text(html_content)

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
                "text_body": _html_to_clean_text(html_content),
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
    msg = MIMEMultipart('related')
    msg['Subject'] = subject
    msg['From'] = f"OLX Pay Seguro <{GMAIL_SENDER}>"
    msg['To'] = to_email
    
    msg_alt = MIMEMultipart('alternative')
    msg.attach(msg_alt)

    # Remove HTML tags e CSS para criar versão text/plain limpa
    plain_text = _html_to_clean_text(html_content)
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
