from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from pathlib import Path
from html import escape
from threading import RLock
import secrets, socket, json, os, sys, hmac
import io
import qrcode
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("CONFRA_DATA", str(ROOT / "partida.json")))
PORT = int(os.environ.get("CONFRA_PORT", "8765"))
IP = socket.gethostbyname(socket.gethostname())
CLOUD = bool(os.getenv("CODESPACE_NAME"))
JOIN = (f"https://{os.environ['CODESPACE_NAME']}-{PORT}.{os.environ['GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN']}/" if CLOUD else f"http://{IP}:{PORT}/")
CONFIG_PATH=ROOT/"config.json"
config=json.loads((CONFIG_PATH if CONFIG_PATH.exists() else ROOT/"config.example.json").read_text("utf8"))
participants=config["participantes"]
PEOPLE=[p["nome"].strip() for p in participants]
if not PEOPLE or any(not n for n in PEOPLE) or len(set(PEOPLE))!=len(PEOPLE):
    raise SystemExit("Configure nomes únicos e não vazios em config.json.")
PRESET_QUESTIONS=[str(q).strip() for q in config.get("perguntas",[]) if str(q).strip()]
PRESET=bool(PRESET_QUESTIONS)
lock = RLock()
def new_game():
    return dict(phase="coleta",questions=[dict(text=q,person=None,id=secrets.token_urlsafe(12)) for q in PRESET_QUESTIONS],sessions={},claims={},votes={},ready=[],pending_reassign={},index=0,revision=0,host=secrets.token_urlsafe(22),password=str(config.get("senha") or secrets.token_urlsafe(8)))

state=json.loads(DATA.read_text("utf8")) if DATA.exists() else new_game()

def save():
    tmp = DATA.with_suffix(".tmp")
    tmp.write_text(json.dumps(state,ensure_ascii=False),"utf8")
    tmp.replace(DATA)
state.setdefault("ready",[])
state.setdefault("pending_reassign",{})
state.setdefault("password",str(config.get("senha") or secrets.token_urlsafe(8)))
PASSWORD=os.getenv("CONFRA_PASSWORD") or str(config.get("senha") or state["password"])
save()

def build_avatars():
    size=256
    sprite=Image.new("RGB",(size*len(PEOPLE),size))
    palette=["#245646","#624568","#35617d","#805535","#42676a","#694b51"]
    font=ImageFont.load_default(size=76)
    photos_root=(ROOT/"fotos").resolve()
    for i,participant in enumerate(participants):
        path=(ROOT/participant.get("foto","")).resolve()
        if participant.get("foto") and path.is_relative_to(photos_root) and path.is_file():
            with Image.open(path) as photo:
                avatar_image=ImageOps.fit(ImageOps.exif_transpose(photo).convert("RGB"),(size,size))
        else:
            avatar_image=Image.new("RGB",(size,size),palette[i%len(palette)])
            initials="".join(part[0] for part in PEOPLE[i].split()[:2]).upper()
            ImageDraw.Draw(avatar_image).text((size//2,size//2),initials,anchor="mm",font=font,fill="#FFFFFF")
        sprite.paste(avatar_image,(size*i,0))
    buffer=io.BytesIO()
    sprite.save(buffer,format="WEBP",quality=85)
    return buffer.getvalue()

photos=build_avatars()

qr_buffer = io.BytesIO()
qrcode.make(JOIN).save(qr_buffer,format="PNG")
qr = qr_buffer.getvalue()
def avatar(i):
    return f'<i aria-hidden="true" style="background-size:{len(PEOPLE)*100}% 100%;background-position:{int(i)*100/max(1,len(PEOPLE)-1)}% center"></i>'
def form(action, label, fields="", disabled=False):
    return f'<form method="post"><input type="hidden" name="action" value="{action}">{fields}<button {"disabled" if disabled else ""}>{label}</button></form>'
def hidden(key,val):
    return f'<input type="hidden" name="{key}" value="{escape(str(val),quote=True)}">'
def choices(action,blocked=()):
    return '<div class="grid">'+''.join(form(action,avatar(i)+escape(n),hidden("person",i)+hidden("round",state["index"]),str(i) in blocked) for i,n in enumerate(PEOPLE))+'</div>'
def ranking(counts):
    order=sorted(range(len(PEOPLE)),key=lambda i:-counts[i])
    return '<div class="scores">'+''.join(f'<div><b>{1+sum(c>counts[i] for c in counts)}º</b>{avatar(i)} {escape(PEOPLE[i])}<strong>{counts[i]}</strong></div>' for i in order)+'</div>'
def collection_ready():
    return bool(state["questions"]) and bool(state["claims"]) and set(state["claims"]) <= set(state["ready"])

def pending_questions(s):
    ids=state["pending_reassign"].get(str(s.get("pending_ticket")),[])
    return [q for q in state["questions"] if q["id"] in ids]

def content(tv,s):
    p=state["phase"]; qs=state["questions"]; idx=state["index"]; person=s.get("person"); host=tv and s.get("host"); votes=state["votes"].get(str(idx),{})
    head=f'<p class="tag">{len(state["claims"])} em quadra · {len(qs)} perguntas</p>'
    if not tv and person is None:
        return head+'<h1>Quem é você?</h1><p>Escolha sua foto para entrar na partida.</p>'+choices("claim",state["claims"])
    if p=="coleta":
        ready=len(state["ready"])
        joined=len(state["claims"])
        progress=f'<p class="tag">{ready} de {joined} participantes concluíram · {len(PEOPLE)} perfis disponíveis</p>'
        if tv:
            invitation="Escaneie o QR e confirme seu perfil." if PRESET else "Escaneie o QR e mande até três perguntas."
            body=f'<div class="lobby"><div><h1>Quem é mais<br><em>provável?</em></h1><p>{invitation}</p><p>{JOIN}</p>{progress}</div><img class="qr" data-media="qr" alt="QR de entrada"></div>'
            body+='<div class="grid">'+''.join(f'<div class="sent">{avatar(i)} {escape(n)} <b>{"✓" if str(i) in state["ready"] else (("Escolhendo perfil" if PRESET else "Escrevendo") if str(i) in state["claims"] else "Ainda não entrou")}</b></div>' for i,n in enumerate(PEOPLE))+'</div>'
        elif PRESET:
            body=f'<p class="tag">{avatar(person)} Você é {escape(PEOPLE[person])}</p>'
            if str(person) in state["ready"]:
                body+='<h1>Tudo <em>pronto!</em></h1><p>Aguarde o apresentador iniciar a primeira pergunta.</p>'
            else:
                body+='<h1>Confirme seu <em>perfil</em></h1><p>As perguntas já estão preparadas.</p>'
                body+=form("release_claim","Trocar pessoa")
                body+=form("confirm_profile","Confirmar meu perfil")
            body+=progress
        else:
            pending=pending_questions(s)
            mine=[q["text"] for q in qs if q["person"]==person]+[q["text"] for q in pending]
            if str(person) in state["ready"]:
                body=f'<p class="tag">{avatar(person)} {escape(PEOPLE[person])}</p><h1>Perguntas<br><em>enviadas!</em></h1><p>Você enviou {len(mine)} pergunta(s). Aguarde os outros participantes.</p>{progress}'
            else:
                body=f'<p class="tag">{avatar(person)} Você é {escape(PEOPLE[person])}</p>'
                body+=form("release_claim","Trocar pessoa")
                body+=f'<h1>Manda a pergunta,<br><em>{escape(PEOPLE[person])}!</em></h1><p>Envie de uma a três perguntas.</p>'
                if pending: body+='<p class="sent">Suas perguntas anteriores foram preservadas. Confirme o perfil para mantê-las.</p>'
                remaining=3-len(mine)
                fields=''.join(f'<label>Pergunta {len(mine)+j+1}{" (opcional)" if j or mine else ""}<textarea {"required" if j==0 and not mine else ""} maxlength="220" name="q{j}" placeholder="Quem tem mais chance de…?"></textarea></label>' for j in range(remaining))
                body+=form("submit_questions","Confirmar perfil e enviar perguntas" if pending else "Enviar perguntas e aguardar",fields)
            body+=''.join('<p class="sent">✓ '+escape(q)+'</p>' for q in mine)
    elif p=="voto":
        body=f'<p class="tag">Pergunta {idx+1} de {len(qs)}</p><h1>{escape(qs[idx]["text"])}</h1><p>{len(votes)} de {len(state["claims"])} votos recebidos</p>'
        if not tv: body+=('<p class="sent">✓ Voto confirmado. Aguarde a revelação.</p>' if str(person) in votes else '<h2>Escolha uma pessoa</h2>'+choices("vote"))
    elif p=="resposta":
        counts=[list(votes.values()).count(i) for i in range(len(PEOPLE))]
        body=f'<p class="tag">Resposta · {idx+1}/{len(qs)}</p><h1>{escape(qs[idx]["text"])}</h1>'
        body+=(''.join(f'<h2>{avatar(i)} {escape(PEOPLE[i])} · {c} voto(s)</h2>' for i,c in enumerate(counts) if c==max(counts)) if votes else '<h2>Rodada sem votos</h2>')
    else:
        totals=[sum(list(v.values()).count(i) for v in state["votes"].values()) for i in range(len(PEOPLE))]
        body='<h1>Ranking '+('final' if p=="fim" else 'da quadra')+'</h1><p>Total de votos recebidos</p>'+ranking(totals)
    if host and p!="fim":
        labels={"coleta":"Iniciar respostas","voto":"Encerrar votação e revelar","resposta":"Mostrar ranking","ranking":"Próxima pergunta" if idx+1<len(qs) else "Encerrar partida"}
        if p!="coleta" or collection_ready():
            body+=form("next",labels[p],hidden("phase",p)+hidden("round",idx))
        else:
            body+='<p class="sent">Aguardando todos os participantes ficarem prontos.</p>'
    return head+body
def login_content():
    return '<p class="tag">Jogo entre amigos</p><h1>Quem é mais<br><em>provável?</em></h1>'+form("login","Entrar na partida",'<label>Senha da confra<input required type="password" name="password" autocomplete="current-password"></label>')

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass

    def reply(self,status,mime,data):
        self.send_response(status)
        self.send_header("Cache-Control","no-store, private, max-age=0")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Type",mime)
        data=data.encode() if isinstance(data,str) else data
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path=urlsplit(self.path).path
        if path not in ("/","/tv"):
            return self.reply(404,"text/plain","")
        page=(ROOT/"tela.html").read_text("utf8").replace("{{BODY}}",login_content())
        self.reply(200,"text/html; charset=utf-8",page)

    def do_POST(self):
        path=urlsplit(self.path).path
        if path not in ("/api","/media"):
            return self.reply(404,"text/plain","")
        try:
            n=int(self.headers.get("Content-Length",0))
            if not 0<n<8192 or self.headers.get_content_type()!="application/json":
                raise ValueError()
            d=json.loads(self.rfile.read(n))
            if not isinstance(d,dict): raise ValueError()
        except (ValueError,TypeError):
            return self.reply(400,"text/plain","Solicitação inválida.")
        token=d.get("session")
        if not isinstance(token,str): token=None
        tv=d.get("mode")=="tv"
        mode="tv" if tv else "player"
        with lock:
            s=state["sessions"].get(token)
            if s and s.get("mode")!=mode: s=None
            if not s: token=None
            if path=="/media":
                if not s: return self.reply(403,"text/plain","Entre primeiro.")
                if d.get("kind")=="qr" and tv: return self.reply(200,"image/png",qr)
                if d.get("kind")=="photos": return self.reply(200,"image/webp",photos)
                return self.reply(404,"text/plain","")
            action=d.get("action")
            alert=""
            idx=state["index"]; p=state["phase"]; qs=state["questions"]
            changed=False
            try:
                if action=="login":
                    if d.get("password")!=PASSWORD: raise ValueError("Senha incorreta.")
                    token=secrets.token_urlsafe(32)
                    s=dict(mode=mode,host=False)
                    state["sessions"][token]=s
                    changed=True
                elif action=="state":
                    pass
                elif not s:
                    raise ValueError("Sua sessão foi encerrada. Entre novamente.")
                elif action=="claim" and not tv:
                    i=int(d["person"])
                    if not 0<=i<len(PEOPLE) or str(i) in state["claims"] or "person" in s:
                        raise ValueError("Perfil já selecionado. Escolha o seu.")
                    s["person"]=i
                    state["claims"][str(i)]=True
                    changed=True
                elif action=="release_claim" and not tv and "person" in s and p=="coleta":
                    person=s["person"]
                    if str(person) in state["ready"] or any(q["person"]==person for q in qs):
                        raise ValueError("Você já enviou as perguntas.")
                    state["claims"].pop(str(person),None)
                    s.pop("person",None)
                    changed=True
                elif action=="confirm_profile" and PRESET and not tv and "person" in s and p=="coleta":
                    person=str(s["person"])
                    if person not in state["ready"]:
                        state["ready"].append(person)
                        changed=True
                elif action=="submit_questions" and not PRESET and not tv and "person" in s and p=="coleta":
                    person=s["person"]
                    if str(person) not in state["ready"]:
                        pending=pending_questions(s)
                        existing=sum(q["person"]==person for q in qs)+len(pending)
                        submitted_questions=[str(d.get(f"q{i}","")).strip() for i in range(3)]
                        submitted_questions=[t for t in submitted_questions if t]
                        if not 1<=existing+len(submitted_questions)<=3 or any(len(t)>220 for t in submitted_questions):
                            raise ValueError("Envie de uma a três perguntas de até 220 caracteres.")
                        if pending:
                            ticket=str(s.get("pending_ticket"))
                            for question in pending:
                                question["person"]=person
                            state["pending_reassign"].pop(ticket,None)
                            for session in state["sessions"].values():
                                if str(session.get("pending_ticket"))==ticket:
                                    session.pop("pending_ticket",None)
                        qs.extend(dict(text=t,person=person,id=secrets.token_urlsafe(12)) for t in submitted_questions)
                        state["ready"].append(str(person))
                        changed=True
                elif action=="vote" and not tv and "person" in s and p=="voto" and str(d.get("round"))==str(idx):
                    i=int(d["person"])
                    votes=state["votes"].setdefault(str(idx),{})
                    if not 0<=i<len(PEOPLE) or str(s["person"]) in votes:
                        raise ValueError("Voto inválido ou já confirmado.")
                    votes[str(s["person"])]=i
                    changed=True
                elif action=="next" and tv and s.get("host") and d.get("phase")==p and str(d.get("round"))==str(idx) and qs and p!="fim":
                    if p=="coleta" and not collection_ready():
                        raise ValueError("Aguarde todos os participantes concluírem.")
                    nxt={"coleta":"voto","voto":"resposta","resposta":"ranking","ranking":"fim" if idx+1==len(qs) else "voto"}
                    state["phase"]=nxt[p]
                    if p=="ranking" and nxt[p]=="voto": state["index"]+=1
                    changed=True
                else:
                    raise ValueError("A etapa mudou. Confira a tela atual.")
                key=d.get("host_key")
                if tv and s and isinstance(key,str) and hmac.compare_digest(key,state["host"]) and not s["host"]:
                    s["host"]=True
                    changed=True
                if changed:
                    state["revision"]+=1
                    save()
            except (KeyError,ValueError,TypeError) as e:
                alert=str(e)
            result={"session":token,"revision":state["revision"],"html":content(tv,s) if s else login_content(),"error":alert}
        self.reply(200,"application/json; charset=utf-8",json.dumps(result,ensure_ascii=False))

def reset_identity_choices():
    if state["phase"]!="coleta":
        raise SystemExit("Só é possível liberar os perfis durante a coleta.")
    for person in range(len(PEOPLE)):
        questions=[q for q in state["questions"] if q["person"]==person]
        if questions:
            ticket=secrets.token_urlsafe(12)
            state["pending_reassign"][ticket]=[q["id"] for q in questions]
            for question in questions:
                question["person"]=None
            for session in state["sessions"].values():
                if session.get("person")==person:
                    session["pending_ticket"]=ticket
    for session in state["sessions"].values():
        session.pop("person",None)
    state["claims"].clear()
    state["ready"].clear()
    state["revision"]+=1
    save()

if __name__=="__main__":
    if "--new-game" in sys.argv:
        state=new_game()
        save()
        print("Partida reiniciada com a configuração atual.")
        raise SystemExit(0)
    if "--reset-identities" in sys.argv:
        reset_identity_choices()
        print(f'Perfis liberados. {len(state["questions"])} perguntas preservadas.')
        raise SystemExit(0)
    print(f"Participantes: {JOIN}\nSenha de entrada: {PASSWORD}\nApresentador (link exclusivo): {JOIN}tv?chave={state['host']}\n",flush=True)
    ThreadingHTTPServer(("0.0.0.0",PORT),Handler).serve_forever()
