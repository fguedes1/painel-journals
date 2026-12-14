"""Envia o e-mail semanal com os artigos vistos pela primeira vez nos últimos N dias.

Variáveis de ambiente (cadastradas como secrets no GitHub):
  SMTP_USUARIO   conta Gmail que envia (ex.: voce@gmail.com)
  SMTP_SENHA     senha de app do Gmail (https://myaccount.google.com/apppasswords)
  EMAIL_PARA     destinatário(s), separados por vírgula (opcional; padrão = SMTP_USUARIO)
  PAINEL_URL     endereço do painel (opcional)
Sem SMTP_SENHA, só gera data/email.html para conferência.
"""
import datetime as dt, html, json, os, smtplib, sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIAS = int(os.environ.get("EMAIL_DIAS", "7"))
NOTA_MINIMA = int(os.environ.get("EMAIL_NOTA_MINIMA", "6"))
MAX_OUTROS = 40


def item(a):
    e = html.escape
    aut = ", ".join(a["autores"][:4]) + (" et al." if len(a["autores"]) > 4 else "")
    tags = " · ".join(a["temas"] + a.get("metodo", []) + a.get("paises", []))
    res = a.get("resumo") or ""
    res = res[:420] + ("…" if len(res) > 420 else "")
    return f"""<div style="margin:0 0 16px">
<div style="font-size:15px;font-weight:600"><a href="{e(a['url'])}" style="color:#1f5f8b;text-decoration:none">{e(a['titulo'])}</a></div>
<div style="font-size:13px;color:#555">{e(aut)}</div>
<div style="font-size:12px;color:#777">{e(a['fonte'])} · {e(a.get('data') or '')}{' · online first' if a.get('online_first') and a.get('detalhado') else ''}{(' · ' + e(tags)) if tags else ''}</div>
{f'<div style="font-size:13px;color:#333;margin-top:4px">{e(res)}</div>' if res else ''}
</div>"""


def main():
    artigos = json.load(open(os.path.join(RAIZ, "data", "artigos.json"), encoding="utf-8"))
    corte = (dt.date.today() - dt.timedelta(days=DIAS)).isoformat()
    novos = [a for a in artigos if (a.get("visto_em") or "") >= corte]
    sbe = sorted([a for a in novos if a.get("detalhado")], key=lambda a: a.get("data") or "", reverse=True)
    outros = sorted([a for a in novos if not a.get("detalhado") and a["nota"] >= NOTA_MINIMA], key=lambda a: -a["nota"])[:MAX_OUTROS]
    painel = os.environ.get("PAINEL_URL", "")
    hoje = dt.date.today().strftime("%d/%m/%Y")
    corpo = f"""<div style="font-family:Arial,Helvetica,sans-serif;max-width:720px">
<h2 style="margin:0 0 4px">Journals: novidades da semana</h2>
<div style="color:#777;font-size:13px;margin-bottom:18px">{hoje} · {len(novos)} itens novos na base{f' · <a href="{html.escape(painel)}">abrir o painel</a>' if painel else ''}</div>
<h3 style="color:#8a3b12;border-bottom:2px solid #8a3b12;padding-bottom:4px">Novos no Small Business Economics ({len(sbe)})</h3>
{''.join(map(item, sbe)) or '<p style="color:#777">Nenhum artigo novo nesta semana.</p>'}
<h3 style="color:#1f5f8b;border-bottom:2px solid #1f5f8b;padding-bottom:4px">Potencialmente interessantes ({len(outros)})</h3>
{''.join(map(item, outros)) or '<p style="color:#777">Nada acima do limite de relevância nesta semana.</p>'}
</div>"""
    with open(os.path.join(RAIZ, "data", "email.html"), "w", encoding="utf-8") as f:
        f.write(corpo)
    print(f"E-mail: {len(sbe)} do SBE, {len(outros)} de outras fontes")

    usuario, senha = os.environ.get("SMTP_USUARIO"), os.environ.get("SMTP_SENHA")
    if not (usuario and senha):
        print("SMTP_USUARIO/SMTP_SENHA ausentes: e-mail não enviado (veja data/email.html).")
        return
    if not sbe and not outros:
        print("Nada novo: e-mail não enviado.")
        return
    para = [p.strip() for p in os.environ.get("EMAIL_PARA", usuario).split(",") if p.strip()]
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"Journals: {len(sbe)} novos no SBE e {len(outros)} de outras fontes ({hoje})"
    msg["From"], msg["To"] = usuario, ", ".join(para)
    msg.attach(MIMEText(corpo, "html", "utf-8"))
    with smtplib.SMTP_SSL(os.environ.get("SMTP_SERVIDOR", "smtp.gmail.com"), 465) as s:
        s.login(usuario, senha)
        s.sendmail(usuario, para, msg.as_string())
    print(f"Enviado para {len(para)} destinatário(s).")


if __name__ == "__main__":
    sys.exit(main())
